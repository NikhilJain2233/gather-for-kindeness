"""Create all Blanket Run DynamoDB tables in DynamoDB Local (or Moto) for local development."""

from __future__ import annotations

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings


def build_table_definitions() -> list[dict]:
    """Return DynamoDB table schemas matching infrastructure/template.yaml."""
    settings = get_settings()
    specs = [
        (settings.dynamodb_users_table, False),
        (settings.dynamodb_user_profiles_table, False),
        (settings.dynamodb_organizations_table, True),
        (settings.dynamodb_organization_memberships_table, False),
        (settings.dynamodb_donations_table, True),
        (settings.dynamodb_missions_table, True),
        (settings.dynamodb_mission_participations_table, True),
    ]

    definitions: list[dict] = []
    for table_name, has_gsi2 in specs:
        attrs = [
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
            {"AttributeName": "GSI1PK", "AttributeType": "S"},
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
        ]
        gsis = [
            {
                "IndexName": "GSI1",
                "KeySchema": [
                    {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ]
        if has_gsi2:
            attrs.extend(
                [
                    {"AttributeName": "GSI2PK", "AttributeType": "S"},
                    {"AttributeName": "GSI2SK", "AttributeType": "S"},
                ]
            )
            gsis.append(
                {
                    "IndexName": "GSI2",
                    "KeySchema": [
                        {"AttributeName": "GSI2PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI2SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            )

        definitions.append(
            {
                "TableName": table_name,
                "AttributeDefinitions": attrs,
                "KeySchema": [
                    {"AttributeName": "PK", "KeyType": "HASH"},
                    {"AttributeName": "SK", "KeyType": "RANGE"},
                ],
                "GlobalSecondaryIndexes": gsis,
                "BillingMode": "PAY_PER_REQUEST",
            }
        )
    return definitions


def ensure_local_tables() -> None:
    """Create all local DynamoDB tables idempotently."""
    settings = get_settings()
    endpoint = settings.dynamodb_endpoint_url or "http://localhost:8001"
    client = boto3.client(
        "dynamodb",
        region_name=settings.aws_region,
        endpoint_url=endpoint,
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )

    for table_def in build_table_definitions():
        name = table_def["TableName"]
        try:
            client.create_table(**table_def)
            print(f"Created table: {name}")
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ResourceInUseException":
                print(f"Table already exists: {name}")
            else:
                raise


if __name__ == "__main__":
    ensure_local_tables()
