"""Infrastructure tests: SAM template structure, security, IAM, API GW, and Mangum."""

from pathlib import Path
from typing import Any

import pytest
import yaml

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "infrastructure" / "template.yaml"


class _CloudFormationLoader(yaml.SafeLoader):
    """YAML loader supporting CloudFormation intrinsic tags (!Ref, !Sub, !GetAtt, etc.)."""


for _tag in ("!Ref", "!Sub", "!GetAtt", "!If", "!Equals", "!Join", "!Select", "!Split"):
    _CloudFormationLoader.add_constructor(
        _tag,
        lambda loader, node, tag=_tag: {tag: loader.construct_scalar(node)}
        if isinstance(node, yaml.ScalarNode)
        else {tag: loader.construct_sequence(node)},
    )


def _load_template() -> dict[str, Any]:
    with TEMPLATE_PATH.open("r", encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_CloudFormationLoader)


@pytest.mark.infra
def test_sam_template_defines_required_resources() -> None:
    tpl = _load_template()
    assert tpl["Transform"] == "AWS::Serverless-2016-10-31"
    resources = tpl["Resources"]

    required_resources = {
        "UserPool": "AWS::Cognito::UserPool",
        "UserPoolClient": "AWS::Cognito::UserPoolClient",
        "UsersTable": "AWS::DynamoDB::Table",
        "UserProfilesTable": "AWS::DynamoDB::Table",
        "OrganizationsTable": "AWS::DynamoDB::Table",
        "OrganizationMembershipsTable": "AWS::DynamoDB::Table",
        "DonationsTable": "AWS::DynamoDB::Table",
        "MissionsTable": "AWS::DynamoDB::Table",
        "MissionParticipationsTable": "AWS::DynamoDB::Table",
        "MediaAssetsBucket": "AWS::S3::Bucket",
        "MediaAssetsBucketPolicy": "AWS::S3::BucketPolicy",
        "ColdWaveAlertsTopic": "AWS::SNS::Topic",
        "NotificationsQueue": "AWS::SQS::Queue",
        "NotificationsDeadLetterQueue": "AWS::SQS::Queue",
        "ProcessingQueue": "AWS::SQS::Queue",
        "ProcessingDeadLetterQueue": "AWS::SQS::Queue",
        "ApiFunctionLogGroup": "AWS::Logs::LogGroup",
        "HttpApiAccessLogGroup": "AWS::Logs::LogGroup",
        "ApiFunctionRole": "AWS::IAM::Role",
        "HttpApi": "AWS::Serverless::HttpApi",
        "ApiFunction": "AWS::Serverless::Function",
        "DispatchNotificationsWorker": "AWS::Serverless::Function",
        "WeatherSyncFunction": "AWS::Serverless::Function",
    }
    for name, expected_type in required_resources.items():
        assert name in resources, f"Missing resource {name}"
        assert resources[name]["Type"] == expected_type

    # Ensure no unnecessary VPC or NAT Gateways are provisioned
    resource_types = {res["Type"] for res in resources.values()}
    assert "AWS::EC2::VPC" not in resource_types
    assert "AWS::EC2::NatGateway" not in resource_types


@pytest.mark.infra
def test_iam_role_is_least_privilege() -> None:
    tpl = _load_template()
    resources = tpl["Resources"]

    # Ensure no IAM users or static access keys exist (Cognito is used for end users)
    resource_types = {res["Type"] for res in resources.values()}
    assert "AWS::IAM::User" not in resource_types
    assert "AWS::IAM::AccessKey" not in resource_types

    role = resources["ApiFunctionRole"]
    props = role["Properties"]

    # Ensure no broad managed policies such as AdministratorAccess are attached
    assert "ManagedPolicyArns" not in props

    # Verify trust policy allows ONLY AWS Lambda service to assume the role
    trust_stmts = props["AssumeRolePolicyDocument"]["Statement"]
    assert len(trust_stmts) == 1
    assert trust_stmts[0]["Effect"] == "Allow"
    assert trust_stmts[0]["Principal"] == {"Service": "lambda.amazonaws.com"}
    assert trust_stmts[0]["Action"] == "sts:AssumeRole"

    # Verify inline policies are strictly scoped to Logs, DynamoDB, S3 proofs/avatars, and SQS
    policies = props["Policies"]
    policy_by_name = {p["PolicyName"]: p["PolicyDocument"]["Statement"] for p in policies}
    assert set(policy_by_name.keys()) == {
        "CloudWatchLogsScopedPolicy",
        "DynamoDBLeastPrivilegePolicy",
        "S3MediaScopedPolicy",
        "SQSScopedPolicy",
    }

    cw_stmts = policy_by_name["CloudWatchLogsScopedPolicy"]
    assert len(cw_stmts) == 1
    assert cw_stmts[0]["Action"] == ["logs:CreateLogStream", "logs:PutLogEvents"]
    assert cw_stmts[0]["Resource"] == {"!Sub": "${ApiFunctionLogGroup.Arn}:*"}

    ddb_stmts = policy_by_name["DynamoDBLeastPrivilegePolicy"]
    assert len(ddb_stmts) == 1
    assert set(ddb_stmts[0]["Action"]) == {
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:DeleteItem",
        "dynamodb:Query",
        "dynamodb:ConditionCheckItem",
        "dynamodb:TransactWriteItems",
    }
    expected_ddb_resources = [
        {"!GetAtt": "UsersTable.Arn"},
        {"!Sub": "${UsersTable.Arn}/index/*"},
        {"!GetAtt": "UserProfilesTable.Arn"},
        {"!Sub": "${UserProfilesTable.Arn}/index/*"},
        {"!GetAtt": "OrganizationsTable.Arn"},
        {"!Sub": "${OrganizationsTable.Arn}/index/*"},
        {"!GetAtt": "OrganizationMembershipsTable.Arn"},
        {"!Sub": "${OrganizationMembershipsTable.Arn}/index/*"},
        {"!GetAtt": "DonationsTable.Arn"},
        {"!Sub": "${DonationsTable.Arn}/index/*"},
        {"!GetAtt": "MissionsTable.Arn"},
        {"!Sub": "${MissionsTable.Arn}/index/*"},
        {"!GetAtt": "MissionParticipationsTable.Arn"},
        {"!Sub": "${MissionParticipationsTable.Arn}/index/*"},
    ]
    assert ddb_stmts[0]["Resource"] == expected_ddb_resources

    # Ensure ApiFunction uses this role and all HttpApi events bind to HttpApi
    # (which causes SAM to generate per-route AWS::Lambda::Permission for apigateway.amazonaws.com)
    api_fn_props = resources["ApiFunction"]["Properties"]
    assert api_fn_props["Role"] == {"!GetAtt": "ApiFunctionRole.Arn"}
    for event_name, event_cfg in api_fn_props["Events"].items():
        assert event_cfg["Type"] == "HttpApi", f"Unexpected event type on {event_name}"
        assert event_cfg["Properties"]["ApiId"] == {"!Ref": "HttpApi"}

    # Ensure no hardcoded AWS account IDs or hardcoded ARNs exist in the template
    raw_text = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert "arn:aws:" not in raw_text


@pytest.mark.infra
def test_api_gateway_jwt_authorizer_access_logs_and_cors() -> None:
    tpl = _load_template()
    http_api = tpl["Resources"]["HttpApi"]["Properties"]
    authorizers = http_api["Auth"]["Authorizers"]
    assert "CognitoJwtAuthorizer" in authorizers
    assert "AccessLogSettings" in http_api
    assert http_api["CorsConfiguration"]["AllowCredentials"] is True
    assert "*" not in str(tpl["Parameters"]["CorsAllowedOrigins"]["Default"])

    events = tpl["Resources"]["ApiFunction"]["Properties"]["Events"]
    assert len(events) <= 45, (
        "Keep HttpApi events grouped under 45 routes so Lambda's 20KB policy limit is respected"
    )
    protected_event_names = [
        "AuthLogout",
        "AuthRevoke",
        "CreateUserProfile",
        "GetMyProfile",
        "UpdateMyProfile",
        "UpdateMyLocation",
        "MyUserGetRoutes",
        "CreateOrganization",
        "UpdateOrganization",
        "OrganizationPostSubRoutes",
        "OrganizationGetSubRoutes",
        "UpdateOrganizationMember",
        "DeleteOrganizationMember",
        "UpdateDonation",
        "CancelDonation",
        "UpdateMission",
        "MissionPostSubRoutes",
        "MissionGetSubRoutes",
        "LeaveMission",
        "ParcelPostRoutes",
        "ParcelGetRoutes",
        "DispatchProtectedPostRoutes",
        "AdjustShelterNeed",
        "DispatchRunGetRoutes",
        "DispatchRunPutRoutes",
        "DispatchRunDeleteRoutes",
        "ListOrgIncomingRuns",
    ]
    for event_name in protected_event_names:
        props = events[event_name]["Properties"]
        assert props["Auth"]["Authorizer"] == "CognitoJwtAuthorizer"
        assert props["Method"] != "ANY"


@pytest.mark.infra
def test_dynamodb_tables_encrypted_and_pay_per_request() -> None:
    tpl = _load_template()
    for table_name in (
        "UsersTable",
        "UserProfilesTable",
        "OrganizationsTable",
        "OrganizationMembershipsTable",
        "DonationsTable",
        "MissionsTable",
        "MissionParticipationsTable",
    ):
        props = tpl["Resources"][table_name]["Properties"]
        assert props["BillingMode"] == "PAY_PER_REQUEST"
        assert props["SSESpecification"]["SSEEnabled"] is True

    topic_props = tpl["Resources"]["ColdWaveAlertsTopic"]["Properties"]
    assert topic_props["KmsMasterKeyId"] == "alias/aws/sns"


@pytest.mark.infra
def test_s3_bucket_blocks_all_public_access_and_encrypts() -> None:
    tpl = _load_template()
    props = tpl["Resources"]["MediaAssetsBucket"]["Properties"]
    pab = props["PublicAccessBlockConfiguration"]
    assert pab["BlockPublicAcls"] is True
    assert pab["BlockPublicPolicy"] is True
    assert pab["IgnorePublicAcls"] is True
    assert pab["RestrictPublicBuckets"] is True
    assert props["VersioningConfiguration"]["Status"] == "Enabled"
    cors_rules = props["CorsConfiguration"]["CorsRules"]
    assert len(cors_rules) == 1
    assert "PUT" in cors_rules[0]["AllowedMethods"]
    sse = props["BucketEncryption"]["ServerSideEncryptionConfiguration"]
    assert sse[0]["ServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256"


@pytest.mark.infra
def test_sqs_queues_encrypted_with_retention_visibility_and_redrive() -> None:
    tpl = _load_template()
    resources = tpl["Resources"]

    notif = resources["NotificationsQueue"]["Properties"]
    assert notif["QueueName"] == {"!Sub": "blanket-run-${Environment}-notifications"}
    assert notif["SqsManagedSseEnabled"] is True
    assert notif["VisibilityTimeout"] >= 30
    assert notif["MessageRetentionPeriod"] > 0
    assert notif["RedrivePolicy"]["maxReceiveCount"] == 5

    proc = resources["ProcessingQueue"]["Properties"]
    assert proc["QueueName"] == {"!Sub": "blanket-run-${Environment}-processing"}
    assert proc["SqsManagedSseEnabled"] is True
    assert proc["VisibilityTimeout"] >= 60
    assert proc["MessageRetentionPeriod"] > 0
    assert proc["RedrivePolicy"]["maxReceiveCount"] == 5


@pytest.mark.infra
def test_cloudwatch_log_groups_have_14_day_default_retention() -> None:
    tpl = _load_template()
    assert tpl["Parameters"]["LogRetentionDays"]["Default"] == 14
    for lg_name in ("ApiFunctionLogGroup", "HttpApiAccessLogGroup"):
        props = tpl["Resources"][lg_name]["Properties"]
        assert props["RetentionInDays"] == {"!Ref": "LogRetentionDays"}


@pytest.mark.infra
def test_lambda_environment_contains_no_embedded_secrets() -> None:
    tpl = _load_template()
    fn = tpl["Resources"]["ApiFunction"]["Properties"]
    assert tpl["Globals"]["Function"]["Runtime"] == "python3.12"
    env_vars = fn["Environment"]["Variables"]
    lowered_keys = {k.lower() for k in env_vars}
    assert not any(
        bad in k for k in lowered_keys for bad in ("secret", "password", "private_key")
    )


@pytest.mark.infra
def test_mangum_handler_imports_and_handles_http_api_v2_health_event() -> None:
    from app.handler import handler

    event = {
        "version": "2.0",
        "routeKey": "GET /api/v1/health",
        "rawPath": "/api/v1/health",
        "rawQueryString": "",
        "headers": {"host": "example.execute-api.us-east-1.amazonaws.com"},
        "requestContext": {
            "accountId": "000000000000",
            "apiId": "testapi",
            "domainName": "example.execute-api.us-east-1.amazonaws.com",
            "domainPrefix": "example",
            "http": {
                "method": "GET",
                "path": "/api/v1/health",
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "pytest",
            },
            "requestId": "test-req-123",
            "routeKey": "GET /api/v1/health",
            "stage": "$default",
            "time": "17/Dec/2026:00:00:00 +0000",
            "timeEpoch": 1797465600000,
        },
        "isBase64Encoded": False,
    }
    response = handler(event, None)
    assert response["statusCode"] == 200
    assert '"status":"healthy"' in response["body"] or '"status": "healthy"' in response["body"]
