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
            # Wait for the page to load
            time.sleep(3)

            current_url = self.driver.current_url
            logging.info(f"Current URL after navigation: {current_url}")

            # Check if we're on the login page by looking for the login button
            try:
                # Try to find the Microsoft login button
                login_button_selectors = [
                    # Button with Microsoft logo SVG
                    (By.XPATH, "//button[contains(@class, 'bg-gradient-to-r') and .//svg]"),
                    # Button containing login text
                    (By.XPATH, "//button[contains(., 'Login') or contains(., 'ログイン')]"),
                    # Any button in the login area
                    (By.CSS_SELECTOR, "button.bg-gradient-to-r"),
                ]

                login_button = None
                for selector_type, selector_value in login_button_selectors:
                    try:
                        login_button = self.driver.find_element(selector_type, selector_value)
                        if login_button.is_displayed():
                            logging.info(f"Found login button using: {selector_value}")
                            break
                    except:
                        continue

                if login_button:
                    # Check if we're on localhost (auto-login) or production (manual login)
                    if 'localhost' in current_url or '127.0.0.1' in current_url:
                        logging.info("Localhost detected - clicking login button automatically")
                        login_button.click()
                        time.sleep(5)  # Wait for login to complete
                        logging.info("Auto-login completed on localhost")
                    else:
                        logging.info("="*60)
                        logging.info("PRODUCTION LOGIN DETECTED")
                        logging.info("Please complete the Microsoft login manually in the browser")
                        logging.info("Waiting for 30 seconds for you to login...")
                        logging.info("="*60)

                        # Wait for user to complete login (check every 2 seconds for 30 seconds)
                        max_wait = 30
                        elapsed = 0
                        while elapsed < max_wait:
                            time.sleep(2)
                            elapsed += 2
                            # Check if we've been redirected away from login page
                            current_url = self.driver.current_url
                            if '/ja' in current_url or '/en' in current_url or 'oauth2/callback' in current_url:
                                logging.info("Login successful! Redirected to chatbot")
                                time.sleep(3)  # Wait for chatbot to load
                                break
                            logging.info(f"Waiting... {max_wait - elapsed} seconds remaining")

                        if elapsed >= max_wait:
                            logging.warning("Login wait timeout - proceeding anyway")
                else:
                    logging.info("No login button found - already logged in or on chatbot page")

            except Exception as e:
                logging.info(f"No login required or already authenticated: {str(e)}")

            # Additional wait for chatbot to fully load
            time.sleep(3)

            # Verify we're on the chatbot page
            final_url = self.driver.current_url
            logging.info(f"Final URL after login: {final_url}")

        except Exception as e:
            logging.warning(f"Login handling error: {str(e)}")

    def wait_for_response(self, timeout=30):
        """Wait for the chatbot to finish responding"""
        try:
            logging.info("Waiting for chatbot response...")

            # Simple approach: Just wait a fixed amount of time
            # This is more reliable than trying to detect loading indicators
            time.sleep(5)  # Initial wait for response to appear

            # Check if we got any response by looking for text content
            max_checks = 6  # Check for 30 seconds total (6 checks x 5 seconds)

            for check in range(max_checks):
                try:
                    # Look for any substantial text content in the page
                    page_text = self.driver.find_element(By.TAG_NAME, "body").text

                    # If we have a reasonable amount of text, assume response is there
                    if len(page_text) > 100:
                        logging.info(f"Response detected after check {check + 1}")
                        time.sleep(2)  # Small additional wait for rendering
                        break

                    logging.info(f"Waiting for response... check {check + 1}/{max_checks}")
                    time.sleep(5)

                except:
                    logging.warning(f"Error checking for response, continuing... check {check + 1}/{max_checks}")
                    time.sleep(5)

            logging.info("Response wait completed")
            return True

        except Exception as e:
            logging.error(f"Error waiting for response: {str(e)}")
            # Even if there's an error, wait a bit before continuing
            time.sleep(5)
            return False

    def get_chatbot_response(self):
        """Extract the chatbot's response from the UI"""
        try:
            # Wait a moment for content to render
            time.sleep(2)

            # Try to find assistant/bot messages
            possible_selectors = [
                # Look for type="assistant" messages
                (By.XPATH, "//div[@type='assistant']"),
                (By.XPATH, "//*[contains(@class, 'assistant')]"),
                # Common message containers
                (By.CLASS_NAME, "bot-message"),
                (By.CLASS_NAME, "assistant-message"),
                (By.XPATH, "//div[contains(@class, 'message')]"),
                # Try to find the last div with text content
                (By.XPATH, "//div[@role='article']"),
            ]

            response_text = None

            for selector_type, selector_value in possible_selectors:
                try:
                    messages = self.driver.find_elements(selector_type, selector_value)
                    if messages:
                        # Get the last message (most recent response)
                        # Filter out empty messages
                        for msg in reversed(messages):
                            text = msg.text.strip()
                            if text and len(text) > 10:  # Ensure it's substantial
                                response_text = text
                                logging.info(f"Found response using selector: {selector_value}")
                                logging.info(f"Response preview: {text[:100]}...")
                                break
                    if response_text:
                        break
                except:
                    continue

            if response_text:
                return response_text

            # Fallback: Get all text from the main chat area
            try:
                chat_area = self.driver.find_element(By.TAG_NAME, "main")
                response_text = chat_area.text
                if response_text and len(response_text) > 10:
                    logging.info("Using main content area text as response")
                    return response_text
            except:
                pass

            logging.warning("Could not extract specific response, returning placeholder")
            return "Response not captured - please check screenshot"

        except Exception as e:
            logging.error(f"Error getting chatbot response: {str(e)}")
            return "Error capturing response"

    def send_question(self, question):
        """Send a question to the chatbot"""
        try:
            # Wait for the input field to be ready
            time.sleep(2)

            # Find the input field - selectors based on ChatInterface.tsx
            possible_input_selectors = [
                # Main input field from ChatInterface.tsx (line 1712)
                (By.CSS_SELECTOR, "input.rounded-\\[38px\\]"),
                (By.CSS_SELECTOR, "input[placeholder]"),
                (By.XPATH, "//input[contains(@class, 'rounded-[38px]')]"),
                # Generic input selectors
                (By.TAG_NAME, "input"),
                (By.TAG_NAME, "textarea"),
                (By.CSS_SELECTOR, "input[type='text']"),
            ]

            input_field = None
            for selector_type, selector_value in possible_input_selectors:
                try:
                    elements = self.driver.find_elements(selector_type, selector_value)
                    for element in elements:
                        if element.is_displayed() and element.is_enabled():
                            input_field = element
                            logging.info(f"Found input field using: {selector_value}")
                            break
                    if input_field:
                        break
                except:
                    continue

            if not input_field:
                raise Exception("Could not find chat input field")

            # Click the input field first (this triggers the chat expansion)
            input_field.click()
            time.sleep(1)  # Wait for expansion animation

            # Clear any existing text
            input_field.clear()
            time.sleep(0.3)

            # Type the question
            input_field.send_keys(question)
            time.sleep(0.5)

            # Submit the question - try different methods
            try:
                # Method 1: Press Enter (primary method from ChatInterface.tsx)
                input_field.send_keys(Keys.RETURN)
                logging.info("Submitted question using Enter key")
            except:
                try:
                    # Method 2: Find and click the send button with the image icon
                    send_button_selectors = [
                        (By.XPATH, "//button[.//img[@alt='Send']]"),
                        (By.CSS_SELECTOR, "button.absolute.right-3"),
                        (By.XPATH, "//button[@type='button' and contains(@class, 'absolute')]"),
                    ]

                    send_button = None
                    for selector_type, selector_value in send_button_selectors:
                        try:
                            send_button = self.driver.find_element(selector_type, selector_value)
                            if send_button.is_displayed() and send_button.is_enabled():
                                send_button.click()
                                logging.info(f"Submitted question using send button: {selector_value}")
                                break
                        except:
                            continue

                    if not send_button:
                        logging.error("Could not find send button")
                        return False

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
            # Common selectors for new chat button
            possible_new_chat_selectors = [
                # Look for Plus icon or New Chat text
                (By.XPATH, "//button[contains(., 'New Chat') or contains(., '新規')]"),
                (By.XPATH, "//button[.//svg[contains(@class, 'Plus')]]"),
                (By.XPATH, "//button[@title='New Chat' or @aria-label='New Chat']"),
                # Icon-based buttons
                (By.XPATH, "//img[contains(@alt, 'NewChat') or contains(@alt, 'New Chat')]"),
                (By.CLASS_NAME, "new-chat-button"),
                # Look for buttons with Plus icon in sidebar
                (By.XPATH, "//aside//button[1]"),
            ]

            for selector_type, selector_value in possible_new_chat_selectors:
                try:
                    new_chat_buttons = self.driver.find_elements(selector_type, selector_value)
                    for button in new_chat_buttons:
                        if button.is_displayed() and button.is_enabled():
                            button.click()
                            time.sleep(3)  # Wait for new chat to initialize
                            logging.info(f"Started new chat session using: {selector_value}")
                            return True
                except:
                    continue

            # Alternative: Refresh the page to start a new session
            logging.info("Could not find new chat button, refreshing page to start new session")
            self.driver.refresh()
            time.sleep(5)  # Wait for page to reload
            return True

        except Exception as e:
            logging.warning(f"Error starting new chat: {str(e)}")
            # Return True anyway to continue with testing
            return True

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
                        logging.info(f"Starting new chat session for question {idx}")
                        self.start_new_chat()

                    # Send the question
                    logging.info(f"Sending question {idx}: {q_data['question'][:80]}...")
                    if not self.send_question(q_data['question']):
                        logging.error(f"Failed to send question {idx}")
                        continue

                    # Wait for response
                    logging.info(f"Waiting for response to question {idx}...")
                    self.wait_for_response()

                    # Get the response
                    logging.info(f"Extracting response for question {idx}...")
                    response = self.get_chatbot_response()
                    logging.info(f"Response extracted: {response[:100] if response else 'None'}...")

                    # Take screenshot
                    logging.info(f"Taking screenshot for question {idx}...")
                    screenshot_path = self.take_screenshot(q_data['number'])
                    logging.info(f"Screenshot saved: {screenshot_path}")

                    # Store results
                    self.results.append({
                        'number': q_data['number'],
                        'question': q_data['question'],
                        'expected_answer': q_data['expected_answer'],
                        'actual_response': response,
                        'screenshot_path': screenshot_path
                    })

                    logging.info(f"✓ Question {idx}/{total_questions} completed successfully")
                    logging.info(f"Progress: {idx}/{total_questions} ({(idx/total_questions)*100:.1f}%)")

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
            logging.info("📊 TEST SUMMARY")
            logging.info(f"{'='*60}")
            logging.info(f"✅ Excel report: {excel_path}")
            logging.info(f"✅ Total questions: {len(self.results)}")
            logging.info(f"✅ Screenshots folder: {self.screenshot_dir}")
            logging.info(f"{'='*60}")

            print(f"\n{'='*60}")
            print("📊 TEST COMPLETED SUCCESSFULLY!")
            print(f"{'='*60}")
            print(f"Excel Report: {excel_path}")
            print(f"Total Questions Tested: {len(self.results)}")
            print(f"Screenshots: {self.screenshot_dir}")
            print(f"{'='*60}\n")

        except Exception as e:
            logging.error(f"Error generating Excel report: {str(e)}")
            print(f"\n❌ ERROR: Failed to generate Excel report: {str(e)}\n")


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
    default_tsv_path = r"/Users/abhishek/Desktop/HR-chatbot/automation_testing/Jinji-san-en.linksafe.v1.tsv"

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
