import json
import logging
import time

from datetime import datetime, timezone

from app import config
from app.aws_client import s3, sqs, dynamodb
from app.processor import process_document


# Configure centralized worker logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


def update_job_status(job_id, status):
    """Update the processing status in DynamoDB."""

    dynamodb.update_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        UpdateExpression="SET #status = :status",
        ExpressionAttributeNames={
            "#status": "status"
        },
        ExpressionAttributeValues={
            ":status": {"S": status}
        },
    )


def save_results(job_id, results, processing_time):
    """Store document processing results in DynamoDB."""

    dynamodb.update_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        UpdateExpression=(
            "SET #status = :status, "
            "results = :results, "
            "completed_at = :completed_at, "
            "processing_time_ms = :processing_time"
        ),
        ExpressionAttributeNames={
            "#status": "status"
        },
        ExpressionAttributeValues={
            ":status": {"S": "COMPLETED"},
            ":results": {"S": json.dumps(results)},
            ":completed_at": {
                "S": datetime.now(timezone.utc).isoformat()
            },
            ":processing_time": {
                "N": str(processing_time)
            },
        },
    )


def process_message(message, queue_url):
    """Process an individual SQS message."""

    body = json.loads(message["Body"])

    job_id = body["job_id"]
    object_key = body["object_key"]

    start_time = time.perf_counter()

    logger.info("Processing job: %s", job_id)

    update_job_status(job_id, "PROCESSING")

    # Download PDF from S3
    response = s3.get_object(
        Bucket=config.S3_BUCKET_NAME,
        Key=object_key,
    )

    contents = response["Body"].read()

    # Extract document information
    results = process_document(contents)

    # Calculate processing latency in milliseconds
    processing_time = round(
        (time.perf_counter() - start_time) * 1000
    )

    # Persist results before acknowledging the message
    save_results(job_id, results, processing_time)

    # Remove successfully processed message from SQS
    sqs.delete_message(
        QueueUrl=queue_url,
        ReceiptHandle=message["ReceiptHandle"],
    )

    logger.info(
        "Completed job %s in %d ms",
        job_id,
        processing_time,
    )


def run_worker():
    """Continuously poll SQS for processing jobs."""

    queue_url = sqs.get_queue_url(
        QueueName=config.SQS_QUEUE_NAME
    )["QueueUrl"]

    logger.info("DocStream worker started")

    while True:

        response = sqs.receive_message(
            QueueUrl=queue_url,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=10,
        )

        messages = response.get("Messages", [])

        for message in messages:
            try:
                process_message(message, queue_url)

            except Exception:
                logger.exception("Document processing failed")

                # Do not delete failed messages.
                # SQS will make them available for retry
                # after the visibility timeout.


if __name__ == "__main__":
    try:
        run_worker()
    except KeyboardInterrupt:
        logger.info("Worker stopped")