#!/usr/bin/env python3
"""
Simple multithreaded script to test chatbot API with questions from Excel file.

Usage:
    python3 test_chatbot_api.py           # Test all questions
    python3 test_chatbot_api.py 10        # Test first 10 questions only
    python3 test_chatbot_api.py 100       # Test first 100 questions only

Output:
    Creates an Excel file: chatbot_test_results_YYYYMMDD_HHMMSS.xlsx
    Format: Qno | Question | Answer from Team | Answer from our chatbot
"""

import pandas as pd
import requests
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import time
from pathlib import Path


def send_question(qno, question, lang="ja"):
    """Send a question to the chatbot API and get response."""
    url = "https://hrchatbot-d.fusoai.daimlertruck.com/api/ask"

    payload = json.dumps({
        "question": question,
        "lang": lang,
        "top": 3
    })

    headers = {
        'accept': 'application/json',
        'accept-language': 'en-GB,en-US;q=0.9,en;q=0.8',
        'content-type': 'application/json',
        'origin': 'https://hrchatbot-d.fusoai.daimlertruck.com',
        'priority': 'u=1, i',
        'referer': f'https://hrchatbot-d.fusoai.daimlertruck.com/{lang}',
        'sec-ch-ua': '"Google Chrome";v="143", "Chromium";v="143", "Not A(Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-origin',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36',
        'x-session-id': 'de69086081bc',
        'x-user-id': '5eceffa9-01be-4554-bb85-59369685d533',
        'Cookie': ''
    }

    try:
        response = requests.post(url, headers=headers, data=payload, timeout=30)

        if response.status_code == 200:
            try:
                result = response.json()
                answer = result.get("answer", "No answer found")
                print(f"✓ Q{qno}: {question[:50]}...")
                return {"qno": qno, "question": question, "answer": answer, "status": "success"}
            except json.JSONDecodeError:
                print(f"✗ Q{qno}: JSON decode error")
                return {"qno": qno, "question": question, "answer": f"Error: Invalid JSON response", "status": "error"}
        else:
            print(f"✗ Q{qno}: HTTP {response.status_code}")
            return {"qno": qno, "question": question, "answer": f"Error: HTTP {response.status_code}", "status": "error"}

    except requests.exceptions.Timeout:
        print(f"✗ Q{qno}: Timeout")
        return {"qno": qno, "question": question, "answer": "Error: Request timeout", "status": "error"}
    except Exception as e:
        print(f"✗ Q{qno}: {str(e)}")
        return {"qno": qno, "question": question, "answer": f"Error: {str(e)}", "status": "error"}


def main():
    import sys

    print("="*70)
    print("Chatbot API Testing Tool")
    print("="*70)

    # Read Excel file generated from intents
    input_file = Path("/Users/abhishek/Desktop/HR-chatbot/automation_testing/data/Main_intents_jp_qna.xlsx")
    print(f"\nReading questions from {input_file}...")

    try:
        df = pd.read_excel(input_file)
        df = df.rename(columns=lambda col: col.strip() if isinstance(col, str) else col)
        missing_cols = {"Question", "Answer"} - set(df.columns)
        if missing_cols:
            raise ValueError(f"Missing required column(s): {', '.join(sorted(missing_cols))}")

        df = df[["Question", "Answer"]].rename(
            columns={"Question": "question", "Answer": "answer"}
        )
        df["question"] = df["question"].astype(str)
        df["answer"] = df["answer"].astype(str)
        df = df.reset_index(drop=True)
        total_questions = len(df)
        print(f"Loaded {total_questions} questions")

        # Option to limit questions for testing
        if len(sys.argv) > 1:
            limit = int(sys.argv[1])
            df = df.head(limit)
            total_questions = len(df)
            print(f"Testing limited to first {limit} questions")
    except Exception as e:
        print(f"Error reading Excel file: {e}")
        return

    # Show total question count
    print("\n" + "="*70)
    print(f"TOTAL QUESTIONS TO PROCESS: {total_questions}")
    print("="*70)

    # Calculate number of batches
    batch_size = 50
    num_batches = (total_questions + batch_size - 1) // batch_size
    print(f"\nProcessing in {num_batches} batch(es) of {batch_size} questions each")
    print("="*70)

    # Prepare results list
    all_results = []

    # Multithreading configuration
    max_workers = 5  # Number of parallel threads

    start_time = time.time()

    # Create output file name (will be updated in real-time)
    output_file = f"chatbot_test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    # Process in batches
    for batch_num in range(num_batches):
        batch_start = batch_num * batch_size
        batch_end = min(batch_start + batch_size, total_questions)
        batch_df = df.iloc[batch_start:batch_end]

        print(f"\n{'='*70}")
        print(f"BATCH {batch_num + 1}/{num_batches}: Processing questions {batch_start + 1} to {batch_end}")
        print(f"{'='*70}")

        batch_results = []

        # Use ThreadPoolExecutor for multithreading
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks for this batch
            future_to_qno = {}
            for idx, row in batch_df.iterrows():
                qno = idx + 1
                question = row['question']
                answer_from_team = row['answer']
                future = executor.submit(send_question, qno, question, lang="en")
                future_to_qno[future] = {"qno": qno, "answer_from_team": answer_from_team}

            # Collect results as they complete
            for future in as_completed(future_to_qno):
                result = future.result()
                meta = future_to_qno[future]
                result["answer_from_team"] = meta["answer_from_team"]
                batch_results.append(result)

        # Sort batch results by question number
        batch_results.sort(key=lambda x: x['qno'])

        # Add batch results to all results
        all_results.extend(batch_results)

        # Create/Update Excel file in real-time
        results_df = pd.DataFrame(all_results)
        results_df = results_df[['qno', 'question', 'answer_from_team', 'answer']]
        results_df.columns = ['Qno', 'Question', 'Answer from Team', 'Answer from our chatbot']

        print(f"\n{'─'*70}")
        print(f"Saving batch {batch_num + 1} results to {output_file}...")

        try:
            results_df.to_excel(output_file, index=False, sheet_name='Test Results')
            print(f"✓ Excel updated with {len(all_results)} total questions!")
        except Exception as e:
            print(f"✗ Error saving Excel file: {e}")
            # Fallback to CSV
            csv_file = output_file.replace('.xlsx', '.csv')
            results_df.to_csv(csv_file, index=False)
            print(f"✓ Saved as CSV instead: {csv_file}")

        print(f"Batch {batch_num + 1} completed: {len(batch_results)} questions processed")

    elapsed_time = time.time() - start_time

    # Print final summary
    print("\n" + "="*70)
    print("FINAL SUMMARY")
    print("="*70)
    print(f"Total questions tested: {total_questions}")
    print(f"Successful responses: {len([r for r in all_results if r['status'] == 'success'])}")
    print(f"Failed responses: {len([r for r in all_results if r['status'] == 'error'])}")
    print(f"Total time: {elapsed_time:.2f} seconds")
    print(f"Average time per question: {elapsed_time/total_questions:.2f} seconds")
    print(f"Output file: {output_file}")
    print("="*70)


if __name__ == "__main__":
    main()
