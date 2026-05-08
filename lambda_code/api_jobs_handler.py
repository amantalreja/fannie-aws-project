import json

from boto3.dynamodb.conditions import Attr, Key

try:
    from api_common import (
        decode_cursor,
        encode_cursor,
        generate_download_url,
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        json_response,
    )
except ImportError:  # pragma: no cover
    from lambda_code.api_common import (
        decode_cursor,
        encode_cursor,
        generate_download_url,
        get_dynamodb_resource,
        get_env,
        get_s3_client,
        json_response,
    )


def _get_job(job_table, job_id):
    response = job_table.get_item(Key={"job_id": job_id}, ConsistentRead=True)
    return response.get("Item")


def _list_jobs(job_table):
    response = job_table.scan()
    jobs = sorted(
        response.get("Items", []),
        key=lambda item: item.get("created_at", ""),
        reverse=True,
    )
    return json_response(200, {"jobs": jobs[:25]})


def _job_status(job_table, job_id):
    job = _get_job(job_table, job_id)
    if not job:
        return json_response(404, {"message": "Job not found."})

    artifacts = {
        "detail_download_url": generate_download_url(
            job.get("output_bucket"),
            job.get("detail_output_key"),
        ),
        "summary_download_url": generate_download_url(
            job.get("output_bucket"),
            job.get("summary_output_key"),
        ),
    }

    return json_response(200, {"job": {**job, "artifacts": artifacts}})


def _job_summary(job_table, job_id):
    job = _get_job(job_table, job_id)
    if not job:
        return json_response(404, {"message": "Job not found."})
    if not job.get("summary_output_key"):
        return json_response(409, {"message": "Summary not ready yet."})

    object_response = get_s3_client().get_object(
        Bucket=job["output_bucket"],
        Key=job["summary_output_key"],
    )
    summary = json.loads(object_response["Body"].read().decode("utf-8"))
    return json_response(200, {"summary": summary})


def _job_results(job_table, result_table, job_id, query_string):
    job = _get_job(job_table, job_id)
    if not job:
        return json_response(404, {"message": "Job not found."})

    limit = int((query_string or {}).get("limit", "25"))
    cursor = decode_cursor((query_string or {}).get("cursor"))
    risk_flag = (query_string or {}).get("risk_flag")

    query_args = {
        "KeyConditionExpression": Key("job_id").eq(job_id),
        "Limit": limit,
    }
    if cursor:
        query_args["ExclusiveStartKey"] = cursor
    if risk_flag:
        query_args["FilterExpression"] = Attr("risk_flag").eq(risk_flag)

    response = result_table.query(**query_args)
    return json_response(
        200,
        {
            "items": response.get("Items", []),
            "next_cursor": encode_cursor(response.get("LastEvaluatedKey")),
        },
    )


def lambda_handler(event, context):
    path = event.get("resource") or event.get("rawPath") or ""
    method = event.get("httpMethod") or event.get("requestContext", {}).get("http", {}).get("method")

    dynamodb = get_dynamodb_resource()
    job_table = dynamodb.Table(get_env("RISK_JOB_TABLE_NAME"))
    result_table = dynamodb.Table(get_env("RESULT_INDEX_TABLE_NAME"))
    path_parameters = event.get("pathParameters") or {}
    query_string = event.get("queryStringParameters") or {}

    if method == "GET" and path.endswith("/jobs"):
        return _list_jobs(job_table)

    job_id = path_parameters.get("job_id")
    if not job_id:
        return json_response(400, {"message": "job_id path parameter is required."})

    if method == "GET" and path.endswith("/summary"):
        return _job_summary(job_table, job_id)
    if method == "GET" and path.endswith("/results"):
        return _job_results(job_table, result_table, job_id, query_string)
    if method == "GET":
        return _job_status(job_table, job_id)

    return json_response(405, {"message": "Method not allowed."})
