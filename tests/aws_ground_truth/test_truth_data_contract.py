"""
Ground Truth data-contract tests.
These fixtures pin known CSV inputs to exact expected outputs.
"""

import csv
import io
import json

import pytest


SUCCESS_CASE_NAMES = [
    "baseline_truth",
    "threshold_edges",
    "regional_mix_truth",
    "low_risk_portfolio",
    "fico_stress_truth",
    "ltv_stress_truth",
    "zero_appraisal_truth",
    "jumbo_balances_truth",
    "condo_concentration_truth",
    "negative_equity_truth",
    "multi_state_rollup_truth",
    "top_ten_risk_truth",
]
FAILURE_CASE_NAMES = ["missing_columns"]


class TestTruthDataContracts:
    """Verify fixed CSV fixtures produce fixed pipeline outcomes."""

    def test_baseline_truth_input_produces_expected_output_csv_in_s3(
        self,
        s3_client,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        truth_success_cases,
    ):
        from .utils import run_job_via_api, wait_for_job_completion

        case = self._get_case(truth_success_cases, "baseline_truth")
        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        run_data = run_job_via_api(
            api_base_url,
            case["csv_bytes"],
            case["file_name"],
        )
        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            run_data["job_id"],
            max_wait_seconds=300,
        )
        assert completed_job["status"] == "COMPLETED"

        detail_object = s3_client.get_object(
            Bucket=completed_job["output_bucket"],
            Key=completed_job["detail_output_key"],
        )
        actual_csv_text = detail_object["Body"].read().decode("utf-8")

        assert self._normalize_csv_text(actual_csv_text) == self._normalize_csv_text(
            case["expected_csv_text"]
        )

    @pytest.mark.parametrize("case_name", SUCCESS_CASE_NAMES)
    def test_fixture_csv_produces_exact_results_and_summary(
        self,
        case_name,
        s3_client,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        truth_success_cases,
    ):
        from .utils import api_request, run_job_via_api, wait_for_job_completion

        case = self._get_case(truth_success_cases, case_name)
        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        run_data = run_job_via_api(
            api_base_url,
            case["csv_bytes"],
            case["file_name"],
        )
        job_id = run_data["job_id"]
        assert run_data["upload_payload"]["job"]["status"] == "UPLOADED"
        assert run_data["start_payload"]["job"]["status"] == "QUEUED"

        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )
        assert completed_job["status"] == "COMPLETED"

        api_summary = api_request(api_base_url, "GET", f"/jobs/{job_id}/summary")["summary"]
        api_results = api_request(api_base_url, "GET", f"/jobs/{job_id}/results?limit=200")["items"]

        summary_object = s3_client.get_object(
            Bucket=completed_job["output_bucket"],
            Key=completed_job["summary_output_key"],
        )
        s3_summary = json.loads(summary_object["Body"].read().decode("utf-8"))

        detail_object = s3_client.get_object(
            Bucket=completed_job["output_bucket"],
            Key=completed_job["detail_output_key"],
        )
        detail_csv_text = detail_object["Body"].read().decode("utf-8")
        detail_rows = list(csv.DictReader(io.StringIO(detail_csv_text)))

        expected_summary = case["expected"]["summary"]
        expected_results = case["expected"]["results"]

        assert self._normalize_summary(api_summary) == self._normalize_summary(
            self._expected_summary(expected_summary, job_id)
        )
        assert self._normalize_summary(s3_summary) == self._normalize_summary(
            self._expected_summary(expected_summary, job_id)
        )
        assert self._normalize_results(api_results) == expected_results
        assert self._normalize_csv_results(detail_rows) == expected_results
        if case["expected_csv_text"] is not None:
            assert self._normalize_csv_text(detail_csv_text) == self._normalize_csv_text(
                case["expected_csv_text"]
            )

    @pytest.mark.parametrize("case_name", FAILURE_CASE_NAMES)
    def test_fixture_csv_produces_expected_failure(
        self,
        case_name,
        dynamodb_resource,
        aws_stack_resources,
        api_base_url,
        truth_failure_cases,
    ):
        from .utils import run_job_via_api, wait_for_job_completion

        case = self._get_case(truth_failure_cases, case_name)
        jobs_table = self._get_table(aws_stack_resources, "JobsTable")

        run_data = run_job_via_api(
            api_base_url,
            case["csv_bytes"],
            case["file_name"],
        )
        job_id = run_data["job_id"]

        completed_job = wait_for_job_completion(
            dynamodb_resource,
            jobs_table,
            job_id,
            max_wait_seconds=300,
        )

        assert completed_job["status"] == case["expected"]["status"]
        assert case["expected"]["error_contains"] in completed_job.get("failure_reason", "")

    @staticmethod
    def _expected_summary(expected_summary, job_id):
        payload = json.loads(json.dumps(expected_summary))
        payload["job_id"] = job_id
        return payload

    @staticmethod
    def _normalize_summary(summary):
        return json.loads(json.dumps(summary, sort_keys=True))

    @staticmethod
    def _normalize_results(items):
        normalized = []
        for item in sorted(items, key=lambda value: value["result_id"]):
            normalized.append(
                {
                    "result_id": item["result_id"],
                    "property_id": item["property_id"],
                    "address_state": item["address_state"],
                    "property_type": item["property_type"],
                    "loan_amount": float(item["loan_amount"]),
                    "appraised_value": float(item["appraised_value"]),
                    "fico": int(item["fico"]),
                    "ltv": float(item["ltv"]),
                    "risk_score": int(item["risk_score"]),
                    "risk_flag": item["risk_flag"],
                    "driver_reason": item["driver_reason"],
                    "estimated_equity": float(item["estimated_equity"]),
                }
            )
        return normalized

    @staticmethod
    def _normalize_csv_results(rows):
        normalized = []
        for index, row in enumerate(rows, start=1):
            normalized.append(
                {
                    "result_id": f"{index:06d}#{row['property_id']}",
                    "property_id": row["property_id"],
                    "address_state": row["address_state"],
                    "property_type": row["property_type"],
                    "loan_amount": float(row["loan_amount"]),
                    "appraised_value": float(row["appraised_value"]),
                    "fico": int(row["fico"]),
                    "ltv": float(row["ltv"]),
                    "risk_score": int(float(row["risk_score"])),
                    "risk_flag": row["risk_flag"],
                    "driver_reason": row["driver_reason"],
                    "estimated_equity": float(row["estimated_equity"]),
                }
            )
        return normalized

    @staticmethod
    def _normalize_csv_text(csv_text):
        return csv_text.replace("\r\n", "\n").strip()

    @staticmethod
    def _get_case(cases, case_name):
        for case in cases:
            if case["name"] == case_name:
                return case
        pytest.fail(f"Truth case {case_name} not found")

    @staticmethod
    def _get_table(resources: dict, logical_id: str) -> str:
        if logical_id not in resources:
            pytest.fail(f"Resource {logical_id} not found in stack")
        return resources[logical_id]["physical_id"]
