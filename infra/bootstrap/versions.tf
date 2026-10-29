terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.18"
    }
  }

  # Bootstrap runs once from an administrator's machine with local state, because the remote
  # state bucket does not exist yet. Afterwards you may migrate this state into the bucket with
  # an `s3` backend block and `terraform init -migrate-state`.
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = var.project
      ManagedBy = "terraform"
      Component = "bootstrap"
    }
  }
}
