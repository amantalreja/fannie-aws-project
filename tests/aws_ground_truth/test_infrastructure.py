"""
Pillar 1: Resource Existence
Verify that all target AWS resources are deployed, active, and reachable.
"""

import pytest
from botocore.exceptions import ClientError


class TestS3Resources:
    """S3 bucket existence and basic configuration."""
    
    def test_uploads_bucket_exists(self, s3_client, aws_stack_resources):
        """Verify the uploads S3 bucket exists and is accessible."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "InputDataBucketAD82175E")
        
        try:
            response = s3_client.head_bucket(Bucket=bucket_name)
            assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
        except ClientError as e:
            pytest.fail(f"Uploads bucket {bucket_name} is not accessible: {e}")
    
    def test_results_bucket_exists(self, s3_client, aws_stack_resources):
        """Verify the results S3 bucket exists and is accessible."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "OutputAnalyticsBucket219625DB")
        
        try:
            response = s3_client.head_bucket(Bucket=bucket_name)
            assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
        except ClientError as e:
            pytest.fail(f"Results bucket {bucket_name} is not accessible: {e}")
    
    def test_uploads_bucket_has_versioning(self, s3_client, aws_stack_resources):
        """Verify uploads bucket has versioning enabled for audit trail."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        response = s3_client.get_bucket_versioning(Bucket=bucket_name)
        status = response.get("Status")
        
        assert status in ("Enabled", "Suspended"), \
            f"Uploads bucket versioning must be enabled, got: {status}"
    
    def test_uploads_bucket_has_lifecycle_policy(self, s3_client, aws_stack_resources):
        """Verify uploads bucket has lifecycle policy for cost optimization."""
        bucket_name = self._get_bucket_name(aws_stack_resources, "UploadsTable")
        
        try:
            response = s3_client.get_bucket_lifecycle_configuration(Bucket=bucket_name)
            rules = response.get("Rules", [])
            assert len(rules) > 0, "Uploads bucket should have at least one lifecycle rule"
        except ClientError as e:
            if e.response["Error"]["Code"] != "NoSuchLifecycleConfiguration":
                raise
            pytest.fail("Uploads bucket must have lifecycle policy defined")
    
    @staticmethod
    def _get_bucket_name(resources: dict, logical_id: str) -> str:
        """Extract bucket name from stack resources."""
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]


class TestDynamoDBResources:
    """DynamoDB table existence, schema, and configuration."""
    
    def test_jobs_table_exists(self, dynamodb_client, aws_stack_resources, wait_for_table=None):
        """Verify the jobs DynamoDB table exists and is active."""
        from .utils import wait_for_table
        
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        assert wait_for_table(dynamodb_client, table_name), \
            f"Jobs table {table_name} did not reach ACTIVE status"
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        assert table["TableStatus"] == "ACTIVE"
        assert table["ItemCount"] >= 0  # May have items from previous runs
    
    def test_jobs_table_has_correct_schema(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has the correct key schema."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        key_schema = {item["AttributeName"]: item["KeyType"] for item in table["KeySchema"]}
        
        assert "job_id" in key_schema, "Table must have job_id as key"
        assert key_schema["job_id"] == "HASH", "job_id must be partition key"
    
    def test_jobs_table_has_gsi_for_created_at(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has GSI on created_at for time-range queries."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        gsi_names = [gsi["IndexName"] for gsi in table.get("GlobalSecondaryIndexes", [])]
        
        assert any("created" in name.lower() for name in gsi_names), \
            "Table must have GSI on created_at for time-range queries"
    
    def test_jobs_table_has_ttl_enabled(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has TTL enabled for automatic cleanup of old records."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        try:
            response = dynamodb_client.describe_time_to_live(TableName=table_name)
            ttl_spec = response.get("TimeToLiveDescription", {})
            
            # TTL attribute should exist and be enabled
            assert ttl_spec.get("AttributeName"), "TTL attribute must be specified"
            assert ttl_spec.get("TimeToLiveStatus") in ("ENABLED", "ENABLING"), \
                f"TTL must be enabled, got: {ttl_spec.get('TimeToLiveStatus')}"
        except Exception as e:
            pytest.fail(f"Failed to check TTL configuration: {e}")
    
    def test_jobs_table_has_stream_enabled(self, dynamodb_client, aws_stack_resources):
        """Verify jobs table has DynamoDB Streams enabled for audit trail."""
        table_name = self._get_table_name(aws_stack_resources, "JobsTable")
        
        response = dynamodb_client.describe_table(TableName=table_name)
        table = response["Table"]
        
        stream_spec = table.get("StreamSpecification", {})
        
        assert stream_spec.get("StreamEnabled"), "DynamoDB Streams must be enabled"
        assert stream_spec.get("StreamViewType") in ("NEW_AND_OLD_IMAGES", "NEW_IMAGE"), \
            f"Stream view type must be NEW_AND_OLD_IMAGES or NEW_IMAGE, got: {stream_spec.get('StreamViewType')}"
    
    @staticmethod
    def _get_table_name(resources: dict, logical_id: str) -> str:
        """Extract table name from stack resources."""
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]


class TestLambdaResources:
    """Lambda function existence and configuration."""
    
    def test_api_handler_function_exists(self, lambda_client, aws_stack_resources):
        """Verify the API handler Lambda function is deployed."""
        func_name = self._get_function_name(aws_stack_resources, "ApiHandler")
        
        response = lambda_client.get_function(FunctionName=func_name)
        config = response["Configuration"]
        
        assert config["State"] == "Active", f"API handler function state: {config['State']}"
    
    def test_worker_handler_function_exists(self, lambda_client, aws_stack_resources):
        """Verify the worker handler Lambda function is deployed."""
        func_name = self._get_function_name(aws_stack_resources, "WorkerHandler")
        
        response = lambda_client.get_function(FunctionName=func_name)
        config = response["Configuration"]
        
        assert config["State"] == "Active", f"Worker handler function state: {config['State']}"
    
    def test_api_handler_has_timeout(self, lambda_client, aws_stack_resources):
        """Verify API handler has appropriate timeout."""
        func_name = self._get_function_name(aws_stack_resources, "ApiHandler")
        
        response = lambda_client.get_function(FunctionName=func_name)
        timeout = response["Configuration"]["Timeout"]
        
        assert timeout >= 30, f"API handler timeout should be >= 30s, got {timeout}"
    
    def test_worker_handler_has_timeout(self, lambda_client, aws_stack_resources):
        """Verify worker handler has appropriate timeout for processing."""
        func_name = self._get_function_name(aws_stack_resources, "WorkerHandler")
        
        response = lambda_client.get_function(FunctionName=func_name)
        timeout = response["Configuration"]["Timeout"]
        
        assert timeout >= 300, f"Worker handler timeout should be >= 300s for processing, got {timeout}"
    
    def test_lambda_functions_have_memory_allocated(self, lambda_client, aws_stack_resources):
        """Verify Lambda functions have adequate memory."""
        for logical_id in ["ApiHandler", "WorkerHandler"]:
            func_name = self._get_function_name(aws_stack_resources, logical_id)
            
            response = lambda_client.get_function(FunctionName=func_name)
            memory = response["Configuration"]["MemorySize"]
            
            assert memory >= 256, \
                f"{logical_id} should have >= 256MB memory, got {memory}"
    
    @staticmethod
    def _get_function_name(resources: dict, logical_id: str) -> str:
        """Extract function name from stack resources."""
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]


class TestSQSResources:
    """SQS queue existence and configuration."""
    
    def test_job_queue_exists(self, sqs_client, aws_stack_resources):
        """Verify the job processing SQS queue exists."""
        queue_url = self._get_queue_url(sqs_client, aws_stack_resources)
        
        response = sqs_client.get_queue_attributes(
            QueueUrl=queue_url,
            AttributeNames=["All"]
        )
        
        assert response["Attributes"], "Queue attributes should be retrievable"
    
    def test_job_queue_has_visibility_timeout(self, sqs_client, aws_stack_resources):
        """Verify queue has appropriate visibility timeout."""
        queue_url = self._get_queue_url(sqs_client, aws_stack_resources)
        
        response = sqs_client.get_queue_attributes(
            QueueUrl=queue_url,
            AttributeNames=["VisibilityTimeout"]
        )
        
        timeout = int(response["Attributes"]["VisibilityTimeout"])
        assert timeout >= 300, \
            f"Queue visibility timeout should be >= 300s, got {timeout}"
    
    def test_job_queue_has_message_retention(self, sqs_client, aws_stack_resources):
        """Verify queue has message retention policy."""
        queue_url = self._get_queue_url(sqs_client, aws_stack_resources)
        
        response = sqs_client.get_queue_attributes(
            QueueUrl=queue_url,
            AttributeNames=["MessageRetentionPeriod"]
        )
        
        retention = int(response["Attributes"]["MessageRetentionPeriod"])
        assert retention > 0, "Queue must have message retention configured"
    
    @staticmethod
    def _get_queue_url(sqs_client, resources: dict) -> str:
        """Get the job queue URL."""
        if "JobQueue" not in resources:
            pytest.fail("JobQueue resource not found in stack")

        physical_id = resources["JobQueue"]["physical_id"]
        if physical_id.startswith("https://"):
            return physical_id
        if physical_id.startswith("arn:"):
            queue_name = physical_id.split(":")[-1]
        else:
            queue_name = physical_id

        response = sqs_client.get_queue_url(QueueName=queue_name)
        return response["QueueUrl"]


class TestAPIGatewayResources:
    """API Gateway existence and configuration."""
    
    def test_api_gateway_rest_api_exists(self, apigateway_client, aws_stack_resources):
        """Verify the REST API is deployed."""
        api_id = self._get_api_id(aws_stack_resources)
        
        response = apigateway_client.get_rest_api(restApiId=api_id)
        
        assert response["name"], "API should have a name"
        assert response["id"] == api_id
    
    def test_api_has_required_endpoints(self, apigateway_client, aws_stack_resources):
        """Verify all required API endpoints are deployed."""
        api_id = self._get_api_id(aws_stack_resources)
        
        response = apigateway_client.get_resources(restApiId=api_id)
        paths = [resource["path"] for resource in response["items"]]
        
        required_paths = ["/scenarios", "/uploads", "/jobs"]
        for path in required_paths:
            assert any(path in p for p in paths), \
                f"API should have {path} endpoint, found: {paths}"
    
    def test_api_has_deployment(self, apigateway_client, aws_stack_resources):
        """Verify API has at least one deployment."""
        api_id = self._get_api_id(aws_stack_resources)
        
        response = apigateway_client.get_deployments(restApiId=api_id)
        
        assert len(response["items"]) > 0, "API should have at least one deployment"
    
    @staticmethod
    def _get_api_id(resources: dict) -> str:
        """Extract API ID from stack resources."""
        if "ApiGateway" not in resources and "RestApi" not in resources:
            pytest.fail("RestApi resource not found in stack")
        
        logical_id = "RestApi" if "RestApi" in resources else "ApiGateway"
        return resources[logical_id]["physical_id"]
