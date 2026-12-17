# Local Development, Testing & AWS Deployment Guide

## 1. Local FastAPI Development

```powershell
# Create virtual environment and install dependencies
uv venv .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements-dev.txt

# Copy environment template
Copy-Item .env.example .env

# Run FastAPI with hot reload
uvicorn app.main:app --reload --port 8000
```

Swagger UI is available at `http://localhost:8000/docs` when `ENVIRONMENT=local`.

## 2. Docker Compose & DynamoDB Local

Start DynamoDB Local and the containerized API:

```powershell
docker compose -f docker/docker-compose.yml up --build -d
```

Initialize the 4 DynamoDB tables and GSIs against DynamoDB Local (`http://localhost:8001`):

```powershell
$env:DYNAMODB_ENDPOINT_URL="http://localhost:8001"
python scripts/init_local_db.py
```

### Important Note on Local Emulation Boundaries

- **DynamoDB Local** emulates DynamoDB tables, GSIs, conditional writes, and `TransactWriteItems`, but does **not** emulate Amazon Cognito User Pools or API Gateway HTTP API JWT authorizers.
- Unit and integration tests in `tests/` use **Moto** (`mock_aws`) plus RSA-signed JWTs to test JWT validation, Cognito flows, and DynamoDB transactions offline.
- Real Cognito login, email delivery, and API Gateway JWT authorization tests require a deployed AWS development environment (`@pytest.mark.aws_live`).

## 3. Running Tests & Validation

```powershell
# Run all unit, integration, and infrastructure tests
pytest -v

# Run by category
pytest -m unit -v
pytest -m integration -v
pytest -m infra -v

# Lint Python code
ruff check app tests scripts

# Validate SAM / CloudFormation template
cfn-lint infrastructure/template.yaml
```

## 4. AWS SAM Local Invocation & Deployment

> **Note**: AWS SAM CLI (`sam`) must be installed to run local Lambda invocations or deploy to AWS.

### Validate & Build Locally
```powershell
sam validate --template-file infrastructure/template.yaml --lint
sam build --template-file infrastructure/template.yaml
```

### Local Lambda Event Invocation
```powershell
sam local start-api --template-file .aws-sam/build/template.yaml
```

### Deploy to AWS (Requires Explicit Approval & AWS Credentials)
Use `infrastructure/samconfig.toml.example` as a starting template for separate `dev` and `production` parameter profiles (`samconfig.toml` is gitignored):

```powershell
# Development environment
sam deploy --config-file infrastructure/samconfig.toml.example --config-env dev `
  --template-file .aws-sam/build/template.yaml

# Production environment (explicit CORS origins, DocsEnabled=false, PITR=true)
sam deploy --config-file infrastructure/samconfig.toml.example --config-env production `
  --template-file .aws-sam/build/template.yaml
```

### Real AWS Cognito Dev Testing (After Deployment)
1. Capture `CognitoUserPoolId`, `CognitoUserPoolClientId`, and `ApiEndpointUrl` from CloudFormation outputs.
2. Configure `.env` with the real `COGNITO_USER_POOL_ID` and `COGNITO_CLIENT_ID`.
3. Register via `POST /api/v1/auth/register`, verify the email confirmation code via `POST /api/v1/auth/verify-email`, and log in via `POST /api/v1/auth/login` to obtain real RS256 Cognito tokens.

