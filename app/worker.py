import uuid
from botocore.exceptions import ClientError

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


def claim_job(job_id, claim_token):
    """Atomically claim a job before processing it."""

    now = int(time.time())

    try:
        dynamodb.update_item(
            TableName=config.DYNAMODB_TABLE_NAME,
            Key={"job_id": {"S": job_id}},
            UpdateExpression=(
                "SET #status = :processing, "
                "lease_until = :lease, "
                "claim_token = :token"
            ),
            ConditionExpression=(
                "attribute_exists(job_id) AND "
                "(#status IN (:pending, :retrying) OR "
                "(#status = :processing AND lease_until <= :now))"
            ),
            ExpressionAttributeNames={
                "#status": "status"
            },
            ExpressionAttributeValues={
                ":processing": {"S": "PROCESSING"},
                ":pending": {"S": "PENDING"},
                ":retrying": {"S": "RETRYING"},
                ":lease": {"N": str(now + 55)},
                ":now": {"N": str(now)},
                ":token": {"S": claim_token},
            },
        )

        return True

    except ClientError as error:
        if (
            error.response["Error"]["Code"]
            == "ConditionalCheckFailedException"
        ):
            return False

        raise

def save_results(job_id, results, processing_time, claim_token):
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
            ":token": {"S": claim_token},
            ":processing": {"S":"PROCESSING"},
        },
        ConditionExpression = "claim_token = :token AND #status = :processing",
    )

def handle_failure(job_id, attempt, error, claim_token):
    """Record processing failures and retry status."""

    status = (
        "FAILED"
        if attempt >= config.MAX_RETRIES
        else "RETRYING"
    )

    dynamodb.update_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        UpdateExpression=(
            "SET #status = :status, "
            "error_message = :error, "
            "attempts = :attempts"
        ),
        ConditionExpression=(
            "claim_token = :token AND #status = :processing"
        ),
        ExpressionAttributeNames={
            "#status": "status"
        },
        ExpressionAttributeValues={
            ":status": {"S": status},
            ":error": {"S": str(error)[:500]},
            ":attempts": {"N": str(attempt)},
            ":token": {"S": claim_token},
            ":processing": {"S": "PROCESSING"},
        },
    )

    logger.warning(
        "Job %s failed on attempt %d: %s",
        job_id,
        attempt,
        status,
    )

def process_message(message, queue_url):
    """Process a job with idempotency and retry handling."""

    body = json.loads(message["Body"])

    job_id = body["job_id"]
    object_key = body["object_key"]
    claim_token = str(uuid.uuid4())

    attempt = int(
        message.get("Attributes", {}).get(
            "ApproximateReceiveCount", "1"
        )
    )

    # Atomically claim the job
    if not claim_job(job_id, claim_token):

        response = dynamodb.get_item(
            TableName=config.DYNAMODB_TABLE_NAME,
            Key={"job_id": {"S": job_id}},
            ConsistentRead=True,
        )

        item = response.get("Item", {})
        status = item.get("status", {}).get("S")

        if status == "COMPLETED":
            logger.info("Skipping completed job: %s", job_id)

            sqs.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=message["ReceiptHandle"],
            )

        return

    start_time = time.perf_counter()

    logger.info(
        "Processing job %s, attempt %d",
        job_id,
        attempt,
    )

    try:
        response = s3.get_object(
            Bucket=config.S3_BUCKET_NAME,
            Key=object_key,
        )

        contents = response["Body"].read()

        results = process_document(contents)

        processing_time = round(
            (time.perf_counter() - start_time) * 1000
        )

        save_results(
            job_id,
            results,
            processing_time,
            claim_token,
        )

    except Exception as error:
        handle_failure(
            job_id,
            attempt,
            error,
            claim_token,
        )

        # Leave message in SQS for retry or DLQ routing
        return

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
            MessageSystemAttributeNames=[
                "ApproximateReceiveCount"
            ],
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