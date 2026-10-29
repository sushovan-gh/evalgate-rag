variable "aws_region" {
  description = "AWS region. Must offer Bedrock (with the configured models) and S3 Vectors."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Value of the `Project` cost-allocation tag."
  type        = string
  default     = "evalgate-rag"
}

variable "environment" {
  description = "Environment name."
  type        = string
}

variable "cost_center" {
  description = "Value of the `CostCenter` tag."
  type        = string
  default     = "rag-platform"
}

variable "repository" {
  description = "Source repository recorded in the `Repository` tag."
  type        = string
  default     = "evalgate-rag"
}

variable "vector_store_backend" {
  description = "`s3vectors` or `opensearch`."
  type        = string
  default     = "s3vectors"
}

variable "api_authorization_type" {
  description = "`AWS_IAM` or `NONE`."
  type        = string
  default     = "AWS_IAM"
}

variable "alarm_email" {
  description = "Optional alarm email."
  type        = string
  default     = null
}

variable "monthly_budget_usd" {
  description = "Optional monthly budget in USD."
  type        = number
  default     = null
}

variable "daily_estimated_cost_threshold_usd" {
  description = "Daily estimated-cost alarm threshold in USD."
  type        = number
  default     = 5
}

variable "query_reserved_concurrency" {
  description = "Reserved concurrency of the query function."
  type        = number
  default     = 10
}

variable "log_retention_days" {
  description = "Log retention in days."
  type        = number
  default     = 30
}

variable "force_destroy" {
  description = "Allow destroying non-empty buckets."
  type        = bool
  default     = false
}
