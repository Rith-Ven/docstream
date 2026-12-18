variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Resource naming prefix"
  type        = string
  default     = "docstream"
}

variable "max_receive_count" {
  description = "Maximum SQS deliveries before DLQ routing"
  type        = number
  default     = 3
}