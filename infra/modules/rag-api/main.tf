locals {
  function_name = "${var.name_prefix}-query"
}

data "aws_iam_policy_document" "query" {
  statement {
    sid       = "InvokeModels"
    actions   = ["bedrock:InvokeModel"]
    resources = var.bedrock_model_arns
  }
}

module "function" {
  source = "../python-lambda"

  function_name                  = local.function_name
  description                    = "Retrieval-augmented answers for POST /query"
  source_dir                     = var.source_dir
  handler                        = "evalgate_rag.handlers.query.handler"
  memory_size                    = var.memory_size
  timeout                        = var.timeout
  reserved_concurrent_executions = var.reserved_concurrent_executions
  log_retention_days             = var.log_retention_days

  environment_variables = merge(var.vector_store.lambda_environment, {
    PIPELINE_CONFIG = var.pipeline_config_json
    PRICING_CONFIG  = var.pricing_config_json
    ENVIRONMENT     = var.environment
    LOG_LEVEL       = "INFO"
  })

  inline_policies = {
    bedrock     = data.aws_iam_policy_document.query.json
    vector-read = var.vector_store.read_policy_json
  }

  tags = var.tags
}

# --- HTTP API -----------------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "access" {
  name              = "/aws/apigateway/${var.name_prefix}-api"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

resource "aws_apigatewayv2_api" "this" {
  name          = "${var.name_prefix}-api"
  protocol_type = "HTTP"
  description   = "Eval-gated RAG query API"

  dynamic "cors_configuration" {
    for_each = length(var.cors_allow_origins) > 0 ? [1] : []
    content {
      allow_origins = var.cors_allow_origins
      allow_methods = ["POST", "OPTIONS"]
      allow_headers = ["content-type", "authorization", "x-amz-date", "x-amz-security-token", "x-amz-content-sha256"]
      max_age       = 300
    }
  }

  tags = var.tags
}

resource "aws_apigatewayv2_integration" "query" {
  api_id                 = aws_apigatewayv2_api.this.id
  integration_type       = "AWS_PROXY"
  integration_uri        = module.function.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}

resource "aws_apigatewayv2_route" "query" {
  api_id             = aws_apigatewayv2_api.this.id
  route_key          = "POST /query"
  target             = "integrations/${aws_apigatewayv2_integration.query.id}"
  authorization_type = var.authorization_type
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = var.throttling_burst_limit
    throttling_rate_limit  = var.throttling_rate_limit
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.access.arn
    format = jsonencode({
      requestId        = "$context.requestId"
      ip               = "$context.identity.sourceIp"
      caller           = "$context.identity.caller"
      requestTime      = "$context.requestTime"
      routeKey         = "$context.routeKey"
      status           = "$context.status"
      responseLength   = "$context.responseLength"
      latencyMs        = "$context.responseLatency"
      integrationError = "$context.integrationErrorMessage"
    })
  }

  tags = var.tags
}

resource "aws_lambda_permission" "api" {
  statement_id  = "AllowApiGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = module.function.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.this.execution_arn}/*/*/query"
}
