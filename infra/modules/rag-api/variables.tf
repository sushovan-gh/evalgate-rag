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

variable "pricing_config_json" {
  description = "Serialised price table (config/pricing.yaml as JSON) used for per-request cost metrics."
  type        = string
}

variable "vector_store" {
  description = "Vector-store module contract (`lambda_environment` and `read_policy_json`)."
  type = object({
    lambda_environment = map(string)
    read_policy_json   = string
  })
}

variable "bedrock_model_arns" {
  description = "Bedrock model / inference profile ARNs the function may invoke (embedding + generation)."
  type        = list(string)
}

variable "authorization_type" {
  description = "Route authorization: `AWS_IAM` (SigV4, default) or `NONE` for throwaway demos only."
  type        = string
  default     = "AWS_IAM"

  validation {
    condition     = contains(["AWS_IAM", "NONE"], var.authorization_type)
    error_message = "authorization_type must be AWS_IAM or NONE."
  }
}

variable "throttling_burst_limit" {
  description = "API Gateway burst limit for the stage."
  type        = number
  default     = 20
}

variable "throttling_rate_limit" {
  description = "API Gateway steady-state requests per second for the stage."
  type        = number
  default     = 10
}

variable "cors_allow_origins" {
  description = "Allowed CORS origins. Empty disables CORS."
  type        = list(string)
  default     = []
}

variable "memory_size" {
  description = "Query function memory (MB)."
  type        = number
  default     = 512
}

variable "timeout" {
  description = "Query function timeout (seconds). API Gateway HTTP APIs cap integrations at 30 s."
  type        = number
  default     = 29
}

variable "reserved_concurrent_executions" {
  description = "Hard cap on concurrent queries, which bounds worst-case Bedrock spend. -1 means unreserved."
  type        = number
  default     = 10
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
