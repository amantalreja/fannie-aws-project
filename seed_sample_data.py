import argparse
import csv
import io
import json
from uuid import uuid4

import boto3


DEFAULT_ROWS = [
    {
        "property_id": "PROP-1001",
        "address_state": "CA",
        "property_type": "single_family",
        "appraised_value": 610000,
        "loan_amount": 402500,
        "fico": 742,
    },
    {
        "property_id": "PROP-1002",
        "address_state": "FL",
        "property_type": "condo",
        "appraised_value": 525000,
        "loan_amount": 438000,
        "fico": 620,
    },
    {
        "property_id": "PROP-1003",
        "address_state": "TX",
        "property_type": "multi_family",
        "appraised_value": 710000,
        "loan_amount": 465500,
        "fico": 708,
    },
]


def _csv_body(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=[
            "property_id",
            "address_state",
            "property_type",
            "appraised_value",
            "loan_amount",
            "fico",
        ],
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def seed_sample_data(input_bucket, job_table_name=None):
    s3_client = boto3.client("s3")
    dynamodb = boto3.resource("dynamodb")

    job_id = f"job-seed-{uuid4().hex[:12]}"
    input_key = f"uploads/{job_id}/sample-property-tape.csv"
    s3_client.put_object(
        Bucket=input_bucket,
        Key=input_key,
        Body=_csv_body(DEFAULT_ROWS).encode("utf-8"),
        ContentType="text/csv",
    )

    if job_table_name:
        job_table = dynamodb.Table(job_table_name)
        job_table.put_item(
            Item={
                "job_id": job_id,
                "scenario_id": "simple-baseline",
                "status": "UPLOADED",
                "input_bucket": input_bucket,
                "input_key": input_key,
                "file_name": "sample-property-tape.csv",
            }
        )

    return {
        "scenario_id": "simple-baseline",
        "job_id": job_id,
        "input_bucket": input_bucket,
        "input_key": input_key,
        "row_count": len(DEFAULT_ROWS),
        "job_seeded": bool(job_table_name),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Upload a simple sample tape and optionally create a job row."
    )
    parser.add_argument("--input-bucket", required=True, help="Input S3 bucket name")
    parser.add_argument(
        "--job-table-name",
        help="Optional risk job table name for seeding an uploaded job record",
    )
    args = parser.parse_args()

    result = seed_sample_data(
        input_bucket=args.input_bucket,
        job_table_name=args.job_table_name,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
