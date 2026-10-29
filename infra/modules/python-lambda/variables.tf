variable "function_name" {
  description = "Name of the Lambda function (also used for its IAM role and log group)."
  type        = string
}

variable "description" {
  description = "Human-readable description of the function."
  type        = string
  default     = ""
}

variable "source_dir" {
  description = "Directory that is zipped as the deployment package (the repository `src/` directory)."
  type        = string
}

variable "source_excludes" {
  description = "Glob patterns excluded from the deployment package."
  type        = list(string)
  default     = ["evalgate/**", "**/__pycache__/**", "**/*.pyc", "*.egg-info/**"]
}

variable "handler" {
  description = "Python handler, e.g. `evalgate_rag.handlers.query.handler`."
  type        = string
}

variable "runtime" {
  description = "Lambda Python runtime."
  type        = string
  default     = "python3.13"
}

variable "architecture" {
  description = "Instruction set architecture. arm64 (Graviton) is roughly 20% cheaper per GB-second."
  type        = string
  default     = "arm64"

  validation {
    condition     = contains(["arm64", "x86_64"], var.architecture)
    error_message = "architecture must be arm64 or x86_64."
  }
}

variable "memory_size" {
  description = "Memory in MB."
  type        = number
  default     = 512
}

variable "timeout" {
  description = "Timeout in seconds."
  type        = number
  default     = 30
}

variable "reserved_concurrent_executions" {
  description = "Reserved concurrency; caps spend and protects downstream quotas. -1 means unreserved."
  type        = number
  default     = -1
}

variable "environment_variables" {
  description = "Environment variables for the function."
  type        = map(string)
  default     = {}
}

variable "inline_policies" {
  description = "Map of policy name to IAM policy JSON attached to the execution role. Keys must be static."
  type        = map(string)
  default     = {}
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention for the function log group."
  type        = number
  default     = 30
}

variable "kms_key_arn" {
  description = "Optional customer managed KMS key for environment variables and logs. Null uses AWS managed keys."
  type        = string
  default     = null
}

variable "tracing_mode" {
  description = "AWS X-Ray tracing mode (`Active` or `PassThrough`)."
  type        = string
  default     = "Active"
}

variable "build_dir" {
  description = "Directory where the deployment zip is written (git-ignored)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
