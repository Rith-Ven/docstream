terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  # Local Moto credentials
  access_key = "testing"
  secret_key = "testing"

  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  skip_region_validation      = true
  s3_use_path_style           = true

  # Direct requests to local AWS emulator
  endpoints {
    s3       = "http://127.0.0.1:5000"
    sqs      = "http://127.0.0.1:5000"
    dynamodb = "http://127.0.0.1:5000"
    sts      = "http://127.0.0.1:5000"
  }
}

# Document storage
resource "aws_s3_bucket" "documents" {
  bucket = "${var.project_name}-documents"
}

# Block public access to uploaded documents
resource "aws_s3_bucket_public_access_block" "documents" {
  bucket = aws_s3_bucket.documents.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Dead-letter queue
resource "aws_sqs_queue" "dead_letter" {
  name                      = "${var.project_name}-dead-letter-queue"
  message_retention_seconds = 1209600
}

# Main processing queue
resource "aws_sqs_queue" "processing" {
  name                       = "${var.project_name}-processing-queue"
  visibility_timeout_seconds = 60
  receive_wait_time_seconds  = 10

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letter.arn
    maxReceiveCount     = var.max_receive_count
  })
}

# Document job tracking
resource "aws_dynamodb_table" "jobs" {
  name         = "${var.project_name}-jobs"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "job_id"

  attribute {
    name = "job_id"
    type = "S"
  }
}