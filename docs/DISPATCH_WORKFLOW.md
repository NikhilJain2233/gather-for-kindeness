# Blanket Run Winter Dispatch & Mid-Route Logistics

This document covers the operational dispatch extensions added on branch `abhishek` for the Winter Hacks Blanket Run brief: keeping stock accurate under concurrent claims, adjusting shelter demand mid-route, and prioritizing shelters during cold waves.

## Key Capabilities

1. **Atomic Partial Pool Claims (`POST /api/v1/dispatch/claims`)**
   - Volunteers specify `donation_id`, `shelter_need_id`, `quantity`, and `vehicle_type` (`SCOOTER`: 5, `AUTO`: 12, `HATCHBACK`: 20, `VAN`: 40).
   - Executes a single DynamoDB `TransactWriteItems` across the collection donation (`available_quantity >= :qty` and optimistic `version` check), target shelter need (`remaining_unclaimed_need >= :qty`), `DispatchRun` creation, and append-only custody `EVENT#` item.
   - Contention failures return HTTP `409` (`CONCURRENCY_CONFLICT`) with `details.fallback_donation_ids`.
   - Undelivered runs can be cancelled safely via `POST /api/v1/dispatch/runs/{run_id}/cancel`, atomically restoring both `Donation.available_quantity` and `ShelterNeed.remaining_unclaimed_need`.
   - Shelters can view incoming en-route pickups via `GET /api/v1/dispatch/organizations/{organization_id}/incoming-runs` and single-run details via `GET /api/v1/dispatch/runs/{run_id}`.
   - Fixed `ParcelsRepository.create_parcel` to reserve `committed_quantity` from the parent donation pool atomically.

2. **Mid-Route Demand Drops & Split Rerouting**
   - Shelter coordinators update demand via `PATCH /api/v1/dispatch/organizations/{organization_id}/needs/{need_id}`.
   - If `(fulfilled_quantity + in_transit_quantity) > needed_quantity`, affected runs are marked `REROUTE_NEEDED` with `surplus_quantity`, suggested nearest unmet shelter (`GSI2` + Haversine + cold-wave severity), and an async `MIDROUTE_REROUTE_ALERT` message sent to `NotificationsQueue`.
   - The app surfaces pending destination changes as notifications. Opening one shows the current and suggested destination; **Start my destination at new location** confirms the suggested reroute and opens campaign tracking.
   - Volunteers confirm full or partial redirects via `POST /api/v1/dispatch/runs/{run_id}/reroute`, moving quantities atomically between the old and target shelter records.

3. **Opt-In Campaign Live Tracking**
   - A campaign group is the set of active runs for the same donation and shelter need. Group members may view each other's route and opted-in current locations.
   - `GET /api/v1/dispatch/runs/{run_id}/tracking` returns active campaign runs and recent shared positions. `PUT /api/v1/dispatch/runs/{run_id}/location` starts/updates location sharing; `DELETE` on that route stops sharing and removes the current position.
   - Only volunteers assigned to an active run in the same campaign can view group routes and locations. Location updates older than two minutes are hidden; delivery and cancellation remove stored positions.
   - Location sharing requires each volunteer to opt in on the live tracking page and may be stopped there at any time.

4. **Cold-Wave Priority & Scheduled Weather Triage**
   - `GET /api/v1/dispatch/matches` ranks `(donation, shelter_need)` pairs using cold-wave severity (`CRITICAL <= 7.5C`, `HIGH <= 12.0C`, `NORMAL`), Haversine distance, category compatibility, and vehicle capacity.
   - `POST /api/v1/dispatch/weather/sync` and `WeatherSyncFunction` (EventBridge `rate(30 minutes)`) refresh shelter temperatures from Open-Meteo (or explicit simulation) and notify `NotificationsQueue` -> `DispatchNotificationsWorker` -> `ColdWaveAlertsTopic` (KMS-encrypted SNS).

5. **Scoped S3 Delivery Proof Uploads & Constant-Time Custody Verification**
   - `POST /api/v1/dispatch/proofs/presign` issues 5-minute S3 `PUT` presigned URLs scoped strictly to `proofs/{run_id}/{user_id}/...` with `AES256` encryption.
   - `POST /api/v1/dispatch/runs/{run_id}/verify-pickup` and `verify-delivery` compare SHA-256 OTP/PIN digests in constant time and reject volunteer self-confirmation (`403`).

## Local Setup

```powershell
.\.venv\Scripts\python.exe -m scripts.init_local_db
.\.venv\Scripts\python.exe -m scripts.seed_winter_relief
.\.venv\Scripts\python.exe -m pytest -q
```
