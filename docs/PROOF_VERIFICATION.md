# Proof Verification

Proof submissions preserve immutable version history in the MissionParticipations table. Each proof has `proof_id`, mission, participation, volunteer, description, evidence references, submission timestamp and review fields.

Evidence references accept private `s3://<bucket>/<object-key>` object references only. The API does not expose S3 objects publicly or return public download URLs; evidence upload/presigned-URL infrastructure is pending. Private proof access is limited to the participant and authorized organization managers.

## Review

```http
POST /api/v1/missions/mission_123/participations/participation_123/review
Authorization: Bearer <manager-token>
Content-Type: application/json

{"decision":"REJECT","rejection_reason":"Evidence is unclear","review_notes":"Please provide a wider photograph"}
```

Approval example:

```json
{"decision":"APPROVE","review_notes":"Verified"}
```

Approvals create completion and outbox records transactionally. Repeated review of an already reviewed proof conflicts. No XP is calculated or awarded.

