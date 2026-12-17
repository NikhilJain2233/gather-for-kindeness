# Organization Management

## Endpoints

| Method | Path | Authentication / Authorization |
|---|---|---|
| POST | `/api/v1/organizations` | Authenticated user |
| GET | `/api/v1/organizations/{organization_id}` | API policy |
| PATCH | `/api/v1/organizations/{organization_id}` | Organization admin |
| GET | `/api/v1/organizations` | Optional |
| GET | `/api/v1/organizations/{organization_id}/members` | Active organization member |
| POST | `/api/v1/organizations/{organization_id}/members` | Organization admin |
| PATCH | `/api/v1/organizations/{organization_id}/members/{user_id}` | Organization admin |
| DELETE | `/api/v1/organizations/{organization_id}/members/{user_id}` | Organization admin |

Creation fields include `name`, `slug`, `description`, `logo_url`, `organization_type`, `city`, and `state`. Supported types are `NGO`, `SHELTER`, `COMMUNITY`, `NON_PROFIT`, and `OTHER`. The creator becomes `ORGANIZATION_ADMIN`; organization and membership are written in one transaction.

Invitations may target `email` even when no account exists and are stored as `PENDING` membership records.

```http
POST /api/v1/organizations
Authorization: Bearer <token>
Content-Type: application/json

{"name":"Chicago Shelter","slug":"chicago-shelter","organization_type":"SHELTER","city":"Chicago","state":"IL"}
```

Platform administrator privileges are independent of organization roles. The last organization administrator cannot be removed or demoted.

