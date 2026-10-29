output "query_url" {
  description = "POST endpoint for questions."
  value       = module.platform.query_url
}

output "documents_upload_uri" {
  description = "Sync documents here to index them."
  value       = module.platform.documents_upload_uri
}

output "dashboard_url" {
  description = "CloudWatch dashboard."
  value       = module.platform.dashboard_url
}

output "vector_store_backend" {
  description = "Active vector-store backend."
  value       = module.platform.vector_store_backend
}

output "pipeline_config_sha256" {
  description = "Hash of the deployed pipeline configuration."
  value       = module.platform.pipeline_config_sha256
}
