from __future__ import annotations

import pytest

from file_upload_support import (
    HEADER,
    VALID_ROW,
    assert_failed,
    assert_no_phantom_rows,
    fixture_bytes,
    generated_rows,
    upload_start_and_wait,
)


@pytest.mark.aws_live
@pytest.mark.parametrize(
    ("case_id", "file_name", "payload", "content_type", "failure_fragments"),
    [
        pytest.param(
            "corrupt_binary_file",
            "corrupt.csv",
            fixture_bytes("corrupt_binary_file", "input.bin"),
            "text/csv",
            ("decode", "utf-8", "missing required columns", "could not"),
            id="corrupt binary content",
        ),
        pytest.param(
            "mixed_data_types",
            "mixed_data_types.csv",
            fixture_bytes("mixed_data_types", "input.csv"),
            "text/csv",
            ("could not convert", "invalid literal"),
            id="text in numeric fields",
        ),
        pytest.param(
            "missing_values",
            "missing_values.csv",
            fixture_bytes("missing_values", "input.csv"),
            "text/csv",
            ("could not convert", "invalid literal"),
            id="blank required values",
        ),
        pytest.param(
            "unclosed_quotes",
            "unclosed_quotes.csv",
            fixture_bytes("unclosed_quotes", "input.csv"),
            "text/csv",
            ("could not convert", "invalid literal", "missing"),
            id="unclosed quote",
        ),
        pytest.param(
            "unsupported_encoding",
            "utf16.csv",
            (HEADER + VALID_ROW).encode("utf-16"),
            "text/csv; charset=utf-16",
            ("decode", "utf-8", "missing required columns"),
            id="unsupported utf16 encoding",
        ),
        pytest.param(
            "header_capitalization",
            "header_capitalization.csv",
            fixture_bytes("header_capitalization", "input.csv"),
            "text/csv",
            ("missing required columns", "property_id"),
            id="case-sensitive headers",
        ),
        pytest.param(
            "partial_failure_atomicity",
            "partial_failure_atomicity.csv",
            generated_rows(100_000, bad_row_at=100_000),
            "text/csv",
            ("could not convert", "invalid literal"),
            id="late bad row remains atomic",
        ),
    ],
)
def test_worker_failures_do_not_write_rows(
    api_base_url,
    dynamodb_resource,
    stack_outputs,
    case_id,
    file_name,
    payload,
    content_type,
    failure_fragments,
):
    """Invalid files should fail processing and leave no result rows."""
    assert case_id
    init_payload, terminal_job = upload_start_and_wait(api_base_url, file_name, payload, content_type)
    assert_failed(terminal_job, failure_fragments)
    assert_no_phantom_rows(dynamodb_resource, stack_outputs, init_payload["job_id"])


@pytest.mark.aws_live
@pytest.mark.parametrize(
    ("case_id", "file_name", "payload", "failure_fragments"),
    [
        pytest.param(
            "negative_numbers",
            "negative_numbers.csv",
            fixture_bytes("negative_numbers", "input.csv"),
            ("negative", "invalid", "must be"),
            marks=pytest.mark.xfail(
                reason="The worker currently accepts negative numeric values.",
                strict=True,
            ),
            id="negative values rejected",
        ),
        pytest.param(
            "ragged_extra_commas",
            "ragged_extra_commas.csv",
            fixture_bytes("ragged_extra_commas", "input.csv"),
            ("extra", "field", "column"),
            marks=pytest.mark.xfail(
                reason="The worker currently ignores extra comma-delimited cells.",
                strict=True,
            ),
            id="ragged rows rejected",
        ),
        pytest.param(
            "invalid_dates",
            "invalid_dates.csv",
            fixture_bytes("invalid_dates", "input.csv"),
            ("valuation_date", "unexpected", "invalid"),
            marks=pytest.mark.xfail(
                reason="The worker currently ignores unexpected extra columns.",
                strict=True,
            ),
            id="invalid dates rejected",
        ),
        pytest.param(
            "malicious_csv_formula_cells",
            "formula_injection.csv",
            fixture_bytes("malicious_csv_formula_cells", "input.csv"),
            ("formula", "unsafe", "invalid"),
            marks=pytest.mark.xfail(
                reason="The worker currently preserves spreadsheet formula-like text.",
                strict=True,
            ),
            id="formula cells rejected",
        ),
        pytest.param(
            "malicious_html_cells",
            "malicious_html.csv",
            fixture_bytes("malicious_html_cells", "input.csv"),
            ("unsafe", "script", "invalid"),
            marks=pytest.mark.xfail(
                reason="The worker currently preserves script-like text.",
                strict=True,
            ),
            id="script cells rejected",
        ),
    ],
)
def test_expected_validation_gaps_are_marked_xfail(
    api_base_url,
    dynamodb_resource,
    stack_outputs,
    case_id,
    file_name,
    payload,
    failure_fragments,
):
    """Known validation gaps use native pytest xfail markers."""
    assert case_id
    init_payload, terminal_job = upload_start_and_wait(api_base_url, file_name, payload)
    assert_failed(terminal_job, failure_fragments)
    assert_no_phantom_rows(dynamodb_resource, stack_outputs, init_payload["job_id"])
