"""
HR Chatbot Automation Testing Script
This script automates testing of the HR chatbot by:
1. Reading questions from a TSV file
2. Inputting them into the chatbot UI
3. Capturing screenshots of responses
4. Generating an Excel report with results
"""

import os
import csv
import time
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Font, Alignment, PatternFill
import logging

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('automation_test.log'),
        logging.StreamHandler()
    ]
)

class HRChatbotTester:
    def __init__(self, frontend_url, tsv_file_path, language='en'):
        """
        Initialize the tester with configuration

        Args:
            frontend_url (str): URL of the frontend application
            tsv_file_path (str): Path to the TSV file containing questions
            language (str): Language to test ('en' for English, 'ja' for Japanese)
        """
        self.frontend_url = frontend_url
        self.tsv_file_path = tsv_file_path
        self.language = language
        self.driver = None
        self.results = []

        # Create directories for outputs
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.screenshot_dir = f"screenshots_{self.timestamp}"
        self.output_dir = f"output_{self.timestamp}"

        os.makedirs(self.screenshot_dir, exist_ok=True)
        os.makedirs(self.output_dir, exist_ok=True)

        logging.info(f"Initialized tester for URL: {frontend_url}")
        logging.info(f"Screenshots will be saved to: {self.screenshot_dir}")
        logging.info(f"Output will be saved to: {self.output_dir}")

    def setup_driver(self):
        """Set up Chrome WebDriver with appropriate options"""
        chrome_options = Options()
        # chrome_options.add_argument('--headless')  # Uncomment for headless mode
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--start-maximized')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')

        # For Windows, you might need to specify the chromedriver path
        # service = Service('path/to/chromedriver.exe')
        # self.driver = webdriver.Chrome(service=service, options=chrome_options)

        self.driver = webdriver.Chrome(options=chrome_options)
        self.driver.implicitly_wait(10)

        logging.info("Chrome WebDriver initialized successfully")

    def read_tsv_file(self):
        """Read questions from TSV file"""
        questions = []

        try:
            with open(self.tsv_file_path, 'r', encoding='utf-8') as file:
                tsv_reader = csv.reader(file, delimiter='\t')
                next(tsv_reader)  # Skip header row

                for idx, row in enumerate(tsv_reader, start=1):
                    if len(row) >= 2:
                        question = row[0].strip()
                        expected_answer = row[1].strip()

                        # Skip empty rows or rows with HTML/formatting issues
                        if question and not question.startswith('<'):
                            questions.append({
                                'number': idx,
                                'question': question,
                                'expected_answer': expected_answer
                            })

            logging.info(f"Successfully read {len(questions)} questions from TSV file")
            return questions

        except Exception as e:
            logging.error(f"Error reading TSV file: {str(e)}")
            return []

    def login_if_required(self):
        """Handle login if the application requires authentication"""
        try:
            # Wait a bit for the page to load
            time.sleep(3)

            # Check if we're on a login page
            # You may need to adjust these selectors based on your actual login page
            current_url = self.driver.current_url

            logging.info(f"Current URL after navigation: {current_url}")

            # If login is required, you'll need to implement the login logic here
            # For example:
            # username_field = self.driver.find_element(By.ID, "username")
            # password_field = self.driver.find_element(By.ID, "password")
            # username_field.send_keys("your_username")
            # password_field.send_keys("your_password")
            # login_button = self.driver.find_element(By.ID, "login-button")
            # login_button.click()
            # time.sleep(3)

            logging.info("Login check completed")

        except Exception as e:
            logging.warning(f"Login handling error: {str(e)}")

    def wait_for_response(self, timeout=30):
        """Wait for the chatbot to finish responding"""
        try:
            # Wait for any loading indicators to disappear
            # Adjust these selectors based on your actual UI
            time.sleep(2)  # Initial wait for response to start

            # Wait for loading to complete (you may need to adjust this)
            max_wait = timeout
            elapsed = 0

            while elapsed < max_wait:
                # Check if there's a loading indicator or typing animation
                # This is a placeholder - adjust based on your UI
                try:
                    # Example: wait for loading spinner to disappear
                    loading_elements = self.driver.find_elements(By.CLASS_NAME, "loading")
                    if not loading_elements:
                        break
                except:
                    pass

                time.sleep(1)
                elapsed += 1

            # Additional wait to ensure response is fully rendered
            time.sleep(2)

            logging.info("Response wait completed")
            return True

        except Exception as e:
            logging.error(f"Error waiting for response: {str(e)}")
            return False

    def get_chatbot_response(self):
        """Extract the chatbot's response from the UI"""
        try:
            # This is a placeholder - adjust based on your actual UI structure
            # You'll need to inspect your chatbot UI to find the right selectors

            # Example: Get the last message in the chat
            # messages = self.driver.find_elements(By.CLASS_NAME, "message")
            # if messages:
            #     return messages[-1].text

            # For now, return a placeholder
            # You'll need to implement this based on your UI

            # Try common chat message selectors
            possible_selectors = [
                (By.CLASS_NAME, "bot-message"),
                (By.CLASS_NAME, "assistant-message"),
                (By.CLASS_NAME, "response-message"),
                (By.XPATH, "//div[contains(@class, 'message')]"),
            ]

            for selector_type, selector_value in possible_selectors:
                try:
                    messages = self.driver.find_elements(selector_type, selector_value)
                    if messages:
                        # Get the last message (most recent response)
                        response = messages[-1].text
                        logging.info(f"Found response using selector: {selector_value}")
                        return response
                except:
                    continue

            # If no specific message found, get visible text from main content area
            main_content = self.driver.find_element(By.TAG_NAME, "main")
            response = main_content.text

            return response if response else "Response not captured"

        except Exception as e:
            logging.error(f"Error getting chatbot response: {str(e)}")
            return "Error capturing response"

    def send_question(self, question):
        """Send a question to the chatbot"""
        try:
            # Find the input field - adjust selector based on your UI
            # Common selectors for chat input fields
            possible_input_selectors = [
                (By.TAG_NAME, "textarea"),
                (By.CSS_SELECTOR, "input[type='text']"),
                (By.CLASS_NAME, "chat-input"),
                (By.XPATH, "//textarea[@placeholder]"),
                (By.XPATH, "//input[@placeholder]"),
            ]

            input_field = None
            for selector_type, selector_value in possible_input_selectors:
                try:
                    input_field = self.driver.find_element(selector_type, selector_value)
                    if input_field.is_displayed():
                        logging.info(f"Found input field using: {selector_value}")
                        break
                except:
                    continue

            if not input_field:
                raise Exception("Could not find chat input field")

            # Clear any existing text
            input_field.clear()

            # Type the question
            input_field.send_keys(question)
            time.sleep(0.5)

            # Submit the question - try different methods
            try:
                # Method 1: Press Enter
                input_field.send_keys(Keys.RETURN)
                logging.info("Submitted question using Enter key")
            except:
                try:
                    # Method 2: Find and click submit button
                    submit_button = self.driver.find_element(By.XPATH, "//button[@type='submit']")
                    submit_button.click()
                    logging.info("Submitted question using submit button")
                except:
                    # Method 3: Try finding send button by common patterns
                    try:
                        send_button = self.driver.find_element(By.XPATH, "//button[contains(., 'Send') or contains(., 'Submit')]")
                        send_button.click()
                        logging.info("Submitted question using send button")
                    except Exception as e:
                        logging.error(f"Could not submit question: {str(e)}")
                        return False

            return True

        except Exception as e:
            logging.error(f"Error sending question: {str(e)}")
            return False

    def take_screenshot(self, question_number):
        """Take a screenshot of the current page"""
        try:
            screenshot_path = os.path.join(
                self.screenshot_dir,
                f"question_{question_number}.png"
            )
            self.driver.save_screenshot(screenshot_path)
            logging.info(f"Screenshot saved: {screenshot_path}")
            return screenshot_path

        except Exception as e:
            logging.error(f"Error taking screenshot: {str(e)}")
            return None

    def start_new_chat(self):
        """Start a new chat session"""
        try:
            # Try to find and click "New Chat" button
            # Adjust selector based on your UI
            possible_new_chat_selectors = [
                (By.XPATH, "//button[contains(., 'New Chat')]"),
                (By.XPATH, "//button[contains(., '新規')]"),
                (By.CLASS_NAME, "new-chat-button"),
                (By.XPATH, "//img[contains(@alt, 'NewChat')]"),
            ]

            for selector_type, selector_value in possible_new_chat_selectors:
                try:
                    new_chat_button = self.driver.find_element(selector_type, selector_value)
                    new_chat_button.click()
                    time.sleep(2)
                    logging.info("Started new chat session")
                    return True
                except:
                    continue

            logging.warning("Could not find new chat button, continuing with current session")
            return False

        except Exception as e:
            logging.warning(f"Error starting new chat: {str(e)}")
            return False

    def run_tests(self):
        """Main test execution function"""
        try:
            # Set up the driver
            self.setup_driver()

            # Navigate to the frontend
            self.driver.get(self.frontend_url)
            logging.info(f"Navigated to: {self.frontend_url}")

            # Handle login if required
            self.login_if_required()

            # Read questions from TSV
            questions = self.read_tsv_file()

            if not questions:
                logging.error("No questions found in TSV file")
                return

            total_questions = len(questions)
            logging.info(f"Starting tests for {total_questions} questions")

            # Process each question
            for idx, q_data in enumerate(questions, start=1):
                logging.info(f"\n{'='*60}")
                logging.info(f"Processing question {idx}/{total_questions}")
                logging.info(f"Question: {q_data['question'][:100]}...")

                try:
                    # Start a new chat for each question (optional)
                    if idx > 1:
                        self.start_new_chat()

                    # Send the question
                    if not self.send_question(q_data['question']):
                        logging.error(f"Failed to send question {idx}")
                        continue

                    # Wait for response
                    self.wait_for_response()

                    # Get the response
                    response = self.get_chatbot_response()

                    # Take screenshot
                    screenshot_path = self.take_screenshot(q_data['number'])

                    # Store results
                    self.results.append({
                        'number': q_data['number'],
                        'question': q_data['question'],
                        'expected_answer': q_data['expected_answer'],
                        'actual_response': response,
                        'screenshot_path': screenshot_path
                    })

                    logging.info(f"Question {idx} completed successfully")

                    # Small delay between questions
                    time.sleep(1)

                except Exception as e:
                    logging.error(f"Error processing question {idx}: {str(e)}")
                    self.results.append({
                        'number': q_data['number'],
                        'question': q_data['question'],
                        'expected_answer': q_data['expected_answer'],
                        'actual_response': f"ERROR: {str(e)}",
                        'screenshot_path': None
                    })

            logging.info(f"\n{'='*60}")
            logging.info("All questions processed")

        except Exception as e:
            logging.error(f"Error during test execution: {str(e)}")

        finally:
            # Generate Excel report
            self.generate_excel_report()

            # Close the browser
            if self.driver:
                self.driver.quit()
                logging.info("Browser closed")

    def generate_excel_report(self):
        """Generate an Excel report with test results"""
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Test Results"

            # Set column widths
            ws.column_dimensions['A'].width = 10
            ws.column_dimensions['B'].width = 60
            ws.column_dimensions['C'].width = 60
            ws.column_dimensions['D'].width = 60
            ws.column_dimensions['E'].width = 30

            # Define header style
            header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)
            header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

            # Add headers
            headers = ['Question No', 'Question', 'Expected Answer', 'Actual Response', 'Screenshot']
            for col_num, header in enumerate(headers, start=1):
                cell = ws.cell(row=1, column=col_num)
                cell.value = header
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = header_alignment

            # Set row height for header
            ws.row_dimensions[1].height = 30

            # Add data rows
            current_row = 2
            for result in self.results:
                # Set row height for screenshots
                ws.row_dimensions[current_row].height = 200

                # Question Number
                ws.cell(row=current_row, column=1).value = result['number']
                ws.cell(row=current_row, column=1).alignment = Alignment(vertical="top", wrap_text=True)

                # Question
                ws.cell(row=current_row, column=2).value = result['question']
                ws.cell(row=current_row, column=2).alignment = Alignment(vertical="top", wrap_text=True)

                # Expected Answer
                ws.cell(row=current_row, column=3).value = result['expected_answer']
                ws.cell(row=current_row, column=3).alignment = Alignment(vertical="top", wrap_text=True)

                # Actual Response
                ws.cell(row=current_row, column=4).value = result['actual_response']
                ws.cell(row=current_row, column=4).alignment = Alignment(vertical="top", wrap_text=True)

                # Screenshot
                if result['screenshot_path'] and os.path.exists(result['screenshot_path']):
                    try:
                        img = Image(result['screenshot_path'])
                        # Resize image to fit in cell
                        img.width = 400
                        img.height = 250
                        # Anchor to cell
                        img.anchor = f'E{current_row}'
                        ws.add_image(img)
                        ws.cell(row=current_row, column=5).value = "See embedded image"
                    except Exception as e:
                        ws.cell(row=current_row, column=5).value = f"Screenshot path: {result['screenshot_path']}"
                        logging.warning(f"Could not embed screenshot: {str(e)}")
                else:
                    ws.cell(row=current_row, column=5).value = "No screenshot available"

                ws.cell(row=current_row, column=5).alignment = Alignment(vertical="top", wrap_text=True)

                current_row += 1

            # Save the workbook
            excel_path = os.path.join(self.output_dir, f'test_results_{self.timestamp}.xlsx')
            wb.save(excel_path)

            logging.info(f"\n{'='*60}")
            logging.info(f"Excel report generated successfully: {excel_path}")
            logging.info(f"Total questions tested: {len(self.results)}")
            logging.info(f"Screenshots saved to: {self.screenshot_dir}")

        except Exception as e:
            logging.error(f"Error generating Excel report: {str(e)}")


def main():
    """Main function to run the automation"""
    print("\n" + "="*60)
    print("HR Chatbot Automation Testing Tool")
    print("="*60 + "\n")

    # Get user inputs
    frontend_url = input("Enter the frontend URL (e.g., http://localhost:5173): ").strip()

    if not frontend_url:
        print("Error: Frontend URL is required!")
        return

    # Default TSV file path
    default_tsv_path = r"C:\Users\ABBISWA\OneDrive - Daimler Truck\Desktop\Fuso_Projects\HR-chatbot\backend\data\Jinji-san-en.linksafe.v1.tsv"

    tsv_file = input(f"Enter TSV file path (press Enter for default): ").strip()
    if not tsv_file:
        tsv_file = default_tsv_path

    if not os.path.exists(tsv_file):
        print(f"Error: TSV file not found: {tsv_file}")
        return

    # Select language
    print("\nSelect language:")
    print("1. English (en)")
    print("2. Japanese (ja)")
    language_choice = input("Enter choice (1 or 2): ").strip()

    language = 'en' if language_choice == '1' else 'ja'

    print(f"\nStarting automation testing...")
    print(f"Frontend URL: {frontend_url}")
    print(f"TSV File: {tsv_file}")
    print(f"Language: {language}")
    print("\n" + "="*60 + "\n")

    # Create tester instance and run tests
    tester = HRChatbotTester(frontend_url, tsv_file, language)
    tester.run_tests()

    print("\n" + "="*60)
    print("Testing completed!")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
