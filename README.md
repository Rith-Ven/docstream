# DocStream
![CI](https://github.com/Rith-Ven/docstream/actions/workflows/ci.yml/badge.svg)

An event-driven, asynchronous document processing platform built with Python, FastAPI, and AWS service integrations. DocStream decouples document ingestion from processing through message queues, enabling independent worker scaling, fault-tolerant job execution, and persistent job tracking.

## Features

- REST API for PDF ingestion and job status retrieval
- Asynchronous document processing using Amazon SQS
- Document storage through Amazon S3
- Persistent job tracking using Amazon DynamoDB
- Atomic conditional writes and idempotent job handling
- Expiring processing leases and stale worker protection
- Automatic retries and dead-letter queue configuration
- PDF text extraction, keyword analysis, and document statistics
- Horizontally scalable worker processes
- Terraform infrastructure definitions
- Automated testing and multi-version continuous integration

## System Architecture

```mermaid
flowchart TD
    A[Client] -->|Upload PDF| B[FastAPI REST API]
    B -->|Store document| C[Amazon S3]
    B -->|Create job| D[Amazon DynamoDB]
    B -->|Publish message| E[Amazon SQS]

    E --> F[Worker 1]
    E --> G[Worker 2]
    E --> H[Worker N]

    F --> I[PDF Processing Engine]
    G --> I
    H --> I

    C -->|Retrieve PDF| I
    I -->|Persist results| D

    E -->|Retry limit exceeded| J[Dead-Letter Queue]

    A -->|Query job status| B
    D -->|Job status and results| B
```

All AWS services are emulated locally using Moto, allowing development and testing without cloud infrastructure costs.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Object Storage | Amazon S3 |
| Message Queue | Amazon SQS |
| Database | Amazon DynamoDB |
| AWS SDK | Boto3 |
| AWS Emulation | Moto |
| Document Processing | Pypdf |
| Infrastructure as Code | Terraform |
| Testing | Pytest, pytest-cov |
| CI | GitHub Actions |
| Benchmarking | HTTPX, ThreadPoolExecutor |

## Reliability and Fault Tolerance

DocStream uses DynamoDB conditional updates to implement exclusive job claiming. Each worker receives a unique claim token and a time-limited processing lease.

If a worker becomes unavailable, another worker can reclaim the job after its lease expires. Conditional result updates prevent stale workers from overwriting results belonging to a newer claim.

Failed processing attempts are retried through SQS message redelivery. A dead-letter queue is configured to isolate messages that exceed the maximum receive count.

Completed jobs are protected against duplicate message processing through idempotency checks.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | /health | Service health check |
| POST | /documents | Upload and queue a PDF |
| GET | /jobs/{job_id} | Retrieve job status and results |

### Job Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> PROCESSING
    PROCESSING --> COMPLETED
    PROCESSING --> RETRYING
    RETRYING --> PROCESSING
    PROCESSING --> FAILED
    PROCESSING --> PROCESSING: Expired lease reclaimed
    COMPLETED --> [*]
    FAILED --> [*]
```

## Performance Benchmarks

Benchmarks were conducted locally using synthetic 10-page PDFs, 50 documents per run, and 10 concurrent upload threads.

| Metric | 1 Worker | 2 Workers | 4 Workers |
|---|---:|---:|---:|
| Completed Documents | 50 | 50 | 50 |
| Success Rate | 100% | 100% | 100% |
| Throughput (docs/s) | 16.18 | 28.16 | 36.51 |
| Total Execution Time | 3.09 s | 1.78 s | 1.37 s |
| Average Upload Latency | 85.54 ms | 82.89 ms | 100.81 ms |
| P95 Upload Latency | 135.41 ms | 122.50 ms | 147.51 ms |
| P95 Processing Latency | 54 ms | 57 ms | 65 ms |

### Observed Results

- Achieved 36.51 documents per second with four independent workers.
- Increased throughput by 125.6% compared with a single worker.
- Reduced total workload completion time by 55.7%.
- Successfully processed 150 documents containing 1,500 pages across three benchmark runs.

These results represent one local benchmark run per worker configuration and are not production AWS performance guarantees.

## Getting Started

### Clone the Repository

```bash
git clone https://github.com/Rith-Ven/docstream.git
cd docstream
```

### Set Up the Python Environment

Python 3.11 or 3.12 is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Start the Local AWS Emulator

Terminal 1:

```bash
moto_server -H 127.0.0.1 -p 5000
```

### Provision Local AWS Resources

Terminal 2:

```bash
source .venv/bin/activate
python -m scripts.setup_aws
```

### Start the API

```bash
python -m uvicorn app.main:app --port 8000
```

### Start a Processing Worker

Terminal 3:

```bash
source .venv/bin/activate
python -m app.worker
```

Additional workers can be started in separate terminals to increase processing capacity.

### Interactive API Documentation

Visit http://127.0.0.1:8000/docs to upload documents and retrieve processing results.

## Running Tests

```bash
python -m pytest tests/ -v --cov=app --cov-report=term-missing
```

The project includes 20 automated tests covering API validation, PDF processing, document storage, asynchronous job execution, duplicate message handling, retry behavior, lease recovery, and stale worker protection.

GitHub Actions automatically runs the test suite on Python 3.11 and 3.12 and enforces a minimum code coverage threshold of 85%.

## Infrastructure as Code

Terraform configurations define the S3 bucket, SQS processing queue, dead-letter queue, DynamoDB table, and S3 public access restrictions.

```bash
cd infrastructure
terraform init
terraform fmt
terraform validate
```

The Terraform configuration has been validated but has not been deployed to AWS. Local resource provisioning is performed through the Python setup script.

## Running Performance Benchmarks

```bash
python -m scripts.benchmark \
    --documents 50 \
    --concurrency 10 \
    --pages 10
```

The benchmarking script measures throughput, upload latency, processing latency, P95 latency, and successful job completion.

## Current Limitations and Future Improvements

- Production AWS deployment and IAM configuration
- Processing lease renewal for long-running documents
- Recovery and reconciliation of partially completed operations across AWS services
- Production concurrency and dead-letter queue integration testing
- OCR support for scanned PDFs
- Containerized deployment and automated infrastructure provisioning
- Distributed observability and monitoring

## Author

Rithanya Venkatesh

Computer Science — University of North Carolina at Chapel Hill
