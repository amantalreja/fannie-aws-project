from __future__ import annotations

import pytest

from file_upload_support import (
    assert_completed,
    file_name_with_special_chars,
    fixture_bytes,
    run_concurrent_same_file_uploads,
    upload_body,
    upload_start_and_wait,
)


@pytest.mark.aws_live
@pytest.mark.parametrize(
    ("case_id", "file_name", "payload"),
    [
        pytest.param(
            "text_numbers",
            "text_numbers.csv",
            fixture_bytes("text_numbers", "input.csv"),
            id="parseable text numbers complete",
        ),
        pytest.param(
            "trailing_spaces_in_cells",
            "trailing_spaces.csv",
            fixture_bytes("trailing_spaces_in_cells", "input.csv"),
            id="trailing spaces are trimmed",
        ),
        pytest.param(
            "long_special_filename",
            file_name_with_special_chars(),
            fixture_bytes("long_special_filename", "input.csv"),
            id="long special filename completes",
        ),
    ],
)
def test_standard_workflow_completes(api_base_url, case_id, file_name, payload):
    """Valid or intentionally tolerated CSV inputs should complete successfully."""
    assert case_id
    _, terminal_job = upload_start_and_wait(api_base_url, file_name, payload)
    assert_completed(terminal_job)


@pytest.mark.aws_live
def test_concurrent_uploads_create_independent_jobs(api_base_url):
    """Concurrent identical uploads should each get a unique completed job."""
    payload = fixture_bytes("concurrent_same_file_uploads", "input.csv")
    run_concurrent_same_file_uploads(api_base_url, payload, "same_file.csv")


@pytest.mark.aws_live
def test_repeated_upload_clicks_are_blocked_after_start(api_base_url):
    """The same job may be re-uploaded before start, but not after it has started."""
    payload = fixture_bytes("concurrent_same_file_uploads", "input.csv")
    init_payload, terminal_job = upload_start_and_wait(api_base_url, "repeated_upload.csv", payload)
    assert_completed(terminal_job)

    status, response_payload, response_text = upload_body(
        api_base_url,
        init_payload,
        payload,
        "text/csv",
    )
    assert status == 409, response_payload or response_text
