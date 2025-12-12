# HR Chatbot Automation Testing

This automation testing tool helps you systematically test the HR chatbot by automatically submitting questions from a TSV file, capturing responses, taking screenshots, and generating a comprehensive Excel report.

## Features

- Reads questions from TSV file (`Jinji-san-en.linksafe.v1.tsv`)
- Automatically navigates and interacts with the HR chatbot frontend
- Submits each question and waits for response
- Captures screenshots of each interaction
- Generates an Excel report with:
  - Question number
  - Original question
  - Expected answer (from TSV)
  - Actual response from chatbot
  - Embedded screenshot

## Prerequisites

### 1. Python Installation
- Python 3.8 or higher
- Check with: `python --version`

### 2. Google Chrome Browser
- Latest version of Google Chrome installed
- ChromeDriver will be installed automatically via webdriver-manager

## Installation

### Step 1: Install Python Dependencies

Open a terminal/command prompt and navigate to the `automation_testing` folder:

```bash
cd "C:\Users\ABBISWA\OneDrive - Daimler Truck\Desktop\Fuso_Projects\HR-chatbot\automation_testing"
```

Install required packages:

```bash
pip install -r requirements.txt
```

### Step 2: Verify Installation

```bash
python -c "import selenium; import openpyxl; print('All dependencies installed successfully!')"
```

## Usage

### Quick Start

1. Make sure the frontend application is running
2. Run the automation script:

```bash
python test_automation.py
```

3. When prompted, enter:
   - **Frontend URL**: The URL where your chatbot is running (e.g., `http://localhost:5173`)
   - **TSV file path**: Press Enter to use default path, or provide custom path
   - **Language**: Choose 1 for English or 2 for Japanese

### Example Run

```
HR Chatbot Automation Testing Tool
============================================================

Enter the frontend URL (e.g., http://localhost:5173): http://localhost:5173
Enter TSV file path (press Enter for default):

Select language:
1. English (en)
2. Japanese (ja)
Enter choice (1 or 2): 1

Starting automation testing...
Frontend URL: http://localhost:5173
TSV File: C:\Users\ABBISWA\OneDrive - Daimler Truck\Desktop\Fuso_Projects\HR-chatbot\backend\data\Jinji-san-en.linksafe.v1.tsv
Language: en
```

## Output

The script creates two directories with timestamps:

### 1. Screenshots Directory
- Name format: `screenshots_YYYYMMDD_HHMMSS`
- Contains: PNG screenshots for each question
- Naming: `question_1.png`, `question_2.png`, etc.

### 2. Output Directory
- Name format: `output_YYYYMMDD_HHMMSS`
- Contains: Excel report with all test results
- File name: `test_results_YYYYMMDD_HHMMSS.xlsx`

### 3. Log File
- Name: `automation_test.log`
- Contains: Detailed execution logs

## Excel Report Format

The generated Excel file contains:

| Column | Description |
|--------|-------------|
| Question No | Sequential number of the question |
| Question | The question text from TSV file |
| Expected Answer | The expected answer from TSV file |
| Actual Response | The actual response from chatbot |
| Screenshot | Embedded screenshot of the interaction |

## Configuration

### Customizing Selectors

The script uses common CSS selectors to find UI elements. If your chatbot UI is different, you may need to update the selectors in `test_automation.py`:

1. **Input field selectors** (around line 200):
   ```python
   possible_input_selectors = [
       (By.TAG_NAME, "textarea"),
       (By.CSS_SELECTOR, "input[type='text']"),
       # Add more selectors as needed
   ]
   ```

2. **Response message selectors** (around line 150):
   ```python
   possible_selectors = [
       (By.CLASS_NAME, "bot-message"),
       (By.CLASS_NAME, "assistant-message"),
       # Add more selectors as needed
   ]
   ```

### Adjusting Wait Times

If the chatbot takes longer to respond, adjust the timeout in the `wait_for_response` method:

```python
def wait_for_response(self, timeout=30):  # Increase timeout value here
```

## Troubleshooting

### Issue: ChromeDriver not found
**Solution**: The script uses `webdriver-manager` which automatically downloads ChromeDriver. Ensure you have internet connection during first run.

### Issue: Cannot find input field
**Solution**:
1. Inspect your chatbot UI to identify the correct input field selector
2. Update the `possible_input_selectors` list in the script
3. Common selectors:
   - `By.ID, "chat-input"`
   - `By.NAME, "message"`
   - `By.XPATH, "//textarea[@placeholder='Type a message']"`

### Issue: Screenshots are blank
**Solution**: Increase wait times before taking screenshots:
```python
time.sleep(3)  # Add more delay before screenshot
```

### Issue: Excel file won't open
**Solution**: Make sure no other program has the Excel file open. Close and retry.

### Issue: Login required
**Solution**: Update the `login_if_required` method with your login credentials:
```python
def login_if_required(self):
    username_field = self.driver.find_element(By.ID, "username")
    password_field = self.driver.find_element(By.ID, "password")
    username_field.send_keys("your_username")
    password_field.send_keys("your_password")
    login_button = self.driver.find_element(By.ID, "login-button")
    login_button.click()
    time.sleep(3)
```

## Advanced Options

### Running in Headless Mode

To run without opening a browser window, uncomment this line in `test_automation.py`:

```python
chrome_options.add_argument('--headless')  # Remove the # at the start
```

### Testing Specific Questions

To test only specific questions, modify the TSV file or update the script to filter questions.

### Custom TSV File Format

The expected TSV format is:
```
question	answer
Question text here	Expected answer here
Next question	Next answer
```

## Project Structure

```
automation_testing/
├── test_automation.py      # Main automation script
├── requirements.txt        # Python dependencies
├── README.md              # This file
├── automation_test.log    # Execution log (created on run)
├── screenshots_*/         # Screenshot directories (created on run)
└── output_*/             # Excel report directories (created on run)
```

## Best Practices

1. **Test in Development First**: Run tests on a dev environment before production
2. **Review Logs**: Check `automation_test.log` for detailed execution information
3. **Backup Reports**: Archive Excel reports for historical tracking
4. **Clean Up**: Periodically delete old screenshot and output directories
5. **Update Selectors**: If UI changes, update selectors in the script

## Support and Issues

For issues or questions:
1. Check the log file: `automation_test.log`
2. Review the troubleshooting section above
3. Contact the development team

## Version History

- **v1.0** (2025-12-12): Initial release
  - Basic automation with Selenium
  - Screenshot capture
  - Excel report generation
  - TSV file parsing

## Future Enhancements

Potential improvements:
- [ ] Parallel execution for faster testing
- [ ] Response validation against expected answers
- [ ] HTML report generation
- [ ] Custom test case selection
- [ ] API testing alongside UI testing
- [ ] Performance metrics collection
