# centralizing configuration so we don't have to keep hardcoding resource names + fake credentials

# local AWS emulator configuration
AWS_ENDPOINT_URL = "http://127.0.0.1:5000"
AWS_REGION = "us-east-1"

# credentials for local dev (dummy ones bc not using actual aws login)
AWS_ACCESS_KEY_ID = "testing"
AWS_SECRET_ACCESS_KEY = "testing"

# AWS resource names
S3_BUCKET_NAME = "docstream-documents"
SQS_QUEUE_NAME = "docstream-processing-queue"
SQS_DLQ_NAME = "docstream-dead-letter-queue"
DYNAMODB_TABLE_NAME = "docstream-jobs"

# max num of processing attempts
MAX_RETRIES = 3