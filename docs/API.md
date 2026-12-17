# API Reference (v1)

All endpoints are versioned under `/api/v1` and return consistent JSON envelopes.

## Response Envelopes

### Success
```json
{
  "success": true,
  "data": {},
  "message": "Optional message",
  "request_id": "uuid-or-aws-request-id"
}
```

### Error
```json
{
  "success": false,
  "error": {
    "code": "RESOURCE_CONFLICT",
    "message": "Username is already taken.",
    "request_id": "uuid-or-aws-request-id",
    "details": null
  }
}
```

Status codes: `400` Bad Request, `401` Authentication Required, `403` Insufficient Permissions, `404` Resource Not Found, `409` Resource Conflict, `422` Validation Error, `500` Internal Error.

## Endpoints

### Health
- `GET /api/v1/health` — Public. Returns non-sensitive service status (`status`, `service`, `version`, `environment`, `timestamp`).

### Authentication (Cognito-Backed)
- `POST /api/v1/auth/register` — Public. Registers user in Cognito and provisions `Users` metadata.
- `POST /api/v1/auth/verify-email` — Public. Confirms Cognito email verification code.
- `POST /api/v1/auth/resend-verification` — Public. Resends verification code.
- `POST /api/v1/auth/login` — Public. Authenticates via `USER_PASSWORD_AUTH` and returns Cognito tokens.
- `POST /api/v1/auth/refresh` — Public. Refreshes tokens via `REFRESH_TOKEN_AUTH`.
- `POST /api/v1/auth/forgot-password` — Public. Initiates Cognito password reset.
- `POST /api/v1/auth/reset-password` — Public. Confirms Cognito password reset code.
- `POST /api/v1/auth/logout` — Protected (Access Token). Calls Cognito `GlobalSignOut`.
- `POST /api/v1/auth/revoke` — Protected. Calls Cognito `RevokeToken` on a refresh token.

### User Profiles
- `POST /api/v1/users/profile` — Protected. Creates profile for authenticated user (`409` on duplicate profile or username).
- `GET /api/v1/users/me` — Protected. Returns private profile (`user_id`, `email`, `platform_roles`, profile fields).
- `PATCH /api/v1/users/me` — Protected. Updates authenticated user's profile (`extra="forbid"` rejects protected fields).
- `GET /api/v1/users/me/organizations` — Protected. Lists organization memberships for the authenticated user.
- `GET /api/v1/users/{user_id}` — Optional Auth. Returns public profile only (excludes `email`, `user_id`, `cognito_sub`, `platform_roles`, `account_status`).

### Organizations
- `POST /api/v1/organizations` — Protected (verified user + `VOLUNTEER`/`ORGANIZATION_ADMIN`/`PLATFORM_ADMIN`). Creates organization with `PENDING` status and assigns creator as `ORGANIZATION_ADMIN`.
- `GET /api/v1/organizations` — Optional Auth. Queries organizations via GSIs (`name_prefix`, `verification_status`, `city`, `limit`).
- `GET /api/v1/organizations/{organization_id}` — Optional Auth. Returns organization details.
- `PATCH /api/v1/organizations/{organization_id}` — Protected (`ORGANIZATION_ADMIN` of that org). Updates mutable metadata (`verification_status` cannot be self-modified).
- `POST /api/v1/organizations/{organization_id}/members` — Protected (`ORGANIZATION_ADMIN` of that org). Adds a member (`409` on duplicate membership).
- `GET /api/v1/organizations/{organization_id}/members` — Protected (active member of that org). Lists members of that organization.

