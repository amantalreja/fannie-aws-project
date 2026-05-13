from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
from pathlib import Path
from urllib import error, request

import pytest

try:
    import boto3
    from boto3.dynamodb.conditions import Key
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:  # pragma: no cover
    boto3 = None
    Key = None
    BotoCoreError = ClientError = Exception


ROOT = Path(__file__).parent
HEADER = "property_id,address_state,property_type,appraised_value,loan_amount,fico\n"
VALID_ROW = "BDD-0001,TX,single_family,250000,125000,760\n"
VALID_CSV = (HEADER + VALID_ROW).encode("utf-8")


def fixture_bytes(case_id: str, file_name: str) -> bytes:
    return (ROOT / case_id / file_name).read_bytes()


def csv_bytes(rows: list[list[object]], header: str = HEADER) -> bytes:
    output = io.StringIO()
    output.write(header)
    writer = csv.writer(output, lineterminator="\n")
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def generated_rows(row_count: int, *, bad_row_at: int | None = None) -> bytes:
    output = io.StringIO()
    output.write(HEADER)
    for index in range(1, row_count + 1):
        if bad_row_at == index:
            output.write(f"BDD-{index:06d},TX,single_family,not-a-number,100000,700\n")
        else:
            output.write(f"BDD-{index:06d},TX,single_family,100000,50000,760\n")
    return output.getvalue().encode("utf-8")


def repeated_bytes(size: int, chunk: bytes = b"not,a,valid,csv\n") -> bytes:
    chunks = []
    remaining = size
    while remaining > 0:
        piece = chunk[:remaining]
        chunks.append(piece)
        remaining -= len(piece)
    return b"".join(chunks)


def file_name_with_special_chars() -> str:
    prefix = "portfolio-special-"
    long_middle = "x" * 180
    return f"{prefix}{long_middle}-spaces-and-symbols-!@#$%^&()[]{{}}.csv"


@pytest.fixture(scope="session")
def aws_config():
    return {
        "region": os.getenv("AWS_REGION", "us-east-1"),
        "profile": os.getenv("AWS_PROFILE") or None,
        "stack_name": os.getenv("CDK_STACK_NAME", "FannieAwsProjectStack"),
    }


@pytest.fixture(scope="session")
def boto_session(aws_config):
    if boto3 is None:
        pytest.skip("boto3 is required for generated BDD AWS tests.")
    return boto3.Session(profile_name=aws_config["profile"], region_name=aws_config["region"])


@pytest.fixture(scope="session")
def stack_outputs(boto_session, aws_config):
    try:
        response = boto_session.client("cloudformation").describe_stacks(
            StackName=aws_config["stack_name"]
        )
    except (BotoCoreError, ClientError) as exc:
        pytest.skip(f"CloudFormation stack outputs are unavailable: {exc}")
    return {
        item["OutputKey"]: item["OutputValue"]
        for item in response["Stacks"][0].get("Outputs", [])
    }


@pytest.fixture(scope="session")
def api_base_url(stack_outputs):
    explicit = os.getenv("GENERATED_BDD_API_BASE_URL") or os.getenv("VITE_API_BASE_URL")
    api_url = explicit or stack_outputs.get("ApiUrl")
    if not api_url:
        pytest.skip("Set GENERATED_BDD_API_BASE_URL or deploy a stack with an ApiUrl output.")
    return api_url.rstrip("/")


@pytest.fixture(scope="session")
def dynamodb_resource(boto_session):
    return boto_session.resource("dynamodb")


@pytest.fixture(scope="session")
def logs_client(boto_session):
    return boto_session.client("logs")


@pytest.fixture(scope="session")
def lambda_log_groups(boto_session, aws_config):
    try:
        response = boto_session.client("cloudformation").describe_stack_resources(
            StackName=aws_config["stack_name"]
        )
    except (BotoCoreError, ClientError):
        return []
    return [
        f"/aws/lambda/{item['PhysicalResourceId']}"
        for item in response.get("StackResources", [])
        if item.get("ResourceType") == "AWS::Lambda::Function"
    ]


def api_request(
    base_url: str,
    method: str,
    path_or_url: str,
    body: bytes | None = None,
    headers: dict | None = None,
):
    url = path_or_url if path_or_url.startswith("http") else f"{base_url}{path_or_url}"
    req = request.Request(url=url, method=method, data=body, headers=headers or {})
    try:
        with request.urlopen(req, timeout=90) as response:
            raw = response.read()
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            return response.status, payload, raw.decode("utf-8", errors="replace")
    except error.HTTPError as exc:
        raw = exc.read()
        text = raw.decode("utf-8", errors="replace")
        try:
            payload = json.loads(text) if text else {}
        except json.JSONDecodeError:
            payload = {"message": text}
        return exc.code, payload, text
    except error.URLError as exc:
        raise AssertionError(f"API request failed before receiving an HTTP response: {exc}") from exc


def init_job(api_base_url: str, file_name: str, content_type: str = "text/csv") -> dict:
    status, payload, _ = api_request(
        api_base_url,
        "POST",
        "/uploads/init",
        body=json.dumps(
            {
                "file_name": file_name,
                "scenario_id": "simple-baseline",
                "content_type": content_type,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert status == 200, payload
    return payload


def upload_body(api_base_url: str, init_payload: dict, body: bytes, content_type: str):
    upload_url = init_payload.get("upload_url") or f"/uploads/{init_payload['job_id']}/file"
    return api_request(
        api_base_url,
        "PUT",
        upload_url,
        body=body,
        headers={"Content-Type": content_type},
    )


def start_job(api_base_url: str, job_id: str):
    return api_request(
        api_base_url,
        "POST",
        f"/jobs/{job_id}/start",
        body=b"{}",
        headers={"Content-Type": "application/json"},
    )


def get_job(api_base_url: str, job_id: str) -> dict:
    status, payload, _ = api_request(api_base_url, "GET", f"/jobs/{job_id}")
    assert status == 200, payload
    return payload["job"]


def wait_for_terminal(api_base_url: str, job_id: str, timeout_seconds: int | None = None) -> dict:
    timeout_seconds = timeout_seconds or int(os.getenv("GENERATED_BDD_JOB_TIMEOUT_SECONDS", "300"))
    deadline = time.time() + timeout_seconds
    last_job = None
    while time.time() < deadline:
        last_job = get_job(api_base_url, job_id)
        if last_job.get("status") in {"COMPLETED", "FAILED"}:
            return last_job
        time.sleep(3)
    raise AssertionError(f"Job {job_id} did not reach a terminal state. Last state: {last_job}")


def compact_job(job: dict) -> dict:
    keys = [
        "job_id",
        "status",
        "file_name",
        "failure_reason",
        "upload_size",
        "created_at",
        "updated_at",
        "completed_at",
        "failed_at",
        "summary_excerpt",
    ]
    return {key: job.get(key) for key in keys if key in job}


def result_count(dynamodb_resource, stack_outputs: dict, job_id: str) -> int:
    table_name = stack_outputs.get("ResultIndexTableName")
    if not table_name:
        pytest.skip("ResultIndexTableName stack output is required to verify phantom rows.")
    table = dynamodb_resource.Table(table_name)
    response = table.query(
        KeyConditionExpression=Key("job_id").eq(job_id),
        Select="COUNT",
    )
    return int(response.get("Count", 0))


def assert_no_phantom_rows(dynamodb_resource, stack_outputs: dict, job_id: str):
    assert result_count(dynamodb_resource, stack_outputs, job_id) == 0


def assert_no_5xx(status: int, payload: dict | str):
    assert status < 500, {"status": status, "payload": payload}


def run_upload(api_base_url: str, file_name: str, payload: bytes, content_type: str = "text/csv"):
    init_payload = init_job(api_base_url, file_name, content_type)
    status, response_payload, response_text = upload_body(
        api_base_url,
        init_payload,
        payload,
        content_type,
    )
    assert_no_5xx(status, response_payload or response_text)
    return init_payload, status, response_payload, response_text


def upload_start_and_wait(
    api_base_url: str,
    file_name: str,
    payload: bytes,
    content_type: str = "text/csv",
):
    init_payload, upload_status, upload_payload, upload_text = run_upload(
        api_base_url,
        file_name,
        payload,
        content_type,
    )
    assert upload_status == 200, upload_payload or upload_text
    start_status, start_payload, _ = start_job(api_base_url, init_payload["job_id"])
    assert_no_5xx(start_status, start_payload)
    assert start_status in (200, 202), start_payload
    return init_payload, wait_for_terminal(api_base_url, init_payload["job_id"])


def assert_completed(job: dict):
    assert job.get("status") == "COMPLETED", compact_job(job)


def assert_failed(job: dict, expected_fragments: tuple[str, ...] = ()):
    assert job.get("status") == "FAILED", compact_job(job)
    reason = job.get("failure_reason", "")
    if expected_fragments:
        assert any(fragment in reason for fragment in expected_fragments), reason


def recent_log_text(logs_client, log_groups: list[str], job_id: str) -> str:
    start_time = int((time.time() - 30 * 60) * 1000)
    messages = []
    for group in log_groups:
        try:
            response = logs_client.filter_log_events(
                logGroupName=group,
                startTime=start_time,
                filterPattern=f'"{job_id}"',
                limit=50,
            )
        except (BotoCoreError, ClientError):
            continue
        messages.extend(event.get("message", "") for event in response.get("events", []))
    return "\n".join(messages)


def run_concurrent_same_file_uploads(api_base_url: str, payload: bytes, file_name: str):
    results = []
    errors = []

    def worker():
        try:
            init_payload, terminal = upload_start_and_wait(api_base_url, file_name, payload)
            assert_completed(terminal)
            results.append(init_payload["job_id"])
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    assert len(results) == 3
    assert len(set(results)) == 3
