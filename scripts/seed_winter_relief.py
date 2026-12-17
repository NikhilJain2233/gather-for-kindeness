"""Seed Delhi-NCR winter hubs, shelter needs, and active runs for live demonstrations."""

from __future__ import annotations

import argparse
import sys

from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.repositories.organizations import OrganizationsRepository
from app.repositories.users import UsersRepository
from app.schemas.dispatch import (
    DispatchClaimRequest,
    ShelterNeedCreateRequest,
    VehicleType,
    WinterItemCategory,
)
from app.schemas.sprint2 import DonationCategory, DonationCreateRequest
from app.services.dispatch_service import DispatchService
from app.services.sprint2_service import Sprint2Service


def seed_winter_data() -> dict[str, str]:
    """Populate realistic winter hubs, shelters, donations, and one active mid-route run."""
    settings = get_settings()
    users = UsersRepository(settings)
    orgs = OrganizationsRepository(settings)
    sprint2 = Sprint2Service(settings)
    dispatch = DispatchService(settings)

    coordinator = users.ensure_user_for_cognito_sub(
        cognito_sub="seed-coordinator-sub",
        email="coordinator@blanketrun.org",
        email_verified=True,
        default_roles=["PLATFORM_ADMIN", "ORGANIZATION_ADMIN", "SHELTER_MANAGER"],
    )
    volunteer = users.ensure_user_for_cognito_sub(
        cognito_sub="seed-volunteer-sub",
        email="arjun.volunteer@blanketrun.org",
        email_verified=True,
        default_roles=["VOLUNTEER"],
    )
    coord_id = str(coordinator["user_id"])
    vol_id = str(volunteer["user_id"])

    hub_org, _ = orgs.create_organization_with_admin(
        organization_name="Connaught Place Winter Desk",
        organization_type="COMMUNITY",
        description="Central winter blanket sorting center near Connaught Place",
        email="cpdesk@blanketrun.org",
        city="Delhi",
        state="Delhi",
        creator_user_id=coord_id,
    )
    shelter_a, _ = orgs.create_organization_with_admin(
        organization_name="Hope Night Shelter Yamuna",
        organization_type="SHELTER",
        description="High-density winter shelter near Yamuna Pushta",
        email="hope.shelter@blanketrun.org",
        city="Delhi",
        state="Delhi",
        creator_user_id=coord_id,
    )
    shelter_b, _ = orgs.create_organization_with_admin(
        organization_name="City Rescue Shelter ISBT",
        organization_type="SHELTER",
        description="24x7 cold-wave shelter near Kashmere Gate",
        email="city.rescue@blanketrun.org",
        city="Delhi",
        state="Delhi",
        creator_user_id=coord_id,
    )

    don_cp = sprint2.create_donation(
        str(hub_org["organization_id"]),
        coord_id,
        DonationCreateRequest(
            title="Heavy Double-Ply Woollen Blankets",
            description="Pressed & weather-wrapped cotton-canvas bales",
            category=DonationCategory.CLOTHING,
            quantity=30,
            unit="BLANKETS",
            pickup_city="Delhi",
            pickup_state="Delhi",
            pickup_instructions="Gate 2 community reception table",
            lat=28.6315,
            lng=77.2167,
            warmth_rating=9,
        ),
    )

    need_hope = dispatch.create_shelter_need(
        str(shelter_a["organization_id"]),
        coord_id,
        ShelterNeedCreateRequest(
            title="Urgent Blankets for Yamuna Shelter",
            item_category=WinterItemCategory.HEAVY_BLANKETS,
            needed_quantity=25,
            min_temp_c=6.1,
            lat=28.6410,
            lng=77.2350,
            contact_hint="Night coordinator desk inside Main Courtyard",
        ),
    )
    need_rescue = dispatch.create_shelter_need(
        str(shelter_b["organization_id"]),
        coord_id,
        ShelterNeedCreateRequest(
            title="Thermal Blankets for Kashmere Gate",
            item_category=WinterItemCategory.HEAVY_BLANKETS,
            needed_quantity=20,
            min_temp_c=5.4,
            lat=28.6675,
            lng=77.2282,
            contact_hint="East entrance triage booth",
        ),
    )

    claim = dispatch.claim_pool_run(
        vol_id,
        DispatchClaimRequest(
            donation_id=don_cp.donation_id,
            shelter_need_id=need_hope.need_id,
            quantity=10,
            vehicle_type=VehicleType.AUTO,
        ),
    )
    return {
        "donation_id": don_cp.donation_id,
        "hope_need_id": need_hope.need_id,
        "rescue_need_id": need_rescue.need_id,
        "active_run_id": claim.run.run_id,
        "pickup_otp": claim.pickup_otp,
        "delivery_pin": claim.delivery_pin,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Blanket Run winter dispatch data.")
    parser.parse_args()
    try:
        seeded = seed_winter_data()
        for key, val in seeded.items():
            print(f"{key}: {val}")
        return 0
    except ClientError as exc:
        print(f"AWS DynamoDB error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
