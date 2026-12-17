# Blanket Run — Phase 1 Backend Foundation & Authentication

Blanket Run is a gamified social-impact and volunteer coordination platform built on a fully serverless, AWS-native architecture.

Phase 1 delivers the **backend foundation, Amazon Cognito authentication, DynamoDB data model, user profiles, organization management, organization-scoped RBAC, AWS SAM infrastructure, tests, and documentation**.

## Technology Stack

- **Backend**: Python 3.12+, FastAPI, Mangum, Pydantic v2, boto3, PyJWT (RS256/JWKS)
- **AWS Services**: AWS Lambda, Amazon API Gateway (HTTP API v2), Amazon Cognito User Pools, Amazon DynamoDB (`TransactWriteItems`), Amazon S3 (presigned delivery proofs), Amazon SQS + DLQ + Amazon SNS (cold-wave & mid-route alerts), EventBridge Schedule, Amazon CloudWatch, AWS IAM
- **Infrastructure**: AWS SAM / CloudFormation (`infrastructure/template.yaml`), Docker & Docker Compose
- **Testing**: Pytest, Moto (isolated AWS emulation), HTTPX/TestClient, `cfn-lint`

## Project Structure

```text
├── app/
│   ├── api/v1/routes/       # health, auth, users, organizations, dispatch, parcels endpoints
│   ├── core/                # config, structured logging, exceptions, JWT verifier, RBAC
│   ├── db/                  # DynamoDB/AWS clients & serialization helpers
│   ├── repositories/        # Users, Organizations, Donations, Missions, Parcels, Dispatch
│   ├── schemas/             # Pydantic v2 request/response models
│   ├── services/            # Auth, User, Organization, Sprint2, Dispatch business logic
│   ├── workers/             # SQS notifications worker & EventBridge weather sync Lambda
│   ├── main.py              # FastAPI app factory
│   └── handler.py           # Mangum Lambda handler
├── infrastructure/
│   └── template.yaml        # AWS SAM infrastructure template
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml   # DynamoDB Local + local API container
├── scripts/
│   └── init_local_db.py     # Initializes local DynamoDB tables & GSIs
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATABASE.md
│   ├── AUTHENTICATION.md
│   ├── API.md
│   └── LOCAL_DEVELOPMENT.md
└── tests/
    ├── unit/
    ├── integration/
    └── infra/
```

## Quick Start (Local)

```powershell
# 1. Create and activate virtual environment
uv venv .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements-dev.txt

# 2. Configure local environment
Copy-Item .env.example .env

# 3. Run unit, integration, and infrastructure tests (uses Moto isolated AWS mocks)
pytest -v

# 4. Start FastAPI locally
uvicorn app.main:app --reload --port 8000
```

Visit Swagger UI at `http://localhost:8000/docs` in `local` mode (disabled by default in `production`).

## Documentation Index

- [Architecture & Request Lifecycle](docs/ARCHITECTURE.md)
- [DynamoDB Schema & Access Patterns](docs/DATABASE.md)
- [Authentication & RBAC](docs/AUTHENTICATION.md)
- [API Reference](docs/API.md)
- [Local Development & AWS Deployment](docs/LOCAL_DEVELOPMENT.md)
- [Winter Dispatch, Mid-Route Rerouting & S3 Proofs](docs/DISPATCH_WORKFLOW.md)

