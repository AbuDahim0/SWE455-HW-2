terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.50"
    }
  }
}

provider "aws" {
  region = var.region
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  name = var.project
}

# ===================================================================
# ECR repositories — one per containerized service.
# ===================================================================
resource "aws_ecr_repository" "api" {
  name                 = "${local.name}-api-handler"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
}

resource "aws_ecr_repository" "worker" {
  name                 = "${local.name}-simulation-worker"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
}

# ===================================================================
# DynamoDB — external data store for all simulation results.
# Partition key: job_id. On-demand billing absorbs the 50-burst cleanly.
# ===================================================================
resource "aws_dynamodb_table" "results" {
  name         = "${local.name}-results"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "job_id"

  attribute {
    name = "job_id"
    type = "S"
  }
}

# ===================================================================
# EventBridge — custom bus + rule that routes events to the worker.
# Pattern matches events emitted by the API handler (source=maas.api,
# detail-type=PiEstimationRequested).
# ===================================================================
resource "aws_cloudwatch_event_bus" "bus" {
  name = "${local.name}-bus"
}

resource "aws_cloudwatch_event_rule" "pi_requested" {
  name           = "${local.name}-pi-requested"
  event_bus_name = aws_cloudwatch_event_bus.bus.name
  event_pattern = jsonencode({
    source        = ["maas.api"]
    "detail-type" = ["PiEstimationRequested"]
  })
}

resource "aws_cloudwatch_event_target" "to_worker" {
  rule           = aws_cloudwatch_event_rule.pi_requested.name
  event_bus_name = aws_cloudwatch_event_bus.bus.name
  target_id      = "worker-lambda"
  arn            = aws_lambda_function.worker.arn
}

# ===================================================================
# IAM — one role per Lambda, each with least-privilege policies.
# ===================================================================
data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ---- API handler role: put events to the custom bus + basic logging ----
resource "aws_iam_role" "api_role" {
  name               = "${local.name}-api-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "api_basic" {
  role       = aws_iam_role.api_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "api_putevents" {
  name = "${local.name}-api-putevents"
  role = aws_iam_role.api_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "events:PutEvents"
      Resource = aws_cloudwatch_event_bus.bus.arn
    }]
  })
}

# ---- Worker role: PutItem on results table + basic logging ----
resource "aws_iam_role" "worker_role" {
  name               = "${local.name}-worker-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "worker_basic" {
  role       = aws_iam_role.worker_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "worker_ddb" {
  name = "${local.name}-worker-ddb"
  role = aws_iam_role.worker_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "dynamodb:PutItem"
      Resource = aws_dynamodb_table.results.arn
    }]
  })
}

# ===================================================================
# CloudWatch log groups — explicit so retention is controlled.
# ===================================================================
resource "aws_cloudwatch_log_group" "api_lg" {
  name              = "/aws/lambda/${local.name}-api-handler"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "worker_lg" {
  name              = "/aws/lambda/${local.name}-simulation-worker"
  retention_in_days = 7
}

# ===================================================================
# Lambdas — container images from ECR.
# ===================================================================
resource "aws_lambda_function" "api" {
  function_name = "${local.name}-api-handler"
  role          = aws_iam_role.api_role.arn
  package_type  = "Image"
  image_uri     = var.api_image_uri
  timeout       = 10
  memory_size   = 256

  environment {
    variables = {
      EVENT_BUS_NAME = aws_cloudwatch_event_bus.bus.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.api_lg,
    aws_iam_role_policy.api_putevents,
    aws_iam_role_policy_attachment.api_basic,
  ]
}

resource "aws_lambda_function" "worker" {
  function_name = "${local.name}-simulation-worker"
  role          = aws_iam_role.worker_role.arn
  package_type  = "Image"
  image_uri     = var.worker_image_uri
  timeout       = var.worker_timeout_s
  memory_size   = var.worker_memory_mb

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.results.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.worker_lg,
    aws_iam_role_policy.worker_ddb,
    aws_iam_role_policy_attachment.worker_basic,
  ]
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowEventBridgeInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.worker.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.pi_requested.arn
}

# ===================================================================
# API Gateway REST API (v1) — POST /estimate_pi with Lambda proxy.
# ===================================================================
resource "aws_api_gateway_rest_api" "api" {
  name        = "${local.name}-api"
  description = "MaaS HW2 — Pi estimation REST API"

  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

resource "aws_api_gateway_resource" "estimate_pi" {
  rest_api_id = aws_api_gateway_rest_api.api.id
  parent_id   = aws_api_gateway_rest_api.api.root_resource_id
  path_part   = "estimate_pi"
}

resource "aws_api_gateway_method" "post" {
  rest_api_id   = aws_api_gateway_rest_api.api.id
  resource_id   = aws_api_gateway_resource.estimate_pi.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "lambda_proxy" {
  rest_api_id             = aws_api_gateway_rest_api.api.id
  resource_id             = aws_api_gateway_resource.estimate_pi.id
  http_method             = aws_api_gateway_method.post.http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.api.invoke_arn
}

resource "aws_api_gateway_deployment" "dep" {
  rest_api_id = aws_api_gateway_rest_api.api.id

  triggers = {
    redeploy = sha1(jsonencode([
      aws_api_gateway_resource.estimate_pi.id,
      aws_api_gateway_method.post.id,
      aws_api_gateway_integration.lambda_proxy.id,
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }

  depends_on = [aws_api_gateway_integration.lambda_proxy]
}

resource "aws_api_gateway_stage" "prod" {
  rest_api_id   = aws_api_gateway_rest_api.api.id
  deployment_id = aws_api_gateway_deployment.dep.id
  stage_name    = "prod"
}

resource "aws_lambda_permission" "allow_apigw" {
  statement_id  = "AllowAPIGWInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  # Any stage, any method on this REST API.
  source_arn = "${aws_api_gateway_rest_api.api.execution_arn}/*/*"
}
