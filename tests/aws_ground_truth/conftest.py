"""
Fixtures and utilities for Ground Truth AWS test suite.
Handles AWS client initialization, resource lookups, and test data generation.
"""

import os
import json
from pathlib import Path
from typing import Dict, List, Any
import pytest
import boto3
from botocore.exceptions import ClientError


@pytest.fixture(scope="session")
def aws_config():
    """Centralized AWS configuration for the test session."""
    return {
        "region": os.getenv("AWS_REGION", "us-east-1"),
        "stack_name": os.getenv("CDK_STACK_NAME", "FannieAwsProjectStack"),
        "profile": os.getenv("AWS_PROFILE", None),
    }


@pytest.fixture(scope="session")
def s3_client(aws_config):
    """Boto3 S3 client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("s3")


@pytest.fixture(scope="session")
def dynamodb_client(aws_config):
    """Boto3 DynamoDB client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("dynamodb")


@pytest.fixture(scope="session")
def dynamodb_resource(aws_config):
    """Boto3 DynamoDB resource for easier table access."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.resource("dynamodb")


@pytest.fixture(scope="session")
def lambda_client(aws_config):
    """Boto3 Lambda client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("lambda")


@pytest.fixture(scope="session")
def sqs_client(aws_config):
    """Boto3 SQS client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("sqs")


@pytest.fixture(scope="session")
def apigateway_client(aws_config):
    """Boto3 API Gateway client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("apigateway")


@pytest.fixture(scope="session")
def iam_client(aws_config):
    """Boto3 IAM client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("iam")


@pytest.fixture(scope="session")
def kms_client(aws_config):
    """Boto3 KMS client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("kms")


@pytest.fixture(scope="session")
def cloudformation_client(aws_config):
    """Boto3 CloudFormation client for test session."""
    session = boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])
    return session.client("cloudformation")


@pytest.fixture(scope="session")
def aws_stack_resources(cloudformation_client, aws_config):
    """
    Retrieve all physical resource IDs from the CDK stack.
    This is the source of truth for all resource lookups.
    Also creates simplified aliases for common resource types.
    """
    try:
        response = cloudformation_client.describe_stack_resources(
            StackName=aws_config["stack_name"]
        )
        resources = response.get("StackResources", [])
        
        resource_map = {}
        for resource in resources:
            logical_id = resource.get("LogicalResourceId")
            physical_id = resource.get("PhysicalResourceId")
            resource_type = resource.get("ResourceType")
            
            resource_map[logical_id] = {
                "physical_id": physical_id,
                "type": resource_type,
                "status": resource.get("ResourceStatus"),
            }
        
        # Collect resources by type first (to avoid dictionary size changes during iteration)
        s3_buckets = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::S3::Bucket"}
        dynamodb_tables = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::DynamoDB::Table"}
        sqs_queues = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::SQS::Queue"}
        lambda_funcs = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::Lambda::Function"}
        api_gateways = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::ApiGateway::RestApi"}
        iam_roles = {lid: res for lid, res in resource_map.items() if res["type"] == "AWS::IAM::Role"}
        
        # Add simplified aliases for common lookups
        for logical_id, res in s3_buckets.items():
            if "InputData" in logical_id:
                resource_map["UploadsTable"] = res  # Backwards compat
            elif "OutputAnalytics" in logical_id:
                resource_map["ResultsBucket"] = res  # Backwards compat
        
        for logical_id, res in dynamodb_tables.items():
            if "RiskJobTable" in logical_id:
                resource_map["JobsTable"] = res  # Backwards compat
            elif "ResultIndexTable" in logical_id:
                resource_map["ResultsTable"] = res  # Backwards compat
        
        for logical_id, res in sqs_queues.items():
            if "RiskProcessingQueue" in logical_id:
                resource_map["JobQueue"] = res  # Backwards compat
        
        for logical_id, res in lambda_funcs.items():
            if "JobsApiLambda" in logical_id:
                resource_map["ApiHandler"] = res
            elif "CollateralWorkerLambda" in logical_id:
                resource_map["WorkerHandler"] = res

        for logical_id, res in iam_roles.items():
            if "JobsApiLambdaServiceRole" in logical_id:
                resource_map["ApiHandlerRole"] = res
            elif "CollateralWorkerLambdaServiceRole" in logical_id:
                resource_map["WorkerHandlerRole"] = res

        for logical_id, res in api_gateways.items():
            resource_map["RestApi"] = res
            resource_map["ApiGateway"] = res
        
        return resource_map
    except ClientError as e:
        pytest.fail(f"Failed to describe stack resources: {e}")


@pytest.fixture(scope="session")
def stack_outputs(cloudformation_client, aws_config):
    """Retrieve CloudFormation stack outputs."""
    try:
        response = cloudformation_client.describe_stacks(StackName=aws_config["stack_name"])
        outputs = response["Stacks"][0].get("Outputs", [])
        return {item["OutputKey"]: item["OutputValue"] for item in outputs}
    except ClientError as e:
        pytest.fail(f"Failed to describe stack outputs: {e}")


@pytest.fixture(scope="session")
def api_base_url(stack_outputs):
    """Deployed API Gateway base URL."""
    api_url = stack_outputs.get("ApiUrl")
    if not api_url:
        pytest.fail("ApiUrl output not found in stack outputs")
    return api_url.rstrip("/")


FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_truth_case(case_name: str) -> Dict[str, Any]:
    csv_path = FIXTURES_DIR / f"{case_name}.csv"
    expected_path = FIXTURES_DIR / f"{case_name}.expected.json"
    expected_csv_path = FIXTURES_DIR / f"{case_name}.expected.csv"
    return {
        "name": case_name,
        "file_name": csv_path.name,
        "csv_bytes": csv_path.read_bytes(),
        "expected": json.loads(expected_path.read_text()),
        "expected_csv_text": expected_csv_path.read_text() if expected_csv_path.exists() else None,
    }


@pytest.fixture(scope="session")
def truth_success_cases() -> List[Dict[str, Any]]:
    """Named CSV fixtures with exact expected successful outputs."""
    return [
        _load_truth_case("baseline_truth"),
        _load_truth_case("threshold_edges"),
        _load_truth_case("regional_mix_truth"),
        _load_truth_case("low_risk_portfolio"),
        _load_truth_case("fico_stress_truth"),
        _load_truth_case("ltv_stress_truth"),
        _load_truth_case("zero_appraisal_truth"),
        _load_truth_case("jumbo_balances_truth"),
        _load_truth_case("condo_concentration_truth"),
        _load_truth_case("negative_equity_truth"),
        _load_truth_case("multi_state_rollup_truth"),
        _load_truth_case("top_ten_risk_truth"),
    ]


@pytest.fixture(scope="session")
def truth_failure_cases() -> List[Dict[str, Any]]:
    """Named CSV fixtures with exact expected failure outcomes."""
    return [
        _load_truth_case("missing_columns"),
    ]


@pytest.fixture
def sample_csv_data() -> bytes:
    """Baseline sample CSV used by legacy happy-path tests."""
    return _load_truth_case("baseline_truth")["csv_bytes"]


@pytest.fixture
def sample_csv_expected_results() -> Dict[str, Dict[str, Any]]:
    """
    Expected results after processing the sample CSV.
    Loaded from the fixed baseline truth fixture.
    """
    expected_rows = _load_truth_case("baseline_truth")["expected"]["results"]
    return {
        row["property_id"]: {
            "property_id": row["property_id"],
            "ltv": row["ltv"],
            "expected_risk_flag": row["risk_flag"],
            "expected_risk_score_range": (row["risk_score"], row["risk_score"]),
        }
        for row in expected_rows
    }
