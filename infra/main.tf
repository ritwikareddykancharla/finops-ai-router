# Root Terraform entrypoint mirroring infra/terraform/main.tf
# Provisions the FinOps AI Router edge & serverless stack:
#   - Private S3 static web bucket + CloudFront SigV4 OAC
#   - CloudFront ordered cache behaviors for /v1/* and /api/* -> Lambda Function URL
#   - Python 3.12 AWS Lambda API origin with scoped Bedrock Converse IAM permissions
#   - DynamoDB workflow budget/audit ledger (alongside PostgreSQL `workflow_budgets` via DATABASE_URL)

module "finops_ai_router" {
  source = "./terraform"
}
