"""
maas-hw2 API handler Lambda.

Contract:
  - Invoked by API Gateway REST API (POST /estimate_pi) via Lambda proxy.
  - Request body: {"total_points": N}
  - Emits a single EventBridge event to the maas-hw2-bus.
  - Returns HTTP 202 Accepted with a generated job_id immediately.

Environment variables:
  EVENT_BUS_NAME  name of the EventBridge custom bus (e.g. "maas-hw2-bus")

IAM required:
  events:PutEvents  on the custom bus
  logs:CreateLogStream, logs:PutLogEvents  (AWSLambdaBasicExecutionRole)
"""
import json
import os
import uuid
from datetime import datetime, timezone

import boto3

EVENT_BUS_NAME = os.environ["EVENT_BUS_NAME"]
events = boto3.client("events")


def _response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
        total_points = int(body["total_points"])
        if total_points <= 0:
            raise ValueError("total_points must be a positive integer")
    except (KeyError, ValueError, TypeError) as e:
        return _response(400, {"error": str(e)})

    job_id = str(uuid.uuid4())
    detail = {
        "job_id": job_id,
        "total_points": total_points,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    events.put_events(Entries=[{
        "Source": "maas.api",
        "DetailType": "PiEstimationRequested",
        "EventBusName": EVENT_BUS_NAME,
        "Detail": json.dumps(detail),
    }])

    print(f"accepted job_id={job_id} total_points={total_points}")
    return _response(202, {"job_id": job_id, "status": "accepted"})
