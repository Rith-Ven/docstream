import json
import uuid

from datetime import datetime, timezone
from fastapi import FastAPI, UploadFile, File, HTTPException

from app.aws_client import s3, sqs, dynamodb
from app import config

app = FastAPI(
    title = "DocStream API",
    description = "Asynchronous document processing platform",
    version = "1.0.0",
)

MAX_FILE_SIZE = 10*1024*1024 #10 MB

@app.get("/health")
def health_check():
    """Check whether the API is running."""
    return {"status":"healthy"}

@app.post("/documents", status_code = 202)
def upload_document(file: UploadFile = File(...)):
    """Upload a PDF and enqueue a processing job."""

    #Validate file type
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code = 400,
            detail = "Only PDF files are supported",
        )

    #Read file contents with a size limit
    contents = file.file.read(MAX_FILE_SIZE + 1)

    if not contents:
        raise HTTPException(
            status_code = 400,
            detail = "File cannot be empty"
        )
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code = 413,
            detail = "File exceeds the 10MB limit",
        )

    #Check the PDF file sig
    if not contents.startswith(b"%PDF-"):
        raise HTTPException(
            status_code = 400,
            detail = "Invalid PDF file",
        )

    # Generate a unique identifier for this job
    job_id = str(uuid.uuid4())

    # Generate a unique S3 object key
    object_key = f"uploads/{job_id}.pdf"

    created_at = datetime.now(timezone.utc).isoformat()

    # Store the original PDF in S3
    s3.put_object(
        Bucket=config.S3_BUCKET_NAME,
        Key=object_key,
        Body=contents,
        ContentType="application/pdf",
    )

    # Store job metadata in DynamoDB
    dynamodb.put_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Item={
            "job_id": {"S": job_id},
            "filename": {"S": file.filename},
            "object_key": {"S": object_key},
            "status": {"S": "PENDING"},
            "created_at": {"S": created_at},
            "file_size": {"N": str(len(contents))},
        },
    )

    # Retrieve the processing queue URL
    queue_url = sqs.get_queue_url(
        QueueName=config.SQS_QUEUE_NAME
    )["QueueUrl"]

    # Publish a message to the processing queue
    sqs.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps({
            "job_id": job_id,
            "object_key": object_key,
        }),
    )

    # Return immediately without waiting for processing
    return {
        "job_id": job_id,
        "filename": file.filename,
        "status": "PENDING",
        "message": "Document queued for processing",
    }

@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    """Retrieve the current status of a processing job."""

    response = dynamodb.get_item(
        TableName=config.DYNAMODB_TABLE_NAME,
        Key={"job_id": {"S": job_id}},
        ConsistentRead=True,
    )

    if "Item" not in response:
        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    item = response["Item"]
    result = {}

    for key, value in item.items():
        if "S" in value:
            if key == "results":
                result[key] = json.loads(value["S"])
            else:
                result[key] = value["S"]

        elif "N" in value:
            result[key] = int(value["N"])

    return result