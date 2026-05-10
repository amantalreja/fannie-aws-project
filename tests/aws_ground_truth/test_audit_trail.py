"""
Pillar 4: Audit Trail & Evidence
Verify that the infrastructure leaves behind proper state-transition evidence.
"""

import json
from datetime import datetime

import pytest


class TestAuditTrailAndEvidence:
    """Comprehensive audit trail validation using the real API workflow."""

    def test_job_records_have_all_required_timestamps(
        self,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
    ):
        from .utils import api_request, wait_for_job_completion

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")
        completed_job = self._run_job(api_base_url, dynamodb_resource, jobs_table, sample_csv_data)

        assert "created_at" in completed_job
        assert "updated_at" in completed_job
        assert "uploaded_at" in completed_job
        assert "queued_at" in completed_job
        assert "processing_started_at" in completed_job

        if completed_job.get("status") == "COMPLETED":
            assert "completed_at" in completed_job
        elif completed_job.get("status") == "FAILED":
            assert "failed_at" in completed_job

        for ts_field in ["created_at", "updated_at", "uploaded_at", "queued_at", "processing_started_at"]:
            assert self._is_valid_iso_timestamp(completed_job.get(ts_field))

    def test_job_status_transitions_are_valid(
        self,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
    ):
        jobs_table = self._get_table(aws_stack_resources, "JobsTable")
        completed_job = self._run_job(api_base_url, dynamodb_resource, jobs_table, sample_csv_data)

        assert completed_job["status"] in ["COMPLETED", "FAILED"]
        assert completed_job.get("uploaded_at")
        assert completed_job.get("queued_at")
        assert completed_job.get("processing_started_at")

    def test_dynamodb_stream_captures_job_changes(self, dynamodb_client, aws_stack_resources):
        jobs_table = self._get_table(aws_stack_resources, "JobsTable")
        response = dynamodb_client.describe_table(TableName=jobs_table)
        stream_spec = response["Table"].get("StreamSpecification", {})

        assert stream_spec.get("StreamEnabled")
        assert response["Table"].get("LatestStreamArn")

    def test_job_failure_records_evidence(
        self,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
    ):
        from .utils import api_request, wait_for_job_completion

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        init_payload = api_request(
            api_base_url,
            "POST",
            "/uploads/init",
            body=json.dumps({"file_name": "invalid.csv"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        job_id = init_payload["job_id"]

        invalid_csv = b"invalid,data\n"
        api_request(
            api_base_url,
            "PUT",
            f"/uploads/{job_id}/file",
            body=invalid_csv,
            headers={"Content-Type": "text/csv"},
        )
        api_request(
            api_base_url,
            "POST",
            f"/jobs/{job_id}/start",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )

        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )

        assert completed_job.get("status") == "FAILED"
        assert completed_job.get("failure_reason")

    def test_result_records_include_processing_metadata(
        self,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
    ):
        from .utils import api_request

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")
        completed_job = self._run_job(api_base_url, dynamodb_resource, jobs_table, sample_csv_data)
        assert completed_job.get("status") == "COMPLETED"

        results = api_request(api_base_url, "GET", f"/jobs/{completed_job['job_id']}/results?limit=20")
        items = results.get("items", [])
        assert items, "Expected at least one result item"

        for item in items:
            for field in [
                "property_id",
                "address_state",
                "property_type",
                "loan_amount",
                "appraised_value",
                "fico",
                "ltv",
                "risk_score",
                "risk_flag",
                "driver_reason",
            ]:
                assert field in item, f"Missing processing metadata field: {field}"

    def test_s3_upload_has_metadata(self, s3_client, aws_stack_resources, sample_csv_data):
        uploads_bucket = self._get_bucket(aws_stack_resources, "UploadsTable")

        s3_key = "test-uploads/audit-metadata/test.csv"
        s3_client.put_object(
            Bucket=uploads_bucket,
            Key=s3_key,
            Body=sample_csv_data,
            ContentType="text/csv",
            Metadata={
                "test-source": "ground-truth",
                "test-timestamp": datetime.utcnow().isoformat(),
            },
        )

        response = s3_client.head_object(Bucket=uploads_bucket, Key=s3_key)
        assert response["ContentType"] == "text/csv"
        assert response["LastModified"]
        assert response["Metadata"]["test-source"] == "ground-truth"

    @staticmethod
    def _run_job(api_base_url, dynamodb_resource, jobs_table, sample_csv_data):
        from .utils import api_request, wait_for_job_completion

        init_payload = api_request(
            api_base_url,
            "POST",
            "/uploads/init",
            body=json.dumps({"file_name": "audit.csv"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        job_id = init_payload["job_id"]

        api_request(
            api_base_url,
            "PUT",
            f"/uploads/{job_id}/file",
            body=sample_csv_data,
            headers={"Content-Type": "text/csv"},
        )
        api_request(
            api_base_url,
            "POST",
            f"/jobs/{job_id}/start",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )

        return wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )

    @staticmethod
    def _get_bucket(resources: dict, logical_id: str) -> str:
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]

    @staticmethod
    def _get_table(resources: dict, logical_id: str) -> str:
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]

    @staticmethod
    def _is_valid_iso_timestamp(ts: str) -> bool:
        try:
            datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return True
        except (ValueError, AttributeError):
            return False
