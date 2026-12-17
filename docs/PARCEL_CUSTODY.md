# Parcel custody and QR verification

Parcels reuse the Donations DynamoDB table. A parcel is stored under
`PK=DONATION#<donation_id>, SK=PARCEL#<parcel_id>`. Pickup claims are stored under
the donation partition as `SK=CLAIM#<claim_id>`. Append-only parcel events use
`PK=PARCEL#<parcel_id>, SK=EVENT#<timestamp>#<event_id>`.

GSI1 resolves only the SHA-256 hash of a QR credential to a parcel. GSI2 resolves
a parcel ID to its metadata for authenticated API operations. QR plaintext is
returned only when a parcel is created. Ordinary parcel responses omit it.

Parcel states: `CREATED`, `ASSIGNED`, `COLLECTED`, `COLLECTED_WITH_DISCREPANCY`,
`IN_TRANSIT`, `DELIVERED`, `DELIVERED_WITH_DISCREPANCY`, `CANCELLED`, `RETURNED`.

Allowed main transitions are `CREATED -> ASSIGNED -> COLLECTED` or
`COLLECTED_WITH_DISCREPANCY -> IN_TRANSIT -> DELIVERED` or
`DELIVERED_WITH_DISCREPANCY`. Cancellation and return transitions are operational
exceptions and require explicit authorized handling.

QR tokens are opaque bearer credentials for resolving a parcel, not standalone
authentication or authorization. All pickup and delivery operations require an
authenticated session and organization/assignment checks. Physical custody still
requires tamper-evident seals and inspection procedures.

## APIs

```http
POST /api/v1/parcels/donations/{donation_id}
POST /api/v1/parcels/claims
POST /api/v1/parcels/verify-pickup
POST /api/v1/parcels/{parcel_id}/verify-delivery
GET /api/v1/parcels/donations/{donation_id}
```

Pickup and delivery discrepancy quantities are retained separately. Donation
committed quantity is not rewritten from volunteer or shelter counts.
