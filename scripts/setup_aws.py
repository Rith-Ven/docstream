import json
from app.aws_client import s3, sqs, dynamodb
from app import config

def setup_s3():
    """Create the bucket used to store uploaded documents."""
    s3.create_bucket(
        Bucket = config.S3_BUCKET_NAME
    )

    print(f"S3 bucket ready: {config.S3_BUCKET_NAME}")

def setup_sqs():
    """Create the processing queue and dead-letter queue."""
    dlq = sqs.create_queue(
        QueueName = config.SQS_DLQ_NAME
    )
    dlq_url = dlq["QueueUrl"]

    # Retrieve dlq ARN
    attributes = sqs.get_queue_attributes(
        QueueUrl = dlq_url,
        AttributeNames = ["QueueArn"],
    )
    dlq_arn = attributes["Attributes"]["QueueArn"]

    # Configure failed messages to move to the DLQ
    redrive_policy = {
        "deadLetterTargetArn": dlq_arn,
        "maxReceiveCount": config.MAX_RETRIES,
    }

    # Create main processing queue
    queue = sqs.create_queue(
        QueueName=config.SQS_QUEUE_NAME,
        Attributes={
            "VisibilityTimeout": "60",
            "ReceiveMessageWaitTimeSeconds": "10",
            "RedrivePolicy": json.dumps(redrive_policy),
        },
    )

    print(f"SQS processing queue ready: {queue['QueueUrl']}")
    print(f"SQS dead-letter queue ready: {dlq_url}")


def setup_dynamodb():
    """Create the table used to track document processing jobs."""

    existing_tables = dynamodb.list_tables()["TableNames"]

    if config.DYNAMODB_TABLE_NAME in existing_tables:
        print("DynamoDB table already exists.")
        return

    dynamodb.create_table(
        TableName=config.DYNAMODB_TABLE_NAME,
        KeySchema=[
            {
                "AttributeName": "job_id",
                "KeyType": "HASH",
            }
        ],
        AttributeDefinitions=[
            {
                "AttributeName": "job_id",
                "AttributeType": "S",
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    dynamodb.get_waiter("table_exists").wait(
        TableName=config.DYNAMODB_TABLE_NAME
    )

    print(f"DynamoDB table ready: {config.DYNAMODB_TABLE_NAME}")


if __name__ == "__main__":
    print("Provisioning local AWS resources...\n")

    setup_s3()
    setup_sqs()
    setup_dynamodb()

    print("\nAll AWS resources provisioned successfully!")