# DynamoDB Schema & Access Patterns

Blanket Run Phase 1 uses four `PAY_PER_REQUEST` DynamoDB tables with Server-Side Encryption (SSE) enabled. No table scans (`Scan`) are performed by any application query.

## 1. Tables

### A. `Users` (`blanket-run-<env>-users`)

- **Primary Key**: `PK` (String), `SK` (String)
- **User Metadata Item**:
  - `PK`: `USER#<user_id>`
  - `SK`: `METADATA`
  - `GSI1PK`: `COGNITO_SUB#<cognito_sub>`
  - `GSI1SK`: `METADATA`
  - Attributes: `user_id`, `cognito_sub`, `email`, `email_verified`, `account_status`, `platform_roles`, `created_at`, `updated_at`
- **Uniqueness Guard Item**:
  - `PK`: `COGNITO_SUB#<cognito_sub>`
  - `SK`: `LOCK`
  - Attributes: `user_id`, `created_at`
- **GSI1**: `GSI1PK` (HASH), `GSI1SK` (RANGE), Projection: `ALL`

### B. `UserProfiles` (`blanket-run-<env>-user-profiles`)

- **Primary Key**: `PK` (String), `SK` (String)
- **Profile Item**:
  - `PK`: `USER#<user_id>`
  - `SK`: `PROFILE`
  - `GSI1PK`: `USERNAME#<username_lower>`
  - `GSI1SK`: `PROFILE`
  - Attributes: `user_id`, `full_name`, `username`, `username_lower`, `bio`, `city`, `state`, `country`, `avatar_url`, `interests`, `created_at`, `updated_at`
- **Uniqueness Guard Item**:
  - `PK`: `USERNAME#<username_lower>`
  - `SK`: `LOCK`
  - Attributes: `user_id`, `created_at`
- **GSI1**: `GSI1PK` (HASH), `GSI1SK` (RANGE), Projection: `ALL`

### C. `Organizations` (`blanket-run-<env>-organizations`)

- **Primary Key**: `PK` (String), `SK` (String)
- **Organization Item**:
  - `PK`: `ORG#<organization_id>`
  - `SK`: `METADATA`
  - `GSI1PK`: `ORG`
  - `GSI1SK`: `<organization_name_lower>#<organization_id>`
  - `GSI2PK`: `STATUS#<verification_status>`
  - `GSI2SK`: `<city_lower>#<organization_id>`
  - Attributes: `organization_id`, `organization_name`, `organization_name_lower`, `description`, `email`, `city`, `verification_status`, `created_by_user_id`, `created_at`, `updated_at`
- **GSI1**: `GSI1PK` (HASH), `GSI1SK` (RANGE), Projection: `ALL`
- **GSI2**: `GSI2PK` (HASH), `GSI2SK` (RANGE), Projection: `ALL`

### D. `OrganizationMemberships` (`blanket-run-<env>-organization-memberships`)

- **Primary Key**: `PK` (String), `SK` (String)
- **Membership Item**:
  - `PK`: `ORG#<organization_id>`
  - `SK`: `MEMBER#<user_id>`
  - `GSI1PK`: `USER#<user_id>`
  - `GSI1SK`: `ORG#<organization_id>`
  - Attributes: `organization_id`, `user_id`, `membership_role`, `membership_status`, `joined_at`, `updated_at`
- **GSI1**: `GSI1PK` (HASH), `GSI1SK` (RANGE), Projection: `ALL`

## 2. Access Patterns Matrix

| Access Pattern | Table / Index | Operation | Key Condition / Parameters |
|---|---|---|---|
| Get user by internal `user_id` | `Users` (Base) | `GetItem` | `PK = USER#<user_id>`, `SK = METADATA` |
| Find user by Cognito `sub` | `Users.GSI1` | `Query` | `GSI1PK = COGNITO_SUB#<sub>`, `GSI1SK = METADATA` |
| Get profile by `user_id` | `UserProfiles` (Base) | `GetItem` | `PK = USER#<user_id>`, `SK = PROFILE` |
| Find user by `username` | `UserProfiles.GSI1` | `Query` | `GSI1PK = USERNAME#<username_lower>`, `GSI1SK = PROFILE` |
| Get organization by ID | `Organizations` (Base) | `GetItem` | `PK = ORG#<organization_id>`, `SK = METADATA` |
| Find organizations by name prefix | `Organizations.GSI1` | `Query` | `GSI1PK = ORG` AND `begins_with(GSI1SK, <prefix_lower>)` |
| Find organizations by status & city | `Organizations.GSI2` | `Query` | `GSI2PK = STATUS#<status>` [AND `begins_with(GSI2SK, <city_lower>#)`] |
| Check specific org membership | `OrganizationMemberships` (Base) | `GetItem` | `PK = ORG#<organization_id>`, `SK = MEMBER#<user_id>` |
| List organization members | `OrganizationMemberships` (Base) | `Query` | `PK = ORG#<organization_id>` AND `begins_with(SK, MEMBER#)` |
| List organizations for a user | `OrganizationMemberships.GSI1` | `Query` | `GSI1PK = USER#<user_id>` AND `begins_with(GSI1SK, ORG#)` |

## 3. Transactions & Conditional Uniqueness

- **User Provisioning (`TransactWriteItems`)**: Writes `USER#<user_id>/METADATA` and `COGNITO_SUB#<sub>/LOCK` with `attribute_not_exists(PK)` on both items so concurrent requests cannot create duplicate user records for one Cognito subject.
- **Profile Creation (`TransactWriteItems`)**: Writes `USER#<user_id>/PROFILE` and `USERNAME#<username_lower>/LOCK` with `attribute_not_exists(PK)` on both items, enforcing one profile per user and globally unique case-insensitive usernames.
- **Username Update (`TransactWriteItems`)**: Atomically deletes the old `USERNAME#<old>/LOCK`, puts the new `USERNAME#<new>/LOCK` (`attribute_not_exists(PK)`), and updates the profile item (`attribute_exists(PK) AND username_lower = :old`).
- **Organization Creation (`TransactWriteItems`)**: Atomically writes `Organizations(ORG#<org_id>/METADATA)` with `verification_status = "PENDING"` and `OrganizationMemberships(ORG#<org_id>/MEMBER#<user_id>)` with `membership_role = "ORGANIZATION_ADMIN"`.
- **Membership Creation (`TransactWriteItems`)**: Performs a `ConditionCheck` on `Organizations(ORG#<org_id>/METADATA)` (`attribute_exists(PK)`) and `Put` on `OrganizationMemberships(ORG#<org_id>/MEMBER#<user_id>)` (`attribute_not_exists(PK)`), preventing duplicate memberships.

