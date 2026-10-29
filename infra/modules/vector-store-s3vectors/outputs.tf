# Shared vector-store contract: every backend module exports these four outputs.

output "backend" {
  description = "Backend identifier understood by the Lambda code."
  value       = "s3vectors"
}

output "lambda_environment" {
  description = "Environment variables that point the Lambda code at this store."
  value = {
    VECTOR_STORE_BACKEND  = "s3vectors"
    S3VECTORS_BUCKET_NAME = aws_s3vectors_vector_bucket.this.vector_bucket_name
    S3VECTORS_INDEX_NAME  = aws_s3vectors_index.this.index_name
  }
}

output "read_policy_json" {
  description = "Least-privilege IAM policy for querying the store."
  value       = data.aws_iam_policy_document.read.json
}

output "write_policy_json" {
  description = "Least-privilege IAM policy for writing to and deleting from the store."
  value       = data.aws_iam_policy_document.write.json
}

output "vector_bucket_arn" {
  description = "ARN of the vector bucket."
  value       = aws_s3vectors_vector_bucket.this.vector_bucket_arn
}

output "index_arn" {
  description = "ARN of the vector index."
  value       = aws_s3vectors_index.this.index_arn
}
