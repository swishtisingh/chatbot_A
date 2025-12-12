# Upload Base64 QnA to Azure CQA

This script uploads Question-Answer pairs from an Excel file to Azure Custom QnA. The answers are expected to be base64 encoded.

## Scripts Available

1. **`upload_base64_to_cqa.py`** - Standard upload script (improved with retry logic)
2. **`upload_with_resume.py`** - Enhanced script with resume capability (recommended for large uploads)

## Excel File Format

The Excel file must contain these columns:
- `Qno`: Question number
- `Question`: The question text
- `Answer_base64`: Base64 encoded answer

## Prerequisites

```bash
pip install pandas openpyxl requests python-dotenv
```

## Environment Variables

Create a `.env` file in `/Users/abhishek/Desktop/HR-chatbot/backend/app/` with:

```env
AZURE_LANGUAGE_ENDPOINT=https://your-endpoint.cognitiveservices.azure.com
AZURE_LANGUAGE_KEY=your-api-key
LANG_PROJECT_EN=your-english-project-name
LANG_PROJECT_JA=your-japanese-project-name
```

Or specify a custom `.env` file path using the `--env` parameter.

## Usage

### Basic Usage (Add to existing QnAs)

```bash
python upload_base64_to_cqa.py \
  --excel /path/to/Main_intents_en_base64.xlsx \
  --lang en
```

### Delete existing QnAs before upload

```bash
python upload_base64_to_cqa.py \
  --excel /path/to/Main_intents_en_base64.xlsx \
  --lang en \
  --delete-existing
```

### Custom batch size

```bash
python upload_base64_to_cqa.py \
  --excel /path/to/Main_intents_en_base64.xlsx \
  --lang en \
  --batch-size 50
```

### Full example with all options

```bash
python upload_base64_to_cqa.py \
  --excel /Users/abhishek/Desktop/HR-chatbot/automation_testing/script/ingestFlow/Main_intents_en_base64.xlsx \
  --lang en \
  --delete-existing \
  --batch-size 100 \
  --env /custom/path/to/.env
```

## Features

- ✅ Reads Excel files with base64 encoded answers
- ✅ Uploads to Azure Custom QnA in batches
- ✅ Handles large answers by chunking (if answer > 20,000 chars)
- ✅ Adds metadata: `base64_encoded=true`, `qno`, chunk info
- ✅ Optional deletion of existing QnAs before upload
- ✅ Progress tracking with status updates
- ✅ Error handling and retry logic
- ✅ Async operation polling

## Output

The script will:
1. Load the Excel file
2. Validate required columns
3. (Optional) Delete existing QnAs
4. Upload QnAs in batches
5. Show progress for each batch
6. Display final status

## Example Run

```bash
cd /Users/abhishek/Desktop/HR-chatbot/automation_testing/script/ingestFlow

python upload_base64_to_cqa.py \
  --excel Main_intents_en_base64.xlsx \
  --lang en \
  --batch-size 50
```

Output:
```
================================================================================
Azure Custom QnA Upload Script (Base64 Excel)
================================================================================
Project: your-project-name
Language: en
Excel file: Main_intents_en_base64.xlsx
Batch size: 50
================================================================================

Reading Excel file: Main_intents_en_base64.xlsx
Found 150 questions in Excel file
✓ Loaded 150 valid QnA pairs

Uploading 150 QnAs in 3 batch(es)...

  Batch 1/3: Uploading 50 QnAs...
    Waiting for operation to complete...
      Status: running
      Status: succeeded
    ✓ Done

  Batch 2/3: Uploading 50 QnAs...
    ✓ Done

  Batch 3/3: Uploading 50 QnAs...
    ✓ Done

✓ Successfully uploaded all 150 QnAs to Azure CQA

================================================================================
✓ Upload completed successfully!
================================================================================
```

## Resume Upload (Recommended for Large Files)

For large uploads (>500 QnAs), use the resume script:

```bash
# Start upload
python upload_with_resume.py \
  --excel Main_intents_en_base64.xlsx \
  --lang en \
  --batch-size 50

# If it fails/times out, resume from where it left off
python upload_with_resume.py \
  --excel Main_intents_en_base64.xlsx \
  --lang en \
  --batch-size 50 \
  --resume
```

## Improvements (Timeout Fixes)

✅ **Increased Timeouts**
- Request timeout: 30s → 180s
- Status check timeout: 30s → 60s
- Max wait time: 300s → 600s

✅ **Retry Logic**
- 3 retries for upload requests
- 5 retries for status checks
- Exponential backoff between retries

✅ **Better Error Handling**
- Continues on partial failures
- Saves progress before failing
- Clear error messages with retry counts

✅ **Resume Capability** (upload_with_resume.py)
- Saves progress after each batch
- Can resume from last successful batch
- Progress file: `upload_progress_{lang}.json`

## Notes

- Questions are truncated to 1,000 characters (Azure limit)
- Answers larger than 20,000 characters are automatically chunked
- Chunked answers create multiple QnAs with `[part N]` suffix
- All answers retain `base64_encoded=true` metadata
- The script waits for each batch operation to complete before proceeding
- Use `--batch-size 50` for better reliability with large uploads
