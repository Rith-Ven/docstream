import pytest
from botocore.exceptions import ClientError

import json

from fastapi.testclient import TestClient

from app.main import app
from app import config, worker


client = TestClient(app)


def upload_pdf(contents):

    response = client.post(
        "/documents",
        files={
            "file": (
                "sample.pdf",
                contents,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 202

    return response.json()["job_id"]


def receive_message(aws_environment):

    sqs = aws_environment["sqs"]

    queue_url = sqs.get_queue_url(
        QueueName=config.SQS_QUEUE_NAME
    )["QueueUrl"]

    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=0,
        MessageSystemAttributeNames=[
            "ApproximateReceiveCount"
        ],
    )

    return response["Messages"][0], queue_url


def test_end_to_end_processing(
    aws_environment, sample_pdf
):

    job_id = upload_pdf(sample_pdf)

    message, queue_url = receive_message(
        aws_environment
    )

    worker.process_message(message, queue_url)

    response = client.get(f"/jobs/{job_id}")

    data = response.json()

    assert data["status"] == "COMPLETED"
    assert data["results"]["page_count"] == 1
    assert data["processing_time_ms"] >= 0


def test_duplicate_message(
    aws_environment, sample_pdf
):

    job_id = upload_pdf(sample_pdf)

    message, queue_url = receive_message(
        aws_environment
    )

    worker.process_message(message, queue_url)

    original = client.get(
        f"/jobs/{job_id}"
    ).json()

    # Deliberately enqueue the same job again
    aws_environment["sqs"].send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps({
            "job_id": job_id,
            "object_key": f"uploads/{job_id}.pdf",
        }),
    )

    duplicate, queue_url = receive_message(
        aws_environment
    )

    worker.process_message(duplicate, queue_url)

    updated = client.get(
        f"/jobs/{job_id}"
    ).json()

    assert original == updated


def test_failed_document(aws_environment):

    # Pass API signature validation but fail PDF parsing
    job_id = upload_pdf(
        b"%PDF-1.4 corrupted document"
    )

    message, queue_url = receive_message(
        aws_environment
    )

    worker.process_message(message, queue_url)

    data = client.get(
        f"/jobs/{job_id}"
    ).json()

    assert data["status"] == "RETRYING"
    assert data["attempts"] == 1
    assert "error_message" in data


def test_maximum_retries(aws_environment):

    job_id = upload_pdf(
        b"%PDF-1.4 corrupted document"
    )

    message, queue_url = receive_message(
        aws_environment
    )

    # Simulate delivery on the final attempt
    message["Attributes"] = {
        "ApproximateReceiveCount": str(
            config.MAX_RETRIES
        )
    }

    worker.process_message(message, queue_url)

    data = client.get(
        f"/jobs/{job_id}"
    ).json()

    assert data["status"] == "FAILED"
    assert data["attempts"] == config.MAX_RETRIES


def test_exclusive_job_claiming(
    aws_environment, sample_pdf
):
    """Only one worker can claim an available job."""

    job_id = upload_pdf(sample_pdf)

    assert worker.claim_job(job_id, "worker-1") is True

    for index in range(2, 6):
        assert worker.claim_job(
            job_id, f"worker-{index}"
        ) is False


def test_expired_lease_recovery(
    aws_environment, sample_pdf
):
    """Another worker can reclaim an expired job."""

    job_id = upload_pdf(sample_pdf)

    assert worker.claim_job(job_id, "worker-1") is True

    # Simulate an expired processing lease
    aws_environment["dynamodb"].update_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        UpdateExpression="SET lease_until = :expired",
        ExpressionAttributeValues={
            ":expired": {"N": "0"}
        },
    )

    assert worker.claim_job(job_id, "worker-2") is True


def test_stale_worker_cannot_save_results(
    aws_environment, sample_pdf
):
    """An old worker cannot overwrite a reclaimed job."""

    job_id = upload_pdf(sample_pdf)

    assert worker.claim_job(job_id, "worker-1") is True

    # Expire the original worker's lease
    aws_environment["dynamodb"].update_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        UpdateExpression="SET lease_until = :expired",
        ExpressionAttributeValues={
            ":expired": {"N": "0"}
        },
    )

    assert worker.claim_job(job_id, "worker-2") is True

    # Original worker attempts to save outdated results
    with pytest.raises(ClientError) as error:
        worker.save_results(
            job_id,
            {"page_count": 1},
            100,
            "worker-1",
        )

    assert (
        error.value.response["Error"]["Code"]
        == "ConditionalCheckFailedException"
    )