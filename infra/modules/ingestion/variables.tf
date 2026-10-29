variable "name_prefix" {
  description = "Prefix for resource names, e.g. `evalgate-dev`."
  type        = string
}

variable "environment" {
  description = "Environment name passed to the function for metric dimensions."
  type        = string
}

variable "source_dir" {
  description = "Directory packaged as the Lambda deployment zip."
  type        = string
}

variable "pipeline_config_json" {
  description = "Serialised pipeline configuration (config/pipeline.yaml as JSON)."
  type        = string
}

variable "vector_store" {
  description = "Vector-store module contract (`lambda_environment` and `write_policy_json`)."
  type = object({
    lambda_environment = map(string)
    write_policy_json  = string
  })
}

variable "bedrock_model_arns" {
  description = "Bedrock model / inference profile ARNs the function may invoke (the embedding model)."
  type        = list(string)
}

variable "documents_prefix" {
  description = "Key prefix that triggers ingestion. Manifests are written outside this prefix."
  type        = string
  default     = "docs/"
}

variable "manifest_prefix" {
  description = "Key prefix for per-document chunk manifests."
  type        = string
  default     = "manifests/"
}

variable "memory_size" {
  description = "Ingestion function memory (MB)."
  type        = number
  default     = 1024
}

variable "timeout" {
  description = "Ingestion function timeout (seconds)."
  type        = number
  default     = 300
}

variable "reserved_concurrent_executions" {
  description = "Caps parallel ingestion so bulk uploads cannot exhaust Bedrock quotas. -1 means unreserved."
  type        = number
  default     = 5
}

variable "max_retry_attempts" {
  description = "Asynchronous retry attempts before an event is sent to the dead-letter queue."
  type        = number
  default     = 2
}

variable "noncurrent_version_expiration_days" {
  description = "Days after which non-current document versions are deleted."
  type        = number
  default     = 30
}

variable "force_destroy" {
  description = "Allow destroying the documents bucket while it still contains objects."
  type        = bool
  default     = false
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention."
  type        = number
  default     = 30
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
