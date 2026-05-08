import json

from botocore.exceptions import ClientError

from lambda_code import api_start_job_handler, api_upload_file_handler, api_upload_init_handler


class FakeTable:
    def __init__(self, item=None):
        self.item = item
        self.items = []
        self.updated = None

    def get_item(self, **kwargs):
        if self.item is None:
            return {}
        return {"Item": self.item}

    def put_item(self, Item):
        self.items.append(Item)
        self.item = Item

    def update_item(self, **kwargs):
        self.updated = kwargs
        values = kwargs["ExpressionAttributeValues"]
        for key, value in values.items():
            if not key.startswith(":"):
                continue
            self.item[key[1:]] = value


class FakeDynamo:
    def __init__(self, tables):
        self.tables = tables

    def Table(self, name):
        return self.tables[name]


class FakeS3Client:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        self.objects[(kwargs["Bucket"], kwargs["Key"])] = kwargs

    def head_object(self, **_kwargs):
        return {"ContentLength": 1234, "ETag": '"abc123"'}


class MissingObjectS3Client:
    def head_object(self, **_kwargs):
        raise ClientError(
            {"Error": {"Code": "404", "Message": "Not Found"}},
            "HeadObject",
        )


class FakeSqsClient:
    def __init__(self):
        self.messages = []

    def send_message(self, **kwargs):
        self.messages.append(kwargs)


def test_upload_init_creates_pending_job_and_upload_url(monkeypatch):
    job_table = FakeTable()
    fake_dynamo = FakeDynamo(
        {
            "job-table": job_table,
        }
    )

    monkeypatch.setattr(
        api_upload_init_handler,
        "get_env",
        lambda name: {
            "INPUT_BUCKET_NAME": "input-bucket",
            "RISK_JOB_TABLE_NAME": "job-table",
        }[name],
    )
    monkeypatch.setattr(api_upload_init_handler, "get_dynamodb_resource", lambda: fake_dynamo)
    monkeypatch.setattr(api_upload_init_handler, "new_job_id", lambda: "job-123")

    response = api_upload_init_handler.lambda_handler(
        {
            "body": json.dumps({"file_name": "portfolio.csv"}),
            "headers": {
                "host": "api.example.com",
                "x-forwarded-proto": "https",
            },
            "requestContext": {"stage": "prod"},
        },
        None,
    )

    payload = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert payload["job_id"] == "job-123"
    assert payload["scenario_id"] == "simple-baseline"
    assert payload["input_key"] == "uploads/job-123/portfolio.csv"
    assert payload["upload_url"] == "https://api.example.com/prod/uploads/job-123/file"
    assert job_table.item["status"] == "UPLOAD_PENDING"


def test_upload_file_stores_csv_in_s3_and_marks_job_uploaded(monkeypatch):
    job_table = FakeTable(
        item={
            "job_id": "job-123",
            "status": "UPLOAD_PENDING",
            "input_bucket": "input-bucket",
            "input_key": "uploads/job-123/input.csv",
            "scenario_id": "simple-baseline",
            "file_name": "input.csv",
        }
    )
    fake_dynamo = FakeDynamo({"job-table": job_table})
    fake_s3 = FakeS3Client()

    monkeypatch.setattr(
        api_upload_file_handler,
        "get_env",
        lambda name: {
            "RISK_JOB_TABLE_NAME": "job-table",
        }[name],
    )
    monkeypatch.setattr(api_upload_file_handler, "get_dynamodb_resource", lambda: fake_dynamo)
    monkeypatch.setattr(api_upload_file_handler, "get_s3_client", lambda: fake_s3)

    response = api_upload_file_handler.lambda_handler(
        {
            "pathParameters": {"job_id": "job-123"},
            "headers": {"content-type": "text/csv"},
            "body": "property_id,address_state,property_type,appraised_value,loan_amount,fico\nPROP-1,FL,condo,500000,430000,620\n",
            "isBase64Encoded": False,
        },
        None,
    )

    payload = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert payload["job"]["status"] == "UPLOADED"
    assert payload["job"]["uploaded_at"]
    stored = fake_s3.objects[("input-bucket", "uploads/job-123/input.csv")]
    assert stored["ContentType"] == "text/csv"


def test_start_job_validates_object_and_queues_message(monkeypatch):
    job_table = FakeTable(
        item={
            "job_id": "job-123",
            "status": "UPLOAD_PENDING",
            "input_bucket": "input-bucket",
            "input_key": "uploads/job-123/input.csv",
            "scenario_id": "baseline",
            "file_name": "input.csv",
        }
    )
    fake_dynamo = FakeDynamo({"job-table": job_table})
    fake_sqs = FakeSqsClient()

    monkeypatch.setattr(
        api_start_job_handler,
        "get_env",
        lambda name: {
            "RISK_JOB_TABLE_NAME": "job-table",
            "PROCESSING_QUEUE_URL": "https://sqs.example/queue",
        }[name],
    )
    monkeypatch.setattr(api_start_job_handler, "get_dynamodb_resource", lambda: fake_dynamo)
    monkeypatch.setattr(api_start_job_handler, "get_s3_client", lambda: FakeS3Client())
    monkeypatch.setattr(api_start_job_handler, "get_sqs_client", lambda: fake_sqs)

    response = api_start_job_handler.lambda_handler(
        {"pathParameters": {"job_id": "job-123"}},
        None,
    )

    payload = json.loads(response["body"])
    assert response["statusCode"] == 202
    assert payload["job"]["status"] == "QUEUED"
    assert payload["job"]["queued_at"]
    assert fake_sqs.messages[0]["QueueUrl"] == "https://sqs.example/queue"


def test_start_job_returns_conflict_when_uploaded_object_is_missing(monkeypatch):
    job_table = FakeTable(
        item={
            "job_id": "job-123",
            "status": "UPLOAD_PENDING",
            "input_bucket": "input-bucket",
            "input_key": "uploads/job-123/input.csv",
            "scenario_id": "baseline",
            "file_name": "input.csv",
        }
    )
    fake_dynamo = FakeDynamo({"job-table": job_table})

    monkeypatch.setattr(
        api_start_job_handler,
        "get_env",
        lambda name: {
            "RISK_JOB_TABLE_NAME": "job-table",
            "PROCESSING_QUEUE_URL": "https://sqs.example/queue",
        }[name],
    )
    monkeypatch.setattr(api_start_job_handler, "get_dynamodb_resource", lambda: fake_dynamo)
    monkeypatch.setattr(api_start_job_handler, "get_s3_client", lambda: MissingObjectS3Client())

    response = api_start_job_handler.lambda_handler(
        {"pathParameters": {"job_id": "job-123"}},
        None,
    )

    payload = json.loads(response["body"])
    assert response["statusCode"] == 409
    assert "not found in S3" in payload["message"]
