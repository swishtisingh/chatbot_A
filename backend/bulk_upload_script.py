#!/usr/bin/env python3
"""
Bulk Upload Script for QnA Excel File

This script uploads an Excel file to the HR Chatbot backend API
and polls for completion status.

Usage:
    python bulk_upload_script.py

Configuration:
    - Edit the variables below to match your setup
"""

import requests
import time
import sys
from pathlib import Path

# Configuration
BACKEND_URL = "http://localhost:8000"
EXCEL_FILE_PATH = "/Users/abhishek/Downloads/KB_JP.xlsx"
LANGUAGE = "ja"  # "en" or "ja"
ADMIN_EMAIL = "admin@example.com"  # Replace with your admin email
POLL_INTERVAL = 2  # seconds between status checks

def upload_file(file_path: str, language: str, admin_email: str):
    """
    Upload Excel file to the bulk upload endpoint.

    Returns:
        dict: Response JSON with jobId
    """
    url = f"{BACKEND_URL}/admin/qna/bulk-upload"

    # Check if file exists
    file = Path(file_path)
    if not file.exists():
        print(f"❌ Error: File not found: {file_path}")
        sys.exit(1)

    print(f"\n{'='*80}")
    print(f"📤 BULK UPLOAD STARTING")
    print(f"{'='*80}")
    print(f"File: {file_path}")
    print(f"Language: {language}")
    print(f"Backend: {BACKEND_URL}")
    print(f"{'='*80}\n")

    # Prepare the file upload
    files = {
        'file': (file.name, open(file_path, 'rb'), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    }

    params = {
        'language': language
    }

    headers = {
        'x-admin-email': admin_email
    }

    try:
        print(f"⏳ Uploading file to {url}...")
        response = requests.post(url, files=files, params=params, headers=headers, timeout=30)

        if response.status_code == 200:
            data = response.json()
            job_id = data.get('jobId')
            status = data.get('status')
            message = data.get('message', '')

            print(f"✅ Upload accepted!")
            print(f"   Job ID: {job_id}")
            print(f"   Status: {status}")
            print(f"   Message: {message}\n")

            return data
        else:
            print(f"❌ Upload failed!")
            print(f"   Status Code: {response.status_code}")
            print(f"   Response: {response.text}\n")
            sys.exit(1)

    except requests.exceptions.ConnectionError:
        print(f"❌ Connection Error: Could not connect to {BACKEND_URL}")
        print(f"   Make sure the backend is running!")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Upload Error: {e}")
        sys.exit(1)
    finally:
        # Close the file
        files['file'][1].close()


def poll_status(job_id: str, admin_email: str, poll_interval: int = 2):
    """
    Poll the status endpoint until job completes or fails.

    Args:
        job_id: Job ID returned from upload
        admin_email: Admin email for authentication
        poll_interval: Seconds between polls
    """
    url = f"{BACKEND_URL}/admin/qna/bulk-upload/{job_id}/status"
    headers = {
        'x-admin-email': admin_email
    }

    print(f"{'='*80}")
    print(f"📊 MONITORING UPLOAD PROGRESS")
    print(f"{'='*80}\n")

    start_time = time.time()
    last_progress = -1
    last_status = ""

    while True:
        try:
            response = requests.get(url, headers=headers, timeout=10)

            if response.status_code == 200:
                data = response.json()

                job_id_resp = data.get('jobId')
                status = data.get('status')
                progress = data.get('progress', 0)
                error = data.get('error')
                result = data.get('result')

                # Only print if progress or status changed
                if progress != last_progress or status != last_status:
                    elapsed = time.time() - start_time

                    # Status emoji mapping
                    status_emoji = {
                        'pending': '⏳',
                        'parsing': '📝',
                        'uploading_blob': '☁️',
                        'uploading_qnas': '⬆️',
                        'deploying': '🚀',
                        'completed': '✅',
                        'failed': '❌'
                    }

                    emoji = status_emoji.get(status, '🔄')

                    # Progress bar
                    bar_length = 40
                    filled = int(bar_length * progress / 100)
                    bar = '█' * filled + '░' * (bar_length - filled)

                    print(f"\r{emoji} [{bar}] {progress}% | {status.upper()} | {elapsed:.1f}s", end='', flush=True)

                    last_progress = progress
                    last_status = status

                # Check if completed or failed
                if status == 'completed':
                    elapsed = time.time() - start_time
                    print(f"\n\n{'='*80}")
                    print(f"✅ UPLOAD COMPLETED SUCCESSFULLY")
                    print(f"{'='*80}")
                    print(f"⏱️  Total Time: {elapsed:.1f} seconds")

                    if result:
                        print(f"\n📊 Results:")
                        print(f"   Status: {result.get('status', 'N/A')}")
                        print(f"   File: {result.get('fileName', 'N/A')}")
                        print(f"   Total Rows: {result.get('totalRows', 0)}")
                        print(f"   Valid Rows: {result.get('validRows', 0)}")
                        print(f"   Uploaded: {result.get('uploaded', 0)}")
                        print(f"   Updated: {result.get('updated', 0)}")
                        print(f"   Added: {result.get('added', 0)}")
                        print(f"   Failed: {result.get('failed', 0)}")
                        print(f"   Batches: {result.get('batches', 0)}")
                        print(f"   Deployed: {result.get('deployed', False)}")
                        print(f"   Duplicates Skipped: {result.get('duplicatesSkipped', 0)}")

                        # Show errors if any
                        errors = result.get('errors', [])
                        if errors:
                            print(f"\n⚠️  Errors ({len(errors)}):")
                            for i, err in enumerate(errors[:10], 1):  # Show first 10 errors
                                print(f"   {i}. {err}")
                            if len(errors) > 10:
                                print(f"   ... and {len(errors) - 10} more errors")

                        # Show warnings if any
                        warnings = result.get('warnings', [])
                        if warnings:
                            print(f"\n⚠️  Warnings ({len(warnings)}):")
                            for i, warn in enumerate(warnings[:10], 1):  # Show first 10 warnings
                                print(f"   {i}. {warn}")
                            if len(warnings) > 10:
                                print(f"   ... and {len(warnings) - 10} more warnings")

                    print(f"\n{'='*80}\n")
                    break

                elif status == 'failed':
                    elapsed = time.time() - start_time
                    print(f"\n\n{'='*80}")
                    print(f"❌ UPLOAD FAILED")
                    print(f"{'='*80}")
                    print(f"⏱️  Total Time: {elapsed:.1f} seconds")

                    if error:
                        print(f"\n💥 Error Details:")
                        print(f"   {error}")

                    print(f"\n{'='*80}\n")
                    sys.exit(1)

            elif response.status_code == 404:
                print(f"\n\n❌ Error: Job not found (ID: {job_id})")
                sys.exit(1)

            else:
                print(f"\n\n❌ Error checking status: {response.status_code}")
                print(f"Response: {response.text}")
                sys.exit(1)

        except requests.exceptions.ConnectionError:
            print(f"\n\n❌ Connection Error: Lost connection to backend")
            sys.exit(1)
        except KeyboardInterrupt:
            print(f"\n\n⚠️  Upload interrupted by user")
            print(f"Job ID: {job_id}")
            print(f"You can check status later using: GET {url}")
            sys.exit(1)
        except Exception as e:
            print(f"\n\n❌ Polling Error: {e}")
            sys.exit(1)

        # Wait before next poll
        time.sleep(poll_interval)


def main():
    """Main function."""
    print(f"\n{'#'*80}")
    print(f"# QnA BULK UPLOAD SCRIPT")
    print(f"{'#'*80}\n")

    # Step 1: Upload file
    response = upload_file(EXCEL_FILE_PATH, LANGUAGE, ADMIN_EMAIL)
    job_id = response.get('jobId')

    if not job_id:
        print(f"❌ Error: No job ID received from server")
        sys.exit(1)

    # Step 2: Poll for status
    poll_status(job_id, ADMIN_EMAIL, POLL_INTERVAL)

    print(f"{'#'*80}")
    print(f"# SCRIPT COMPLETED")
    print(f"{'#'*80}\n")


if __name__ == "__main__":
    main()
