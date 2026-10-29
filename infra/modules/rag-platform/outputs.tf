output "query_url" {
  description = "POST endpoint for questions; use with `evalgate run --api-url`."
  value       = module.api.query_url
}

output "api_execution_arn" {
  description = "Grant `execute-api:Invoke` on `<this>/*/POST/query` to callers."
  value       = module.api.execution_arn
}

output "documents_bucket" {
  description = "Upload Markdown or text files to s3://<bucket>/docs/ to index them."
  value       = module.ingestion.documents_bucket_name
}

output "documents_upload_uri" {
  description = "S3 URI to sync documents to."
  value       = "s3://${module.ingestion.documents_bucket_name}/${module.ingestion.documents_prefix}"
}

output "vector_store_backend" {
  description = "Active vector-store backend."
  value       = var.vector_store_backend
}

output "query_function_name" {
  description = "Query function name."
  value       = module.api.function_name
}

output "ingest_function_name" {
  description = "Ingestion function name."
  value       = module.ingestion.function_name
}

output "dashboard_url" {
  description = "CloudWatch dashboard URL."
  value       = module.observability.dashboard_url
}

output "alarm_topic_arn" {
  description = "SNS topic for alarms and budget alerts."
  value       = module.observability.alarm_topic_arn
}

output "pipeline_config_sha256" {
  description = "Hash of the deployed pipeline configuration, for comparing with eval reports."
  value       = sha256(local.pipeline_config_json)
}
