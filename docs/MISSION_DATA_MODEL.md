# Mission Data Model

## DynamoDB tables

### Donations

- Primary key: `PK=ORG#<organization_id>`, `SK=DONATION#<donation_id>`
- GSI1: `GSI1PK=DONATION#<donation_id>`, `GSI1SK=METADATA` for ID lookup.
- Organization inventory uses the primary-key query.

### Missions

- Primary key: `PK=ORG#<organization_id>`, `SK=MISSION#<mission_id>`
- GSI1: mission ID lookup.
- GSI2: `STATUS#<status>` plus `GSI2SK=<city>#<state>#<category>#<starts_at>#<mission_id>` for public/status discovery.
- GSI reads are eventually consistent.

### MissionParticipations

- Primary key: `PK=MISSION#<mission_id>`, `SK=USER#<user_id>`
- GSI1: `GSI1PK=USER#<user_id>`, `GSI1SK=MISSION#<mission_id>` for current-user participation lookup.
- GSI2: `GSI2PK=MISSION#<mission_id>`, `GSI2SK=<status>#<timestamp>#<proof_id>` for organization submission lookup.

Proof history uses `PK=PARTICIPATION#<participation_id>`, `SK=PROOF#<timestamp>#<proof_id>`. Approval completion uses `PK=PARTICIPATION#<participation_id>, SK=COMPLETION`. Future-processing outbox records use `PK=OUTBOX#MISSION#<mission_id>, SK=COMPLETION#<participation_id>`. Proof and completion records coexist through separate sort keys in the same table.

All tables use `PAY_PER_REQUEST`.

## Transactions and concurrency

Mission join writes participation and increments mission participant count in `TransactWriteItems`. The participation primary key prevents duplicate participation and the mission update condition requires `OPEN` status and `participant_count < capacity`, preventing over-allocation.

Leave is transactional: participation changes to `WITHDRAWN` and mission count decrements exactly once through the joined-to-withdrawn condition.

Conditional-check/transaction-conflict failures map to `409 RESOURCE_CONFLICT` or retryable conflict responses. Pagination uses opaque DynamoDB continuation cursors.

