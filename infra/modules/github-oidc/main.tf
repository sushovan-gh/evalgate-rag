# Keyless CI/CD: GitHub Actions exchanges its OIDC token for short-lived AWS credentials, so no
# access keys are ever stored in the repository. Two roles keep blast radius small:
#   * plan  - read-only, assumable from pull requests and main, used for `terraform plan` and the
#             optional live eval.
#   * apply - assumable only from jobs bound to a GitHub environment (dev/prod), so protection
#             rules such as required reviewers apply before any change reaches AWS.

data "aws_partition" "current" {}
data "aws_caller_identity" "current" {}

locals {
  partition    = data.aws_partition.current.partition
  account_id   = data.aws_caller_identity.current.account_id
  repo         = "${var.github_owner}/${var.github_repo}"
  provider_arn = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : var.existing_oidc_provider_arn
  plan_subjects = concat(
    ["repo:${local.repo}:pull_request", "repo:${local.repo}:ref:refs/heads/main"],
    var.plan_subjects,
  )
  apply_subjects = [for env in var.deploy_environments : "repo:${local.repo}:environment:${env}"]
  ci_role_arns = [
    "arn:${local.partition}:iam::${local.account_id}:role/${var.role_name_prefix}-plan",
    "arn:${local.partition}:iam::${local.account_id}:role/${var.role_name_prefix}-apply",
  ]
}

resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_oidc_provider ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  tags           = var.tags
}

data "aws_iam_policy_document" "trust_plan" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = local.plan_subjects
    }
  }
}

data "aws_iam_policy_document" "trust_apply" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = local.apply_subjects
    }
  }
}

# --- Plan role ----------------------------------------------------------------------------------

resource "aws_iam_role" "plan" {
  name                 = "${var.role_name_prefix}-plan"
  description          = "Read-only role for terraform plan and evals from ${local.repo}"
  assume_role_policy   = data.aws_iam_policy_document.trust_plan.json
  max_session_duration = var.max_session_duration
  tags                 = var.tags
}

resource "aws_iam_role_policy_attachment" "plan_readonly" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan" {
  statement {
    sid       = "ReadState"
    actions   = ["s3:ListBucket"]
    resources = [var.state_bucket_arn]
  }

  statement {
    sid       = "ReadStateObjects"
    actions   = ["s3:GetObject"]
    resources = ["${var.state_bucket_arn}/*"]
  }

  statement {
    # `terraform plan` takes the S3-native state lock.
    sid       = "StateLock"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${var.state_bucket_arn}/*.tflock"]
  }

  statement {
    sid = "ReadVectorStores"
    actions = [
      "s3vectors:GetVectorBucket",
      "s3vectors:GetIndex",
      "s3vectors:ListIndexes",
      "s3vectors:ListVectorBuckets",
      "s3vectors:ListTagsForResource",
      "aoss:BatchGetCollection",
      "aoss:GetAccessPolicy",
      "aoss:GetSecurityPolicy",
      "aoss:ListCollections",
      "aoss:ListTagsForResource",
    ]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = var.allow_bedrock_eval ? [1] : []
    content {
      sid     = "LiveEval"
      actions = ["bedrock:InvokeModel"]
      resources = [
        "arn:${local.partition}:bedrock:*::foundation-model/*",
        "arn:${local.partition}:bedrock:*:${local.account_id}:inference-profile/*",
      ]
    }
  }
}

resource "aws_iam_role_policy" "plan" {
  name   = "terraform-plan"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan.json
}

# --- Apply role ---------------------------------------------------------------------------------

resource "aws_iam_role" "apply" {
  name                 = "${var.role_name_prefix}-apply"
  description          = "Deploy role for GitHub environments of ${local.repo}"
  assume_role_policy   = data.aws_iam_policy_document.trust_apply.json
  max_session_duration = var.max_session_duration
  tags                 = var.tags
}

resource "aws_iam_role_policy_attachment" "apply_poweruser" {
  role       = aws_iam_role.apply.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/PowerUserAccess"
}

data "aws_iam_policy_document" "apply" {
  statement {
    sid       = "StateBucket"
    actions   = ["s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [var.state_bucket_arn, "${var.state_bucket_arn}/*"]
  }

  statement {
    # PowerUserAccess excludes IAM; allow it only for the stacks' own roles and policies.
    sid = "ManageStackIam"
    actions = [
      "iam:AttachRolePolicy",
      "iam:CreatePolicy",
      "iam:CreatePolicyVersion",
      "iam:CreateRole",
      "iam:DeletePolicy",
      "iam:DeletePolicyVersion",
      "iam:DeleteRole",
      "iam:DeleteRolePolicy",
      "iam:DetachRolePolicy",
      "iam:GetPolicy",
      "iam:GetPolicyVersion",
      "iam:GetRole",
      "iam:GetRolePolicy",
      "iam:ListAttachedRolePolicies",
      "iam:ListInstanceProfilesForRole",
      "iam:ListPolicyVersions",
      "iam:ListRolePolicies",
      "iam:PassRole",
      "iam:PutRolePolicy",
      "iam:TagPolicy",
      "iam:TagRole",
      "iam:UntagPolicy",
      "iam:UntagRole",
      "iam:UpdateAssumeRolePolicy",
      "iam:UpdateRole",
      "iam:UpdateRoleDescription",
    ]
    resources = [
      "arn:${local.partition}:iam::${local.account_id}:role/${var.managed_resource_prefix}*",
      "arn:${local.partition}:iam::${local.account_id}:policy/${var.managed_resource_prefix}*",
    ]
  }

  statement {
    # Defence in depth: the CI roles can never modify themselves.
    sid       = "DenySelfModification"
    effect    = "Deny"
    actions   = ["iam:*"]
    resources = local.ci_role_arns
  }
}

resource "aws_iam_role_policy" "apply" {
  name   = "terraform-apply"
  role   = aws_iam_role.apply.id
  policy = data.aws_iam_policy_document.apply.json
}
