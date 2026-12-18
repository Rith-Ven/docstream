output "documents_bucket" {
  description = "S3 document storage bucket"
  value       = aws_s3_bucket.documents.bucket
}

output "processing_queue_url" {
  description = "SQS processing queue URL"
  value       = aws_sqs_queue.processing.url
}

output "dead_letter_queue_url" {
  description = "SQS dead-letter queue URL"
  value       = aws_sqs_queue.dead_letter.url
}

output "jobs_table" {
  description = "DynamoDB job tracking table"
  value       = aws_dynamodb_table.jobs.name
}