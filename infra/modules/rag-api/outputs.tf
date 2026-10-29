output "api_id" {
  description = "HTTP API ID."
  value       = aws_apigatewayv2_api.this.id
}

output "api_endpoint" {
  description = "Base URL of the API."
  value       = aws_apigatewayv2_api.this.api_endpoint
}

output "query_url" {
  description = "Full URL for POST /query (pass to `evalgate run --api-url`)."
  value       = "${aws_apigatewayv2_api.this.api_endpoint}/query"
}

output "execution_arn" {
  description = "Execution ARN, used to grant `execute-api:Invoke` to callers when auth is AWS_IAM."
  value       = aws_apigatewayv2_api.this.execution_arn
}

output "stage_name" {
  description = "Stage name."
  value       = aws_apigatewayv2_stage.default.name
}

output "function_name" {
  description = "Query function name."
  value       = module.function.function_name
}

output "role_arn" {
  description = "Query function execution role ARN."
  value       = module.function.role_arn
}

output "log_group_name" {
  description = "Query function log group."
  value       = module.function.log_group_name
}
