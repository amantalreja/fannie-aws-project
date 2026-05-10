# AWS Ground Truth Test Suite

Production-grade automated testing for live AWS infrastructure. This test suite serves as the **Answer Key** for evaluating AI testing tools against real AWS environments.

## Overview

The Ground Truth test suite is organized into four pillars that comprehensively validate AWS infrastructure:

### Pillar 1: Resource Existence (`test_infrastructure.py`)
Verify that all target AWS resources are deployed, active, and reachable.
- S3 buckets exist and are accessible
- DynamoDB tables are ACTIVE with correct schema
- Lambda functions are deployed
- SQS queues exist and are configured
- API Gateway REST API is deployed with endpoints

**Key Tests:**
- `TestS3Resources.test_uploads_bucket_exists` - Verify S3 bucket access
- `TestDynamoDBResources.test_jobs_table_has_correct_schema` - Verify table structure
- `TestLambdaResources.test_api_handler_function_exists` - Verify Lambda functions

### Pillar 2: Security & Configuration (`test_security.py`)
Assert that strict enterprise defaults are applied.
- S3 encryption (SSE-S3 or SSE-KMS)
- Public access blocked on all buckets
- DynamoDB encryption at rest
- Point-in-time recovery enabled
- Least-privilege IAM roles
- No wildcard permissions
- API Gateway logging and tracing enabled

**Key Tests:**
- `TestS3SecurityConfiguration.test_uploads_bucket_encryption_enabled` - Verify encryption
- `TestDynamoDBSecurityConfiguration.test_jobs_table_encryption_at_rest` - DynamoDB encryption
- `TestLambdaSecurityConfiguration.test_lambda_execution_role_has_least_privilege` - IAM validation

### Pillar 3: End-Result State Verification (`test_happy_path.py`)
Execute complete job workflow and validate terminal states with result verification.
- Upload CSV to S3
- Create job in DynamoDB
- Process via Lambda
- Wait for completion (robust retry loops)
- Validate scoring results match expected values
- Verify summary statistics

**Key Tests:**
- `TestCompleteJobWorkflow.test_complete_job_workflow_with_result_validation` - Full workflow + result validation
- `TestCompleteJobWorkflow.test_job_workflow_handles_processing_errors_gracefully` - Error handling
- Validates LTV, risk_score, and risk_flag for each property against ground truth

### Pillar 4: Audit Trail & Evidence (`test_audit_trail.py`)
Verify that infrastructure maintains proper state-transition evidence.
- All jobs have created_at, updated_at, completed_at timestamps
- Valid state transitions (UPLOADED → QUEUED → PROCESSING → COMPLETED/FAILED)
- Failed jobs have failure_reason documented
- DynamoDB Streams capture changes
- S3 uploads have metadata

**Key Tests:**
- `TestAuditTrailAndEvidence.test_job_records_have_all_required_timestamps` - Timestamp validation
- `TestAuditTrailAndEvidence.test_job_status_transitions_are_valid` - State machine validation
- `TestAuditTrailAndEvidence.test_job_failure_records_evidence` - Failure documentation

## Result Validation

The test suite validates that CSV processing results are **correct** according to the scoring logic:

### Scoring Logic Ground Truth

```python
LTV = (loan_amount / appraised_value) * 100

Risk Flag:
  - "High Risk" if LTV > 80 AND FICO < 650
  - "Elevated" if LTV >= 80 OR FICO < 650 (but not both above thresholds)
  - "Normal" otherwise

Risk Score:
  - Base: 20-80 points depending on LTV band (70+, 80+, 90+)
  - Adjustment: 0-40 points depending on FICO (600, 650, 700 thresholds)
  - Capped at 100
```

Test sample properties:
- TEST-0001: LTV=80.0%, FICO=750 → "Elevated", score ~50
- TEST-0002: LTV=85.0%, FICO=620 → "High Risk", score ~90
- TEST-0003: LTV=90.0%, FICO=680 → "Elevated", score ~65

## Prerequisites

1. **AWS Credentials**: Configure AWS CLI with appropriate credentials
   ```bash
   aws configure
   # or set environment variables:
   export AWS_REGION=us-east-1
   export AWS_PROFILE=<profile-name>
   ```

2. **Deployed Stack**: CDK stack must be deployed to AWS
   ```bash
   cdk deploy
   ```

3. **Python Packages**: Install test dependencies
   ```bash
   pip install -r tests/aws_ground_truth/requirements-test.txt
   ```

## Running the Tests

### Run all tests
```bash
pytest tests/aws_ground_truth/ -v
```

### Run specific pillar
```bash
# Infrastructure tests only
pytest tests/aws_ground_truth/test_infrastructure.py -v

# Security tests only
pytest tests/aws_ground_truth/test_security.py -v

# Happy path tests only
pytest tests/aws_ground_truth/test_happy_path.py -v

# Audit trail tests only
pytest tests/aws_ground_truth/test_audit_trail.py -v
```

### Run specific test class
```bash
pytest tests/aws_ground_truth/test_infrastructure.py::TestS3Resources -v
```

### Run with markers
```bash
# Skip slow tests
pytest tests/aws_ground_truth/ -m "not slow" -v

# Run only infrastructure tests
pytest tests/aws_ground_truth/ -m "infrastructure" -v
```

### Run with custom stack name
```bash
CDK_STACK_NAME="MyCustomStack" pytest tests/aws_ground_truth/ -v
```

### Generate coverage report
```bash
pytest tests/aws_ground_truth/ --cov=tests --cov-report=html
```

## Configuration

Environment variables control test behavior:

```bash
# AWS Configuration
AWS_REGION=us-east-1
AWS_PROFILE=default

# Stack Configuration
CDK_STACK_NAME=FannieAwsProjectStack

# Test Configuration
PYTEST_TIMEOUT=600  # Max seconds per test
```

## Test Fixtures

The `conftest.py` provides reusable fixtures:

```python
# AWS Clients
s3_client                # Boto3 S3 client
dynamodb_client          # Boto3 DynamoDB client
dynamodb_resource        # Boto3 DynamoDB resource
lambda_client            # Boto3 Lambda client
sqs_client              # Boto3 SQS client
apigateway_client       # Boto3 API Gateway client
iam_client              # Boto3 IAM client
kms_client              # Boto3 KMS client
cloudformation_client   # Boto3 CloudFormation client

# Stack Resources
aws_stack_resources     # Dict mapping logical IDs to physical IDs

# Test Data
sample_csv_data         # Pre-generated sample CSV
sample_csv_expected_results  # Expected scoring results

# Utility Functions
wait_for_table()        # Poll DynamoDB for table status
wait_for_lambda_function()  # Poll for Lambda availability
wait_for_job_completion()   # Poll for job completion (max 5 min)
calculate_expected_ltv()    # Ground truth LTV calculation
calculate_expected_risk_score()  # Ground truth risk score
determine_expected_risk_flag()   # Ground truth risk flag
```

## Result Validation Examples

The test suite validates actual vs. expected results:

```python
# Validates each property has correct LTV
assert abs(ltv - expected_ltv) < 0.1

# Validates risk flag matches scoring logic
assert risk_flag == expected_flag  # "Normal", "Elevated", "High Risk"

# Validates risk score is in expected range
assert score_min <= risk_score <= score_max

# Validates summary statistics
assert summary.get("total_records") == expected_count
assert "average_risk_score" in summary
assert "counts_by_risk_flag" in summary
```

## Common Issues

### Connection Errors
```
ClientError: An error occurred (InvalidUserID) accessing the key.

Solution: Verify AWS credentials are set and have access to the stack.
```

### Stack Not Found
```
ClientError: An error occurred (ValidationError) accessing the stack.

Solution: Verify stack is deployed and CDK_STACK_NAME is correct.
```

### Timeout Errors
```
TimeoutError: Job did not complete within 300 seconds

Solution: Increase timeout (PYTEST_TIMEOUT) or check Lambda logs for errors.
```

### Missing Resources
```
ResourceNotFoundException: Specified resource not found

Solution: Verify CDK deployment is complete and all resources were created.
```

## Interpretation Guide

### Test Results

**PASSED**: Infrastructure meets ground truth standard
- Resource exists and is properly configured
- Security controls are in place
- Workflow executes and produces correct results
- Audit trail is complete

**FAILED**: Infrastructure does not meet standard
- Review error message for specific failure
- Check AWS console for resource state
- Verify IAM permissions and security policies
- Re-run to determine if failure is persistent

**SKIPPED**: Cannot test in current environment
- Resource may not exist in stack
- Check stack definition and deployment
- May indicate stack configuration issue

### Result Validation

**Risk Score Validation**:
- Expected range is based on simplified logic
- Actual scores should fall within ±10% of expected
- Exact scores depend on implementation specifics

**LTV Calculation**:
- Must be within ±0.1% of ground truth
- Formula: `(loan_amount / appraised_value) * 100`

**Risk Flag Classification**:
- Must match ground truth exactly
- High Risk: LTV > 80 AND FICO < 650
- Elevated: LTV >= 80 OR FICO < 650 (but not both)
- Normal: Otherwise

## CI/CD Integration

Add to your CI/CD pipeline:

```yaml
# .github/workflows/ground-truth-tests.yml
name: Ground Truth Tests
on: [push, pull_request]

jobs:
  ground-truth:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: aws-actions/configure-aws-credentials@v1
        with:
          role-to-assume: arn:aws:iam::ACCOUNT:role/GithubActionsRole
      - run: pip install boto3 pytest pytest-timeout
      - run: pytest tests/aws_ground_truth/ -v --junit-xml=test-results.xml
      - uses: dorny/test-reporter@v1
        with:
          name: Ground Truth Results
          path: test-results.xml
```

## Best Practices

1. **Run before deploying**: Validate all infrastructure standards are met
2. **Use in regression testing**: Catch breaking changes early
3. **Document failures**: Save test logs when failures occur
4. **Update ground truth**: When scoring logic changes, update expected values
5. **Isolate test data**: Use unique job IDs to avoid test collisions
6. **Clean up resources**: Remove test data after runs to avoid clutter

## Extending the Test Suite

To add new tests:

1. Identify which pillar the test belongs to
2. Add test class to appropriate file (test_infrastructure.py, etc.)
3. Use provided fixtures and utility functions
4. Follow naming convention: `test_<descriptive_name>`
5. Include docstring explaining what is tested
6. Add assertions with clear failure messages

Example:

```python
def test_my_new_validation(self, s3_client, aws_stack_resources):
    """Verify that my specific requirement is met."""
    bucket = self._get_bucket(aws_stack_resources, "MyBucket")
    
    response = s3_client.head_bucket(Bucket=bucket)
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 200, \
        f"Bucket {bucket} is not accessible"
```

## Support

For issues or questions:
1. Check test logs: `cat test_results.log`
2. Review AWS CloudWatch logs for Lambda/API errors
3. Verify stack deployment: `cdk list`
4. Validate credentials: `aws sts get-caller-identity`
