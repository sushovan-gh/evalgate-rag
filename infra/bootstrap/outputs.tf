output "state_bucket" {
  description = "Terraform state bucket; use it in infra/envs/*/backend.hcl."
  value       = aws_s3_bucket.state.id
}

output "plan_role_arn" {
  description = "Set as the repository variable AWS_ROLE_ARN."
  value       = module.github_oidc.plan_role_arn
}

output "apply_role_arn" {
  description = "Set as the variable AWS_DEPLOY_ROLE_ARN on the dev and prod GitHub environments."
  value       = module.github_oidc.apply_role_arn
}

output "backend_config" {
  description = "Contents for infra/envs/<env>/backend.hcl (replace <env>)."
  value       = <<-EOT
    bucket = "${aws_s3_bucket.state.id}"
    key    = "evalgate-rag/<env>/terraform.tfstate"
    region = "${data.aws_region.current.region}"
  EOT
}
