import pytest
import boto3

from io import BytesIO
from moto import mock_aws
from reportlab.pdfgen import canvas

from app import config
from app import main, worker
from scripts import setup_aws

# A pytest fixture prepares resources that multiple tests can reuse

#Creates a fresh S3 bucket, SQS queue, and DynamoDB table for each test
@pytest.fixture
def aws_environment(monkeypatch):
    """Create isolated AWS resources for each test."""
    with mock_aws():
        clients = {}
        for service in ["s3", "sqs", "dynamodb"]:
            clients[service] = boto3.client(
                service,
                region_name = config.AWS_REGION,
                aws_access_key_id = "testing",
                aws_secret_access_key = "testing",
            )
        #Replace local server clients with isolated mocks
        for module in [main, worker, setup_aws]:
            for service, client in clients.items():
                monkeypatch.setattr(
                    module, service, client
                )
        setup_aws.setup_s3()
        setup_aws.setup_sqs()
        setup_aws.setup_dynamodb()

        yield clients

# Generates a valid PDF without relying on files from your computer
# monkeypatch temporarily replaces the application's AWS clients with isolated test clients
@pytest.fixture
def sample_pdf():
    """Generate a valid PDF entirely in memory."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(
        50, 750,
        "Cloud computing supports distributed systems."
    )
    pdf.drawString(
        50,730,
        "Cloud applications require reliable systems."
    )
    pdf.save()
    return buffer.getvalue()

