"""Utility functions for AWS Ground Truth test suite."""

import json
import time
from urllib import error, request
from typing import Dict, List, Any, Optional
from botocore.exceptions import ClientError


def wait_for_table(dynamodb_client, table_name: str, max_attempts: int = 30) -> bool:
    """
    Wait for DynamoDB table to reach ACTIVE status.
    Polls every 2 seconds, max 60 seconds total.
    """
    for attempt in range(max_attempts):
        try:
            response = dynamodb_client.describe_table(TableName=table_name)
            status = response["Table"]["TableStatus"]
            if status == "ACTIVE":
                return True
            time.sleep(2)
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                time.sleep(2)
                continue
            raise
    
    return False


def wait_for_lambda_function(lambda_client, function_name: str, max_attempts: int = 30) -> bool:
    """
    Wait for Lambda function to be available.
    Validates that the function can be invoked.
    """
    for attempt in range(max_attempts):
        try:
            lambda_client.get_function(FunctionName=function_name)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                time.sleep(2)
                continue
            raise
    
    return False


def wait_for_job_completion(
    dynamodb_resource, table_name: str, job_id: str, max_wait_seconds: int = 300
) -> Optional[Dict[str, Any]]:
    """
    Poll DynamoDB for job completion.
    Returns the final job record when status is COMPLETED or FAILED.
    Raises TimeoutError if max_wait_seconds exceeded.
    """
    table = dynamodb_resource.Table(table_name)
    start_time = time.time()
    
    while time.time() - start_time < max_wait_seconds:
        try:
            response = table.get_item(Key={"job_id": job_id})
            job = response.get("Item")
            
            if not job:
                time.sleep(2)
                continue
            
            status = job.get("status")
            if status in ("COMPLETED", "FAILED"):
                return job
            
            time.sleep(2)
        except ClientError as e:
            raise
    
    raise TimeoutError(f"Job {job_id} did not complete within {max_wait_seconds} seconds")


def get_s3_bucket_encryption_status(s3_client, bucket_name: str) -> Dict[str, Any]:
    """
    Retrieve S3 bucket encryption (SSE-S3 or SSE-KMS) configuration.
    Returns encryption metadata or empty dict if no encryption.
    """
    try:
        response = s3_client.get_bucket_encryption(Bucket=bucket_name)
        return response.get("ServerSideEncryptionConfiguration", {})
    except ClientError as e:
        if e.response["Error"]["Code"] == "ServerSideEncryptionConfigurationNotFoundError":
            return {}
        raise


def get_s3_bucket_public_access_status(s3_client, bucket_name: str) -> Dict[str, bool]:
    """
    Check S3 bucket's Public Access Block settings.
    Returns a dict with four boolean flags.
    """
    try:
        response = s3_client.get_public_access_block(Bucket=bucket_name)
        config = response.get("PublicAccessBlockConfiguration", {})
        return {
            "BlockPublicAcls": config.get("BlockPublicAcls", False),
            "IgnorePublicAcls": config.get("IgnorePublicAcls", False),
            "BlockPublicPolicy": config.get("BlockPublicPolicy", False),
            "RestrictPublicBuckets": config.get("RestrictPublicBuckets", False),
        }
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
            return {
                "BlockPublicAcls": False,
                "IgnorePublicAcls": False,
                "BlockPublicPolicy": False,
                "RestrictPublicBuckets": False,
            }
        raise


def get_iam_role_inline_policies(iam_client, role_name: str) -> List[str]:
    """Retrieve all inline policy names attached to an IAM role."""
    policies = []
    paginator = iam_client.get_paginator("list_role_policies")
    
    for page in paginator.paginate(RoleName=role_name):
        policies.extend(page.get("PolicyNames", []))
    
    return policies


def get_iam_role_policy_document(iam_client, role_name: str, policy_name: str) -> Dict:
    """Retrieve the actual inline policy document for a role."""
    response = iam_client.get_role_policy(RoleName=role_name, PolicyName=policy_name)
    return response.get("PolicyDocument", {})


def validate_least_privilege_policy(policy_document: Dict, expected_actions: List[str]) -> bool:
    """
    Validate that a policy grants only expected actions (no wildcards).
    Returns True if policy is least-privilege.
    """
    statements = policy_document.get("Statement", [])
    
    for statement in statements:
        if statement.get("Effect") == "Allow":
            actions = statement.get("Action", [])
            if isinstance(actions, str):
                actions = [actions]
            
            for action in actions:
                if "*" in action:
                    return False
                if action not in expected_actions:
                    return False
    
    return True


def calculate_expected_ltv(appraised_value: float, loan_amount: float) -> float:
    """Calculate Loan-to-Value ratio as a percentage."""
    if appraised_value <= 0:
        return 0.0
    return (loan_amount / appraised_value) * 100


def calculate_expected_risk_score(ltv: float, fico: int) -> int:
    """
    Calculate expected risk score based on the real worker logic.
    This must stay aligned with lambda_code/worker_handler.py.
    """
    score = 0

    if ltv > 60:
        score += 20
    if ltv > 70:
        score += 20
    if ltv > 80:
        score += 25
    if ltv > 90:
        score += 15

    if fico < 750:
        score += 10
    if fico < 700:
        score += 15
    if fico < 600:
        score += 10
    if fico < 650:
        score += 20

    return score


def determine_expected_risk_flag(ltv: float, fico: int) -> str:
    """Determine expected risk flag based on scoring logic."""
    if ltv > 80 and fico < 650:
        return "High Risk"
    elif ltv > 80 or fico < 650:
        return "Elevated"
    else:
        return "Normal"


def api_request(
    base_url: str,
    method: str,
    path: str,
    body: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Make a JSON API request to the deployed API Gateway."""
    url = f"{base_url.rstrip('/')}{path}"
    req = request.Request(url=url, method=method.upper(), data=body, headers=headers or {})

    try:
        with request.urlopen(req, timeout=60) as response:
            raw = response.read()
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8") if exc.fp else ""
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"message": raw}
        raise AssertionError(f"API {method} {path} failed with {exc.code}: {payload}") from exc


def run_job_via_api(
    base_url: str,
    csv_bytes: bytes,
    file_name: str,
    scenario_id: str = "simple-baseline",
) -> Dict[str, Any]:
    """Run the real upload -> start workflow through API Gateway."""
    init_payload = api_request(
        base_url,
        "POST",
        "/uploads/init",
        body=json.dumps(
            {
                "file_name": file_name,
                "scenario_id": scenario_id,
                "content_type": "text/csv",
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    job_id = init_payload["job_id"]

    upload_payload = api_request(
        base_url,
        "PUT",
        f"/uploads/{job_id}/file",
        body=csv_bytes,
        headers={"Content-Type": "text/csv"},
    )
    start_payload = api_request(
        base_url,
        "POST",
        f"/jobs/{job_id}/start",
        body=b"{}",
        headers={"Content-Type": "application/json"},
    )
    return {
        "job_id": job_id,
        "init_payload": init_payload,
        "upload_payload": upload_payload,
        "start_payload": start_payload,
    }
