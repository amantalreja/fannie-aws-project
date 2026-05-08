import argparse
from datetime import datetime, timedelta, timezone

import boto3


LAMBDA_PREFIXES = [
    "UploadInitLambda",
    "UploadFileLambda",
    "StartJobLambda",
    "CollateralWorkerLambda",
    "JobsApiLambda",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Inspect recent collateral-risk runs by reading DynamoDB job state and "
            "CloudWatch logs for the deployed AWS Lambdas."
        )
    )
    parser.add_argument("--stack-name", default="FannieAwsProjectStack")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--job-id", help="Optional job_id to focus on one run.")
    parser.add_argument("--minutes", type=int, default=30, help="How far back to search logs.")
    parser.add_argument(
        "--max-events",
        type=int,
        default=20,
        help="Maximum log events to print per Lambda.",
    )
    parser.add_argument(
        "--max-jobs",
        type=int,
        default=10,
        help="How many recent jobs to print when --job-id is not provided.",
    )
    return parser.parse_args()


def print_section(title):
    print()
    print(title)
    print("-" * len(title))


def get_stack_resources(cloudformation, stack_name):
    response = cloudformation.describe_stack_resources(StackName=stack_name)
    return response["StackResources"]


def get_stack_outputs(cloudformation, stack_name):
    response = cloudformation.describe_stacks(StackName=stack_name)
    outputs = response["Stacks"][0].get("Outputs", [])
    return {item["OutputKey"]: item["OutputValue"] for item in outputs}


def find_lambda_functions(resources):
    lambda_resources = [r for r in resources if r["ResourceType"] == "AWS::Lambda::Function"]
    found = []
    for prefix in LAMBDA_PREFIXES:
        match = next(
            (item for item in lambda_resources if item["LogicalResourceId"].startswith(prefix)),
            None,
        )
        if match:
            found.append((prefix, match["PhysicalResourceId"]))
    return found


def load_jobs(dynamodb, table_name, job_id=None, max_jobs=10):
    table = dynamodb.Table(table_name)
    if job_id:
        item = table.get_item(Key={"job_id": job_id}, ConsistentRead=True).get("Item")
        return [item] if item else []

    response = table.scan(Limit=max_jobs * 3)
    items = response.get("Items", [])
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return items[:max_jobs]


def print_jobs(jobs):
    if not jobs:
        print("No jobs found.")
        return

    for job in jobs:
        print(
            f"{job.get('job_id')} | status={job.get('status')} | "
            f"file={job.get('file_name')} | created={job.get('created_at')}"
        )
        for field in [
            "uploaded_at",
            "queued_at",
            "processing_started_at",
            "completed_at",
            "failed_at",
            "failure_reason",
        ]:
            if job.get(field):
                print(f"  {field}: {job[field]}")


def fetch_log_events(logs_client, function_name, minutes, max_events, job_id=None):
    start_time = int((datetime.now(timezone.utc) - timedelta(minutes=minutes)).timestamp() * 1000)
    log_group_name = f"/aws/lambda/{function_name}"
    paginator = logs_client.get_paginator("filter_log_events")
    events = []

    for page in paginator.paginate(logGroupName=log_group_name, startTime=start_time):
        for event in page.get("events", []):
            message = event.get("message", "").rstrip()
            if job_id and job_id not in message:
                continue
            events.append(
                {
                    "timestamp": event.get("timestamp"),
                    "message": message,
                }
            )

    events.sort(key=lambda item: item["timestamp"])
    return events[-max_events:]


def format_timestamp(timestamp_ms):
    moment = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
    return moment.isoformat()


def print_logs(logs_client, lambda_functions, minutes, max_events, job_id=None):
    for logical_name, function_name in lambda_functions:
        title = f"{logical_name} ({function_name})"
        print_section(title)
        try:
            events = fetch_log_events(
                logs_client,
                function_name,
                minutes=minutes,
                max_events=max_events,
                job_id=job_id,
            )
        except logs_client.exceptions.ResourceNotFoundException:
            print("Log group not found yet.")
            continue

        if not events:
            print("No matching log events found.")
            continue

        for event in events:
            print(f"[{format_timestamp(event['timestamp'])}] {event['message']}")


def main():
    args = parse_args()
    session = boto3.Session(region_name=args.region)
    cloudformation = session.client("cloudformation")
    logs_client = session.client("logs")
    dynamodb = session.resource("dynamodb")

    resources = get_stack_resources(cloudformation, args.stack_name)
    outputs = get_stack_outputs(cloudformation, args.stack_name)
    lambda_functions = find_lambda_functions(resources)

    print_section("Stack")
    print(f"stack_name: {args.stack_name}")
    print(f"region: {args.region}")
    print(f"api_url: {outputs.get('ApiUrl')}")

    print_section("Jobs")
    jobs = load_jobs(
        dynamodb,
        outputs["RiskJobTableName"],
        job_id=args.job_id,
        max_jobs=args.max_jobs,
    )
    print_jobs(jobs)

    print_section("Lambda Logs")
    print(
        f"Showing up to {args.max_events} recent log events per Lambda "
        f"from the last {args.minutes} minute(s)."
    )
    if args.job_id:
        print(f"Filtering to messages containing job_id: {args.job_id}")

    print_logs(
        logs_client,
        lambda_functions,
        minutes=args.minutes,
        max_events=args.max_events,
        job_id=args.job_id,
    )


if __name__ == "__main__":
    main()
