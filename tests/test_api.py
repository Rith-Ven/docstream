from fastapi.testclient import TestClient

from app.main import app
from app import config


client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_upload_document(aws_environment, sample_pdf):

    response = client.post(
        "/documents",
        files={
            "file": (
                "sample.pdf",
                sample_pdf,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 202

    data = response.json()

    assert data["status"] == "PENDING"
    assert "job_id" in data


def test_invalid_file_type(aws_environment):

    response = client.post(
        "/documents",
        files={
            "file": (
                "sample.txt",
                b"Hello world",
                "text/plain",
            )
        },
    )

    assert response.status_code == 400


def test_empty_file(aws_environment):

    response = client.post(
        "/documents",
        files={
            "file": (
                "empty.pdf",
                b"",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400


def test_invalid_pdf_signature(aws_environment):

    response = client.post(
        "/documents",
        files={
            "file": (
                "invalid.pdf",
                b"Not a real PDF",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 400


def test_missing_job(aws_environment):

    response = client.get("/jobs/nonexistent")

    assert response.status_code == 404


def test_upload_stores_document(
    aws_environment, sample_pdf
):

    response = client.post(
        "/documents",
        files={
            "file": (
                "sample.pdf",
                sample_pdf,
                "application/pdf",
            )
        },
    )

    job_id = response.json()["job_id"]

    s3 = aws_environment["s3"]

    stored = s3.get_object(
        Bucket=config.S3_BUCKET_NAME,
        Key=f"uploads/{job_id}.pdf",
    )

    assert stored["Body"].read() == sample_pdf


def test_job_status(aws_environment, sample_pdf):

    upload = client.post(
        "/documents",
        files={
            "file": (
                "sample.pdf",
                sample_pdf,
                "application/pdf",
            )
        },
    )

    job_id = upload.json()["job_id"]

    response = client.get(f"/jobs/{job_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "PENDING"