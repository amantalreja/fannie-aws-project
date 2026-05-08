import json

from botocore.exceptions import ClientError

try:
    from api_common import (
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        get_sqs_client,
        json_response,
        now_iso,
    )
except ImportError:  # pragma: no cover
    from lambda_code.api_common import (
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        get_sqs_client,
        json_response,
        now_iso,
    )


STARTED_STATUSES = {"QUEUED", "PROCESSING", "COMPLETED"}


def lambda_handler(event, context):
    job_id = (event.get("pathParameters") or {}).get("job_id")
    if not job_id:
        return json_response(400, {"message": "job_id path parameter is required."})

    dynamodb = get_dynamodb_resource()
    job_table = dynamodb.Table(get_env("RISK_JOB_TABLE_NAME"))
    job_response = job_table.get_item(Key={"job_id": job_id}, ConsistentRead=True)
    job = job_response.get("Item")
    if not job:
        return json_response(404, {"message": "Job not found."})

    if job.get("status") in STARTED_STATUSES:
        return json_response(200, {"job": job, "message": "Job already started."})

    s3_client = get_s3_client()
    try:
        head_response = s3_client.head_object(
            Bucket=job["input_bucket"],
            Key=job["input_key"],
        )
    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code", "")
        if error_code in {"404", "NoSuchKey", "NotFound"}:
            return json_response(
                409,
                {
                    "message": (
                        "Uploaded file was not found in S3 for this job. "
                        "The upload likely did not complete successfully."
                    )
                },
            )
        raise

    message_body = {
        "job_id": job_id,
        "input_bucket": job["input_bucket"],
        "input_key": job["input_key"],
        "scenario_id": job["scenario_id"],
        "file_name": job.get("file_name"),
    }
    get_sqs_client().send_message(
        QueueUrl=get_env("PROCESSING_QUEUE_URL"),
        MessageBody=json.dumps(message_body),
    )

    timestamp = now_iso()
    job_table.update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET #status = :status, updated_at = :updated_at, "
            "queued_at = :queued_at, upload_size = :upload_size, upload_etag = :upload_etag"
        ),
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": "QUEUED",
            ":updated_at": timestamp,
            ":queued_at": timestamp,
            ":upload_size": head_response.get("ContentLength", 0),
            ":upload_etag": head_response.get("ETag", "").strip("\""),
        },
    )

    refreshed = job_table.get_item(Key={"job_id": job_id}, ConsistentRead=True)["Item"]
    return json_response(202, {"job": refreshed})
