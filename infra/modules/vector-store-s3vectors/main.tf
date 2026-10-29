# Amazon S3 Vectors: a serverless vector store billed per GB stored and per query, with no
# provisioned capacity. It is the default backend because an idle dev environment costs cents.

resource "aws_s3vectors_vector_bucket" "this" {
  vector_bucket_name = "${var.name_prefix}-vectors"
  force_destroy      = var.force_destroy
  tags               = var.tags
}

resource "aws_s3vectors_index" "this" {
  vector_bucket_name = aws_s3vectors_vector_bucket.this.vector_bucket_name
  index_name         = var.index_name
  data_type          = "float32"
  dimension          = var.dimensions
  distance_metric    = var.distance_metric

  metadata_configuration {
    # Chunk text is returned with results but never filtered on, so it does not count towards
    # the filterable-metadata size limit.
    non_filterable_metadata_keys = ["text"]
  }

  tags = var.tags
}

data "aws_iam_policy_document" "read" {
  statement {
    sid       = "QueryVectors"
    actions   = ["s3vectors:QueryVectors", "s3vectors:GetVectors"]
    resources = [aws_s3vectors_index.this.index_arn]
  }
}

data "aws_iam_policy_document" "write" {
  statement {
    sid = "WriteVectors"
    actions = [
      "s3vectors:PutVectors",
      "s3vectors:DeleteVectors",
      "s3vectors:GetVectors",
      "s3vectors:ListVectors",
    ]
    resources = [aws_s3vectors_index.this.index_arn]
  }
}
