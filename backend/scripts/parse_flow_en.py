# parse PDF -> flow_en.json

import json, re
from pathlib import Path
from PyPDF2 import PdfReader


PDF_FILE = Path(r"..\data\Flow_Jinji-san-en.pdf")   
OUTPUT_JSON = Path(r"..\data\flow_en.json")

# Fixed descriptions
GLOBAL_DESCRIPTION = (
    "To start the search about HR queries, please type the short sentence in the search box "
    "or click on a related topic from the buttons below."
)
SUBCAT_DESCRIPTION = "Please select a button that applies to your concern:"
QUESTION_DESCRIPTION = "Please select the question that best answers your concern:"


def extract_pdf_text(pdf_path):
    """
    Extract all text from PDF.
    """
    reader = PdfReader(pdf_path)
    text = ""
    for page in reader.pages:
        if page.extract_text():
            text += page.extract_text() + "\n"

    return text


def parse_flow_text(text):
    """
    Parse PDF text into flat JSON with Category -> Subcategory -> Questions.
    """
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    data = []
    current_category = None
    current_subcategory = None
    current_questions = []

    for line in lines:
        # 🧹 Clean up noise like "Confidential"
        line = line.replace("Confidential", "").strip()
        if not line:
            continue

        # Questions like "1.1.1. How to access Smart Life?"
        if re.match(r"^\d+\.\d+\.\d+\.\s", line):
            q = re.sub(r"^\d+\.\d+\.\d+\.\s*", "", line).strip()
            current_questions.append(q)

        # Subcategories like "1.1. Smart Life"
        elif re.match(r"^\d+\.\d+\.\s", line):
            # save previous subcategory/questions
            if current_subcategory and current_questions:
                data.append({
                    "global_description": GLOBAL_DESCRIPTION,
                    "category": current_category,
                    "sub_category_description": SUBCAT_DESCRIPTION,
                    "sub_category": current_subcategory,
                    "description": QUESTION_DESCRIPTION,
                    "questions": current_questions
                })
                current_questions = []

            current_subcategory = re.sub(r"^\d+\.\d+\.\s*", "", line).strip()

        # Categories like "1. Time/Absence"
        elif re.match(r"^\d+\.\s", line):
            # save any existing subcategory before switching category
            if current_subcategory and current_questions:
                data.append({
                    "global_description": GLOBAL_DESCRIPTION,
                    "category": current_category,
                    "sub_category_description": SUBCAT_DESCRIPTION,
                    "sub_category": current_subcategory,
                    "description": QUESTION_DESCRIPTION,
                    "questions": current_questions
                })
                current_questions = []

            current_category = re.sub(r"^\d+\.\s*", "", line).strip()
            current_subcategory = None

        else:
            # continuation of a long question, only if it's not a new number
            if current_questions and not re.match(r"^\d+\.", line):
                current_questions[-1] += " " + line

    # Save the last collected block
    if current_subcategory and current_questions:
        data.append({
            "global_description": GLOBAL_DESCRIPTION,
            "category": current_category,
            "sub_category_description": SUBCAT_DESCRIPTION,
            "sub_category": current_subcategory,
            "description": QUESTION_DESCRIPTION,
            "questions": current_questions
        })

    return data


def main():
    text = extract_pdf_text(PDF_FILE)
    parsed = parse_flow_text(text)

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(parsed, f, indent=2, ensure_ascii=False)

    print(f"✅ Flow JSON saved to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
