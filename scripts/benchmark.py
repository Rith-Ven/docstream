import argparse
import time
import statistics
import math

from io import BytesIO
from concurrent.futures import ThreadPoolExecutor

import httpx
from reportlab.pdfgen import canvas


API_URL = "http://127.0.0.1:8000"


def generate_pdf(page_count=10):
    """Generate a reproducible PDF workload."""

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)

    for page in range(page_count):

        for line in range(30):
            pdf.drawString(
                50,
                750 - line * 20,
                "Cloud computing enables scalable "
                "and reliable distributed systems."
            )

        pdf.showPage()

    pdf.save()

    return buffer.getvalue()


def submit_document(index, contents):
    """Upload a document and measure API latency."""

    start = time.perf_counter()

    response = httpx.post(
        f"{API_URL}/documents",
        files={
            "file": (
                f"benchmark_{index}.pdf",
                contents,
                "application/pdf",
            )
        },
        timeout=30,
    )

    response.raise_for_status()

    latency = (time.perf_counter() - start) * 1000

    return response.json()["job_id"], latency


def wait_for_jobs(job_ids):
    """Poll until all submitted jobs reach a terminal state."""

    pending = set(job_ids)
    completed = []
    failed = []

    deadline = time.monotonic() + 180

    with httpx.Client(timeout=10) as client:

        while pending:

            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"{len(pending)} jobs did not finish"
                )

            for job_id in list(pending):

                response = client.get(
                    f"{API_URL}/jobs/{job_id}"
                )

                response.raise_for_status()

                job = response.json()

                if job["status"] == "COMPLETED":
                    completed.append(job)
                    pending.remove(job_id)

                elif job["status"] == "FAILED":
                    failed.append(job)
                    pending.remove(job_id)

            if pending:
                time.sleep(0.2)

    return completed, failed


def percentile(values, p):
    """Calculate a percentile using nearest rank."""

    ordered = sorted(values)
    index = math.ceil(len(ordered) * p / 100) - 1

    return ordered[max(0, index)]


def run_benchmark(document_count, concurrency, pages):

    contents = generate_pdf(pages)

    print("\nDocStream Performance Benchmark")
    print("-" * 45)
    print(f"Documents: {document_count}")
    print(f"Pages per document: {pages}")
    print(f"Concurrent uploads: {concurrency}")
    print(f"Document size: {len(contents)} bytes")

    start = time.perf_counter()

    # Submit multiple documents concurrently
    with ThreadPoolExecutor(
        max_workers=concurrency
    ) as executor:

        submissions = list(
            executor.map(
                lambda index: submit_document(
                    index, contents
                ),
                range(document_count),
            )
        )

    job_ids = [
        job_id for job_id, latency in submissions
    ]

    upload_latencies = [
        latency for job_id, latency in submissions
    ]

    completed, failed = wait_for_jobs(job_ids)

    elapsed = time.perf_counter() - start

    processing_times = [
        job["processing_time_ms"]
        for job in completed
    ]

    print("\nBenchmark Results")
    print("-" * 45)

    print(f"Completed jobs: {len(completed)}")
    print(f"Failed jobs: {len(failed)}")

    print(
        f"Success rate: "
        f"{len(completed) / document_count * 100:.2f}%"
    )

    print(f"Total elapsed time: {elapsed:.2f} s")

    print(
        f"Throughput: "
        f"{len(completed) / elapsed:.2f} documents/sec"
    )

    print(
        f"Average upload latency: "
        f"{statistics.mean(upload_latencies):.2f} ms"
    )

    print(
        f"P95 upload latency: "
        f"{percentile(upload_latencies, 95):.2f} ms"
    )

    if processing_times:

        print(
            f"Average processing latency: "
            f"{statistics.mean(processing_times):.2f} ms"
        )

        print(
            f"P95 processing latency: "
            f"{percentile(processing_times, 95):.2f} ms"
        )

        print(
            f"Maximum processing latency: "
            f"{max(processing_times)} ms"
        )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--documents", type=int, default=50
    )

    parser.add_argument(
        "--concurrency", type=int, default=10
    )

    parser.add_argument(
        "--pages", type=int, default=10
    )

    args = parser.parse_args()

    if min(args.documents, args.concurrency, args.pages) < 1:
        parser.error("All arguments must be positive")

    run_benchmark(
        args.documents,
        args.concurrency,
        args.pages,
    )