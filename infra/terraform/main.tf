terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.70"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.5"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_caller_identity" "current" {}

locals {
  bucket_name = "finops-router-web-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
  common_tags = {
    Project     = "finops-ai-router"
    Environment = var.environment
    ManagedBy   = "terraform"
  }
}

# 1. Per-Workflow Budget & Audit Ledger (DynamoDB companion alongside PostgreSQL workflow_budgets)
resource "aws_dynamodb_table" "workflow_budgets" {
  name         = "${var.project_prefix}-workflow-budgets-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "workflow_id"
  range_key    = "span_id"

  attribute {
    name = "workflow_id"
    type = "S"
  }

  attribute {
    name = "span_id"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = local.common_tags
}

# 2. Least-Privilege IAM Role for Lambda + AWS Bedrock Converse + Budget Ledger
resource "aws_iam_role" "lambda_exec" {
  name = "${var.project_prefix}-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "lambda.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "lambda_logs" {
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "bedrock_and_budget_ledger" {
  name = "${var.project_prefix}-bedrock-dynamodb-policy"
  role = aws_iam_role.lambda_exec.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "BedrockConverseAccess"
        Effect   = "Allow"
        Action   = ["bedrock:Converse", "bedrock:InvokeModel"]
        Resource = "*"
      },
      {
        Sid    = "WorkflowBudgetLedgerAccess"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query"
        ]
        Resource = aws_dynamodb_table.workflow_budgets.arn
      }
    ]
  })
}

# 3. Serverless Gateway Origin (Python 3.12 Lambda Function URL)
data "archive_file" "lambda_bundle" {
  type        = "zip"
  output_path = "${path.module}/build/finops_router_lambda.zip"

  source {
    content  = file("${path.module}/../../backend/lambda_handler.py")
    filename = "backend/lambda_handler.py"
  }
}

resource "aws_lambda_function" "api_origin" {
  function_name    = "${var.project_prefix}-api-origin"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.12"
  handler          = "backend.lambda_handler.handler"
  filename         = data.archive_file.lambda_bundle.output_path
  source_code_hash = data.archive_file.lambda_bundle.output_base64sha256
  timeout          = 30
  memory_size      = 256

  environment {
    variables = {
      FINOPS_BUDGET_TABLE          = aws_dynamodb_table.workflow_budgets.name
      FINOPS_LIVE_BEDROCK          = var.enable_live_bedrock ? "1" : "0"
      FINOPS_BEDROCK_FAST_MODEL    = "us.amazon.nova-lite-v1:0"
      FINOPS_BEDROCK_FLAGSHIP_MODEL = "us.anthropic.claude-sonnet-4-6"
    }
  }

  tags = local.common_tags
}

resource "aws_lambda_function_url" "api_origin" {
  function_name      = aws_lambda_function.api_origin.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "public_url_invoke" {
  statement_id           = "PublicUrlInvoke"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api_origin.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "public_fn_invoke_via_url" {
  statement_id             = "PublicFnInvokeViaUrl"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.api_origin.function_name
  principal                = "*"
  invoked_via_function_url = true
}

# 4. Private S3 Origin for Static Web Assets (Served via CloudFront OAC)
resource "aws_s3_bucket" "frontend" {
  bucket = local.bucket_name
  tags   = local.common_tags
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# 5. CloudFront OAC + Distribution routing / -> S3, /v1/* and /api/* -> Lambda API Origin
resource "aws_cloudfront_origin_access_control" "web_oac" {
  name                              = "${var.project_prefix}-oac"
  description                       = "SigV4 OAC for FinOps AI Router private S3 origin"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "web" {
  enabled             = true
  default_root_object = "index.html"
  comment             = "FinOps AI Router"
  price_class         = "PriceClass_100"

  origin {
    origin_id                = "S3WebOrigin"
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.web_oac.id
  }

  origin {
    origin_id   = "LambdaApiOrigin"
    domain_name = replace(replace(aws_lambda_function_url.api_origin.function_url, "https://", ""), "/", "")

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  default_cache_behavior {
    target_origin_id       = "S3WebOrigin"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = "658327ea-f89d-4fab-a63d-7e88639e58f6"
  }

  ordered_cache_behavior {
    path_pattern             = "/v1/*"
    target_origin_id         = "LambdaApiOrigin"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    compress                 = true
    cache_policy_id          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    origin_request_policy_id = "b689b0a8-53d0-40ab-baf2-68738e2966ac"
  }

  ordered_cache_behavior {
    path_pattern             = "/api/*"
    target_origin_id         = "LambdaApiOrigin"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    compress                 = true
    cache_policy_id          = "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
    origin_request_policy_id = "b689b0a8-53d0-40ab-baf2-68738e2966ac"
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  tags = local.common_tags
}

resource "aws_s3_bucket_policy" "allow_cloudfront_oac" {
  bucket = aws_s3_bucket.frontend.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowCloudFrontOAC"
        Effect    = "Allow"
        Principal = { Service = "cloudfront.amazonaws.com" }
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.frontend.arn}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.web.arn
          }
        }
      }
    ]
  })
}
