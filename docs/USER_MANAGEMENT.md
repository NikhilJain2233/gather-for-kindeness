# User Management

## Endpoints

| Method | Path | Authentication |
|---|---|---|
| GET | `/api/v1/users/me` | Cognito JWT |
| PATCH | `/api/v1/users/me` | Cognito JWT |
| GET | `/api/v1/users/{user_id}` | Optional |

`GET /users/me` automatically creates an idempotent default profile on first authenticated access.

## Example

```http
PATCH /api/v1/users/me
Authorization: Bearer <token>
Content-Type: application/json

{"full_name":"Alice Kind","username":"alice_kind","city":"Chicago","state":"IL"}
```

```json
{"success":true,"data":{"user_id":"...","email":"alice@example.org","full_name":"Alice Kind","username":"alice_kind","city":"Chicago","state":"IL","account_status":"ACTIVE","created_at":"...","updated_at":"..."},"request_id":"..."}
```

Protected fields (`user_id`, roles, and account status) are not accepted in profile request schemas. Public profiles exclude email and internal account fields. Duplicate usernames are enforced by a conditional DynamoDB lock. Common errors include `401 AUTHENTICATION_REQUIRED`, `409 RESOURCE_CONFLICT`, and `422` Pydantic validation errors.

