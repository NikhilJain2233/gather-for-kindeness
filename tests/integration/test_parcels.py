import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_parcel_qr_pickup_and_delivery(client: TestClient, mint_jwt) -> None:
    donor_token = mint_jwt(sub="parcel-donor", email="donor@example.org", email_verified=True)
    donor_headers = {"Authorization": f"Bearer {donor_token}"}
    collection = client.post(
        "/api/v1/organizations",
        headers=donor_headers,
        json={
            "organization_name": "Parcel Collection Point",
            "organization_type": "COMMUNITY",
            "email": "collection@example.org",
            "city": "Pune",
        },
    )
    assert collection.status_code == 201
    collection_id = collection.json()["data"]["organization_id"]

    shelter_admin_token = mint_jwt(
        sub="parcel-shelter-admin",
        email="shelter-admin@example.org",
        email_verified=True,
    )
    shelter_headers = {"Authorization": f"Bearer {shelter_admin_token}"}
    shelter = client.post(
        "/api/v1/organizations",
        headers=shelter_headers,
        json={
            "organization_name": "Parcel Shelter",
            "organization_type": "SHELTER",
            "email": "shelter@example.org",
            "city": "Pune",
        },
    )
    assert shelter.status_code == 201
    shelter_id = shelter.json()["data"]["organization_id"]

    volunteer_token = mint_jwt(
        sub="parcel-volunteer",
        email="parcel-volunteer@example.org",
        email_verified=True,
    )
    volunteer_headers = {"Authorization": f"Bearer {volunteer_token}"}
    assert client.post(
        "/api/v1/users/profile",
        headers=volunteer_headers,
        json={"full_name": "Parcel Volunteer", "username": "parcel_volunteer"},
    ).status_code == 201
    volunteer_profile = client.get("/api/v1/users/me", headers=volunteer_headers)
    assert volunteer_profile.status_code == 200
    volunteer_id = volunteer_profile.json()["data"]["user_id"]
    added = client.post(
        f"/api/v1/organizations/{collection_id}/members",
        headers=donor_headers,
        json={"user_id": volunteer_id, "membership_role": "ORGANIZATION_MEMBER"},
    )
    assert added.status_code in {201, 200}

    receiver_token = mint_jwt(
        sub="parcel-receiver",
        email="parcel-receiver@example.org",
        email_verified=True,
    )
    receiver_headers = {"Authorization": f"Bearer {receiver_token}"}
    assert client.post(
        "/api/v1/users/profile",
        headers=receiver_headers,
        json={"full_name": "Parcel Receiver", "username": "parcel_receiver"},
    ).status_code == 201
    receiver_profile = client.get("/api/v1/users/me", headers=receiver_headers)
    assert receiver_profile.status_code == 200
    receiver_id = receiver_profile.json()["data"]["user_id"]
    receiver_added = client.post(
        f"/api/v1/organizations/{shelter_id}/members",
        headers=shelter_headers,
        json={"user_id": receiver_id, "membership_role": "ORGANIZATION_MEMBER"},
    )
    assert receiver_added.status_code in {201, 200}

    donation = client.post(
        f"/api/v1/organizations/{collection_id}/donations",
        headers=donor_headers,
        json={
            "title": "Winter blankets",
            "category": "CLOTHING",
            "quantity": 10,
            "unit": "BLANKETS",
            "pickup_city": "Pune",
            "pickup_state": "Maharashtra",
        },
    )
    assert donation.status_code == 201
    donation_id = donation.json()["data"]["donation_id"]

    parcel = client.post(
        f"/api/v1/parcels/donations/{donation_id}",
        headers=donor_headers,
        json={"item_type": "BLANKET", "committed_quantity": 10, "size": "QUEEN"},
    )
    assert parcel.status_code == 200, parcel.text
    parcel_data = parcel.json()["data"]
    assert "qr_token" in parcel_data
    parcel_id = parcel_data["parcel_id"]

    ordinary_get = client.get(
        f"/api/v1/parcels/donations/{donation_id}", headers=donor_headers
    )
    assert ordinary_get.status_code == 200
    assert "qr_token" not in ordinary_get.text

    claim = client.post(
        "/api/v1/parcels/claims",
        headers=donor_headers,
        json={
            "volunteer_id": volunteer_id,
            "collection_point_id": collection_id,
            "shelter_id": shelter_id,
            "parcel_ids": [parcel_id],
        },
    )
    assert claim.status_code == 200, claim.text

    pickup = client.post(
        "/api/v1/parcels/verify-pickup",
        headers=volunteer_headers,
        json={
            "qr_token": parcel_data["qr_token"],
            "actual_quantity": 8,
            "discrepancy_reason": "Two blankets missing",
        },
    )
    assert pickup.status_code == 200, pickup.text
    assert pickup.json()["data"]["status"] == "COLLECTED_WITH_DISCREPANCY"

    duplicate = client.post(
        "/api/v1/parcels/verify-pickup",
        headers=volunteer_headers,
        json={"qr_token": parcel_data["qr_token"], "actual_quantity": 8},
    )
    assert duplicate.status_code == 409

    delivery = client.post(
        f"/api/v1/parcels/{parcel_id}/verify-delivery",
        headers=receiver_headers,
        json={
            "qr_token": parcel_data["qr_token"],
            "actual_received_quantity": 8,
        },
    )
    assert delivery.status_code == 200, delivery.text
