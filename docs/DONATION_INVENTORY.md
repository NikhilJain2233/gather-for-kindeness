# Donation Inventory

## Endpoints

- `POST /api/v1/organizations/{organization_id}/donations`
- `GET /api/v1/organizations/{organization_id}/donations`
- `GET /api/v1/donations/{donation_id}`
- `PATCH /api/v1/donations/{donation_id}`
- `POST /api/v1/donations/{donation_id}/cancel`

Organization admins and collection/shelter managers may create and manage inventory. Organization inventory lists require active organization membership.

Public donation responses omit `pickup_instructions`.

Create request:

```http
POST /api/v1/organizations/org_123/donations
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "title": "Rice and lentil food packages",
  "description": "Food packages for families",
  "category": "FOOD",
  "quantity": 100,
  "unit": "PACKETS",
  "pickup_city": "Bhopal",
  "pickup_state": "Madhya Pradesh",
  "pickup_instructions": "Use the north loading entrance"
}
```

The backend generates `donation_id`, `organization_id`, `created_by`, timestamps, `available_quantity=quantity`, `reserved_quantity=0`, and initial `AVAILABLE` status. Protected fields cannot be supplied through Pydantic request schemas.

