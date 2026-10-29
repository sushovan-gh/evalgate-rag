variable "name_prefix" {
  description = "Prefix for resource names. The collection name is truncated to 26 characters."
  type        = string
}

variable "index_name" {
  description = "Index created by the Lambda code on first write."
  type        = string
  default     = "chunks"
}

variable "principal_arns" {
  description = "IAM principal ARNs (the Lambda execution roles) granted data-plane access."
  type        = list(string)
}

variable "standby_replicas" {
  description = "`ENABLED` for production high availability, `DISABLED` halves the minimum OCU bill for dev."
  type        = string
  default     = "DISABLED"

  validation {
    condition     = contains(["ENABLED", "DISABLED"], var.standby_replicas)
    error_message = "standby_replicas must be ENABLED or DISABLED."
  }
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
