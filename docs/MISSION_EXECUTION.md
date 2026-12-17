# Mission Execution

## Lifecycle

`JOINED -> IN_PROGRESS -> SUBMITTED -> APPROVED -> COMPLETED`

Alternative:

`SUBMITTED -> REJECTED -> IN_PROGRESS -> SUBMITTED`

In this implementation approval and completion are recorded atomically, with the final participation status `COMPLETED`; proof status is `APPROVED`. Rejection moves participation to `REJECTED`, after which the volunteer may resubmit.

## APIs

- `POST /api/v1/missions/{mission_id}/participations/{participation_id}/start`
- `POST /api/v1/missions/{mission_id}/participations/{participation_id}/submit`
- `POST /api/v1/missions/{mission_id}/participations/{participation_id}/proof` (legacy alias)
- `GET /api/v1/missions/{mission_id}/participations/{participation_id}/proof`
- `GET /api/v1/organizations/{organization_id}/missions/{mission_id}/submissions`
- `POST /api/v1/missions/{mission_id}/participations/{participation_id}/review`
- `GET /api/v1/missions/{mission_id}/participations/me`
- `GET /api/v1/users/me/missions/progress`

Start and proof submission require ownership. Organization admins, collection managers and shelter managers may review submissions. A reviewer cannot review their own submission.

