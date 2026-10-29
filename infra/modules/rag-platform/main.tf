# Composition module: wires the vector store, ingestion, query API and observability together.
# Environment roots (infra/envs/*) only choose sizes and thresholds; the RAG behaviour itself
# comes from config/pipeline.yaml, which is exactly the file the eval gate scores on every PR.

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  repo_root = "${path.module}/../../.."

  pipeline_config_path = coalesce(var.pipeline_config_path, "${local.repo_root}/config/pipeline.yaml")
  pricing_config_path  = coalesce(var.pricing_config_path, "${local.repo_root}/config/pricing.yaml")
  source_dir           = coalesce(var.source_dir, "${local.repo_root}/src")

  # The `local` section configures laptop/Docker providers only and is not sent to Lambda.
  pipeline = { for key, value in yamldecode(file(local.pipeline_config_path)) : key => value if key != "local" }
  pricing  = yamldecode(file(local.pricing_config_path))

  pipeline_config_json = jsonencode(local.pipeline)
  pricing_config_json  = jsonencode(local.pricing)

  embedding_model_id  = local.pipeline.embedding.model_id
  generation_model_id = local.pipeline.generation.model_id

  region     = data.aws_region.current.region
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition

  # Cross-region inference profiles (ids like `us.amazon.nova-lite-v1:0`) need permission on the
  # profile and on the underlying foundation model in every region the profile can route to.
  profile_regex = "^(us|eu|apac|global)\\."
  model_arns = {
    for id in distinct([local.embedding_model_id, local.generation_model_id]) : id => (
      can(regex(local.profile_regex, id))
      ? [
        "arn:${local.partition}:bedrock:${local.region}:${local.account_id}:inference-profile/${id}",
        "arn:${local.partition}:bedrock:*::foundation-model/${replace(id, "/${local.profile_regex}/", "")}",
      ]
      : ["arn:${local.partition}:bedrock:${local.region}::foundation-model/${id}"]
    )
  }

  tags = merge(var.tags, { Environment = var.environment })

  vector_store = var.vector_store_backend == "s3vectors" ? {
    lambda_environment = module.s3vectors[0].lambda_environment
    read_policy_json   = module.s3vectors[0].read_policy_json
    write_policy_json  = module.s3vectors[0].write_policy_json
    } : {
    lambda_environment = module.opensearch[0].lambda_environment
    read_policy_json   = module.opensearch[0].read_policy_json
    write_policy_json  = module.opensearch[0].write_policy_json
  }
}

module "s3vectors" {
  source = "../vector-store-s3vectors"
  count  = var.vector_store_backend == "s3vectors" ? 1 : 0

  name_prefix     = var.name_prefix
  dimensions      = local.pipeline.embedding.dimensions
  distance_metric = try(local.pipeline.retrieval.distance_metric, "cosine")
  force_destroy   = var.force_destroy
  tags            = local.tags
}

module "opensearch" {
  source = "../vector-store-opensearch"
  count  = var.vector_store_backend == "opensearch" ? 1 : 0

  name_prefix = var.name_prefix
  # Role ARNs are deterministic, which avoids a cycle between the data access policy and the
  # functions whose environment needs the collection endpoint.
  principal_arns = [
    "arn:${local.partition}:iam::${local.account_id}:role/${var.name_prefix}-ingest",
    "arn:${local.partition}:iam::${local.account_id}:role/${var.name_prefix}-query",
  ]
  standby_replicas = var.opensearch_standby_replicas
  tags             = local.tags
}

module "ingestion" {
  source = "../ingestion"

  name_prefix                    = var.name_prefix
  environment                    = var.environment
  source_dir                     = local.source_dir
  pipeline_config_json           = local.pipeline_config_json
  vector_store                   = { lambda_environment = local.vector_store.lambda_environment, write_policy_json = local.vector_store.write_policy_json }
  bedrock_model_arns             = local.model_arns[local.embedding_model_id]
  reserved_concurrent_executions = var.ingest_reserved_concurrency
  force_destroy                  = var.force_destroy
  log_retention_days             = var.log_retention_days
  tags                           = local.tags
}

module "api" {
  source = "../rag-api"

  name_prefix                    = var.name_prefix
  environment                    = var.environment
  source_dir                     = local.source_dir
  pipeline_config_json           = local.pipeline_config_json
  pricing_config_json            = local.pricing_config_json
  vector_store                   = { lambda_environment = local.vector_store.lambda_environment, read_policy_json = local.vector_store.read_policy_json }
  bedrock_model_arns             = flatten(values(local.model_arns))
  authorization_type             = var.api_authorization_type
  throttling_burst_limit         = var.api_throttling_burst_limit
  throttling_rate_limit          = var.api_throttling_rate_limit
  cors_allow_origins             = var.cors_allow_origins
  reserved_concurrent_executions = var.query_reserved_concurrency
  log_retention_days             = var.log_retention_days
  tags                           = local.tags
}

module "observability" {
  source = "../observability"

  name_prefix                        = var.name_prefix
  environment                        = var.environment
  query_function_name                = module.api.function_name
  ingest_function_name               = module.ingestion.function_name
  api_id                             = module.api.api_id
  api_stage                          = module.api.stage_name
  dlq_name                           = module.ingestion.dlq_name
  alarm_email                        = var.alarm_email
  latency_p95_threshold_ms           = var.latency_p95_threshold_ms
  daily_estimated_cost_threshold_usd = var.daily_estimated_cost_threshold_usd
  monthly_budget_usd                 = var.monthly_budget_usd
  cost_allocation_tag                = var.cost_allocation_tag
  tags                               = local.tags
}
