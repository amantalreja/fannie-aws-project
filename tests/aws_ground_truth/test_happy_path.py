"""
Pillar 3: End-Result State Verification (Happy Path)
Test the complete API-driven job workflow and verify terminal states.
"""

import json
import time

import pytest
from botocore.exceptions import ClientError


class TestCompleteJobWorkflow:
    """End-to-end workflow: API init, API upload, API start, poll, validate."""

    def test_complete_job_workflow_with_result_validation(
        self,
        s3_client,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
        sample_csv_expected_results,
    ):
        from .utils import api_request, wait_for_job_completion

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        init_payload = api_request(
            api_base_url,
            "POST",
            "/uploads/init",
            body=json.dumps(
                {
                    "file_name": "ground_truth.csv",
                    "scenario_id": "simple-baseline",
                    "content_type": "text/csv",
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        job_id = init_payload["job_id"]

        upload_payload = api_request(
            api_base_url,
            "PUT",
            f"/uploads/{job_id}/file",
            body=sample_csv_data,
            headers={"Content-Type": "text/csv"},
        )
        assert upload_payload["job"]["status"] == "UPLOADED"

        start_payload = api_request(
            api_base_url,
            "POST",
            f"/jobs/{job_id}/start",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )
        assert start_payload["job"]["status"] == "QUEUED"

        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )

        assert completed_job is not None, f"Job {job_id} did not complete"
        assert completed_job.get("status") == "COMPLETED", \
            f"Expected COMPLETED, got {completed_job.get('status')}"

        results_data = api_request(api_base_url, "GET", f"/jobs/{job_id}/results?limit=100")
        result_items = results_data.get("items", [])
        assert len(result_items) == len(sample_csv_expected_results)

        for result in result_items:
            property_id = result.get("property_id")
            if property_id in sample_csv_expected_results:
                self._validate_result_record(result, sample_csv_expected_results[property_id])

        summary_data = api_request(api_base_url, "GET", f"/jobs/{job_id}/summary")
        summary = summary_data["summary"]
        assert summary["total_records"] == len(sample_csv_expected_results)
        assert summary["high_risk_count"] == 1

    def test_job_workflow_validates_audit_timestamps(
        self,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
    ):
        from .utils import api_request, wait_for_job_completion

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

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
        time.sleep(0.1)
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

        assert completed_job.get("created_at")
        assert completed_job.get("updated_at")
        assert completed_job.get("queued_at")
        assert completed_job.get("processing_started_at")
        assert completed_job.get("completed_at")
        assert completed_job["created_at"] <= completed_job["updated_at"]
        assert completed_job["queued_at"] <= completed_job["processing_started_at"]
        assert completed_job["processing_started_at"] <= completed_job["completed_at"]

    def test_job_workflow_handles_processing_errors_gracefully(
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

        invalid_csv = b"property_id,address_state\nPROP-0001,TX\n"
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

    def test_results_output_files_exist_on_completion(
        self,
        s3_client,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        sample_csv_data,
    ):
        from .utils import api_request, wait_for_job_completion

        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        init_payload = api_request(
            api_base_url,
            "POST",
            "/uploads/init",
            body=json.dumps({"file_name": "output.csv"}).encode("utf-8"),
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

        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )

        assert completed_job.get("status") == "COMPLETED"
        results_bucket = completed_job["output_bucket"]
        summary_key = completed_job["summary_output_key"]
        detail_key = completed_job["detail_output_key"]

        try:
            s3_client.head_object(Bucket=results_bucket, Key=summary_key)
            s3_client.head_object(Bucket=results_bucket, Key=detail_key)
        except ClientError as e:
            pytest.fail(f"Expected output artifact missing: {e}")

    @staticmethod
    def _validate_result_record(result: dict, expected: dict) -> None:
        ltv = float(result.get("ltv", 0))
        assert abs(ltv - expected["ltv"]) < 0.1

        assert result.get("risk_flag") == expected["expected_risk_flag"]

        risk_score = int(result.get("risk_score", 0))
        score_min, score_max = expected["expected_risk_score_range"]
        assert score_min <= risk_score <= score_max

    @staticmethod
    def _get_table(resources: dict, logical_id: str) -> str:
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]
