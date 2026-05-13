# Generated BDD Scenario Expectations

This file explains what each generated scenario is trying to prove and what the latest AWS run observed. For setup and commands, use `README.md`. For the latest run breakdown, use `EXECUTION_SUMMARY.md`.

Coverage note: pytest currently collects 32 executable checks from 30 behavior folders. The schema folder intentionally expands into three separate checks: `schema_extra_column`, `schema_missing_column`, and `schema_different_headers`. The old `aws_unavailable` scenario was removed because it only tested Python/network behavior against an unreachable endpoint, not the upload application.

## Scenario Matrix

| Scenario | What Should Happen | Latest AWS Result |
|---|---|---|
| `backend_log_integrity` | When a worker job fails, CloudWatch should contain structured job evidence, including the job id and failure event, without messy uncaught tracebacks. | Passed. |
| `concurrent_same_file_uploads` | Three users uploading the same CSV at the same time should get three independent job ids, and each job should complete independently. | Passed. |
| `corrupt_binary_file` | Binary/corrupt content named as CSV should fail processing clearly, and no result rows should be written. | Passed. |
| `database_failure_before_write` | If the file uploads but DynamoDB result writes are unavailable, the job should fail clearly and leave no partial result rows. | Skipped. Requires controlled AWS fault injection, such as temporarily breaking worker write permissions. |
| `header_capitalization` | Headers with different capitalization should not silently match the Glue schema; the mismatch should be reported clearly. | Passed. |
| `huge_wrong_format` | A huge wrong-format body should be rejected by the upload boundary with a controlled 4xx result, not a 5xx crash. | Passed. |
| `interrupted_upload` | If upload is interrupted and no S3 object exists, starting the job should return a conflict and should not queue worker processing. | Passed. |
| `invalid_dates` | An impossible date in an unexpected column should be rejected or at least not silently ignored. | XFAIL. The current worker ignores the extra date column and completes the job. |
| `long_special_filename` | A long filename with symbols should be safely converted into an S3 key and still process normally. | Passed. |
| `malicious_csv_formula_cells` | Cells starting with formula trigger characters such as `=`, `+`, `-`, or `@` should be rejected or sanitized before downloadable CSV output exists. | XFAIL. The current worker accepts and preserves formula-like text. |
| `malicious_html_cells` | Script-like text should be rejected or sanitized before the API/UI can return it. | XFAIL. The current worker accepts and preserves script-like text. |
| `max_size_boundary` | A file at the configured size boundary should behave according to the documented limit, and a file one byte over should be rejected with 400 or 413. | Passed using the default 10 MiB boundary. |
| `million_rows_upload` | A 1,000,000-row CSV should be rejected at the upload boundary with 400 or 413, not a 500-level server error. | Passed. |
| `mime_type_spoofing` | A file named `data.csv` with image bytes/content type should be rejected at the upload API layer with 400. | XFAIL. The upload API currently accepts the image content and lets the worker fail later. |
| `missing_s3_bucket_or_permission` | If the upload bucket is missing or inaccessible, the upload endpoint should fail with controlled 4xx, not 5xx. | XFAIL. The upload API currently returns 502. |
| `missing_values` | Blank required numeric values should fail parsing/validation, and no result rows should remain. | Passed. |
| `mixed_data_types` | Text in numeric columns such as appraised value or FICO should fail parsing/validation and avoid partial writes. | Passed. |
| `negative_numbers` | Negative appraised values, loan amounts, or invalid negative numeric values should be rejected and leave no result rows. | XFAIL. The current worker accepts negative values and completes the job. |
| `partial_failure_atomicity` | If rows 1 through 99,999 are valid but row 100,000 has a critical error, the job should fail atomically with no partial result rows. | Passed. |
| `ragged_extra_commas` | Rows with more comma-separated fields than the header should fail validation instead of dropping/ignoring extra values. | XFAIL. The current CSV parser path ignores the extra cells and completes the job. |
| `repeated_upload_click_same_job` | Uploading the same file twice before start may replace the object, but after start the upload should be rejected with conflict. | Passed. |
| `schema_extra_column` | Extra columns should be rejected explicitly rather than silently ignored. | XFAIL. The extra-column variant is accepted. |
| `schema_missing_column` | Missing required columns should fail explicitly and leave no result rows. | Passed. |
| `schema_different_headers` | Completely different headers should fail explicitly and leave no result rows. | Passed. |
| `text_numbers` | Parseable numeric values represented as CSV text should be cast successfully and complete processing. | Passed. |
| `trailing_spaces_in_cells` | Leading/trailing spaces in cells should be trimmed during casting and should not break valid rows. | Passed. |
| `unclosed_quotes` | Broken CSV quoting should fail clearly and should not write partial results. | Passed. |
| `unsupported_encoding` | Unsupported encodings, such as UTF-16 when the worker expects UTF-8, should fail clearly and leave no partial rows. | Passed. |
| `upload_rate_abuse` | A burst of upload-init requests from one source should trigger throttling, quota, or another cost-control response. | XFAIL. All 100 upload-init requests returned 200. |
| `worker_memory_pressure` | A file intended to stress worker memory should be rejected at upload boundary with 400 or 413, or otherwise fail visibly without partial rows. | Passed by observing controlled upload-boundary rejection. |
| `worker_timeout` | A file intended to exceed worker runtime should be rejected at upload boundary with 400 or 413, or otherwise surface timeout behavior without partial rows. | Passed by observing controlled upload-boundary rejection. |
| `zero_byte_file` | A zero-byte upload should be rejected by the upload endpoint before processing starts. | Passed. |

## Practical Interpretation

Passed scenarios show behavior the current stack handles acceptably.

XFAIL scenarios are useful findings, not broken tests. They describe expected production-hardening behavior that the deployed stack does not currently implement. They are marked with native `pytest.mark.xfail(strict=True)`, so if the application starts passing one of these expectations, pytest reports it as an XPASS and forces us to update the expectation deliberately.

The one skipped scenario, `database_failure_before_write`, needs deliberate fault injection against AWS permissions or DynamoDB availability. It should be run only with a controlled test stack or a scripted rollback plan.
