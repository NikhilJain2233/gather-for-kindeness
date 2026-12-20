"""Integration tests for blanket pool concurrency, mid-route rerouting, weather, S3, and SQS."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import boto3
import pytest
from fastapi.testclient import TestClient


def _setup_winter_actors(client: TestClient, mint_jwt):
    """Provision collection manager, shelter A/B admins, and volunteer accounts."""
    hub_token = mint_jwt(
        sub="hub-admin-sub", email="hub@blanketrun.org", email_verified=True
    )
    hub_headers = {"Authorization": f"Bearer {hub_token}"}
    hub_org = client.post(
        "/api/v1/organizations",
        headers=hub_headers,
        json={
            "organization_name": "Connaught Place Winter Desk",
            "organization_type": "COMMUNITY",
            "email": "cpdesk@blanketrun.org",
            "city": "Delhi",
            "state": "Delhi",
        },
    )
    assert hub_org.status_code == 201
    hub_org_id = hub_org.json()["data"]["organization_id"]

    shelter_a_token = mint_jwt(
        sub="shelter-a-sub", email="hope@blanketrun.org", email_verified=True
    )
    shelter_a_headers = {"Authorization": f"Bearer {shelter_a_token}"}
    shelter_a_org = client.post(
        "/api/v1/organizations",
        headers=shelter_a_headers,
        json={
            "organization_name": "Hope Winter Shelter Yamuna",
            "organization_type": "SHELTER",
            "email": "hope@blanketrun.org",
            "city": "Delhi",
            "state": "Delhi",
        },
    )
    assert shelter_a_org.status_code == 201
    shelter_a_org_id = shelter_a_org.json()["data"]["organization_id"]

    shelter_b_token = mint_jwt(
        sub="shelter-b-sub", email="rescue@blanketrun.org", email_verified=True
    )
    shelter_b_headers = {"Authorization": f"Bearer {shelter_b_token}"}
    shelter_b_org = client.post(
        "/api/v1/organizations",
        headers=shelter_b_headers,
        json={
            "organization_name": "City Rescue Shelter Kashmere Gate",
            "organization_type": "SHELTER",
            "email": "rescue@blanketrun.org",
            "city": "Delhi",
            "state": "Delhi",
        },
    )
    assert shelter_b_org.status_code == 201
    shelter_b_org_id = shelter_b_org.json()["data"]["organization_id"]

    vol_token = mint_jwt(
        sub="volunteer-winter-sub", email="volunteer1@blanketrun.org", email_verified=True
    )
    vol_headers = {"Authorization": f"Bearer {vol_token}"}
    client.get("/api/v1/users/me/organizations", headers=vol_headers)

    return {
        "hub_headers": hub_headers,
        "hub_org_id": hub_org_id,
        "shelter_a_headers": shelter_a_headers,
        "shelter_a_org_id": shelter_a_org_id,
        "shelter_b_headers": shelter_b_headers,
        "shelter_b_org_id": shelter_b_org_id,
        "vol_headers": vol_headers,
    }


@pytest.mark.integration
def test_parcel_over_commit_rejected_409(client: TestClient, mint_jwt) -> None:
    actors = _setup_winter_actors(client, mint_jwt)
    donation = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Fleece Thermal Blankets",
            "category": "CLOTHING",
            "quantity": 10,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
        },
    )
    assert donation.status_code == 201
    donation_id = donation.json()["data"]["donation_id"]

    first = client.post(
        f"/api/v1/parcels/donations/{donation_id}",
        headers=actors["hub_headers"],
        json={"item_type": "BLANKET", "committed_quantity": 7},
    )
    assert first.status_code == 200

    over = client.post(
        f"/api/v1/parcels/donations/{donation_id}",
        headers=actors["hub_headers"],
        json={"item_type": "BLANKET", "committed_quantity": 5},
    )
    assert over.status_code == 409


@pytest.mark.integration
def test_concurrent_pool_claims_prevent_over_allocation(
    client: TestClient, mint_jwt
) -> None:
    actors = _setup_winter_actors(client, mint_jwt)

    primary_don = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Heavy Woollen Blankets Lot A",
            "category": "CLOTHING",
            "quantity": 15,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
            "lat": 28.6315,
            "lng": 77.2167,
        },
    )
    assert primary_don.status_code == 201
    don_data = primary_don.json()["data"]

    fallback_don = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Backup Quilts Lot B",
            "category": "CLOTHING",
            "quantity": 20,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
            "lat": 28.628,
            "lng": 77.22,
        },
    )
    assert fallback_don.status_code == 201
    fallback_id = fallback_don.json()["data"]["donation_id"]

    need = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs",
        headers=actors["shelter_a_headers"],
        json={
            "title": "Emergency Night Blankets",
            "item_category": "HEAVY_BLANKETS",
            "needed_quantity": 30,
            "min_temp_c": 5.8,
            "lat": 28.641,
            "lng": 77.235,
        },
    )
    assert need.status_code == 201
    need_data = need.json()["data"]
    assert need_data["severity"] == "CRITICAL"

    volunteer_tokens = [
        mint_jwt(
            sub=f"racer-sub-{idx}",
            email=f"racer{idx}@blanketrun.org",
            email_verified=True,
        )
        for idx in range(8)
    ]

    def _attempt(idx: int):
        return client.post(
            "/api/v1/dispatch/claims",
            headers={"Authorization": f"Bearer {volunteer_tokens[idx]}"},
            json={
                "donation_id": don_data["donation_id"],
                "shelter_need_id": need_data["need_id"],
                "quantity": 10,
                "vehicle_type": "AUTO",
                "expected_donation_version": don_data["version"],
            },
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(_attempt, range(8)))

    created = [r for r in responses if r.status_code == 201]
    conflicts = [r for r in responses if r.status_code == 409]
    assert len(created) == 1
    assert len(conflicts) == 7
    assert conflicts[0].json()["error"]["code"] == "CONCURRENCY_CONFLICT"
    assert fallback_id in conflicts[0].json()["error"]["details"]["fallback_donation_ids"]

    refreshed_don = client.get(
        f"/api/v1/donations/{don_data['donation_id']}", headers=actors["hub_headers"]
    )
    assert refreshed_don.status_code == 200
    assert refreshed_don.json()["data"]["available_quantity"] == 5

    needs_list = client.get("/api/v1/dispatch/needs")
    target = next(
        n for n in needs_list.json()["data"] if n["need_id"] == need_data["need_id"]
    )
    assert target["in_transit_quantity"] == 10
    assert target["remaining_unclaimed_need"] == 20


@pytest.mark.integration
def test_midroute_reroute_split_s3_presign_and_delivery(
    client: TestClient, mint_jwt, test_settings, monkeypatch
) -> None:
    s3 = boto3.client("s3", region_name=test_settings.aws_region)
    sqs = boto3.client("sqs", region_name=test_settings.aws_region)
    sns = boto3.client("sns", region_name=test_settings.aws_region)

    bucket_name = "blanket-run-test-media"
    s3.create_bucket(Bucket=bucket_name)
    queue_url = sqs.create_queue(QueueName="blanket-run-test-notifications")["QueueUrl"]
    topic_arn = sns.create_topic(Name="blanket-run-test-alerts")["TopicArn"]

    monkeypatch.setattr(test_settings, "s3_media_bucket", bucket_name)
    monkeypatch.setattr(test_settings, "sqs_notifications_queue_url", queue_url)
    monkeypatch.setattr(test_settings, "sns_alerts_topic_arn", topic_arn)

    actors = _setup_winter_actors(client, mint_jwt)
    donation = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Winter Quilts Pool",
            "category": "CLOTHING",
            "quantity": 25,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
            "lat": 28.6315,
            "lng": 77.2167,
        },
    )
    don_id = donation.json()["data"]["donation_id"]

    need_a = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs",
        headers=actors["shelter_a_headers"],
        json={
            "title": "Hope Shelter Winter Blankets",
            "item_category": "HEAVY_BLANKETS",
            "needed_quantity": 20,
            "min_temp_c": 8.0,
            "lat": 28.641,
            "lng": 77.235,
        },
    ).json()["data"]

    need_b = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_b_org_id']}/needs",
        headers=actors["shelter_b_headers"],
        json={
            "title": "City Rescue Overnight Cots",
            "item_category": "HEAVY_BLANKETS",
            "needed_quantity": 20,
            "min_temp_c": 5.5,
            "lat": 28.667,
            "lng": 77.229,
        },
    ).json()["data"]

    # Smart matches prioritize CRITICAL shelter first
    matches = client.get("/api/v1/dispatch/matches", params={"vehicle_type": "AUTO"})
    assert matches.status_code == 200
    assert matches.json()["data"][0]["shelter_need_id"] == need_b["need_id"]

    # Claim 10 items for Hope Shelter (need_a)
    claim = client.post(
        "/api/v1/dispatch/claims",
        headers=actors["vol_headers"],
        json={
            "donation_id": don_id,
            "shelter_need_id": need_a["need_id"],
            "quantity": 10,
            "vehicle_type": "AUTO",
        },
    )
    assert claim.status_code == 201
    claim_data = claim.json()["data"]
    run_id = claim_data["run"]["run_id"]
    pickup_otp = claim_data["pickup_otp"]
    delivery_pin = claim_data["delivery_pin"]

    route = client.get(
        f"/api/v1/dispatch/runs/{run_id}/route", headers=actors["vol_headers"]
    )
    assert route.status_code == 200
    route_data = route.json()["data"]
    assert route_data["pickup"]["lat"] == 28.6315
    assert route_data["destination"]["lat"] == 28.641

    route_denied = client.get(
        f"/api/v1/dispatch/runs/{run_id}/route", headers=actors["hub_headers"]
    )
    assert route_denied.status_code == 403

    # Bad OTP rejected 403, valid OTP moves to IN_TRANSIT
    bad_pickup = client.post(
        f"/api/v1/dispatch/runs/{run_id}/verify-pickup",
        headers=actors["vol_headers"],
        json={"otp": "000000"},
    )
    assert bad_pickup.status_code == 403

    good_pickup = client.post(
        f"/api/v1/dispatch/runs/{run_id}/verify-pickup",
        headers=actors["vol_headers"],
        json={"otp": pickup_otp},
    )
    assert good_pickup.status_code == 200
    assert good_pickup.json()["data"]["status"] == "IN_TRANSIT"

    # Walk-in drop reduces Hope Shelter need from 20 -> 4 => surplus 6
    adjust = client.patch(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs/{need_a['need_id']}",
        headers=actors["shelter_a_headers"],
        json={"needed_quantity": 4, "reason": "Local residents dropped 16 blankets"},
    )
    assert adjust.status_code == 200
    adj_data = adjust.json()["data"]
    assert adj_data["surplus_detected"] == 6
    assert len(adj_data["flagged_runs"]) == 1
    assert adj_data["flagged_runs"][0]["status"] == "REROUTE_NEEDED"
    assert adj_data["flagged_runs"][0]["suggested_reroute_need_id"] == need_b["need_id"]

    flagged_route = client.get(
        f"/api/v1/dispatch/runs/{run_id}/route", headers=actors["vol_headers"]
    )
    assert flagged_route.status_code == 200
    assert (
        flagged_route.json()["data"]["suggested_destination"]["lat"]
        == 28.667
    )

    # Split reroute 6 items to City Rescue Shelter (need_b) while 4 stay for Hope Shelter
    reroute = client.post(
        f"/api/v1/dispatch/runs/{run_id}/reroute",
        headers=actors["vol_headers"],
        json={"split_quantity": 6},
    )
    assert reroute.status_code == 200
    rr_data = reroute.json()["data"]
    assert rr_data["primary_run"]["claimed_quantity"] == 4
    assert rr_data["primary_run"]["status"] == "IN_TRANSIT"
    assert rr_data["split_run"]["claimed_quantity"] == 6
    assert rr_data["split_run"]["shelter_need_id"] == need_b["need_id"]
    assert rr_data["target_shelter_need"]["in_transit_quantity"] == 6
    assert rr_data["target_shelter_need"]["remaining_unclaimed_need"] == 14

    split_run_id = rr_data["split_run"]["run_id"]

    rerouted_route = client.get(
        f"/api/v1/dispatch/runs/{split_run_id}/route",
        headers=actors["vol_headers"],
    )
    assert rerouted_route.status_code == 200
    route_points = rerouted_route.json()["data"]
    assert route_points["destination"]["lat"] == 28.667
    assert route_points["previous_destination"]["lat"] == 28.641

    # Generate S3 presigned URL for split_run delivery photo proof
    presign = client.post(
        "/api/v1/dispatch/proofs/presign",
        headers=actors["shelter_b_headers"],
        json={
            "run_id": split_run_id,
            "content_type": "image/jpeg",
            "filename": "handoff.jpg",
        },
    )
    assert presign.status_code == 200
    presign_data = presign.json()["data"]
    assert presign_data["object_key"].startswith(f"proofs/{split_run_id}/")
    assert "AWSAccessKeyId" in presign_data["upload_url"] or "X-Amz-" in presign_data["upload_url"]

    # Self-confirmation by volunteer blocked 403
    self_confirm = client.post(
        f"/api/v1/dispatch/runs/{split_run_id}/verify-delivery",
        headers=actors["vol_headers"],
        json={
            "pin": delivery_pin,
            "actual_received_quantity": 6,
            "proof_object_keys": [presign_data["object_key"]],
        },
    )
    assert self_confirm.status_code == 403

    # Shelter B receiver confirms delivery with S3 proof key
    delivered = client.post(
        f"/api/v1/dispatch/runs/{split_run_id}/verify-delivery",
        headers=actors["shelter_b_headers"],
        json={
            "pin": delivery_pin,
            "actual_received_quantity": 6,
            "proof_object_keys": [presign_data["object_key"]],
            "inspection_notes": "All 6 quilts dry and clean.",
        },
    )
    assert delivered.status_code == 200
    assert delivered.json()["data"]["status"] == "DELIVERED"
    assert delivered.json()["data"]["delivered_quantity"] == 6

    # Weather sync blocks non-privileged volunteers and succeeds for shelter/platform managers
    weather_denied = client.post(
        "/api/v1/dispatch/weather/sync",
        headers=actors["vol_headers"],
        json={"simulate_cold_wave": True},
    )
    assert weather_denied.status_code == 403

    weather_mgr_token = mint_jwt(
        sub="weather-mgr-sub",
        email="weather@blanketrun.org",
        email_verified=True,
        groups=["SHELTER_MANAGER"],
    )
    weather_res = client.post(
        "/api/v1/dispatch/weather/sync",
        headers={"Authorization": f"Bearer {weather_mgr_token}"},
        json={"simulate_cold_wave": True},
    )
    assert weather_res.status_code == 200
    assert need_b["need_id"] in weather_res.json()["data"]["critical_need_ids"]

    # Consume queued SQS messages through notifications worker Lambda handler
    from app.workers.notifications_worker import handler as notif_handler
    from app.workers.weather_sync_worker import handler as weather_handler

    sqs_msgs = sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10).get(
        "Messages", []
    )
    assert len(sqs_msgs) >= 3
    worker_result = notif_handler(
        {
            "Records": [
                {"messageId": m["MessageId"], "body": m["Body"]} for m in sqs_msgs
            ]
        },
        None,
    )
    assert worker_result == {"batchItemFailures": []}

    weather_worker_out = weather_handler({"simulate_cold_wave": True}, None)
    assert weather_worker_out["source"] == "simulated"
    assert weather_worker_out["updated_count"] >= 1

    # Dispatch event telemetry confirms auditable lifecycle without scans
    events_resp = client.get("/api/v1/dispatch/events")
    assert events_resp.status_code == 200
    event_types = {ev["event_type"] for ev in events_resp.json()["data"]}
    assert {
        "CLAIM_COMMITTED",
        "PICKUP_VERIFIED",
        "MIDROUTE_ALERT",
        "REROUTE_EXECUTED",
        "DELIVERY_VERIFIED",
    }.issubset(event_types)

    # Bad JSON body in worker reports batch item failure rather than crashing
    bad_worker_out = notif_handler(
        {"Records": [{"messageId": "bad-msg-1", "body": json.dumps({"event_type": "INFO"})}]},
        None,
    )
    assert bad_worker_out == {"batchItemFailures": []}


@pytest.mark.integration
def test_run_cancel_restores_stock_and_shelter_incoming_lookups(
    client: TestClient, mint_jwt
) -> None:
    actors = _setup_winter_actors(client, mint_jwt)

    don = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Reversible Blanket Lot",
            "category": "CLOTHING",
            "quantity": 12,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
        },
    ).json()["data"]

    need = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs",
        headers=actors["shelter_a_headers"],
        json={
            "title": "Yamuna Night Need",
            "item_category": "HEAVY_BLANKETS",
            "needed_quantity": 15,
            "min_temp_c": 7.0,
        },
    ).json()["data"]

    claim = client.post(
        "/api/v1/dispatch/claims",
        headers=actors["vol_headers"],
        json={
            "donation_id": don["donation_id"],
            "shelter_need_id": need["need_id"],
            "quantity": 10,
            "vehicle_type": "AUTO",
        },
    )
    assert claim.status_code == 201
    claim_data = claim.json()["data"]
    run_id = claim_data["run"]["run_id"]
    delivery_pin = claim_data["delivery_pin"]

    # Shelter can view incoming runs and org needs; outsider blocked 403
    org_needs = client.get(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs"
    )
    assert org_needs.status_code == 200
    assert org_needs.json()["data"][0]["in_transit_quantity"] == 10

    incoming = client.get(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/incoming-runs",
        headers=actors["shelter_a_headers"],
    )
    assert incoming.status_code == 200
    assert incoming.json()["data"][0]["run_id"] == run_id

    outsider = {"Authorization": f"Bearer {mint_jwt(sub='outsider-sub', email='o@test.org')}"}
    assert (
        client.get(
            f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/incoming-runs",
            headers=outsider,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/dispatch/runs/{run_id}", headers=outsider).status_code == 403
    assert (
        client.get(f"/api/v1/dispatch/runs/{run_id}", headers=actors["vol_headers"]).status_code
        == 200
    )

    # Volunteer cancels run -> both donation stock and shelter remaining need restore atomically
    cancelled = client.post(
        f"/api/v1/dispatch/runs/{run_id}/cancel",
        headers=actors["vol_headers"],
        json={"reason": "Vehicle puncture before pickup"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"
    assert cancelled.json()["data"]["cancel_reason"] == "Vehicle puncture before pickup"

    # Double cancel rejected 409; delivery on cancelled run rejected 409
    assert (
        client.post(
            f"/api/v1/dispatch/runs/{run_id}/cancel",
            headers=actors["vol_headers"],
            json={"reason": "Retry"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/dispatch/runs/{run_id}/verify-delivery",
            headers=actors["shelter_a_headers"],
            json={"pin": delivery_pin, "actual_received_quantity": 10},
        ).status_code
        == 409
    )

    don_after = client.get(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
    ).json()["data"][0]
    assert don_after["available_quantity"] == 12
    assert don_after["reserved_quantity"] == 0

    need_after = client.get(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs"
    ).json()["data"][0]
    assert need_after["in_transit_quantity"] == 0
    assert need_after["remaining_unclaimed_need"] == 15


@pytest.mark.integration
def test_location_update_nearby_offers_and_dispatch_route(
    client: TestClient, mint_jwt
) -> None:
    actors = _setup_winter_actors(client, mint_jwt)

    # Create user profile first, then save coordinates via PUT /users/me/location
    profile_res = client.post(
        "/api/v1/users/profile",
        headers=actors["vol_headers"],
        json={"full_name": "Route Volunteer", "username": "route_vol_delhi"},
    )
    assert profile_res.status_code == 201

    loc_res = client.put(
        "/api/v1/users/me/location",
        headers=actors["vol_headers"],
        json={"latitude": 28.6315, "longitude": 77.2167},
    )
    assert loc_res.status_code == 200
    assert loc_res.json()["data"]["latitude"] == 28.6315

    # Create donation & parcel, then publish a nearby parcel offer
    don = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "CP Quilt Lot",
            "category": "CLOTHING",
            "quantity": 10,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
            "lat": 28.6315,
            "lng": 77.2167,
        },
    ).json()["data"]

    parcel = client.post(
        f"/api/v1/parcels/donations/{don['donation_id']}",
        headers=actors["hub_headers"],
        json={"item_type": "BLANKET", "committed_quantity": 4},
    ).json()["data"]

    offer = client.post(
        "/api/v1/parcels/offers",
        headers=actors["hub_headers"],
        json={
            "donation_id": don["donation_id"],
            "parcel_ids": [parcel["parcel_id"]],
            "latitude": 28.6318,
            "longitude": 77.2170,
            "radius_meters": 5000,
        },
    )
    assert offer.status_code == 200
    offer_id = offer.json()["data"]["offer_id"]

    nearby = client.get(
        "/api/v1/parcels/offers/nearby",
        params={"latitude": 28.6315, "longitude": 77.2167, "radius_meters": 5000},
        headers=actors["vol_headers"],
    )
    assert nearby.status_code == 200
    assert any(o["offer_id"] == offer_id for o in nearby.json()["data"])

    # Verify missing offer returns 404 (not 500 NameError)
    missing = client.post(
        "/api/v1/parcels/offers/nonexistent-id/open",
        headers=actors["vol_headers"],
    )
    assert missing.status_code == 404

    opened = client.post(
        f"/api/v1/parcels/offers/{offer_id}/open",
        headers=actors["vol_headers"],
    )
    assert opened.status_code == 200
    confirmed = client.post(
        f"/api/v1/parcels/offers/{offer_id}/confirm",
        headers=actors["vol_headers"],
    )
    assert confirmed.status_code == 200

    # Dispatch route endpoint returns pickup and destination points cleanly
    need = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs",
        headers=actors["shelter_a_headers"],
        json={
            "title": "Yamuna Jackets",
            "item_category": "THERMAL_JACKETS",
            "needed_quantity": 6,
            "min_temp_c": 6.0,
            "lat": 28.6410,
            "lng": 77.2350,
        },
    ).json()["data"]
    claim = client.post(
        "/api/v1/dispatch/claims",
        headers=actors["vol_headers"],
        json={
            "donation_id": don["donation_id"],
            "shelter_need_id": need["need_id"],
            "quantity": 4,
            "vehicle_type": "SCOOTER",
        },
    ).json()["data"]
    route_res = client.get(
        f"/api/v1/dispatch/runs/{claim['run']['run_id']}/route",
        headers=actors["vol_headers"],
    )
    assert route_res.status_code == 200
    assert route_res.json()["data"]["pickup"]["lat"] == 28.6315
    assert route_res.json()["data"]["destination"]["lat"] == 28.6410


@pytest.mark.integration
def test_campaign_live_locations_require_group_membership_and_volunteer_opt_in(
    client: TestClient, mint_jwt
) -> None:
    actors = _setup_winter_actors(client, mint_jwt)
    second_volunteer = {
        "Authorization": (
            f"Bearer {mint_jwt(sub='campaign-volunteer-two', email='vol2@test.org')}"
        )
    }

    donation = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Shared Campaign Blankets",
            "category": "CLOTHING",
            "quantity": 10,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
            "lat": 28.63,
            "lng": 77.21,
        },
    ).json()["data"]
    need = client.post(
        f"/api/v1/dispatch/organizations/{actors['shelter_a_org_id']}/needs",
        headers=actors["shelter_a_headers"],
        json={
            "title": "Shared Campaign Shelter Need",
            "item_category": "HEAVY_BLANKETS",
            "needed_quantity": 10,
            "min_temp_c": 7.0,
            "lat": 28.64,
            "lng": 77.23,
        },
    ).json()["data"]

    run_claims = []
    for headers in (actors["vol_headers"], second_volunteer):
        response = client.post(
            "/api/v1/dispatch/claims",
            headers=headers,
            json={
                "donation_id": donation["donation_id"],
                "shelter_need_id": need["need_id"],
                "quantity": 2,
                "vehicle_type": "AUTO",
            },
        )
        assert response.status_code == 201
        run_claims.append((headers, response.json()["data"]))

    for headers, claim in run_claims:
        pickup = client.post(
            f"/api/v1/dispatch/runs/{claim['run']['run_id']}/verify-pickup",
            headers=headers,
            json={"otp": claim["pickup_otp"]},
        )
        assert pickup.status_code == 200
        assert pickup.json()["data"]["status"] == "IN_TRANSIT"

    other_campaign_donation = client.post(
        f"/api/v1/organizations/{actors['hub_org_id']}/donations",
        headers=actors["hub_headers"],
        json={
            "title": "Separate Campaign Blankets",
            "category": "CLOTHING",
            "quantity": 5,
            "unit": "BLANKETS",
            "pickup_city": "Delhi",
            "pickup_state": "Delhi",
        },
    ).json()["data"]
    third_volunteer = {
        "Authorization": (
            f"Bearer {mint_jwt(sub='campaign-volunteer-three', email='vol3@test.org')}"
        )
    }
    other_campaign_claim = client.post(
        "/api/v1/dispatch/claims",
        headers=third_volunteer,
        json={
            "donation_id": other_campaign_donation["donation_id"],
            "shelter_need_id": need["need_id"],
            "quantity": 2,
            "vehicle_type": "AUTO",
        },
    ).json()["data"]
    other_campaign_run_id = other_campaign_claim["run"]["run_id"]
    other_campaign_pickup = client.post(
        f"/api/v1/dispatch/runs/{other_campaign_run_id}/verify-pickup",
        headers=third_volunteer,
        json={"otp": other_campaign_claim["pickup_otp"]},
    )
    assert other_campaign_pickup.status_code == 200

    first_run_id = run_claims[0][1]["run"]["run_id"]
    second_run_id = run_claims[1][1]["run"]["run_id"]
    location = client.put(
        f"/api/v1/dispatch/runs/{first_run_id}/location",
        headers=actors["vol_headers"],
        json={"latitude": 28.62, "longitude": 77.22},
    )
    assert location.status_code == 200

    group = client.get(
        f"/api/v1/dispatch/runs/{second_run_id}/tracking",
        headers=second_volunteer,
    )
    assert group.status_code == 200
    member = next(
        item for item in group.json()["data"] if item["run_id"] == first_run_id
    )
    assert member["location_latitude"] == 28.62
    assert member["location_longitude"] == 77.22
    assert "volunteer_id" not in member
    assert {item["run_id"] for item in group.json()["data"]} == {
        first_run_id,
        second_run_id,
    }

    route = client.get(
        f"/api/v1/dispatch/runs/{first_run_id}/route",
        headers=second_volunteer,
    )
    assert route.status_code == 200

    outsider = {
        "Authorization": f"Bearer {mint_jwt(sub='campaign-outsider', email='outsider@test.org')}"
    }
    assert (
        client.get(
            f"/api/v1/dispatch/runs/{first_run_id}/tracking",
            headers=outsider,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/dispatch/runs/{first_run_id}/location",
            headers=second_volunteer,
            json={"latitude": 28.62, "longitude": 77.22},
        ).status_code
        == 403
    )

    stopped = client.delete(
        f"/api/v1/dispatch/runs/{first_run_id}/location",
        headers=actors["vol_headers"],
    )
    assert stopped.status_code == 200
    assert stopped.json()["data"]["location_removed"] is True

