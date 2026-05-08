from botocore.exceptions import ClientError

try:
    from api_common import (
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        json_response,
        now_iso,
        to_dynamo_value,
    )
except ImportError:  # pragma: no cover
    from lambda_code.api_common import (
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        json_response,
        now_iso,
        to_dynamo_value,
    )


def lambda_handler(event, context):
    job_id = (event.get("pathParameters") or {}).get("job_id")
    if not job_id:
        return json_response(400, {"message": "job_id path parameter is required."})

    body = event.get("body")
    if body in (None, ""):
        return json_response(400, {"message": "CSV file body is required."})

    if event.get("isBase64Encoded"):
        import base64

        file_bytes = base64.b64decode(body)
    else:
        file_bytes = body.encode("utf-8")

    dynamodb = get_dynamodb_resource()
    job_table = dynamodb.Table(get_env("RISK_JOB_TABLE_NAME"))
    job = job_table.get_item(Key={"job_id": job_id}, ConsistentRead=True).get("Item")
    if not job:
        return json_response(404, {"message": "Job not found."})

    if job.get("status") in {"QUEUED", "PROCESSING", "COMPLETED"}:
        return json_response(409, {"message": "Job upload can no longer be modified."})

    content_type = (
        (event.get("headers") or {}).get("content-type")
        or (event.get("headers") or {}).get("Content-Type")
        or "text/csv"
    )

    s3_client = get_s3_client()
    s3_client.put_object(
        Bucket=job["input_bucket"],
        Key=job["input_key"],
        Body=file_bytes,
        ContentType=content_type,
    )

    try:
        head_response = s3_client.head_object(Bucket=job["input_bucket"], Key=job["input_key"])
    except ClientError as error:  # pragma: no cover
        return json_response(500, {"message": f"Upload verification failed: {error}"})

    timestamp = now_iso()
    job_table.update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET #status = :status, updated_at = :updated_at, uploaded_at = :uploaded_at, "
            "upload_size = :upload_size, upload_etag = :upload_etag"
        ),
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues=to_dynamo_value(
            {
                ":status": "UPLOADED",
                ":updated_at": timestamp,
                ":uploaded_at": timestamp,
                ":upload_size": head_response.get("ContentLength", len(file_bytes)),
                ":upload_etag": head_response.get("ETag", "").strip("\""),
            }
        ),
    )

    refreshed = job_table.get_item(Key={"job_id": job_id}, ConsistentRead=True)["Item"]
    return json_response(200, {"job": refreshed})
