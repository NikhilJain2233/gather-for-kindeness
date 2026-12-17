# Authentication & Role-Based Access Control (RBAC)

## 1. Identity Provider Design

- **Amazon Cognito User Pools** is the sole credential and password store.
- No custom password hashing or secondary password table exists in DynamoDB or FastAPI.
- The `/api/v1/auth/*` endpoints delegate directly to Cognito (`SignUp`, `ConfirmSignUp`, `ResendConfirmationCode`, `InitiateAuth`, `ForgotPassword`, `ConfirmForgotPassword`, `GlobalSignOut`, `RevokeToken`) without logging or persisting passwords or tokens.

## 2. JWT Validation & JWKS Caching

Protected routes use a two-layer verification model:
1. **Edge Verification (API Gateway HTTP API)**: `CognitoJwtAuthorizer` validates the `Authorization: Bearer <token>` header against the Cognito User Pool issuer and app client audience before invoking Lambda.
2. **Application Verification (`app/core/security.py`)**:
   - Enforces `alg == "RS256"` and non-empty `kid`.
   - Fetches and caches Cognito public keys from `{cognito_issuer}/.well-known/jwks.json` using a thread-safe TTL cache (`COGNITO_JWKS_CACHE_TTL_SECONDS`, default `3600` seconds) with rate-limited rotation refresh on unknown `kid`.
   - Validates signature, `exp` (with small configurable clock leeway), `iss`, `sub`, and `token_use` (`access` or `id`).
   - Validates `client_id` for `access` tokens and `aud` for `id` tokens.

## 3. FastAPI Authentication Dependencies (`app/core/rbac.py`)

- `require_authenticated_user` (alias `get_current_user`): Requires a valid Cognito Bearer JWT, resolves/provisions the internal `Users` record from `cognito_sub`, and verifies `account_status == "ACTIVE"`.
- `get_optional_user`: Returns `None` if no `Authorization` header is present; still rejects malformed or invalid Bearer tokens with `401`.
- `require_verified_user`: Requires `email_verified == True` (from verified JWT claim or confirmed `Users` record) and raises `403` otherwise.

## 4. Application-Level RBAC & Organization Isolation

### Roles (`PlatformRole`)
- `VOLUNTEER`
- `ORGANIZATION_ADMIN`
- `ORGANIZATION_MEMBER`
- `COLLECTION_MANAGER`
- `SHELTER_MANAGER`
- `PLATFORM_ADMIN`

### Authorization Dependencies
- `require_platform_role(*roles)`: Enforces server-stored platform roles (`Users.platform_roles` and valid `cognito:groups`). Never accepts roles from request bodies.
- `require_organization_membership`: Reads `organization_id` from the URL path and verifies an `ACTIVE` record in `OrganizationMemberships` for `(ORG#<organization_id>, MEMBER#<user_id>)`.
- `require_organization_role(*roles)`: Enforces both active membership in `organization_id` and that `membership_role` is in `roles`.

### Cross-Organization Isolation Guarantee
A user who is `ORGANIZATION_ADMIN` in Organization A and `ORGANIZATION_MEMBER` in Organization B is authorized for admin actions **only** on Organization A. Attempting `PATCH /api/v1/organizations/{org_B_id}` or `POST /api/v1/organizations/{org_B_id}/members` fails with `403 Forbidden` because permissions are evaluated strictly against `PK = ORG#<organization_id>, SK = MEMBER#<user_id>`.

