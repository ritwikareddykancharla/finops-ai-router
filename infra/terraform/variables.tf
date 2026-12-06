variable "aws_region" {
  description = "AWS region for S3, Lambda, DynamoDB, and Bedrock"
  type        = string
  default     = "us-west-2"
}

variable "project_prefix" {
  description = "Resource naming prefix"
  type        = string
  default     = "finops-router"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "prod"
}

variable "enable_live_bedrock" {
  description = "Enable live AWS Bedrock Converse invocations when true; deterministic simulation fallback when false"
  type        = bool
  default     = false
}

variable "bedrock_lightweight_model" {
  description = "Default Amazon Bedrock lightweight model ID"
  type        = string
  default     = "us.amazon.nova-lite-v1:0"
}
