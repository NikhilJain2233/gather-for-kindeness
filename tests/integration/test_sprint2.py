"""Focused Moto integration tests for donations, missions, and joins."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_donation_mission_publish_join_workflow(client: TestClient, mint_jwt) -> None:
    token = mint_jwt(sub="sub-sprint2-admin", email="admin@sprint2.org", email_verified=True)
    headers = {"Authorization": f"Bearer {token}"}

    org = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"organization_name": "Sprint Two Shelter", "email": "shelter@sprint2.org", "city": "Bhopal"},
    )
    assert org.status_code == 201
    org_id = org.json()["data"]["organization_id"]

    donation = client.post(
        f"/api/v1/organizations/{org_id}/donations",
        headers=headers,
        json={
            "title": "Rice and lentil packages",
            "description": "Community food packages",
            "category": "FOOD",
            "quantity": 100,
            "unit": "PACKETS",
            "pickup_city": "Bhopal",
            "pickup_state": "Madhya Pradesh",
            "pickup_instructions": "Private loading dock",
        },
    )
    assert donation.status_code == 201, donation.text
    donation_id = donation.json()["data"]["donation_id"]
    assert donation.json()["data"]["available_quantity"] == 100

    public_donation = client.get(f"/api/v1/donations/{donation_id}")
    assert public_donation.status_code == 200
    assert "pickup_instructions" not in public_donation.json()["data"]

    mission = client.post(
        f"/api/v1/organizations/{org_id}/missions",
        headers=headers,
        json={
            "donation_id": donation_id,
            "title": "Distribute food packages",
            "description": "Help families collect packages",
            "category": "FOOD_DISTRIBUTION",
            "location_city": "Bhopal",
            "location_state": "Madhya Pradesh",
            "starts_at": "2027-01-20T09:00:00Z",
            "ends_at": "2027-01-20T13:00:00Z",
            "capacity": 2,
            "estimated_xp": 100,
        },
    )
    assert mission.status_code == 201, mission.text
    mission_id = mission.json()["data"]["mission_id"]

    publish = client.post(f"/api/v1/missions/{mission_id}/publish", headers=headers)
    assert publish.status_code == 200

    volunteer_token = mint_jwt(sub="sub-sprint2-volunteer", email="volunteer@sprint2.org", email_verified=True)
    volunteer_headers = {"Authorization": f"Bearer {volunteer_token}"}
    join = client.post(f"/api/v1/missions/{mission_id}/join", headers=volunteer_headers)
    assert join.status_code == 200, join.text
    assert join.json()["data"]["status"] == "JOINED"

    discovery = client.get("/api/v1/missions", params={"status": "OPEN", "city": "Bhopal"})
    assert discovery.status_code == 200
    assert any(m["mission_id"] == mission_id for m in discovery.json()["data"])


@pytest.mark.integration
def test_mission_capacity_and_duplicate_join(client: TestClient, mint_jwt) -> None:
    token = mint_jwt(sub="sub-sprint2-cap-admin", email="cap-admin@sprint2.org", email_verified=True)
    headers = {"Authorization": f"Bearer {token}"}
    org = client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"organization_name": "Capacity Shelter", "email": "capacity@sprint2.org", "city": "Delhi"},
    )
    assert org.status_code == 201
    org_id = org.json()["data"]["organization_id"]
    mission = client.post(
        f"/api/v1/organizations/{org_id}/missions",
        headers=headers,
        json={
            "title": "Cleanup",
            "category": "CLEANUP",
            "location_city": "Delhi",
            "location_state": "Delhi",
            "starts_at": "2027-02-20T09:00:00Z",
            "ends_at": "2027-02-20T11:00:00Z",
            "capacity": 1,
        },
    )
    assert mission.status_code == 201
    mission_id = mission.json()["data"]["mission_id"]
    assert client.post(f"/api/v1/missions/{mission_id}/publish", headers=headers).status_code == 200

    volunteer_1 = mint_jwt(sub="sub-sprint2-v1", email="v1@sprint2.org", email_verified=True)
    volunteer_2 = mint_jwt(sub="sub-sprint2-v2", email="v2@sprint2.org", email_verified=True)
    h1 = {"Authorization": f"Bearer {volunteer_1}"}
    h2 = {"Authorization": f"Bearer {volunteer_2}"}
    assert client.post(f"/api/v1/missions/{mission_id}/join", headers=h1).status_code == 200
    assert client.post(f"/api/v1/missions/{mission_id}/join", headers=h1).status_code == 409
    assert client.post(f"/api/v1/missions/{mission_id}/join", headers=h2).status_code == 409
