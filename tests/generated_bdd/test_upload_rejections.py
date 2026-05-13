from __future__ import annotations

import pytest

from file_upload_support import fixture_bytes, generated_rows, init_job, repeated_bytes, run_upload, start_job


@pytest.mark.aws_live
@pytest.mark.parametrize(
    ("case_id", "file_name", "payload", "content_type", "expected_statuses"),
    [
        pytest.param("zero_byte_file", "zero_byte.csv", b"", "text/csv", (400,), id="zero byte"),
        pytest.param(
            "mime_type_spoofing",
            "data.csv",
            fixture_bytes("mime_type_spoofing", "input.png"),
            "image/png",
            (400,),
            marks=pytest.mark.xfail(
                reason="The upload API currently accepts spoofed image content and lets the worker fail later.",
                strict=True,
            ),
            id="mime spoof rejected at upload",
        ),
        pytest.param(
            "huge_wrong_format",
            "huge_wrong_format.csv",
            repeated_bytes(11 * 1024 * 1024),
            "text/csv",
            (400, 413),
            id="huge wrong format rejected",
        ),
        pytest.param(
            "million_rows_upload",
            "million_rows.csv",
            generated_rows(1_000_000),
            "text/csv",
            (400, 413),
            id="million rows boundary rejected",
        ),
        pytest.param(
            "worker_memory_pressure",
            "worker_memory_pressure.csv",
            generated_rows(500_000),
            "text/csv",
            (400, 413),
            id="memory pressure boundary rejected",
        ),
        pytest.param(
            "worker_timeout",
            "worker_timeout.csv",
            generated_rows(750_000),
            "text/csv",
            (400, 413),
            id="timeout pressure boundary rejected",
        ),
    ],
)
def test_upload_rejections_are_handled_without_5xx(
    api_base_url,
    case_id,
    file_name,
    payload,
    content_type,
    expected_statuses,
):
    """Upload-layer rejections should be intentional 4xx outcomes, never server crashes."""
    assert case_id
    _, status, response_payload, response_text = run_upload(api_base_url, file_name, payload, content_type)
    assert status in expected_statuses, response_payload or response_text


@pytest.mark.aws_live
def test_max_size_boundary(api_base_url):
    """A file at the boundary is handled deliberately, and one byte over is rejected."""
    limit = 10 * 1024 * 1024
    _, at_status, at_payload, at_text = run_upload(
        api_base_url,
        "at_limit.csv",
        repeated_bytes(limit),
        "text/csv",
    )
    assert at_status in (200, 400, 413), at_payload or at_text

    _, over_status, over_payload, over_text = run_upload(
        api_base_url,
        "over_limit.csv",
        repeated_bytes(limit + 1),
        "text/csv",
    )
    assert over_status in (400, 413), over_payload or over_text


@pytest.mark.aws_live
def test_interrupted_upload_cannot_start(api_base_url):
    """A job initialized without a completed upload should not queue worker processing."""
    init_payload = init_job(api_base_url, "interrupted_upload.csv")
    status, payload, text = start_job(api_base_url, init_payload["job_id"])
    assert status == 409, payload or text
