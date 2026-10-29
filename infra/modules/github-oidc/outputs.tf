output "oidc_provider_arn" {
  description = "ARN of the GitHub OIDC identity provider."
  value       = local.provider_arn
}

output "plan_role_arn" {
  description = "Read-only role for plans and evals. Store as the repository variable AWS_ROLE_ARN."
  value       = aws_iam_role.plan.arn
}

output "apply_role_arn" {
  description = "Deploy role. Store as the environment variable AWS_DEPLOY_ROLE_ARN on the dev and prod environments."
  value       = aws_iam_role.apply.arn
}
