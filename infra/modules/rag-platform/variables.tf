variable "name_prefix" {
  description = "Prefix for every resource name, e.g. `evalgate-dev`. Lowercase letters, digits and hyphens."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,20}$", var.name_prefix))
    error_message = "name_prefix must be 3-21 characters of lowercase letters, digits and hyphens."
  }
}

variable "environment" {
  description = "Environment name (dev, prod, ...)."
  type        = string
}

variable "vector_store_backend" {
  description = "Vector store implementation: `s3vectors` (default, no idle cost) or `opensearch`."
  type        = string
  default     = "s3vectors"

  validation {
    condition     = contains(["s3vectors", "opensearch"], var.vector_store_backend)
    error_message = "vector_store_backend must be s3vectors or opensearch."
  }
}

variable "pipeline_config_path" {
  description = "Path to the pipeline configuration. Defaults to the repository's config/pipeline.yaml, the same file the eval gate tests."
  type        = string
  default     = null
}

variable "pricing_config_path" {
  description = "Path to the price table. Defaults to the repository's config/pricing.yaml."
  type        = string
  default     = null
}

variable "source_dir" {
  description = "Python source directory packaged into the functions. Defaults to the repository's src/."
  type        = string
  default     = null
}

variable "api_authorization_type" {
  description = "`AWS_IAM` (SigV4) or `NONE` (demo only)."
  type        = string
  default     = "AWS_IAM"
}

variable "api_throttling_burst_limit" {
  description = "HTTP API burst limit."
  type        = number
  default     = 20
}

variable "api_throttling_rate_limit" {
  description = "HTTP API steady-state requests per second."
  type        = number
  default     = 10
}

variable "cors_allow_origins" {
  description = "Allowed CORS origins for the API. Empty disables CORS."
  type        = list(string)
  default     = []
}

variable "query_reserved_concurrency" {
  description = "Reserved concurrency of the query function (spend guard rail). -1 means unreserved."
  type        = number
  default     = 10
}

variable "ingest_reserved_concurrency" {
  description = "Reserved concurrency of the ingestion function. -1 means unreserved."
  type        = number
  default     = 5
}

variable "opensearch_standby_replicas" {
  description = "Standby replicas for the OpenSearch Serverless backend (`ENABLED` or `DISABLED`)."
  type        = string
  default     = "DISABLED"
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for all log groups."
  type        = number
  default     = 30
}

variable "force_destroy" {
  description = "Allow `terraform destroy` to delete buckets that still contain data (dev only)."
  type        = bool
  default     = false
}

variable "alarm_email" {
  description = "Optional email for alarm notifications."
  type        = string
  default     = null
}

variable "latency_p95_threshold_ms" {
  description = "p95 query latency alarm threshold in milliseconds."
  type        = number
  default     = 8000
}

variable "daily_estimated_cost_threshold_usd" {
  description = "Alarm threshold for the summed per-request cost estimate over 24 hours."
  type        = number
  default     = 5
}

variable "monthly_budget_usd" {
  description = "Optional AWS Budgets monthly limit. Null disables the budget."
  type        = number
  default     = null
}

variable "cost_allocation_tag" {
  description = "Cost-allocation tag used by the budget filter; should match a provider default tag."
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
  description = "Extra tags for every resource (provider default_tags are applied as well)."
  type        = map(string)
  default     = {}
}
