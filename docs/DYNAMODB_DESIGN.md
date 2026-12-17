# DynamoDB Design

All tables use `PAY_PER_REQUEST` and SSE. Normal application access uses GetItem and Query, never table scans.

## Tables

- **Users**: `PK=USER#<id>, SK=METADATA`; Cognito-sub uniqueness is in GSI1 and a lock item.
- **UserProfiles**: `PK=USER#<id>, SK=PROFILE`; username uniqueness lock `PK=USERNAME#<normalized>, SK=LOCK`, and GSI1 for username lookup.
- **Organizations**: `PK=ORG#<id>, SK=METADATA`; GSI1 for name order/prefix and GSI2 for verification/city. Slug locks use `PK=SLUG#<slug>, SK=LOCK`.
- **OrganizationMemberships**: `PK=ORG#<id>, SK=MEMBER#<user_id>` or `INVITE#<email>`; GSI1 lists memberships for a user/email.

Organization creation, its initial admin membership, and slug lock are a `TransactWriteItems` operation. Username and slug duplicate prevention use conditional writes. Transaction conflicts are mapped to `409` or retried for concurrent profile provisioning as appropriate.

List endpoints should use DynamoDB `Limit` and `ExclusiveStartKey`/opaque continuation tokens for pagination. UTC ISO timestamps are stored consistently.

## Sprint 3 mission execution

Sprint 3 reuses the MissionParticipations table; it adds GSI2:

- `GSI2PK=MISSION#<mission_id>`
- `GSI2SK=<proof status>#<submitted timestamp>#<proof id>`

GSI2 supports organization submission queries for awaiting proofs. Proof history uses `PK=PARTICIPATION#<participation_id>` and `SK=PROOF#<timestamp>#<proof_id>`. Completion uses `SK=COMPLETION`, and a future-processing outbox uses `PK=OUTBOX#MISSION#<mission_id>, SK=COMPLETION#<participation_id>`.

Approval/rejection writes proof and participation state in one transaction. Approval additionally writes completion and outbox records. Completion uniqueness is guarded by the completion key. GSI reads remain eventually consistent.

## Local testing

The integration suite uses Moto/DynamoDB Local through the repository test fixtures:

```bash
.venv/Scripts/python.exe -m pytest -q
```

AWS integration tests are not executed unless credentials and an integration environment are explicitly configured. `sam validate` and `cfn-lint` can be run locally; this implementation does not deploy resources.
