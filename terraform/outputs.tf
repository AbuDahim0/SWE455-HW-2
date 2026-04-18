output "invoke_url" {
  description = "Full POST URL for submitting simulations."
  value       = "${aws_api_gateway_stage.prod.invoke_url}/estimate_pi"
}

output "rest_api_name" {
  description = "API Gateway REST API name (use as ApiName dimension in CloudWatch)."
  value       = aws_api_gateway_rest_api.api.name
}

output "api_stage_name" {
  description = "API Gateway stage name."
  value       = aws_api_gateway_stage.prod.stage_name
}

output "results_table" {
  description = "DynamoDB table storing all results."
  value       = aws_dynamodb_table.results.name
}

output "event_bus_name" {
  description = "EventBridge custom bus name."
  value       = aws_cloudwatch_event_bus.bus.name
}

output "event_rule_name" {
  description = "EventBridge rule name."
  value       = aws_cloudwatch_event_rule.pi_requested.name
}

output "api_lambda_name" {
  description = "Lambda function name for the API handler."
  value       = aws_lambda_function.api.function_name
}

output "worker_lambda_name" {
  description = "Lambda function name for the simulation worker."
  value       = aws_lambda_function.worker.function_name
}

output "api_ecr_repo_url" {
  description = "ECR repo URL for the API handler image."
  value       = aws_ecr_repository.api.repository_url
}

output "worker_ecr_repo_url" {
  description = "ECR repo URL for the simulation worker image."
  value       = aws_ecr_repository.worker.repository_url
}
