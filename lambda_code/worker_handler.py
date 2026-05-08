import csv
import io
import json
import os
from collections import Counter, defaultdict

import boto3

try:
    from api_common import now_iso, to_dynamo_value
except ImportError:  # pragma: no cover
    from lambda_code.api_common import now_iso, to_dynamo_value


DEFAULT_SCENARIO = {
    "scenario_id": "simple-baseline",
    "display_name": "Simple Baseline",
    "high_risk_ltv_threshold": 80.0,
    "high_risk_fico_threshold": 650,
}


STATUS_TIMESTAMP_FIELDS = {
    "QUEUED": "queued_at",
    "PROCESSING": "processing_started_at",
    "COMPLETED": "completed_at",
    "FAILED": "failed_at",
}


def _get_s3_client():
    return boto3.client("s3")


def _get_glue_client():
    return boto3.client("glue")


def _get_dynamodb_resource():
    return boto3.resource("dynamodb")


def _load_glue_schema(glue_client, database_name, table_name):
    response = glue_client.get_table(DatabaseName=database_name, Name=table_name)
    columns = response["Table"]["StorageDescriptor"]["Columns"]
    return [(column["Name"], column["Type"]) for column in columns]


def _cast_value(raw_value, glue_type):
    normalized = (raw_value or "").strip()
    if glue_type in {"int", "bigint"}:
        return int(normalized)
    if glue_type in {"double", "float", "decimal"}:
        return float(normalized)
    return normalized


def _typed_rows(csv_text, schema):
    reader = csv.DictReader(io.StringIO(csv_text))
    field_names = reader.fieldnames or []
    expected_columns = [name for name, _ in schema]
    missing_columns = [name for name in expected_columns if name not in field_names]
    if missing_columns:
        raise ValueError(f"Input file missing required columns: {missing_columns}")

    rows = []
    for raw_row in reader:
        row = {}
        for column_name, glue_type in schema:
            row[column_name] = _cast_value(raw_row[column_name], glue_type)
        rows.append(row)
    return rows


def calculate_property_metrics(row, scenario=None):
    scenario = scenario or DEFAULT_SCENARIO
    appraised_value = row["appraised_value"]
    loan_amount = row["loan_amount"]
    fico = row["fico"]
    ltv = (loan_amount / appraised_value) * 100.0 if appraised_value else 0.0

    risk_score = 0
    if ltv > 60:
        risk_score += 20
    if ltv > 70:
        risk_score += 20
    if ltv > 80:
        risk_score += 25
    if ltv > 90:
        risk_score += 15

    if fico < 750:
        risk_score += 10
    if fico < 700:
        risk_score += 15
    if fico < 650:
        risk_score += 20
    if fico < 600:
        risk_score += 10

    if ltv > scenario["high_risk_ltv_threshold"] and fico < scenario["high_risk_fico_threshold"]:
        risk_flag = "High Risk"
        driver_reason = "High LTV and low FICO"
    elif ltv > scenario["high_risk_ltv_threshold"]:
        risk_flag = "Elevated"
        driver_reason = "High LTV"
    elif fico < scenario["high_risk_fico_threshold"]:
        risk_flag = "Elevated"
        driver_reason = "Low FICO"
    else:
        risk_flag = "Normal"
        driver_reason = "Within simple thresholds"

    estimated_equity = max(0.0, appraised_value - loan_amount)

    return {
        "ltv": round(ltv, 2),
        "risk_score": round(risk_score, 2),
        "risk_flag": risk_flag,
        "driver_reason": driver_reason,
        "estimated_equity": round(estimated_equity, 2),
    }


def build_summary(job_id, scenario_id, rows):
    counts_by_risk_flag = dict(Counter(row["risk_flag"] for row in rows))
    state_rollups = defaultdict(lambda: {"count": 0, "loan_amount_total": 0.0, "score_total": 0.0})
    property_rollups = defaultdict(lambda: {"count": 0, "loan_amount_total": 0.0, "score_total": 0.0})

    for row in rows:
        state_bucket = state_rollups[row["address_state"]]
        state_bucket["count"] += 1
        state_bucket["loan_amount_total"] += row["loan_amount"]
        state_bucket["score_total"] += row["risk_score"]

        property_bucket = property_rollups[row["property_type"]]
        property_bucket["count"] += 1
        property_bucket["loan_amount_total"] += row["loan_amount"]
        property_bucket["score_total"] += row["risk_score"]

    def finalize_rollups(source, label_name):
        return sorted(
            [
                {
                    label_name: label,
                    "count": bucket["count"],
                    "total_loan_amount": round(bucket["loan_amount_total"], 2),
                    "average_risk_score": round(bucket["score_total"] / bucket["count"], 2),
                }
                for label, bucket in source.items()
            ],
            key=lambda item: item["average_risk_score"],
            reverse=True,
        )

    top_high_risk_properties = sorted(
        [
            {
                "property_id": row["property_id"],
                "address_state": row["address_state"],
                "property_type": row["property_type"],
                "risk_score": row["risk_score"],
                "risk_flag": row["risk_flag"],
                "ltv": row["ltv"],
                "fico": row["fico"],
            }
            for row in rows
        ],
        key=lambda item: item["risk_score"],
        reverse=True,
    )[:10]

    total_loan_amount = sum(row["loan_amount"] for row in rows)
    total_appraised_value = sum(row["appraised_value"] for row in rows)

    return {
        "job_id": job_id,
        "scenario_id": scenario_id,
        "total_records": len(rows),
        "total_loan_amount": round(total_loan_amount, 2),
        "total_appraised_value": round(total_appraised_value, 2),
        "average_risk_score": round(
            sum(row["risk_score"] for row in rows) / len(rows),
            2,
        ) if rows else 0.0,
        "high_risk_count": counts_by_risk_flag.get("High Risk", 0),
        "counts_by_risk_flag": counts_by_risk_flag,
        "rollups_by_state": finalize_rollups(state_rollups, "address_state"),
        "rollups_by_property_type": finalize_rollups(property_rollups, "property_type"),
        "top_high_risk_properties": top_high_risk_properties,
    }


def _serialize_csv(rows):
    if not rows:
        raise ValueError("No rows were produced for output.")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _serialize_json(payload):
    return json.dumps(payload, indent=2)


def _detail_output_key(job_id):
    return f"processed/{job_id}/detail.csv"


def _summary_output_key(job_id):
    return f"processed/{job_id}/summary.json"


def _log_event(event_name, **fields):
    print(json.dumps({"event": event_name, **fields}, sort_keys=True))


def _update_job_status(job_table, job_id, status, extra_fields=None):
    timestamp = now_iso()
    extra_fields = dict(extra_fields or {})
    lifecycle_timestamp_field = STATUS_TIMESTAMP_FIELDS.get(status)
    if lifecycle_timestamp_field and lifecycle_timestamp_field not in extra_fields:
        extra_fields[lifecycle_timestamp_field] = timestamp

    expression_names = {"#status": "status", "#updated_at": "updated_at"}
    expression_values = to_dynamo_value({
        ":status": status,
        ":updated_at": timestamp,
    })
    update_fragments = ["#status = :status", "#updated_at = :updated_at"]

    for field_name, value in extra_fields.items():
        name_token = f"#{field_name}"
        value_token = f":{field_name}"
        expression_names[name_token] = field_name
        expression_values[value_token] = to_dynamo_value(value)
        update_fragments.append(f"{name_token} = {value_token}")

    job_table.update_item(
        Key={"job_id": job_id},
        UpdateExpression="SET " + ", ".join(update_fragments),
        ExpressionAttributeNames=expression_names,
        ExpressionAttributeValues=expression_values,
    )


def _start_output_crawler(glue_client, crawler_name):
    try:
        glue_client.start_crawler(Name=crawler_name)
        return "started"
    except glue_client.exceptions.CrawlerRunningException:
        return "already_running"
    except Exception:
        return "start_failed"


def _write_result_index(result_table, job_id, rows):
    with result_table.batch_writer() as batch:
        for index, row in enumerate(rows, start=1):
            batch.put_item(
                Item=to_dynamo_value(
                    {
                        "job_id": job_id,
                        "result_id": f"{index:06d}#{row['property_id']}",
                        "property_id": row["property_id"],
                        "address_state": row["address_state"],
                        "property_type": row["property_type"],
                        "loan_amount": row["loan_amount"],
                        "appraised_value": row["appraised_value"],
                        "fico": row["fico"],
                        "ltv": row["ltv"],
                        "risk_score": row["risk_score"],
                        "risk_flag": row["risk_flag"],
                        "driver_reason": row["driver_reason"],
                        "estimated_equity": row["estimated_equity"],
                    }
                )
            )


def _process_job(message, s3_client, glue_client, job_table, result_table, output_bucket):
    job_id = message["job_id"]
    input_bucket = message["input_bucket"]
    input_key = message["input_key"]
    scenario_id = message.get("scenario_id") or DEFAULT_SCENARIO["scenario_id"]

    _log_event(
        "job_started",
        job_id=job_id,
        input_bucket=input_bucket,
        input_key=input_key,
        scenario_id=scenario_id,
    )
    _update_job_status(
        job_table,
        job_id,
        "PROCESSING",
        {
            "input_bucket": input_bucket,
            "input_key": input_key,
            "scenario_id": scenario_id,
        },
    )

    schema = _load_glue_schema(
        glue_client,
        os.environ["GLUE_DATABASE_NAME"],
        os.environ["GLUE_RAW_TABLE_NAME"],
    )
    _log_event(
        "schema_loaded",
        job_id=job_id,
        columns=[column_name for column_name, _ in schema],
        column_count=len(schema),
    )
    object_response = s3_client.get_object(Bucket=input_bucket, Key=input_key)
    csv_text = object_response["Body"].read().decode("utf-8")
    typed_rows = _typed_rows(csv_text, schema)
    _log_event("input_loaded", job_id=job_id, total_rows=len(typed_rows))

    processed_rows = []
    for row in typed_rows:
        metrics = calculate_property_metrics(row, DEFAULT_SCENARIO)
        _log_event(
            "processing_row",
            job_id=job_id,
            property_id=row["property_id"],
            ltv=metrics["ltv"],
            fico=row["fico"],
            risk_flag=metrics["risk_flag"],
            risk_score=metrics["risk_score"],
        )
        processed_rows.append({**row, **metrics})

    detail_output_key = _detail_output_key(job_id)
    summary_output_key = _summary_output_key(job_id)
    summary = build_summary(job_id, scenario_id, processed_rows)

    s3_client.put_object(
        Bucket=output_bucket,
        Key=detail_output_key,
        Body=_serialize_csv(processed_rows).encode("utf-8"),
        ContentType="text/csv",
        Metadata={"job_id": job_id, "scenario_id": scenario_id},
    )
    s3_client.put_object(
        Bucket=output_bucket,
        Key=summary_output_key,
        Body=_serialize_json(summary).encode("utf-8"),
        ContentType="application/json",
        Metadata={"job_id": job_id, "scenario_id": scenario_id},
    )
    _log_event(
        "outputs_written",
        job_id=job_id,
        output_bucket=output_bucket,
        detail_output_key=detail_output_key,
        summary_output_key=summary_output_key,
    )

    _write_result_index(result_table, job_id, processed_rows)
    crawler_status = _start_output_crawler(
        glue_client,
        os.environ["GLUE_OUTPUT_CRAWLER_NAME"],
    )
    _log_event(
        "crawler_invoked",
        job_id=job_id,
        crawler_name=os.environ["GLUE_OUTPUT_CRAWLER_NAME"],
        crawler_status=crawler_status,
    )

    _update_job_status(
        job_table,
        job_id,
        "COMPLETED",
        {
            "output_bucket": output_bucket,
            "detail_output_key": detail_output_key,
            "summary_output_key": summary_output_key,
            "crawler_status": crawler_status,
            "summary_excerpt": {
                "total_records": summary["total_records"],
                "average_risk_score": summary["average_risk_score"],
                "high_risk_count": summary["high_risk_count"],
                "counts_by_risk_flag": summary["counts_by_risk_flag"],
            },
        },
    )
    _log_event(
        "job_completed",
        job_id=job_id,
        total_rows=summary["total_records"],
        high_risk_count=summary["high_risk_count"],
        average_risk_score=summary["average_risk_score"],
        crawler_status=crawler_status,
    )

    return {
        "job_id": job_id,
        "scenario_id": scenario_id,
        "detail_output_key": detail_output_key,
        "summary_output_key": summary_output_key,
        "crawler_status": crawler_status,
    }


def lambda_handler(event, context):
    s3_client = _get_s3_client()
    glue_client = _get_glue_client()
    dynamodb = _get_dynamodb_resource()

    job_table = dynamodb.Table(os.environ["RISK_JOB_TABLE_NAME"])
    result_table = dynamodb.Table(os.environ["RESULT_INDEX_TABLE_NAME"])
    output_bucket = os.environ["OUTPUT_BUCKET_NAME"]

    results = []
    for record in event.get("Records", []):
        message = json.loads(record["body"])
        try:
            results.append(
                _process_job(
                    message,
                    s3_client,
                    glue_client,
                    job_table,
                    result_table,
                    output_bucket,
                )
            )
        except Exception as error:
            _update_job_status(
                job_table,
                message["job_id"],
                "FAILED",
                {
                    "failure_reason": str(error),
                },
            )
            _log_event(
                "job_failed",
                job_id=message["job_id"],
                error=str(error),
            )
            raise

    return {"statusCode": 200, "body": json.dumps({"results": results})}
