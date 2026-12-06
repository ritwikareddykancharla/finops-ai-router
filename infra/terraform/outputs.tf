output "cloudfront_url" {
  description = "Live HTTPS CloudFront URL serving the Ocean Create UI Pro frontend and /api/* router"
  value       = "https://${aws_cloudfront_distribution.web.domain_name}/"
}

output "cloudfront_distribution_id" {
  description = "CloudFront Distribution ID"
  value       = aws_cloudfront_distribution.web.id
}

output "lambda_function_url" {
  description = "Direct Lambda Function URL for /api/* origin"
  value       = aws_lambda_function_url.api_origin.function_url
}

output "s3_bucket_name" {
  description = "Private S3 bucket hosting frontend/dist/"
  value       = aws_s3_bucket.frontend.id
}

output "dynamodb_budget_table" {
  description = "DynamoDB table storing per-workflow FinOps USD and token spend"
  value       = aws_dynamodb_table.workflow_budgets.name
}
