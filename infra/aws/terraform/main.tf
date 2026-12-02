# ILLUSTRATIVE SKELETON ONLY - never planned or applied (it would create billable resources).
terraform {
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  default = "ap-south-1"
}

variable "image_uri" {
  description = "ECR image built from infra/Dockerfile.api"
}

resource "aws_s3_bucket" "documents" {
  bucket_prefix = "aiops-documents-"
}

resource "aws_secretsmanager_secret" "app" {
  name_prefix = "aiops-app-"
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aiops/api"
  retention_in_days = 30
}

# To be completed next semester: aws_db_instance (PostgreSQL + pgvector), aws_ecs_cluster,
# aws_ecs_task_definition (image_uri, port 7860), aws_ecs_service + aws_lb (ALB, /health),
# IAM task role limited to the documents bucket, EventBridge rule for weekly `ml.score`.
