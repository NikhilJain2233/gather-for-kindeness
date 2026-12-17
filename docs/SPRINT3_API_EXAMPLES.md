# Sprint 3 API Examples

## Submit proof

```http
POST /api/v1/missions/mission_123/participations/participation_123/proof
Authorization: Bearer <volunteer-token>
Content-Type: application/json
```

```json
{
  "description": "Distributed 50 meal packages to families.",
  "evidence_urls": ["s3://private-proof-bucket/mission-123/photo-1.jpg"]
}
```

## State transition errors

Invalid transitions and duplicate review operations use `409` and `RESOURCE_CONFLICT`:

```json
{
  "success": false,
  "error": {
    "code": "RESOURCE_CONFLICT",
    "message": "Submission or completion has already changed."
  }
}
```

Unauthorized proof access or organization review uses `403`. Missing resources use `404`.

## Testing

Run local Moto tests:

```bash
.venv/Scripts/python.exe -m pytest -q
```

Lint the SAM/CloudFormation template:

```bash
.venv/Scripts/cfn-lint.exe infrastructure/template.yaml
```

AWS integration tests require separately configured credentials and resources and are not run by the local suite.
