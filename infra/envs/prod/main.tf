module "platform" {
  source = "../../modules/rag-platform"

  name_prefix          = "evalgate-${var.environment}"
  environment          = var.environment
  vector_store_backend = var.vector_store_backend

  api_authorization_type      = var.api_authorization_type
  api_throttling_burst_limit  = 50
  api_throttling_rate_limit   = 25
  query_reserved_concurrency  = var.query_reserved_concurrency
  ingest_reserved_concurrency = 10
  opensearch_standby_replicas = "ENABLED"

  alarm_email                        = var.alarm_email
  monthly_budget_usd                 = var.monthly_budget_usd
  daily_estimated_cost_threshold_usd = var.daily_estimated_cost_threshold_usd
  latency_p95_threshold_ms           = 6000
  cost_allocation_tag                = { key = "Project", value = var.project }

  log_retention_days = var.log_retention_days
  force_destroy      = var.force_destroy
}
