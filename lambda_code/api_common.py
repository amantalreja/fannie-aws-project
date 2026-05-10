import base64
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import boto3


def get_s3_client():
    return boto3.client("s3")


def get_sqs_client():
    return boto3.client("sqs")


def get_dynamodb_resource():
    return boto3.resource("dynamodb")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def ttl_epoch(days=30):
    return int((datetime.now(timezone.utc).timestamp()) + (days * 24 * 60 * 60))


def json_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "*",
            "Access-Control-Allow-Methods": "*",
        },
        "body": json.dumps(to_plain_json(body)),
    }


def parse_json_body(event):
    raw_body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")
    return json.loads(raw_body)


def to_plain_json(value):
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, dict):
        return {key: to_plain_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_plain_json(item) for item in value]
    return value


def to_dynamo_value(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: to_dynamo_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_dynamo_value(item) for item in value]
    return value


def new_job_id():
    return f"job-{uuid4().hex[:20]}"


def make_upload_key(job_id, file_name):
    safe_name = file_name.rsplit("/", 1)[-1] or "input.csv"
    return f"uploads/{job_id}/{safe_name}"


def encode_cursor(last_evaluated_key):
    if not last_evaluated_key:
        return None
    raw = json.dumps(to_plain_json(last_evaluated_key)).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def decode_cursor(cursor):
    if not cursor:
        return None
    raw = base64.urlsafe_b64decode(cursor.encode("utf-8")).decode("utf-8")
    return json.loads(raw)


def build_job_item(job_id, scenario_id, input_bucket, input_key, file_name):
    timestamp = now_iso()
    return {
        "job_id": job_id,
        "scenario_id": scenario_id,
        "status": "UPLOAD_PENDING",
        "input_bucket": input_bucket,
        "input_key": input_key,
        "file_name": file_name,
        "created_at": timestamp,
        "updated_at": timestamp,
        "expires_at": ttl_epoch(),
    }


def get_request_base_url(event):
    headers = {str(key).lower(): value for key, value in (event.get("headers") or {}).items()}
    protocol = headers.get("x-forwarded-proto", "https")
    host = headers.get("host", "")
    stage = (event.get("requestContext") or {}).get("stage", "")
    if not host:
        return ""
    if stage:
        return f"{protocol}://{host}/{stage}"
    return f"{protocol}://{host}"


def generate_download_url(bucket_name, object_key, expires_in=3600):
    if not bucket_name or not object_key:
        return None
    return get_s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket_name, "Key": object_key},
        ExpiresIn=expires_in,
    )


def get_env(name):
    return os.environ[name]
