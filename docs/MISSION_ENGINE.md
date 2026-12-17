# Mission Engine

## Endpoints

Organization operations:

- `POST /api/v1/organizations/{organization_id}/missions`
- `GET /api/v1/organizations/{organization_id}/missions`
- `PATCH /api/v1/missions/{mission_id}`
- `POST /api/v1/missions/{mission_id}/publish`
- `POST /api/v1/missions/{mission_id}/cancel`

Discovery and participation:

- `GET /api/v1/missions`
- `GET /api/v1/missions/{mission_id}`
- `POST /api/v1/missions/{mission_id}/join`
- `DELETE /api/v1/missions/{mission_id}/join`
- `GET /api/v1/users/me/missions`

Discovery supports `city`, `state`, `category`, and `status` query parameters plus `limit`/`cursor`. Draft missions are not returned publicly. Publish/cancel and organization mission management require an organization admin or authorized manager role.

Publish example:

```http
POST /api/v1/organizations/org_123/missions
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "title": "Distribute 50 food packages",
  "description": "Help distribute food packages",
  "category": "FOOD_DISTRIBUTION",
  "location_city": "Bhopal",
  "location_state": "Madhya Pradesh",
  "starts_at": "2026-12-20T09:00:00Z",
  "ends_at": "2026-12-20T13:00:00Z",
  "capacity": 10,
  "estimated_xp": 100
}
```

`estimated_xp` is display metadata only. `mission_id`, `created_by`, `organization_id`, `participant_count`, timestamps, and initial status are backend-owned.

