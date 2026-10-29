output "documents_bucket_name" {
  description = "Upload documents to s3://<this bucket>/<documents_prefix>."
  value       = aws_s3_bucket.documents.id
}

output "documents_bucket_arn" {
  description = "ARN of the documents bucket."
  value       = aws_s3_bucket.documents.arn
}

output "documents_prefix" {
  description = "Key prefix that triggers ingestion."
  value       = var.documents_prefix
}

output "function_name" {
  description = "Ingestion function name."
  value       = module.function.function_name
}

output "role_arn" {
  description = "Ingestion function execution role ARN."
  value       = module.function.role_arn
}

output "log_group_name" {
  description = "Ingestion function log group."
  value       = module.function.log_group_name
}

output "dlq_arn" {
  description = "Dead-letter queue ARN."
  value       = aws_sqs_queue.dlq.arn
}

output "dlq_name" {
  description = "Dead-letter queue name."
  value       = aws_sqs_queue.dlq.name
}
