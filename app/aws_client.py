# Boto3 is the official AWS SDK for Python - lets Python applications communicate with AWS services programmatically
# overriding endpoint URL to connect to Moto (lets us practice AWS API operation w/o paying for cloud resources)

import boto3
from app import config

def create_client(service_name):
    """create a client connected to the local AWS emulator."""
    return boto3.client(
        service_name,
        endpoint_url = config.AWS_ENDPOINT_URL,
        region_name = config.AWS_REGION,
        aws_access_key_id = config.AWS_ACCESS_KEY_ID,
        aws_secret_access_key = config.AWS_SECRET_ACCESS_KEY,
    )

s3 = create_client("s3")
sqs = create_client("sqs")
dynamodb = create_client("dynamodb")