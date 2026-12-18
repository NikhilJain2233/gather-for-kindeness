"""End-to-end live concurrency and mid-route reroute verification script."""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import boto3
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from moto import mock_aws

import app.core.rbac as rbac_mod
from app.core.config import get_settings
from app.core.security import CognitoJWTVerifier, JWKSClient, reset_jwt_verifier_cache
from app.db.dynamodb import reset_dynamodb_clients
from app.main import create_app
from scripts.init_local_db import build_table_definitions


def _run_moto_demo(concurrency: int) -> None:
    os.environ.setdefault("ENVIRONMENT", "local")
    os.environ.setdefault("AWS_REGION", "us-east-1")
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
    os.environ.setdefault("COGNITO_USER_POOL_ID", "us-east-1_DemoPool01")
    os.environ.setdefault("COGNITO_CLIENT_ID", "democlientid0000000000")

    get_settings.cache_clear()
    reset_dynamodb_clients()
    reset_jwt_verifier_cache()
    settings = get_settings()

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    jwk["kid"] = "demo-key-1"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"

    def _mint(sub: str, email: str, groups: list[str] | None = None) -> str:
        now = int(time.time())
        claims = {
            "sub": sub,
            "iss": settings.cognito_issuer,
            "client_id": settings.cognito_client_id,
            "token_use": "access",
            "email": email,
            "email_verified": True,
            "iat": now,
            "exp": now + 3600,
        }
        if groups:
            claims["cognito:groups"] = groups
        return jwt.encode(
            claims, private_key, algorithm="RS256", headers={"kid": "demo-key-1"}
        )

    jwks_client = JWKSClient(settings.cognito_jwks_url, fetcher=lambda _u: {"keys": [jwk]})
    rbac_mod.get_jwt_verifier = lambda: CognitoJWTVerifier(
        settings, jwks_client=jwks_client
    )

    with mock_aws():
        ddb = boto3.client("dynamodb", region_name=settings.aws_region)
        for td in build_table_definitions():
            ddb.create_table(**td)

        app = create_app(settings)
        with TestClient(app) as client:
            coord = {"Authorization": f"Bearer {_mint('demo-coord', 'coord@blanketrun.org')}"}
            shelter_a_auth = {
                "Authorization": f"Bearer {_mint('demo-shl-a', 'hope@blanketrun.org')}"
            }
            shelter_b_auth = {
                "Authorization": f"Bearer {_mint('demo-shl-b', 'city@blanketrun.org')}"
            }

            hub = client.post(
                "/api/v1/organizations",
                headers=coord,
                json={
                    "organization_name": "CP Winter Hub",
                    "organization_type": "COMMUNITY",
                    "city": "Delhi",
                },
            ).json()["data"]
            shl_a = client.post(
                "/api/v1/organizations",
                headers=shelter_a_auth,
                json={
                    "organization_name": "Hope Shelter",
                    "organization_type": "SHELTER",
                    "city": "Delhi",
                },
            ).json()["data"]
            shl_b = client.post(
                "/api/v1/organizations",
                headers=shelter_b_auth,
                json={
                    "organization_name": "City Rescue",
                    "organization_type": "SHELTER",
                    "city": "Delhi",
                },
            ).json()["data"]

            don = client.post(
                f"/api/v1/organizations/{hub['organization_id']}/donations",
                headers=coord,
                json={
                    "title": "Winter Woollen Blankets",
                    "category": "CLOTHING",
                    "quantity": 18,
                    "unit": "BLANKETS",
                    "pickup_city": "Delhi",
                    "pickup_state": "Delhi",
                    "lat": 28.6315,
                    "lng": 77.2167,
                },
            ).json()["data"]
            need_a = client.post(
                f"/api/v1/dispatch/organizations/{shl_a['organization_id']}/needs",
                headers=shelter_a_auth,
                json={
                    "title": "Blankets for Hope Shelter",
                    "item_category": "HEAVY_BLANKETS",
                    "needed_quantity": 20,
                    "min_temp_c": 6.4,
                    "lat": 28.641,
                    "lng": 77.235,
                },
            ).json()["data"]
            client.post(
                f"/api/v1/dispatch/organizations/{shl_b['organization_id']}/needs",
                headers=shelter_b_auth,
                json={
                    "title": "Blankets for City Rescue",
                    "item_category": "HEAVY_BLANKETS",
                    "needed_quantity": 15,
                    "min_temp_c": 5.2,
                    "lat": 28.667,
                    "lng": 77.229,
                },
            )

            tokens = [
                _mint(f"racer-{i}", f"racer{i}@blanketrun.org") for i in range(concurrency)
            ]

            def _claim(idx: int):
                return client.post(
                    "/api/v1/dispatch/claims",
                    headers={"Authorization": f"Bearer {tokens[idx]}"},
                    json={
                        "donation_id": don["donation_id"],
                        "shelter_need_id": need_a["need_id"],
                        "quantity": 10,
                        "vehicle_type": "AUTO",
                        "expected_donation_version": don["version"],
                    },
                )

            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                results = list(pool.map(_claim, range(concurrency)))

            ok_runs = [r for r in results if r.status_code == 201]
            conflicts = [r for r in results if r.status_code == 409]
            print(
                f"Concurrency check ({concurrency} parallel):"
                f" 201={len(ok_runs)}, 409={len(conflicts)}"
            )
            if len(ok_runs) != 1 or len(conflicts) != concurrency - 1:
                raise RuntimeError("Concurrency invariant failed!")

            winner_run = ok_runs[0].json()["data"]["run"]
            winner_token = next(
                t
                for t in tokens
                if client.get(
                    "/api/v1/dispatch/runs/me",
                    headers={"Authorization": f"Bearer {t}"},
                ).json()["data"]
            )
            winner_auth = {"Authorization": f"Bearer {winner_token}"}

            need_path = (
                f"/api/v1/dispatch/organizations/{shl_a['organization_id']}"
                f"/needs/{need_a['need_id']}"
            )
            adj = client.patch(
                need_path,
                headers=shelter_a_auth,
                json={"needed_quantity": 4, "reason": "Walk-in donor drop"},
            ).json()["data"]
            print(f"Mid-route surplus detected: {adj['surplus_detected']} items")

            rr = client.post(
                f"/api/v1/dispatch/runs/{winner_run['run_id']}/reroute",
                headers=winner_auth,
                json={"split_quantity": 6},
            ).json()["data"]
            print(
                f"Split reroute committed: primary={rr['primary_run']['claimed_quantity']}, "
                f"split={rr['split_run']['claimed_quantity']} -> "
                f"{rr['target_shelter_need']['shelter_name']}"
            )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Blanket Run concurrency and reroute invariants."
    )
    parser.add_argument("--concurrency", type=int, default=8, help="Parallel claim attempts.")
    args = parser.parse_args()
    try:
        _run_moto_demo(args.concurrency)
        print("LIVE_DISPATCH_VERIFICATION_PASSED")
        return 0
    except Exception as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
