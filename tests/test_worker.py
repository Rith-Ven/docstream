import json

from concurrent.futures import ThreadPoolExecutor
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


def test_concurrent_job_claiming(
    aws_environment, sample_pdf
):

    job_id = upload_pdf(sample_pdf)

    def attempt_claim(index):
        return worker.claim_job(
            job_id, f"worker-{index}"
        )

    with ThreadPoolExecutor(max_workers=5) as executor:
        results = list(
            executor.map(attempt_claim, range(5))
        )

    # Only one worker should claim the job
    assert results.count(True) == 1
    assert results.count(False) == 4