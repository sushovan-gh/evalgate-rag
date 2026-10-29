# Shared vector-store contract: every backend module exports these four outputs.

output "backend" {
  description = "Backend identifier understood by the Lambda code."
  value       = "opensearch"
}

output "lambda_environment" {
  description = "Environment variables that point the Lambda code at this store."
  value = {
    VECTOR_STORE_BACKEND  = "opensearch"
    OPENSEARCH_ENDPOINT   = aws_opensearchserverless_collection.this.collection_endpoint
    OPENSEARCH_INDEX_NAME = var.index_name
  }
}

output "read_policy_json" {
  description = "IAM policy for querying the collection (fine-grained rights live in the data access policy)."
  value       = data.aws_iam_policy_document.access.json
}

output "write_policy_json" {
  description = "IAM policy for writing to the collection (fine-grained rights live in the data access policy)."
  value       = data.aws_iam_policy_document.access.json
}

output "collection_arn" {
  description = "ARN of the collection."
  value       = aws_opensearchserverless_collection.this.arn
}

output "collection_endpoint" {
  description = "HTTPS endpoint of the collection."
  value       = aws_opensearchserverless_collection.this.collection_endpoint
}
