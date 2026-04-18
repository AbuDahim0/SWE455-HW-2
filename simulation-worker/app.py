"""
maas-hw2 simulation worker Lambda.

Contract:
  - Triggered by EventBridge rule maas-hw2-pi-requested on bus maas-hw2-bus.
  - Event detail: {"job_id": "...", "total_points": N, "submitted_at": "..."}
  - Runs the Monte Carlo estimator and writes one row to DynamoDB.

Environment variables:
  TABLE_NAME  DynamoDB table name (e.g. "maas-hw2-results")

IAM required:
  dynamodb:PutItem  on the results table
  logs:CreateLogStream, logs:PutLogEvents  (AWSLambdaBasicExecutionRole)
"""
import os
import random
import time
from datetime import datetime, timezone
from decimal import Decimal

import boto3

TABLE_NAME = os.environ["TABLE_NAME"]
table = boto3.resource("dynamodb").Table(TABLE_NAME)


def estimate_pi(n):
    inside_circle = 0
    for _ in range(n):
        x, y = random.uniform(-1, 1), random.uniform(-1, 1)
        if x**2 + y**2 <= 1:
            inside_circle += 1
    return (4 * inside_circle) / n


def handler(event, context):
    detail = event["detail"]
    job_id = detail["job_id"]
    total_points = int(detail["total_points"])

    t0 = time.time()
    pi_estimate = estimate_pi(total_points)
    duration_s = time.time() - t0

    item = {
        "job_id": job_id,
        "total_points": total_points,
        "pi_estimate": Decimal(str(pi_estimate)),
        "duration_seconds": Decimal(str(round(duration_s, 4))),
        "submitted_at": detail.get("submitted_at"),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    table.put_item(Item=item)

    print(
        f"done job_id={job_id} total_points={total_points} "
        f"pi={pi_estimate} duration_s={duration_s:.3f}"
    )
    return {
        "job_id": job_id,
        "pi_estimate": pi_estimate,
        "duration_seconds": duration_s,
    }
