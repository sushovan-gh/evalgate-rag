variable "github_owner" {
  description = "GitHub user or organisation that owns the repository."
  type        = string
}

variable "github_repo" {
  description = "Repository name."
  type        = string
}

variable "create_oidc_provider" {
  description = "Create the GitHub OIDC identity provider. Set false if the account already has one."
  type        = bool
  default     = true
}

variable "existing_oidc_provider_arn" {
  description = "ARN of an existing token.actions.githubusercontent.com provider (when create_oidc_provider is false)."
  type        = string
  default     = null
}

variable "role_name_prefix" {
  description = "Prefix of the two CI roles. Must not overlap with `managed_resource_prefix`."
  type        = string
  default     = "github-evalgate-rag"
}

variable "managed_resource_prefix" {
  description = "Name prefix of the IAM roles and policies the apply role is allowed to manage (the stacks' `name_prefix`)."
  type        = string
  default     = "evalgate-"
}

variable "deploy_environments" {
  description = "GitHub environments whose jobs may assume the apply role."
  type        = list(string)
  default     = ["dev", "prod"]
}

variable "plan_subjects" {
  description = "Extra OIDC `sub` patterns allowed to assume the read-only plan role."
  type        = list(string)
  default     = []
}

variable "state_bucket_arn" {
  description = "ARN of the Terraform state bucket."
  type        = string
}

variable "allow_bedrock_eval" {
  description = "Let the plan role invoke Bedrock models so pull requests can run the live eval."
  type        = bool
  default     = true
}

variable "max_session_duration" {
  description = "Maximum session duration of the CI roles in seconds."
  type        = number
  default     = 3600
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
