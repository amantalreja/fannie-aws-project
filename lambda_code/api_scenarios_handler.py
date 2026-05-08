try:
    from api_common import json_response
except ImportError:  # pragma: no cover
    from lambda_code.api_common import json_response


DEFAULT_SCENARIOS = [
    {
        "scenario_id": "simple-baseline",
        "display_name": "Simple Baseline",
        "description": "Simple row-by-row scoring using LTV and FICO only.",
        "high_risk_ltv_threshold": 80,
        "high_risk_fico_threshold": 650,
    }
]


def lambda_handler(event, context):
    return json_response(200, {"scenarios": DEFAULT_SCENARIOS})
