# Sprint 2 API Examples

## Volunteer joins a mission

```http
POST /api/v1/missions/mission_123/join
Authorization: Bearer <access_token>
```

Successful response:

```json
{
  "success": true,
  "data": {
    "participation_id": "part_123",
    "mission_id": "mission_123",
    "user_id": "user_123",
    "organization_id": "org_123",
    "status": "JOINED",
    "joined_at": "2026-12-17T12:00:00+00:00",
    "updated_at": "2026-12-17T12:00:00+00:00"
  }
}
```

Duplicate participation and capacity/status conflicts use:

```json
{
  "success": false,
  "error": {
    "code": "RESOURCE_CONFLICT",
    "message": "Participation conflict, duplicate join, or mission capacity/status changed."
  }
}
```

Full participation list example:

```http
GET /api/v1/users/me/missions
Authorization: Bearer <access_token>
```
