# Generated BDD AWS Tests

These tests exercise the deployed file-upload workflow through API Gateway, S3, SQS, Lambda, DynamoDB, Glue, and CloudWatch. They are intended to be runnable by someone who clones the repo and has access to the AWS test stack.

## What Is In This Folder

- `test_upload_rejections.py`: upload-boundary checks, including zero-byte files, oversized files, spoofed MIME types, and interrupted uploads.
- `test_worker_failures.py`: bad CSV content that should fail processing and leave no DynamoDB result rows.
- `test_standard_workflows.py`: valid or tolerated uploads that should complete.
- `test_schema_and_faults.py`: schema validation, throttling/cost-control expectations, CloudWatch evidence, and controlled fault-injection placeholders.
- `<scenario_name>/behavior.feature`: English behavior description for each scenario.
- `<scenario_name>/input.*`: small fixtures used by tests.
- `file_upload_support.py`: shared API/AWS helpers only.
- `SCENARIO_EXPECTATIONS.md`: expected behavior and latest observed result by scenario.
- `EXECUTION_SUMMARY.md`: latest full AWS run summary.

Large payloads, such as million-row files, are generated at runtime so the repo does not store giant CSV fixtures.

## Prerequisites

From the repo root, create a Python environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Make sure AWS credentials are available:

```bash
aws sts get-caller-identity
```

Deploy the stack if it is not already deployed:

```bash
cdk deploy
```

The tests can discover the API URL from the CloudFormation stack output named `ApiUrl`. You can also provide it explicitly.

## Environment

Defaults usually work after deployment, but these variables are available:

```bash
export AWS_REGION=us-east-1
export AWS_PROFILE=your-profile-name
export CDK_STACK_NAME=FannieAwsProjectStack
export GENERATED_BDD_API_BASE_URL=https://your-api-id.execute-api.us-east-1.amazonaws.com/prod
export GENERATED_BDD_JOB_TIMEOUT_SECONDS=300
```

`AWS_PROFILE` and `GENERATED_BDD_API_BASE_URL` are optional. Set `GENERATED_BDD_API_BASE_URL` when you want to run against a specific API instead of the deployed stack output.

## Run The Tests

Collect tests without calling AWS:

```bash
pytest tests/generated_bdd --collect-only -q
```

Run the full generated BDD suite:

```bash
pytest tests/generated_bdd -v
```

Run one test file:

```bash
pytest tests/generated_bdd/test_upload_rejections.py -v
```

Run one test function:

```bash
pytest tests/generated_bdd/test_schema_and_faults.py::test_upload_rate_abuse_is_throttled -v
```

Run one parameterized case by keyword:

```bash
pytest tests/generated_bdd/test_upload_rejections.py::test_upload_rejections_are_handled_without_5xx -v -k "million rows"
```

Show xfail reasons:

```bash
pytest tests/generated_bdd -v -rx
```

## Expected Results

The latest recorded full run was:

```text
22 passed, 1 skipped, 9 xfailed, 0 deselected
```

`xfail` cases are known product gaps, not broken tests. They use `pytest.mark.xfail(strict=True)`, so pytest will flag them if the application behavior improves and the expectation needs to be updated.

The skipped `database_failure_before_write` case requires deliberate AWS fault injection, such as temporarily breaking worker write permissions. Do not run that as a normal shared-stack test without a rollback plan.

## Ground Truth Isolation

Generated BDD tests must not import or copy from `tests/aws_ground_truth/`. The ground-truth suite is the trusted oracle layer and should be run separately during final evaluation.
