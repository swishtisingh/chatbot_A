"""
Enhanced upload script with resume capability and better error handling.
Usage: python upload_with_resume.py --excel Main_intents_en_base64.xlsx --lang en
"""

import json
from pathlib import Path
from upload_base64_to_cqa import (
    _load_env, _resolve_project, _wait_for_operation,
    _load_excel_to_qnas, _handle_chunking, _delete_all_qnas
)
import requests
import time
import argparse


def save_progress(progress_file: Path, batch_num: int, total_batches: int):
    """Save current progress to file"""
    with open(progress_file, 'w') as f:
        json.dump({
            'last_completed_batch': batch_num,
            'total_batches': total_batches,
            'timestamp': time.time()
        }, f)


def load_progress(progress_file: Path) -> dict:
    """Load progress from file"""
    if not progress_file.exists():
        return {'last_completed_batch': -1}

    with open(progress_file, 'r') as f:
        return json.load(f)


def upload_qnas_with_resume(
    qnas: list[dict],
    project: str,
    cfg: dict[str, str],
    batch_size: int = 100,
    progress_file: Path = None
) -> None:
    """Upload QnAs with resume capability"""

    if progress_file is None:
        progress_file = Path("upload_progress.json")

    url = f"{cfg['endpoint']}/language/query-knowledgebases/projects/{project}/qnas"
    headers = {
        "Ocp-Apim-Subscription-Key": cfg["key"],
        "Content-Type": "application/json",
    }
    params = {"api-version": "2021-10-01"}

    total_batches = (len(qnas) + batch_size - 1) // batch_size

    # Load previous progress
    progress = load_progress(progress_file)
    start_batch = progress.get('last_completed_batch', -1) + 1

    if start_batch > 0:
        print(f"\n📥 Resuming from batch {start_batch + 1}/{total_batches}")
        print(f"   (Skipping first {start_batch * batch_size} QnAs)")
    else:
        print(f"\nUploading {len(qnas)} QnAs in {total_batches} batch(es)...")

    for batch_num in range(start_batch, total_batches):
        start_idx = batch_num * batch_size
        end_idx = min(start_idx + batch_size, len(qnas))
        batch_qnas = qnas[start_idx:end_idx]

        payload = [{"op": "add", "value": qna} for qna in batch_qnas]

        print(f"\n  Batch {batch_num + 1}/{total_batches}: Uploading {len(batch_qnas)} QnAs (Q{start_idx + 1}-Q{end_idx})...")

        # Retry logic for batch upload
        max_upload_retries = 3
        upload_success = False

        for retry in range(max_upload_retries):
            try:
                resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=180)

                if resp.status_code not in (200, 202):
                    error_msg = resp.text[:500]
                    print(f"  ❌ Failed: {resp.status_code} - {error_msg}")

                    if retry < max_upload_retries - 1:
                        print(f"    Retrying batch upload ({retry + 1}/{max_upload_retries})...")
                        time.sleep(10)
                        continue
                    else:
                        print(f"    ❌ Batch upload failed after {max_upload_retries} attempts")
                        print(f"    💾 Progress saved. You can resume with: --resume")
                        save_progress(progress_file, batch_num - 1, total_batches)
                        raise RuntimeError(f"Batch upload failed")

                upload_success = True
                break

            except requests.exceptions.Timeout:
                print(f"    ⚠ Upload timeout (attempt {retry + 1}/{max_upload_retries})")
                if retry < max_upload_retries - 1:
                    time.sleep(15)
                else:
                    print(f"    ❌ Upload timed out after {max_upload_retries} attempts")
                    print(f"    💾 Progress saved. Resume with: --resume")
                    save_progress(progress_file, batch_num - 1, total_batches)
                    raise RuntimeError(f"Batch upload timed out")

            except requests.exceptions.RequestException as e:
                print(f"    ⚠ Request error (attempt {retry + 1}/{max_upload_retries}): {str(e)[:100]}")
                if retry < max_upload_retries - 1:
                    time.sleep(15)
                else:
                    print(f"    ❌ Request failed after {max_upload_retries} attempts")
                    print(f"    💾 Progress saved. Resume with: --resume")
                    save_progress(progress_file, batch_num - 1, total_batches)
                    raise RuntimeError(f"Request failed: {str(e)}")

        if not upload_success:
            save_progress(progress_file, batch_num - 1, total_batches)
            raise RuntimeError(f"Batch {batch_num + 1} upload failed")

        operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

        if operation_location:
            print(f"    Waiting for operation to complete...")
            result = _wait_for_operation(operation_location, headers, max_wait=600)

            if "error" in result:
                print(f"    ⚠ {result['error']}")
                if "details" in result:
                    print(f"    Details: {json.dumps(result['details'], indent=2)[:200]}")

                # Log but continue
                print(f"    ⚠ Batch {batch_num + 1} may have issues, but continuing...")
            else:
                print(f"    ✓ Done")
        else:
            print(f"    ✓ Done (sync)")

        # Save progress after successful batch
        save_progress(progress_file, batch_num, total_batches)

        # Small delay between batches
        if batch_num < total_batches - 1:
            time.sleep(2)

    # Clean up progress file on success
    if progress_file.exists():
        progress_file.unlink()

    print(f"\n✓ Successfully uploaded all {len(qnas)} QnAs to Azure CQA")


def main():
    parser = argparse.ArgumentParser(
        description="Upload Excel with base64 answers to Azure CQA (with resume)"
    )
    parser.add_argument("--excel", type=Path, required=True, help="Excel file path")
    parser.add_argument("--lang", choices=["en", "ja"], required=True, help="Language")
    parser.add_argument("--delete-existing", action="store_true", help="Delete existing QnAs")
    parser.add_argument("--batch-size", type=int, default=100, help="Batch size")
    parser.add_argument("--resume", action="store_true", help="Resume from last saved progress")
    parser.add_argument("--env", type=str, help="Path to .env file")

    args = parser.parse_args()

    # Load config
    cfg = _load_env(args.env)
    project = _resolve_project(args.lang, cfg)

    print("\n" + "="*80)
    print("Azure Custom QnA Upload (With Resume Support)")
    print("="*80)
    print(f"Project: {project}")
    print(f"Language: {args.lang}")
    print(f"Excel: {args.excel}")
    print(f"Batch size: {args.batch_size}")
    print(f"Resume: {args.resume}")
    print("="*80)

    # Check for existing progress
    progress_file = Path(f"upload_progress_{args.lang}.json")

    if args.resume and not progress_file.exists():
        print("\n❌ No progress file found. Starting fresh upload.")
        args.resume = False

    # Delete existing QnAs if requested (and not resuming)
    if args.delete_existing and not args.resume:
        response = input("\n⚠️  Delete ALL existing QnAs? (yes/no): ").strip().lower()
        if response == 'yes':
            _delete_all_qnas(project, cfg)
        else:
            print("❌ Operation cancelled")
            return

    # Load and process Excel
    source_name = args.excel.stem
    qnas = _load_excel_to_qnas(args.excel, source_name)

    if not qnas:
        print("❌ No valid QnAs found")
        return

    # Handle chunking
    qnas = _handle_chunking(qnas)

    # Upload with resume support
    try:
        upload_qnas_with_resume(qnas, project, cfg, args.batch_size, progress_file)

        print("\n" + "="*80)
        print("✓ Upload completed successfully!")
        print("="*80)

    except Exception as e:
        print(f"\n❌ Upload failed: {str(e)}")
        print(f"\n💾 Progress saved to: {progress_file}")
        print(f"\nTo resume, run:")
        print(f"  python upload_with_resume.py --excel {args.excel} --lang {args.lang} --resume")
        return 1


if __name__ == "__main__":
    exit(main() or 0)
