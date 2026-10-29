variable "name_prefix" {
  description = "Prefix for resource names, e.g. `evalgate-dev`."
  type        = string
}

variable "environment" {
  description = "Environment name; matches the `Environment` dimension of the custom metrics."
  type        = string
}

variable "metric_namespace" {
  description = "CloudWatch namespace of the embedded-metric-format metrics emitted by the functions."
  type        = string
  default     = "EvalGateRAG"
}

variable "query_function_name" {
  description = "Query Lambda function name."
  type        = string
}

variable "ingest_function_name" {
  description = "Ingestion Lambda function name."
  type        = string
}

variable "api_id" {
  description = "HTTP API ID."
  type        = string
}

variable "api_stage" {
  description = "HTTP API stage name."
  type        = string
  default     = "$default"
}

variable "dlq_name" {
  description = "Ingestion dead-letter queue name."
  type        = string
}

variable "alarm_email" {
  description = "Optional email subscribed to the alarm topic (requires confirmation). Null disables it."
  type        = string
  default     = null
}

variable "latency_p95_threshold_ms" {
  description = "Alarm when p95 end-to-end query latency exceeds this many milliseconds."
  type        = number
  default     = 8000
}

variable "daily_estimated_cost_threshold_usd" {
  description = "Alarm when the summed per-request cost estimate over 24 hours exceeds this value."
  type        = number
  default     = 5
}

variable "monthly_budget_usd" {
  description = "Optional AWS Budgets monthly limit filtered on the cost-allocation tag. Null disables it."
  type        = number
  default     = null
}

variable "cost_allocation_tag" {
  description = "Cost-allocation tag (key and value) used by the budget filter. Activate the key in Billing first."
  type = object({
    key   = string
    value = string
  })
  default = {
    key   = "Project"
    value = "evalgate-rag"
  }
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
