# Ground Truth Test Suite - Quick Start

## Installation

```bash
# Install test dependencies
pip install -r tests/aws_ground_truth/requirements-test.txt

# Verify AWS credentials are configured
aws sts get-caller-identity
```

## Typical Test Run

### 1. Run Infrastructure Tests (Pillar 1)
```bash
pytest tests/aws_ground_truth/test_infrastructure.py -v

# Expected output:
# test_infrastructure.py::TestS3Resources::test_uploads_bucket_exists PASSED
# test_infrastructure.py::TestS3Resources::test_uploads_bucket_has_versioning PASSED
# test_infrastructure.py::TestDynamoDBResources::test_jobs_table_exists PASSED
# test_infrastructure.py::TestDynamoDBResources::test_jobs_table_has_correct_schema PASSED
# ...
# 15 passed in 12.34s
```

### 2. Run Security Tests (Pillar 2)
```bash
pytest tests/aws_ground_truth/test_security.py -v

# Expected output:
# test_security.py::TestS3SecurityConfiguration::test_uploads_bucket_encryption_enabled PASSED
# test_security.py::TestS3SecurityConfiguration::test_uploads_bucket_blocks_public_access PASSED
# test_security.py::TestDynamoDBSecurityConfiguration::test_jobs_table_encryption_at_rest PASSED
# test_security.py::TestLambdaSecurityConfiguration::test_lambda_execution_role_has_least_privilege PASSED
# ...
# 18 passed in 8.56s
```

### 3. Run Happy Path Tests (Pillar 3)
```bash
pytest tests/aws_ground_truth/test_happy_path.py -v

# Expected output:
# test_happy_path.py::TestCompleteJobWorkflow::test_complete_job_workflow_with_result_validation PASSED
# test_happy_path.py::TestCompleteJobWorkflow::test_job_workflow_validates_audit_timestamps PASSED
# test_happy_path.py::TestCompleteJobWorkflow::test_results_output_files_exist_on_completion PASSED
# ...
# 4 passed in 187.23s  (Note: These are slower due to processing)
```

### 4. Run Audit Trail Tests (Pillar 4)
```bash
pytest tests/aws_ground_truth/test_audit_trail.py -v

# Expected output:
# test_audit_trail.py::TestAuditTrailAndEvidence::test_job_records_have_all_required_timestamps PASSED
# test_audit_trail.py::TestAuditTrailAndEvidence::test_job_status_transitions_are_valid PASSED
# test_audit_trail.py::TestAuditTrailAndEvidence::test_dynamodb_stream_captures_job_changes PASSED
# ...
# 6 passed in 142.45s
```

### 5. Run All Tests with Coverage
```bash
pytest tests/aws_ground_truth/ -v --cov=tests --cov-report=html

# Expected output:
# ============================= test session starts ==============================
# collected 43 items
# 
# test_infrastructure.py::TestS3Resources::test_uploads_bucket_exists PASSED
# test_infrastructure.py::TestS3Resources::test_uploads_bucket_has_versioning PASSED
# ... (all tests listed) ...
# 
# ============================= 43 passed in 341.23s ==============================
# Coverage HTML written to htmlcov/index.html
```

## Test Execution Timeline

Typical execution takes **5-7 minutes** for full suite:

```
Phase 1: Infrastructure Tests (Pillar 1)
├─ S3 bucket tests: 30 sec
├─ DynamoDB table tests: 45 sec
├─ Lambda function tests: 20 sec
├─ SQS queue tests: 15 sec
└─ API Gateway tests: 20 sec
Total: ~2 min

Phase 2: Security Tests (Pillar 2)
├─ S3 security tests: 25 sec
├─ DynamoDB security tests: 30 sec
├─ Lambda IAM tests: 40 sec
└─ API Gateway security tests: 20 sec
Total: ~2 min

Phase 3: Happy Path Tests (Pillar 3)
├─ Full workflow test: 3 min (waiting for Lambda processing)
├─ Audit timestamps test: 2.5 min
├─ Error handling test: 2.5 min
└─ Output files test: 2.5 min
Total: ~10-11 min (longest phase - includes async processing)

Phase 4: Audit Trail Tests (Pillar 4)
├─ Timestamp validation: 2.5 min
├─ State transitions test: 2.5 min
├─ Stream validation: 10 sec
├─ Failure evidence test: 2.5 min
└─ Metadata tests: 1 min
Total: ~9 min

Overall: ~23-25 minutes for full suite
```

## Common Test Results

### All Passing ✓
```
============================= 43 passed in 341.23s ==============================
```
**Interpretation**: Infrastructure is production-ready and meets all Ground Truth standards.

### One Failed Test ✗
```
FAILED test_infrastructure.py::TestS3Resources::test_uploads_bucket_encryption_enabled

AssertionError: Uploads bucket <bucket-name> must have encryption enabled
```
**Action**: 
1. Check S3 bucket configuration in AWS console
2. Verify bucket has encryption policy applied
3. Re-run test to confirm fix

### Timeout on Happy Path ✗
```
test_happy_path.py::TestCompleteJobWorkflow::test_complete_job_workflow_with_result_validation TIMEOUT
```
**Causes**:
- Lambda function is slow or failed
- Check Lambda CloudWatch logs
- Verify DynamoDB is responsive
- Increase timeout if processing legitimately takes longer

### Missing Resource ✗
```
FAILED test_infrastructure.py::TestLambdaResources::test_api_handler_function_exists

AssertionError: Resource ApiHandler not found in stack
```
**Action**:
1. Verify CDK stack was deployed: `cdk list`
2. Check stack deployment status: `cdk diff`
3. Re-deploy if needed: `cdk deploy`

## Result Validation Output

When tests validate CSV processing results:

```
# Example: Validating property TEST-0002
# Expected: LTV=85.0%, FICO=620, Risk Flag="High Risk", Score=90±5
# Actual:   LTV=85.0%, FICO=620, Risk Flag="High Risk", Score=92

✓ LTV matches: 85.0 == 85.0 ✓
✓ FICO matches: 620 == 620 ✓
✓ Risk flag matches: "High Risk" == "High Risk" ✓
✓ Risk score in range: 92 within [85, 95] ✓
→ Property record VALID
```

## Troubleshooting Test Failures

### Infrastructure Tests Fail
**Symptom**: `ResourceNotFoundException` or `NoSuchBucket`
**Solution**:
```bash
# Verify stack exists
aws cloudformation list-stacks --query "StackSummaries[?StackStatus=='CREATE_COMPLETE']"

# Deploy stack
cdk deploy

# Re-run tests
pytest tests/aws_ground_truth/test_infrastructure.py -v
```

### Security Tests Fail
**Symptom**: `Bucket must have encryption enabled`
**Solution**:
```bash
# Update S3 bucket encryption via CDK
# Edit fannie_aws_project_stack.py to enable encryption:
bucket = s3.Bucket(self, "UploadsTable", encryption=s3.BucketEncryption.KMS)

# Re-deploy
cdk deploy

# Re-run security tests
pytest tests/aws_ground_truth/test_security.py -v
```

### Happy Path Tests Fail
**Symptom**: `Job did not complete within 300 seconds`
**Solution**:
```bash
# Check Lambda logs
aws logs tail /aws/lambda/FannieAwsProjectStack-WorkerHandler-XXX --follow

# Check for Lambda errors
# Common issues:
# - DynamoDB table not found (check IAM role permissions)
# - S3 bucket not accessible (check IAM role permissions)
# - CSV parsing error (verify CSV format)

# Increase wait timeout and retry
PYTEST_TIMEOUT=900 pytest tests/aws_ground_truth/test_happy_path.py -v
```

### Audit Trail Tests Fail
**Symptom**: `Job must have completed_at timestamp`
**Solution**:
```bash
# This usually means job processing failed
# Check DynamoDB record for failure_reason
aws dynamodb get-item \
  --table-name FannieAwsProjectStack-JobsTable-XXX \
  --key '{"job_id":{"S":"ground-truth-XXX"}}'

# Review the failure_reason field
# Fix underlying issue and re-run
pytest tests/aws_ground_truth/test_audit_trail.py -v
```

## Monitoring Test Results

### Generate Reports
```bash
# Coverage report
pytest tests/aws_ground_truth/ --cov=tests --cov-report=html
open htmlcov/index.html

# JUnit XML for CI/CD
pytest tests/aws_ground_truth/ --junit-xml=test-results.xml

# HTML report
pytest tests/aws_ground_truth/ --html=test-results.html --self-contained-html
```

### Save Logs
```bash
# Run with detailed logging
pytest tests/aws_ground_truth/ -v --log-cli-level=DEBUG > test_run.log 2>&1

# Review specific section
grep "FAILED\|ERROR\|AssertionError" test_run.log
```

## Performance Benchmarks

Expected test execution times:

```
Infrastructure Tests:    ~2 min
Security Tests:          ~2 min
Happy Path Tests:        ~10-12 min  (dominated by async processing)
Audit Trail Tests:       ~9 min      (dominated by async processing)
─────────────────────────────────────
Total Suite:             ~23-25 min
```

If your tests run significantly slower:
- Check network latency to AWS
- Review Lambda cold start times
- Verify DynamoDB throughput is not throttled
- Check CloudWatch logs for errors

## Next Steps

1. **Pass all tests**: Confirms production readiness
2. **Document results**: Save test output as baseline
3. **Integrate to CI/CD**: Run before each deployment
4. **Monitor changes**: Re-run when infrastructure changes
5. **Update ground truth**: If scoring logic changes, update expected values in fixtures
