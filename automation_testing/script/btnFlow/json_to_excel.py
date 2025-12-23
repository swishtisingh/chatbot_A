import json
import pandas as pd
import re
from pathlib import Path

def clean_html(text):
    """Remove HTML tags from text"""
    clean = re.compile('<.*?>')
    return re.sub(clean, '', text)

def json_to_excel(json_file_path, output_excel_path):
    """
    Convert JSON file to Excel with columns: qno, Question, Category, subcategory, Answer

    Args:
        json_file_path: Path to input JSON file
        output_excel_path: Path to output Excel file
    """
    # Read JSON file
    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Prepare data for Excel
    rows = []
    qno = 1

    for item in data:
        category = item.get('category', '')
        sub_category = item.get('sub_category', '')
        questions = item.get('questions', [])

        for q in questions:
            question = q.get('question', '')
            answer = q.get('answer', '')

            # Clean HTML from answer
            answer_clean = clean_html(answer)

            rows.append({
                'qno': qno,
                'Question': question,
                'Category': category,
                'subcategory': sub_category,
                'Answer': answer_clean
            })
            qno += 1

    # Create DataFrame
    df = pd.DataFrame(rows)

    # Write to Excel
    df.to_excel(output_excel_path, index=False, engine='openpyxl')
    print(f"Excel file created successfully: {output_excel_path}")
    print(f"Total questions processed: {len(rows)}")

if __name__ == "__main__":
    # Define paths
    json_file = "/Users/abhishek/Desktop/HR-chatbot/automation_testing/json/btnFlow/flow_jp.json"
    output_file = "/Users/abhishek/Desktop/HR-chatbot/automation_testing/script/btnFlow/flow_jp.xlsx"

    # Convert JSON to Excel
    json_to_excel(json_file, output_file)
