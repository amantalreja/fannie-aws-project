# Simplified Property Risk Aggregator

This repository is now oriented around a native AWS deployment path only. The React frontend talks to API Gateway, the API Lambdas create and track jobs in DynamoDB, SQS carries the async work, the worker Lambda processes the uploaded CSV from S3, and Glue provides schema/catalog support.

## Current scoring behavior

The worker logic is intentionally simple and remains row-based.

For each row in the uploaded CSV:
- calculate `ltv = loan_amount / appraised_value * 100`
- compute a basic `risk_score`
- flag `High Risk` when `ltv > 80` and `fico < 650`

## Expected CSV columns

- `property_id`
- `address_state`
- `property_type`
- `appraised_value`
- `loan_amount`
- `fico`

## Deploy the AWS backend

From the repo root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
cdk synth
cdk deploy
```

Capture the `ApiUrl` stack output after deploy.

## Run the frontend against API Gateway

```bash
cd frontend
npm install
cp .env.example .env
```

Set `VITE_API_BASE_URL` in `frontend/.env` to the deployed `ApiUrl`, then run:

```bash
npm run dev
```

The frontend runs at:

```text
http://localhost:4173
```

## Generate a sample upload file

Generate a 50-row sample CSV:

```bash
python3 generate_sample_tape.py
```

This creates:

- `sample_data/sample_property_tape.csv`

Upload that file through the React UI after the backend is deployed.

## API contract used by the frontend

- `GET /scenarios`
- `POST /uploads/init`
- `POST /jobs/{job_id}/start`
- `GET /jobs`
- `GET /jobs/{job_id}`
- `GET /jobs/{job_id}/summary`
- `GET /jobs/{job_id}/results`

## Observability and job tracking

The worker Lambda now emits structured JSON logs to CloudWatch for major milestones such as:
- `job_started`
- `schema_loaded`
- `input_loaded`
- `processing_row`
- `outputs_written`
- `crawler_invoked`
- `job_completed`
- `job_failed`

The `RiskJobTable` tracks the job lifecycle with explicit states and timestamps:
- `QUEUED` with `queued_at`
- `PROCESSING` with `processing_started_at`
- `COMPLETED` with `completed_at`
- `FAILED` with `failed_at`

## Validation

Backend tests:

```bash
.venv/bin/python -m pytest -q
```

Frontend tests:

```bash
cd frontend
npm test
```

Frontend build:

```bash
cd frontend
npm run build
```
