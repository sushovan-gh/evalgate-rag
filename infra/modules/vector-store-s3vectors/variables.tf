variable "name_prefix" {
  description = "Prefix for resource names (lowercase letters, digits and hyphens)."
  type        = string
}

variable "dimensions" {
  description = "Embedding dimensions; must match `embedding.dimensions` in config/pipeline.yaml."
  type        = number

  validation {
    condition     = var.dimensions >= 1 && var.dimensions <= 4096
    error_message = "dimensions must be between 1 and 4096."
  }
}

variable "distance_metric" {
  description = "Distance metric for the index (`cosine` or `euclidean`)."
  type        = string
  default     = "cosine"

  validation {
    condition     = contains(["cosine", "euclidean"], var.distance_metric)
    error_message = "distance_metric must be cosine or euclidean."
  }
}

variable "index_name" {
  description = "Vector index name."
  type        = string
  default     = "chunks"
}

variable "force_destroy" {
  description = "Allow destroying the vector bucket while it still contains indexes and vectors."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
