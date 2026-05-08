try:
    from api_common import (
        build_job_item,
        get_dynamodb_resource,
        get_env,
        get_request_base_url,
        json_response,
        make_upload_key,
        new_job_id,
        parse_json_body,
    )
except ImportError:  # pragma: no cover
    from lambda_code.api_common import (
        build_job_item,
        get_dynamodb_resource,
        get_env,
        get_request_base_url,
        json_response,
        make_upload_key,
        new_job_id,
        parse_json_body,
    )


def lambda_handler(event, context):
    payload = parse_json_body(event)
    file_name = payload.get("file_name")
    scenario_id = payload.get("scenario_id") or "simple-baseline"

    if not file_name:
        return json_response(
            400,
            {"message": "file_name is required."},
        )

    input_bucket = get_env("INPUT_BUCKET_NAME")
    job_table = get_dynamodb_resource().Table(get_env("RISK_JOB_TABLE_NAME"))

    job_id = new_job_id()
    object_key = make_upload_key(job_id, file_name)
    content_type = payload.get("content_type") or "text/csv"

    job_table.put_item(
        Item=build_job_item(job_id, scenario_id, input_bucket, object_key, file_name)
    )
    upload_url = f"{get_request_base_url(event)}/uploads/{job_id}/file"

    return json_response(
        200,
        {
            "job_id": job_id,
            "scenario_id": scenario_id,
            "input_bucket": input_bucket,
            "input_key": object_key,
            "upload_url": upload_url,
            "upload_method": "PUT",
            "headers": {"Content-Type": content_type},
        },
    )
