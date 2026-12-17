# Blanket Run — Phase 1 Architecture

## 1. High-Level AWS Serverless Architecture

```mermaid
flowchart LR
    Client["Web / Mobile Client"] --> APIGW["Amazon API Gateway HTTP API ($default)"]
    APIGW -->|"JWT Authorizer (Protected Routes)"| Cognito["Amazon Cognito User Pool"]
    APIGW -->|"AWS_PROXY"| Lambda["AWS Lambda (Python 3.12 + Mangum + FastAPI)"]
    Lambda -->|"Cognito Auth Flows"| Cognito
    Lambda -->|"JWKS Public Keys (Cached)"| Cognito
    Lambda -->|"Least-Privilege CRUD / Transactions"| DDB["Amazon DynamoDB (4 Tables, PAY_PER_REQUEST)"]
    Lambda -->|"Structured JSON Logs"| CW["Amazon CloudWatch Logs"]
    PrepS3["Amazon S3 (Private Media Bucket - AES256)"] -.->|"Future Avatar Uploads"| Lambda
    PrepSQS1["Amazon SQS (blanket-run-notifications + DLQ)"] -.->|"Future Notifications"| Lambda
    PrepSQS2["Amazon SQS (blanket-run-processing + DLQ)"] -.->|"Future Async Jobs"| Lambda
```

## 2. Request Lifecycle

1. **Ingress (`API Gateway HTTP API v2`)**:
   - Enforces environment-specific CORS rules.
   - Routes marked with `CognitoJwtAuthorizer` verify the Bearer JWT (`iss`, `aud`/`client_id`, `exp`, RS256 signature) at the gateway edge before invoking Lambda.
   - Public routes (`/api/v1/health`, `/api/v1/auth/*`, public read endpoints) pass directly to Lambda.
2. **Lambda Execution (`app/handler.py`)**:
   - `Mangum(app, lifespan="off")` translates the API Gateway v2 HTTP event into ASGI scope for FastAPI.
3. **Middleware (`app/main.py`)**:
   - `request_context_middleware` binds `X-Request-ID` (or AWS `aws_request_id`) into `contextvars` so every structured log entry and JSON response includes correlation tracking.
   - `CORSMiddleware` applies origin restrictions.
4. **Defense-in-Depth Authentication & RBAC (`app/core/security.py`, `app/core/rbac.py`)**:
   - FastAPI dependencies re-verify the Cognito Bearer JWT using cached JWKS public keys, enforce `token_use`, resolve the Cognito `sub` to an internal `user_id` in `Users`, verify `account_status == "ACTIVE"`, and check server-side platform roles or organization-scoped memberships in DynamoDB.
5. **Service & Repository Layers (`app/services/`, `app/repositories/`)**:
   - Pydantic v2 validates inputs (`extra="forbid"` prevents mass-assignment / privilege escalation).
   - Repositories execute DynamoDB `GetItem`, `Query`, conditional `PutItem`/`UpdateItem`, and atomic `TransactWriteItems`. Zero `Scan` operations exist.
6. **Centralized Error Handling (`app/core/error_handlers.py`)**:
   - Maps domain exceptions (`AppError` hierarchy), validation errors, and unexpected exceptions to a consistent JSON error envelope without leaking stack traces or AWS internals.

## 3. IAM Least-Privilege Design

The Lambda execution role (`ApiFunctionRole` in `infrastructure/template.yaml`) follows strict least privilege:
- **CloudWatch Logs**: `logs:CreateLogStream` and `logs:PutLogEvents` scoped exclusively to `${ApiFunctionLogGroup.Arn}:*`.
- **DynamoDB**: Only `GetItem`, `PutItem`, `UpdateItem`, `DeleteItem`, `Query`, and `ConditionCheckItem` scoped to the exact 4 table ARNs and their `/index/*` ARNs. `dynamodb:Scan`, `dynamodb:*`, and wildcard `Resource: "*"` are explicitly avoided.

## 4. Infrastructure Preparation for Future Phases

- **Amazon S3 (`MediaAssetsBucket`)**: Private bucket (`blanket-run-<env>-media-<account>-<region>`) with `PublicAccessBlockConfiguration` enabled on all 4 settings, `BucketOwnerEnforced` ownership, and AES-256 encryption.
- **Amazon SQS (`NotificationsQueue` & `ProcessingQueue` + DLQs)**:
  - `blanket-run-<env>-notifications` (`VisibilityTimeout: 60s`, `MessageRetentionPeriod: 4 days`, SSE enabled) with `blanket-run-<env>-notifications-dlq` (`14-day` retention, `maxReceiveCount: 5`).
  - `blanket-run-<env>-processing` (`VisibilityTimeout: 120s`, `MessageRetentionPeriod: 7 days`, SSE enabled) with `blanket-run-<env>-processing-dlq` (`14-day` retention, `maxReceiveCount: 5`).
- **CloudWatch Log Groups**: Both Lambda (`/aws/lambda/blanket-run-<env>-api`) and API Gateway HTTP API access logs (`/aws/apigateway/blanket-run-<env>-http-api`) are explicitly configured with 14-day retention (`LogRetentionDays: 14`).

## 5. Production Documentation Policy

- In `local`, `dev`, and `staging`, FastAPI Swagger (`/docs`), ReDoc (`/redoc`), and `/openapi.json` are enabled by default.
- In `production`, `Settings.is_docs_enabled` disables `/docs`, `/redoc`, and `/openapi.json` (`None`) unless explicitly opted in via `DOCS_ENABLED=true`.

