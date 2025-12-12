# Quick Start Guide

## Setup (One-time)

1. **Double-click `setup.bat`** to install all dependencies
   - This will install Selenium, openpyxl, and other required packages

## Running Tests

### Option 1: Using Batch File (Easiest)
1. Make sure your frontend is running (e.g., `http://localhost:5173`)
2. **Double-click `run_tests.bat`**
3. Follow the prompts:
   - Enter frontend URL
   - Press Enter to use default TSV file
   - Choose language (1 for English, 2 for Japanese)

### Option 2: Using Command Line
```bash
python test_automation.py
```

## What Happens

1. Browser opens automatically (Chrome)
2. Script navigates to your frontend URL
3. For each question in the TSV file:
   - Submits the question
   - Waits for response
   - Takes a screenshot
4. Generates Excel report with all results
5. Browser closes automatically

## Results

After completion, check these folders:
- `screenshots_YYYYMMDD_HHMMSS/` - Contains all screenshots
- `output_YYYYMMDD_HHMMSS/` - Contains Excel report
- `automation_test.log` - Detailed execution log

## Tips

- Make sure Chrome browser is installed
- Ensure frontend is running before starting tests
- Don't interact with the browser while tests are running
- Check the log file if something goes wrong

## Example Test Flow

```
1. Script opens browser
2. Navigates to http://localhost:5173
3. Waits for page to load
4. Finds the chat input field
5. Enters question #1: "I want to issue Childcare leave..."
6. Clicks Send/Submit
7. Waits for response
8. Takes screenshot
9. Saves result
10. Repeats for all questions
11. Generates Excel with all results
```

## Need Help?

See `README.md` for detailed documentation and troubleshooting.
