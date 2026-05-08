import json

from lambda_code.worker_handler import (
    _log_event,
    _update_job_status,
    build_summary,
    calculate_property_metrics,
)


def test_calculate_property_metrics_flags_high_risk_row():
    row = {
        "property_id": "PROP-1002",
        "address_state": "FL",
        "property_type": "condo",
        "appraised_value": 500000.0,
        "loan_amount": 430000.0,
        "fico": 620,
    }

    metrics = calculate_property_metrics(row)

    assert metrics["ltv"] == 86.0
    assert metrics["risk_flag"] == "High Risk"
    assert metrics["driver_reason"] == "High LTV and low FICO"
    assert metrics["risk_score"] > 50


def test_build_summary_aggregates_simple_results():
    processed_rows = [
        {
            "property_id": "PROP-1",
            "address_state": "CA",
            "property_type": "single_family",
            "loan_amount": 200000.0,
            "appraised_value": 350000.0,
            "fico": 740,
            "ltv": 57.14,
            "risk_score": 10.0,
            "risk_flag": "Normal",
        },
        {
            "property_id": "PROP-2",
            "address_state": "FL",
            "property_type": "condo",
            "loan_amount": 350000.0,
            "appraised_value": 400000.0,
            "fico": 620,
            "ltv": 87.5,
            "risk_score": 80.0,
            "risk_flag": "High Risk",
        },
    ]

    summary = build_summary("job-1", "simple-baseline", processed_rows)

    assert summary["job_id"] == "job-1"
    assert summary["scenario_id"] == "simple-baseline"
    assert summary["total_records"] == 2
    assert summary["total_loan_amount"] == 550000.0
    assert summary["total_appraised_value"] == 750000.0
    assert summary["average_risk_score"] == 45.0
    assert summary["high_risk_count"] == 1
    assert summary["counts_by_risk_flag"] == {"Normal": 1, "High Risk": 1}
    assert summary["top_high_risk_properties"][0]["property_id"] == "PROP-2"


class FakeJobTable:
    def __init__(self):
        self.calls = []

    def update_item(self, **kwargs):
        self.calls.append(kwargs)


def test_update_job_status_adds_lifecycle_timestamp():
    table = FakeJobTable()

    _update_job_status(table, "job-42", "PROCESSING", {"input_key": "uploads/job-42/input.csv"})

    call = table.calls[0]
    values = call["ExpressionAttributeValues"]
    assert values[":status"] == "PROCESSING"
    assert ":processing_started_at" in values
    assert call["ExpressionAttributeNames"]["#processing_started_at"] == "processing_started_at"


def test_log_event_emits_json(capsys):
    _log_event(
        "processing_row",
        property_id="PROP-1002",
        ltv=86.0,
        risk_flag="High Risk",
        risk_score=80.0,
    )

    logged = capsys.readouterr().out.strip()
    payload = json.loads(logged)
    assert payload["event"] == "processing_row"
    assert payload["property_id"] == "PROP-1002"
