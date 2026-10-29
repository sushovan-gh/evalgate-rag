variable "aws_region" {
  description = "Region for the state bucket."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Value of the `Project` tag."
  type        = string
  default     = "evalgate-rag"
}

variable "github_owner" {
  description = "GitHub user or organisation that owns the repository."
  type        = string
}

variable "github_repo" {
  description = "Repository name."
  type        = string
  default     = "evalgate-rag"
}

variable "state_bucket_name" {
  description = "Override the state bucket name. Defaults to `evalgate-tfstate-<account>-<region>`."
  type        = string
  default     = null
}

variable "create_oidc_provider" {
  description = "Create the GitHub OIDC provider (false if the account already has one)."
  type        = bool
  default     = true
}

variable "existing_oidc_provider_arn" {
  description = "Existing GitHub OIDC provider ARN when create_oidc_provider is false."
  type        = string
  default     = null
}

variable "deploy_environments" {
  description = "GitHub environments allowed to assume the apply role."
  type        = list(string)
  default     = ["dev", "prod"]
}
