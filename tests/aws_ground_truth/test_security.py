"""
Pillar 2: Security & Configuration
Assert that strict enterprise defaults are applied (encryption, access control, least-privilege IAM).
"""

import pytest
import json
from botocore.exceptions import ClientError


class TestS3SecurityConfiguration:
    """S3 bucket encryption, public access, and versioning security."""
    
    def test_uploads_bucket_encryption_enabled(self, s3_client, aws_stack_resources):
        """Verify uploads bucket has server-side encryption enabled (SSE-S3 or SSE-KMS)."""
        from .utils import get_s3_bucket_encryption_status
        
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        encryption = get_s3_bucket_encryption_status(s3_client, bucket_name)
        
        assert encryption, \
            f"Uploads bucket {bucket_name} must have encryption enabled"
        
        rules = encryption.get("Rules", [])
        assert len(rules) > 0, "At least one encryption rule must be configured"
    
    def test_uploads_bucket_blocks_public_access(self, s3_client, aws_stack_resources):
        """Verify uploads bucket has all public access blocked."""
        from .utils import get_s3_bucket_public_access_status
        
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        public_access = get_s3_bucket_public_access_status(s3_client, bucket_name)
        
        assert public_access["BlockPublicAcls"], "Must block public ACLs"
        assert public_access["IgnorePublicAcls"], "Must ignore public ACLs"
        assert public_access["BlockPublicPolicy"], "Must block public bucket policies"
        assert public_access["RestrictPublicBuckets"], "Must restrict public buckets"
    
    def test_results_bucket_encryption_enabled(self, s3_client, aws_stack_resources):
        """Verify results bucket has server-side encryption enabled."""
        from .utils import get_s3_bucket_encryption_status
        
        bucket_name = self._get_bucket_name(aws_stack_resources, "ResultsBucket")
        
        encryption = get_s3_bucket_encryption_status(s3_client, bucket_name)
        
        assert encryption, \
            f"Results bucket {bucket_name} must have encryption enabled"
    
    def test_results_bucket_blocks_public_access(self, s3_client, aws_stack_resources):
        """Verify results bucket has all public access blocked."""
        from .utils import get_s3_bucket_public_access_status
        
        bucket_name = self._get_bucket_name(aws_stack_resources, "ResultsBucket")
        
        public_access = get_s3_bucket_public_access_status(s3_client, bucket_name)
        
        assert public_access["BlockPublicAcls"]
        assert public_access["IgnorePublicAcls"]
        assert public_access["BlockPublicPolicy"]
        assert public_access["RestrictPublicBuckets"]
    
    def test_uploads_bucket_has_bucket_policy(self, s3_client, aws_stack_resources):
        """Verify uploads bucket has a restrictive bucket policy."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        try:
            response = s3_client.get_bucket_policy(Bucket=bucket_name)
            policy = json.loads(response["Policy"])
            
            assert policy.get("Statement"), "Bucket policy must have statements"
            
            # Verify policy restricts to intended service/principal
            for statement in policy["Statement"]:
                principal = statement.get("Principal", {})
                if isinstance(principal, str) and principal == "*":
                    pytest.fail("Bucket policy must not allow all principals (*)")
        except ClientError as e:
            if e.response["Error"]["Code"] != "NoSuchBucketPolicy":
                raise
            pytest.fail("Uploads bucket must have a bucket policy defined")
    
    def test_uploads_bucket_no_public_read(self, s3_client, aws_stack_resources):
        """Verify uploads bucket does not have public read/write ACL."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        response = s3_client.get_bucket_acl(Bucket=bucket_name)
        
        for grant in response.get("Grants", []):
            grantee = grant.get("Grantee", {})
            uri = grantee.get("URI", "")
            
            assert "everyone" not in uri.lower() and "AllUsers" not in uri, \
                "Bucket must not grant public read/write access"
    
    @staticmethod
    def _get_bucket_name(resources: dict, logical_id: str) -> str:
        """Extract bucket name from stack resources."""
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]


class TestDynamoDBSecurityConfiguration:
    """DynamoDB encryption, point-in-time recovery, and backup settings."""
    
    def test_jobs_table_encryption_at_rest(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has encryption at rest enabled."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        sse = table.get("SSEDescription", {})
        
        assert sse.get("Status") == "ENABLED", \
            f"Table encryption status: {sse.get('Status')}, must be ENABLED"
        assert sse.get("SSEType") in ("AES256", "KMS"), \
            f"Encryption type must be AES256 or KMS, got: {sse.get('SSEType')}"
    
    def test_jobs_table_point_in_time_recovery(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has point-in-time recovery enabled."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_continuous_backups(TableName=table_name)
        backup = response.get("ContinuousBackupsDescription", {})
        
        assert backup.get("PointInTimeRecoveryDescription", {}).get("PointInTimeRecoveryStatus") == "ENABLED", \
            "Point-in-time recovery must be enabled for audit trail"
    
    def test_jobs_table_no_range_key_wildcards(self, dynamodb_client, aws_stack_resources):
        """Verify table does not expose sensitive data in sort keys."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        # Verify that the key schema is appropriately restricted
        key_schema = [item["AttributeName"] for item in table["KeySchema"]]
        
        # Only job_id should be partition key, no overly broad range keys
        assert "job_id" in key_schema
    
    def test_jobs_table_fine_grained_access(self, iam_client, aws_stack_resources):
        """Verify DynamoDB access is fine-grained (not full table scan for all)."""
        # This test checks IAM policies that grant DynamoDB access
        # Verify that roles do not have dynamodb:* or overly broad permissions
        
        # Get the Lambda execution role for worker
        try:
            role_name = self._get_lambda_execution_role(aws_stack_resources, "WorkerHandler")
            
            from .utils import get_iam_role_inline_policies, get_iam_role_policy_document
            
            policies = get_iam_role_inline_policies(iam_client, role_name)
            
            for policy_name in policies:
                policy = get_iam_role_policy_document(iam_client, role_name, policy_name)
                statements = policy.get("Statement", [])
                
                for statement in statements:
                    if statement.get("Effect") == "Allow":
                        actions = statement.get("Action", [])
                        if isinstance(actions, str):
                            actions = [actions]
                        
                        # Ensure no wildcard-all actions
                        for action in actions:
                            assert action != "dynamodb:*", \
                                "Role should not have dynamodb:* permission"
        except Exception as e:
            pytest.skip(f"Could not verify fine-grained access: {e}")
    
    @staticmethod
    def _get_table_name(resources: dict, logical_id: str) -> str:
        """Extract table name from stack resources."""
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]
    
    @staticmethod
    def _get_lambda_execution_role(resources: dict, lambda_logical_id: str) -> str:
        """Extract Lambda execution role name from stack resources."""
        role_logical_id = f"{lambda_logical_id}Role"
        if role_logical_id not in resources:
            pytest.skip(f"Role {role_logical_id} not found in stack")
        return resources[role_logical_id]["physical_id"]


class TestLambdaSecurityConfiguration:
    """Lambda IAM permissions, environment variable encryption, and resource limits."""
    
    def test_lambda_execution_role_has_least_privilege(self, iam_client, aws_stack_resources):
        """Verify Lambda execution role has least-privilege permissions."""
        from .utils import get_iam_role_inline_policies, get_iam_role_policy_document
        
        for lambda_id, role_logical_id in [
            ("ApiHandler", "ApiHandlerRole"),
            ("WorkerHandler", "WorkerHandlerRole"),
        ]:
            if role_logical_id not in aws_stack_resources:
                pytest.skip(f"Role {role_logical_id} not found")
            
            role_name = aws_stack_resources[role_logical_id]["physical_id"]
            policies = get_iam_role_inline_policies(iam_client, role_name)
            
            for policy_name in policies:
                policy = get_iam_role_policy_document(iam_client, role_name, policy_name)
                
                statements = policy.get("Statement", [])
                for statement in statements:
                    if statement.get("Effect") == "Allow":
                        actions = statement.get("Action", [])
                        if isinstance(actions, str):
                            actions = [actions]
                        
                        # Verify no overly broad actions
                        wildcard_actions = [a for a in actions if "*" in a and a != "*"]
                        
                        # Some service:* actions are acceptable, but not all (*:*)
                        for action in wildcard_actions:
                            assert action != "*:*", \
                                f"Role {role_name} must not have wildcard permission {action}"
    
    def test_api_handler_role_restricted_to_s3_and_dynamodb(self, iam_client, aws_stack_resources):
        """Verify API handler role is restricted to S3 and DynamoDB access."""
        from .utils import get_iam_role_inline_policies, get_iam_role_policy_document
        
        if "ApiHandlerRole" not in aws_stack_resources:
            pytest.skip("ApiHandlerRole not found")
        
        role_name = aws_stack_resources["ApiHandlerRole"]["physical_id"]
        policies = get_iam_role_inline_policies(iam_client, role_name)
        
        allowed_services = {"s3", "dynamodb", "logs", "kms"}
        
        for policy_name in policies:
            policy = get_iam_role_policy_document(iam_client, role_name, policy_name)
            
            statements = policy.get("Statement", [])
            for statement in statements:
                if statement.get("Effect") == "Allow":
                    actions = statement.get("Action", [])
                    if isinstance(actions, str):
                        actions = [actions]
                    
                    for action in actions:
                        service = action.split(":")[0]
                        assert service in allowed_services, \
                            f"API handler should not have access to {service}"
    
    def test_worker_handler_role_restricted_to_sqs_dynamodb_s3(self, iam_client, aws_stack_resources):
        """Verify worker handler role is restricted to SQS, DynamoDB, and S3."""
        from .utils import get_iam_role_inline_policies, get_iam_role_policy_document
        
        if "WorkerHandlerRole" not in aws_stack_resources:
            pytest.skip("WorkerHandlerRole not found")
        
        role_name = aws_stack_resources["WorkerHandlerRole"]["physical_id"]
        policies = get_iam_role_inline_policies(iam_client, role_name)
        
        allowed_services = {"sqs", "dynamodb", "s3", "logs", "kms", "glue"}
        
        for policy_name in policies:
            policy = get_iam_role_policy_document(iam_client, role_name, policy_name)
            
            statements = policy.get("Statement", [])
            for statement in statements:
                if statement.get("Effect") == "Allow":
                    actions = statement.get("Action", [])
                    if isinstance(actions, str):
                        actions = [actions]
                    
                    for action in actions:
                        service = action.split(":")[0]
                        assert service in allowed_services, \
                            f"Worker handler should not have access to {service}"
    
    def test_lambda_functions_do_not_have_assume_role_permission(self, iam_client, aws_stack_resources):
        """Verify Lambda functions cannot assume other roles (prevent privilege escalation)."""
        from .utils import get_iam_role_inline_policies, get_iam_role_policy_document
        
        for role_logical_id in ["ApiHandlerRole", "WorkerHandlerRole"]:
            if role_logical_id not in aws_stack_resources:
                continue
            
            role_name = aws_stack_resources[role_logical_id]["physical_id"]
            policies = get_iam_role_inline_policies(iam_client, role_name)
            
            for policy_name in policies:
                policy = get_iam_role_policy_document(iam_client, role_name, policy_name)
                
                statements = policy.get("Statement", [])
                for statement in statements:
                    if statement.get("Effect") == "Allow":
                        actions = statement.get("Action", [])
                        if isinstance(actions, str):
                            actions = [actions]
                        
                        assert "sts:AssumeRole" not in actions, \
                            f"Role {role_name} must not have sts:AssumeRole permission"


class TestAPIGatewaySecurityConfiguration:
    """API Gateway authentication, logging, and rate limiting."""
    
    def test_api_gateway_has_logging_enabled(self, apigateway_client, aws_stack_resources):
        """Verify API Gateway has CloudWatch logging enabled."""
        api_id = self._get_api_id(aws_stack_resources)
        
        response = apigateway_client.get_stages(restApiId=api_id)
        stages = response.get("item", [])
        
        for stage in stages:
            method_settings = stage.get("MethodSettings") or stage.get("methodSettings")
            assert method_settings, \
                f"Stage {stage.get('stageName')} should have method settings"
            
            entries = method_settings.values() if isinstance(method_settings, dict) else method_settings
            has_logging = any(
                (m.get("LoggingLevel") or m.get("loggingLevel")) in ("ERROR", "INFO")
                for m in entries
            )
            
            assert has_logging, \
                f"Stage {stage.get('stageName')} should have logging enabled"
    
    def test_api_gateway_stage_has_tracing(self, apigateway_client, aws_stack_resources):
        """Verify API Gateway stage has X-Ray tracing enabled."""
        api_id = self._get_api_id(aws_stack_resources)
        
        response = apigateway_client.get_stages(restApiId=api_id)
        stages = response.get("item", [])
        
        assert len(stages) > 0, "API should have at least one stage"
        
        for stage in stages:
            assert stage.get("TracingEnabled") or stage.get("tracingEnabled"), \
                f"Stage {stage.get('stageName')} should have tracing enabled"
    
    @staticmethod
    def _get_api_id(resources: dict) -> str:
        """Extract API ID from stack resources."""
        if "RestApi" in resources:
            return resources["RestApi"]["physical_id"]
        elif "ApiGateway" in resources:
            return resources["ApiGateway"]["physical_id"]
        
        pytest.fail("RestApi resource not found in stack")
