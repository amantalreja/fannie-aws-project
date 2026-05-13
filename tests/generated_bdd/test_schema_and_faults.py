from __future__ import annotations

import time

import pytest

from file_upload_support import (
    api_request,
    assert_failed,
    assert_no_5xx,
    assert_no_phantom_rows,
    fixture_bytes,
    init_job,
    recent_log_text,
    run_upload,
    start_job,
    upload_body,
    upload_start_and_wait,
)


@pytest.mark.aws_live
@pytest.mark.parametrize(
    ("case_id", "file_name", "payload", "failure_fragments"),
    [
        pytest.param(
            "schema_extra_column",
            "schema_extra_column.csv",
            fixture_bytes("schema_extra_missing_different_headers", "input_extra_column.csv"),
            ("unexpected", "extra", "column"),
            marks=pytest.mark.xfail(
                reason="The worker currently ignores extra columns.",
                strict=True,
            ),
            id="extra column rejected",
        ),
        pytest.param(
            "schema_missing_column",
            "schema_missing_column.csv",
            fixture_bytes("schema_extra_missing_different_headers", "input_missing_column.csv"),
            ("missing required columns", "fico"),
            id="missing column rejected",
        ),
        pytest.param(
            "schema_different_headers",
            "schema_different_headers.csv",
            fixture_bytes("schema_extra_missing_different_headers", "input_different_headers.csv"),
            ("missing required columns", "property_id"),
            id="different headers rejected",
        ),
    ],
)
def test_schema_mismatches_fail_without_rows(
    api_base_url,
    dynamodb_resource,
    stack_outputs,
    case_id,
    file_name,
    payload,
    failure_fragments,
):
    """Schema mismatches should fail explicitly and avoid partial rows."""
    assert case_id
    init_payload, terminal_job = upload_start_and_wait(api_base_url, file_name, payload)
    assert_failed(terminal_job, failure_fragments)
    assert_no_phantom_rows(dynamodb_resource, stack_outputs, init_payload["job_id"])


@pytest.mark.aws_live
@pytest.mark.xfail(
    reason="The upload API currently returns a 502 for missing S3 buckets instead of a controlled 4xx.",
    strict=True,
)
def test_missing_s3_bucket_upload_fails_without_success(api_base_url, dynamodb_resource, stack_outputs):
    """If the input bucket is missing, upload should fail with a 4xx response, not a 5xx crash."""
    table_name = stack_outputs.get("RiskJobTableName")
    if not table_name:
        pytest.skip("RiskJobTableName stack output is required for missing bucket fault injection.")

    init_payload = init_job(api_base_url, "missing_bucket.csv")
    table = dynamodb_resource.Table(table_name)
    table.update_item(
        Key={"job_id": init_payload["job_id"]},
        UpdateExpression="SET input_bucket = :bucket",
        ExpressionAttributeValues={":bucket": f"missing-bucket-{int(time.time())}"},
    )
    status, payload, text = upload_body(
        api_base_url,
        init_payload,
        fixture_bytes("long_special_filename", "input.csv"),
        "text/csv",
    )
    assert_no_5xx(status, payload or text)
    assert status in (400, 403, 404), payload or text


@pytest.mark.aws_live
@pytest.mark.xfail(
    reason="The API currently accepts all 100 upload-init requests without throttling.",
    strict=True,
)
def test_upload_rate_abuse_is_throttled(api_base_url):
    """A burst of upload-init requests should trigger throttling or another cost-control response."""
    statuses = []
    for index in range(100):
        status, payload, _ = api_request(
            api_base_url,
            "POST",
            "/uploads/init",
            body=(
                '{"file_name": "rate-abuse-%03d.csv", '
                '"scenario_id": "simple-baseline", "content_type": "text/csv"}' % index
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        assert_no_5xx(status, payload)
        statuses.append(status)
    assert any(status in (403, 429) for status in statuses), statuses


@pytest.mark.aws_live
def test_backend_logs_have_structured_failure_evidence(
    api_base_url,
    dynamodb_resource,
    stack_outputs,
    logs_client,
    lambda_log_groups,
):
    """A failed worker job should emit structured CloudWatch evidence by job id."""
    init_payload, terminal_job = upload_start_and_wait(
        api_base_url,
        "backend_log_integrity.csv",
        fixture_bytes("backend_log_integrity", "input.csv"),
    )
    assert_failed(terminal_job, ("could not convert",))
    assert_no_phantom_rows(dynamodb_resource, stack_outputs, init_payload["job_id"])

    time.sleep(8)
    text = recent_log_text(logs_client, lambda_log_groups, init_payload["job_id"])
    assert init_payload["job_id"] in text, f"No CloudWatch log events found for {init_payload['job_id']}."
    assert "job_failed" in text or "job_completed" in text, text
    assert "Traceback" not in text, text


@pytest.mark.aws_live
def test_database_failure_before_write_requires_controlled_fault_injection():
    """This scenario needs a separate stack or scripted IAM/DynamoDB rollback plan."""
    pytest.skip(
        "Requires controlled AWS fault injection, such as temporarily breaking worker DynamoDB write permissions."
    )
