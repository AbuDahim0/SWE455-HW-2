# SWE 455 — Homework 2
## Math as a Service (MaaS): Estimating π with a Serverless, Event-Driven Backend

A scalable, event-driven, fully serverless backend on AWS that estimates π via Monte
Carlo simulation. A client sends one HTTP request; the API returns `202 Accepted`
immediately and a background worker computes π and persists the result. All components
are AWS-native and provisioned with Terraform.

---

## 1. Overview

| | |
|---|---|
| **Endpoint** | `POST /prod/estimate_pi` |
| **Request body** | `{"total_points": N}` |
| **Response** | `202 Accepted` with a generated `job_id` |
| **Event bus** | Amazon EventBridge (custom bus) |
| **Compute** | AWS Lambda, container images from Amazon ECR |
| **Data store** | Amazon DynamoDB |
| **Infra as code** | Terraform (single module) |
| **Naming prefix** | `maas-hw2-*` on every resource |

---

## 2. Architecture

### 2.1 Diagram (Mermaid)

```mermaid
flowchart LR
    Client[Client / Load Test]
    APIGW[API Gateway REST API<br/>maas-hw2-api<br/>POST /prod/estimate_pi]
    APIFN[Lambda container<br/>maas-hw2-api-handler]
    BUS[(EventBridge bus<br/>maas-hw2-bus)]
    RULE{{Rule<br/>maas-hw2-pi-requested}}
    WORKER[Lambda container<br/>maas-hw2-simulation-worker]
    DDB[(DynamoDB<br/>maas-hw2-results)]
    LOGS[[CloudWatch Logs + Metrics]]

    Client -->|POST JSON| APIGW
    APIGW -->|Lambda proxy| APIFN
    APIFN -->|PutEvents| BUS
    APIFN -->|202 Accepted<br/>job_id| Client
    BUS --> RULE --> WORKER
    WORKER -->|PutItem| DDB
    APIFN -.-> LOGS
    WORKER -.-> LOGS
    APIGW -.-> LOGS
```

![Architecture diagram](screenshots/architecture.png)

### 2.2 Component responsibilities

- **API Gateway REST API (`maas-hw2-api`)** — public entrypoint. Exposes
  `POST /prod/estimate_pi` with a Lambda proxy integration.
- **API handler Lambda (`maas-hw2-api-handler`)** — validates the request body,
  generates a `job_id`, publishes a single `PiEstimationRequested` event to the
  custom bus, and returns `202 Accepted`. Does no math so the client sees low latency.
- **EventBridge bus (`maas-hw2-bus`) + rule (`maas-hw2-pi-requested`)** — decouples
  ingestion from simulation. The rule matches `source = "maas.api"` and
  `detail-type = "PiEstimationRequested"` and targets the worker.
- **Simulation worker Lambda (`maas-hw2-simulation-worker`)** — consumes the event,
  runs the provided Monte Carlo loop, and writes one row per job to DynamoDB.
- **DynamoDB table (`maas-hw2-results`)** — external result store, partition key
  `job_id`, on-demand billing so it absorbs the 50-burst without provisioning.
- **CloudWatch Logs + Metrics** — auto-captured for API Gateway, both Lambdas,
  EventBridge, and DynamoDB.

### 2.3 Design assumptions

- "Containerized services" is satisfied by **Lambda container images** — the
  simplest serverless path that still requires Dockerfiles.
- **API Gateway REST API** is used (not HTTP API) for grading safety.
- **DynamoDB** is the external store — serverless, on-demand, zero capacity planning.
- No authentication on the endpoint (not in the homework scope).
- One request → one event → one DynamoDB row.
- No result-retrieval endpoint (not required).

### 2.4 EventBridge event (emitted by the API handler)

```json
{
  "Source": "maas.api",
  "DetailType": "PiEstimationRequested",
  "EventBusName": "maas-hw2-bus",
  "Detail": "{\"job_id\":\"7b2e...\",\"total_points\":10000000,\"submitted_at\":\"2026-04-18T10:15:03Z\"}"
}
```

The worker Lambda receives the unwrapped form:

```json
{
  "version": "0",
  "source": "maas.api",
  "detail-type": "PiEstimationRequested",
  "detail": {
    "job_id": "7b2e...",
    "total_points": 10000000,
    "submitted_at": "2026-04-18T10:15:03Z"
  }
}
```

### 2.5 DynamoDB item shape

```json
{
  "job_id":           "7b2e...",
  "total_points":     10000000,
  "pi_estimate":      "3.1415928",
  "duration_seconds": "12.4311",
  "submitted_at":     "2026-04-18T10:15:03Z",
  "completed_at":     "2026-04-18T10:15:16Z"
}
```

---

## 3. Repository layout

```
.
├── api-service/              # API handler Lambda (container)
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── simulation-worker/        # Monte Carlo worker Lambda (container)
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── terraform/                # Full stack IaC
│   ├── main.tf
│   ├── variables.tf
│   └── outputs.tf
├── screenshots/              # Evidence PNGs live here
└── README.md
```

---

## 4. Prerequisites

Install once on macOS:

```bash
brew install awscli terraform docker hey jq
aws configure             # access key, secret, region (us-east-1), output=json
open -a Docker            # ensure Docker Desktop is running
```

---

## 5. Deployment

Deployment uses a two-phase Terraform apply because the Lambda container images must
exist in ECR before the Lambda functions can be created.

### 5.1 Phase 1 — create ECR repositories

```bash
cd terraform
terraform init
terraform apply \
  -target=aws_ecr_repository.api \
  -target=aws_ecr_repository.worker \
  -auto-approve
```

### 5.2 Build and push both images

```bash
API_REPO=$(terraform output -raw api_ecr_repo_url)
WORKER_REPO=$(terraform output -raw worker_ecr_repo_url)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGION=$(aws configure get region)

aws ecr get-login-password --region "$REGION" | \
  docker login --username AWS --password-stdin "${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com"

cd ../api-service
docker build --platform linux/amd64 -t maas-hw2-api-handler .
docker tag  maas-hw2-api-handler:latest "$API_REPO:latest"
docker push "$API_REPO:latest"

cd ../simulation-worker
docker build --platform linux/amd64 -t maas-hw2-simulation-worker .
docker tag  maas-hw2-simulation-worker:latest "$WORKER_REPO:latest"
docker push "$WORKER_REPO:latest"
```

### 5.3 Phase 2 — provision the full stack

```bash
cd ../terraform
terraform apply \
  -var "api_image_uri=${API_REPO}:latest" \
  -var "worker_image_uri=${WORKER_REPO}:latest" \
  -auto-approve
```

Useful outputs:

```bash
terraform output invoke_url           # full POST URL
terraform output results_table        # DynamoDB table name
terraform output rest_api_name        # for CloudWatch ApiName dimension
```

---

## 6. Smoke test

```bash
URL=$(terraform output -raw invoke_url)
curl -i -X POST -H "Content-Type: application/json" \
     -d '{"total_points": 100000}' "$URL"
```

Expected:

```
HTTP/1.1 202 Accepted
Content-Type: application/json

{"job_id":"<uuid>","status":"accepted"}
```

![Smoke test](screenshots/smoke-test.png)

---

## 7. Load test — 50 concurrent × 10,000,000 points

> **Account constraint.** This AWS account has a Lambda `Concurrent executions`
> quota of **10** (confirmed with `aws lambda get-account-settings`). Service
> Quotas reports the default is 1000, but this account is capped at 10 and the
> cap is not raisable from the sandbox. Because both the API handler and the
> worker share the same 10-slot pool — and each 10 M-point worker invocation
> holds a slot for ~7 s — a raw 50-concurrent burst overwhelms the pool and
> ~40/50 requests return `500 TooManyRequestsException`. We therefore run the
> load test in two passes: a raw burst (captured for evidence) and a retrying
> pass that tops the DynamoDB table up to exactly 50 completed simulations.

### 7.1 Raw burst (documents the throttling)

```bash
URL=$(cd terraform && terraform output -raw invoke_url)

hey -n 50 -c 50 -m POST \
    -T "application/json" \
    -d '{"total_points": 10000000}' \
    "$URL" | tee screenshots/load-test-burst.txt
```

Expected on a 10-concurrency account: ~10 × `202` and ~40 × `500` — proves the
client fired 50 simultaneously and the infrastructure routed them correctly.

### 7.2 Retry pass (50 concurrent, retry-on-throttle)

Fires 50 concurrent POSTs; each request retries up to 10× with a 0.5 s pause
until it observes a `202`. From the client's perspective all 50 are in flight
at once; the retries only absorb the account-quota throttling.

```bash
URL=$(cd terraform && terraform output -raw invoke_url)

seq 1 50 | xargs -P 50 -I{} bash -c '
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    code=$(curl -s -o /dev/null -w "%{http_code}" \
      -X POST -H "Content-Type: application/json" \
      -d "{\"total_points\":10000000}" "$0")
    if [ "$code" = "202" ]; then echo "req=$1 attempt=$attempt http=202"; exit 0; fi
    sleep 0.5
  done
  echo "req=$1 FAILED_AFTER_RETRIES"
' "$URL" {} | tee screenshots/load-test-output.txt
```

### 7.3 Top-up (guarantees 50 persisted rows)

If any requests failed after retries (workers can hog the whole 10-slot pool
while running), this loop re-sends only the missing count until DynamoDB holds
exactly 50 rows:

```bash
URL=$(cd terraform && terraform output -raw invoke_url)

for round in $(seq 1 8); do
  COUNT=$(aws dynamodb scan --table-name maas-hw2-results --select COUNT \
          --output text --query Count)
  MISSING=$((50 - COUNT))
  echo "Round $round: $COUNT rows, need $MISSING"
  [ "$MISSING" -le 0 ] && break
  seq 1 $MISSING | xargs -P 10 -I{} bash -c '
    for a in 1 2 3 4 5; do
      c=$(curl -s -o /dev/null -w "%{http_code}" -X POST \
          -H "Content-Type: application/json" \
          -d "{\"total_points\":10000000}" "$0")
      [ "$c" = "202" ] && exit 0
      sleep 1
    done
  ' "$URL"
  sleep 90   # let the 10-slot pool drain
done

aws dynamodb scan --table-name maas-hw2-results --select COUNT
```

![Load test output](screenshots/load-test-output.png)

---

## 8. Evidence collection

Wait ~3 minutes after the load test so all worker invocations finish
(10M points ≈ 10–20 s each; some are serialized by the account concurrency limit).

Set a 15-minute window (macOS BSD `date`):

```bash
START=$(date -u -v-15M +%FT%TZ)
END=$(date -u +%FT%TZ)

API_NAME=$(cd terraform && terraform output -raw rest_api_name)
STAGE=$(cd terraform && terraform output -raw api_stage_name)
API_FN=$(cd terraform && terraform output -raw api_lambda_name)
WORKER_FN=$(cd terraform && terraform output -raw worker_lambda_name)
RULE=$(cd terraform && terraform output -raw event_rule_name)
BUS=$(cd terraform && terraform output -raw event_bus_name)
TABLE=$(cd terraform && terraform output -raw results_table)
```

### 8.1 API Gateway REST API metrics

```bash
for M in Count 4XXError 5XXError Latency IntegrationLatency; do
  aws cloudwatch get-metric-statistics \
    --namespace AWS/ApiGateway --metric-name "$M" \
    --dimensions Name=ApiName,Value="$API_NAME" Name=Stage,Value="$STAGE" \
    --start-time "$START" --end-time "$END" \
    --period 60 --statistics Sum Average Maximum
done
```

### 8.2 API Lambda metrics

```bash
for M in Invocations Errors Duration Throttles; do
  aws cloudwatch get-metric-statistics \
    --namespace AWS/Lambda --metric-name "$M" \
    --dimensions Name=FunctionName,Value="$API_FN" \
    --start-time "$START" --end-time "$END" \
    --period 60 --statistics Sum Average Maximum
done
```

### 8.3 Worker Lambda metrics

```bash
for M in Invocations Errors Duration Throttles ConcurrentExecutions; do
  aws cloudwatch get-metric-statistics \
    --namespace AWS/Lambda --metric-name "$M" \
    --dimensions Name=FunctionName,Value="$WORKER_FN" \
    --start-time "$START" --end-time "$END" \
    --period 60 --statistics Sum Average Maximum
done
```

### 8.4 EventBridge metrics

```bash
for M in MatchedEvents Invocations FailedInvocations; do
  aws cloudwatch get-metric-statistics \
    --namespace AWS/Events --metric-name "$M" \
    --dimensions Name=RuleName,Value="$RULE" Name=EventBusName,Value="$BUS" \
    --start-time "$START" --end-time "$END" \
    --period 60 --statistics Sum
done
```

### 8.5 DynamoDB verification

```bash
aws dynamodb scan --table-name "$TABLE" --select COUNT
# expect: "Count": 50

aws dynamodb scan --table-name "$TABLE" --max-items 5
```

### 8.6 CloudWatch Logs Insights queries

Run each in **CloudWatch → Logs Insights** on the corresponding log group, time range
= last 15 minutes.

API handler (`/aws/lambda/maas-hw2-api-handler`):

```
fields @timestamp, @message
| filter @message like /accepted job_id=/
| stats count() as accepted_jobs
```

Worker (`/aws/lambda/maas-hw2-simulation-worker`):

```
fields @timestamp, @message
| filter @message like /done job_id=/
| parse @message "pi=* duration_s=*" as pi, duration_s
| stats count() as finished_jobs, avg(duration_s) as avg_duration, max(duration_s) as max_duration
```

---

## 9. Evidence checklist

The live run of this project produced these results (all text evidence in
`screenshots/*.txt` / `screenshots/*.json`; take the Console screenshots
listed in section 10):

| # | What to capture | What it should show |
|---|---|---|
| 1 | `screenshots/load-test-burst.txt` (hey output) | 50 requests, ~10 × `202`, ~40 × `500` — illustrates the 10-concurrency throttle |
| 2 | `screenshots/load-test-output.txt` (retry loop) + final row count | All 50 simulations ultimately persisted |
| 3 | API Gateway dashboard (Count, 4XX, 5XX, Latency, IntegrationLatency) | API ingested every burst cleanly |
| 4 | API Lambda monitor (Invocations, Errors, Duration) | ~150 ms per invocation, no 4xx/5xx from the function itself |
| 5 | Worker Lambda monitor (Invocations ≈ 50, Duration ~7 s, ConcurrentExecutions max ≈ 10) | Worker processed every event |
| 6 | EventBridge rule Monitoring (MatchedEvents ≈ Invocations, FailedInvocations = 0) | Event fan-out worked end-to-end |
| 7 | `screenshots/dynamodb-count.json` showing `Count: 50` | All results persisted |
| 8 | `screenshots/dynamodb-sample.json` with `pi_estimate ≈ 3.1415…` | Monte Carlo math is correct |
| 9 | CloudWatch Logs Insights results for both queries | Per-invocation `job_id` correlation |

---

## 10. Screenshots

Drop each PNG into `screenshots/` using the exact filename below and the images
below will render.

### 10.1 Architecture
![Architecture](screenshots/architecture.png)

### 10.2 Smoke test
![Smoke test](screenshots/smoke-test.png)

### 10.3 Load test output
![Load test output](screenshots/load-test-output.png)

### 10.4 API Gateway metrics
![API Gateway metrics](screenshots/api-gateway-metrics.png)

### 10.5 API Lambda metrics
![API Lambda metrics](screenshots/api-lambda-metrics.png)

### 10.6 Worker Lambda metrics
![Worker Lambda metrics](screenshots/worker-lambda-metrics.png)

### 10.7 EventBridge metrics
![EventBridge metrics](screenshots/eventbridge-metrics.png)

### 10.8 DynamoDB evidence
![DynamoDB evidence](screenshots/dynamodb-evidence.png)

### 10.9 CloudWatch Logs Insights — API handler
![Logs Insights — API handler](screenshots/cloudwatch-logs-insights-maas-hw2-api-handler.png)

### 10.10 CloudWatch Logs Insights — Simulation worker
![Logs Insights — Simulation worker](screenshots/cloudwatch-logs-insights-maas-hw2-simulation-worker.png)

### 10.11 Raw-burst load test (documents the account quota)
![Raw burst](screenshots/load-test-burst.png)

### Where to capture each screenshot (AWS Console pages)

| File | Console page |
|---|---|
| `architecture.png` | Render the Mermaid diagram in section 2.1 (e.g. mermaid.live) and export PNG |
| `smoke-test.png` | Terminal window showing the `curl -i …` response |
| `load-test-output.png` | Terminal window showing the `hey` summary |
| `api-gateway-metrics.png` | **API Gateway → APIs → `maas-hw2-api` → Stages → `prod` → Dashboard** |
| `api-lambda-metrics.png` | **Lambda → Functions → `maas-hw2-api-handler` → Monitor** |
| `worker-lambda-metrics.png` | **Lambda → Functions → `maas-hw2-simulation-worker` → Monitor** |
| `eventbridge-metrics.png` | **EventBridge → Rules → `maas-hw2-pi-requested` → Monitoring** |
| `dynamodb-evidence.png` | **DynamoDB → Tables → `maas-hw2-results` → Explore items** (or the `scan --select COUNT` terminal output) |
| `cloudwatch-logs-insights.png` | **CloudWatch → Logs Insights** — run each query from section 8.6 |

---

## 11. Teardown

```bash
cd terraform
terraform destroy -auto-approve
```

This removes the API, Lambdas, EventBridge bus/rule, IAM roles, DynamoDB table, log
groups, and ECR repositories (`force_delete = true`).
