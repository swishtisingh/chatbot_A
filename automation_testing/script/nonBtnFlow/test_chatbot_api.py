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
        'Cookie': '_oauth2_proxy_0=ZzvCuA0z4HwWAOhMcB_-FhKJXAcmF7lvmfCsGNEWX-eFIzt9QMpZHo3p0Zoo55gSpWJkkzr0t-tJSA7JNKY6Pg7iUaCmwHu_26oBoR5pa8ZaZe6Wev6xUcnD8v-eQ7prvTWiBxY0iH1IW0zmGzc317e9oi4zwrKWfihxcAmLVVMl5KmGxZciPx9JRWp_hVSt40K722k3d_QfVaFXxF5-eJ4wqA0rypRoNNV1SGv9jA8yFzqUosl1PE4adsCxefn3MOaiX48YyqqihKRAHkRcaMZ6czqP2E4_U7ihMdEoy_E60aTd21NAW3gTg0HrFhbeKR7Z6hDwenxsy0AUItgTVEU62kZlIXRfxmRaNh-8h6UR7FE8IuI4c6vhjTL4G07RSXXK1xwwN6e103ScGbe72oBOEAKqCc4WxPyInAwgf_otiaaVjzU8erUzNqjpD1w-I9Do_cKDtHQ_ewZbJ55ghK9F5ofDzgRhx40xCXPfW8XqWtoTfWsxHZjmZgUZSMWC0rU6nNGPo45Mw7X135C3TnnAIquYTjT-UrySQryMehHlacD5ssTdtQ40Z54eIfOpLGQ7p8cfynbFzL0YUuVxuvIgiao-EO2x0wsKogBulJhf6VitycMwNi1v5wwQJVYuSzO3aP9Bq249rVhDFl0N_pxv5OTnTp8Nj9RXfu3jzlXawduxo7qQ8PR83osI4IKjIRidlJ3jI5h8gn-xlK1Fu4snl6zhxFnCaAfBxWaxgo6GK3SFh8RhIHr47EPu83ZybTtuzRhMyZc6Z8WjZvs0t09btI0CvrOK8U1o93OWwCN7QycnBxJCfXNKnZnJUs9dxnQiYT25C3ne5xCE8piezGtjnO6OSaYUZNKchwmiE3bOhyyoVXjdboi0RWxPjabWO6blTFEpLfI8B-vaWghZkVB0-Ql4dSjQmnidyOzgIQF9XeeO6KYfBfwYCWQqbeV1fWGqR5sZLLUMfZ026Tyf2b3ddb4Q2bh2USeTIMaHcQVBnEOUWwTkYRIUf0CYq1TdwwWr9ylEhCz33h2bJBb9NAlUR3GIzQQ06Q6NIBE9uScyQiwae84hgP3oDpWTijvKV36HMt3MMKHjN979ITDIKzMHjvwIJm5-GqDWT_IvdojKc_ECFyVeCfLgcPz9jJjWGeMUhwzYAsE-4-mrVfzH0Vh1YqgDJb-ROndWtyqSYmPtjPQALOpK6H3IhP7rNLIS7C1SBvQyN-BSP2nJNt7umB3HZXBLKBSo8jdwBT2JNNRvslD66XGH_J7xQWQmwa8KSOsnlLcKDZi7jyKcHxMxRp1QcQjglrz42HmkgDJewetvLFr9GXIgSOYTm2-5eIgeF60X5IyGkNgo-zTrK0ZE_pPh7oXmJOWQ54fPYv0nGWxJuF_QNWYjHrKDRisr94TuzGzObh4K3z2dLkb5MBAcoF0CxjGwlxIuVv3iEIkmra30xtxYGFqZGbaP18smbPgbpojquG_Y4xxJy1WGOCeeSQ38njMIp2mQavskWd6xlY0U4hndLmTyhJr_u5ZoO5VStdpogSVgzQjOED1lf8MrU1DZODIXa6wi2kuToioJSF5NPhLtPRN3BDBGpjqH-CZ1f8mQKWRqblhuHxgRtI3x5BbEGpZNU1TmmPe-m-xrWfTmfyrMUOWoHHfmB9GOc67Ga7KeeKAf6_PtXlJOR43vdT0oi-yzv4E_DMUVnZaraJqneWcDhHSYZIk9jUw1crQQG9d5zLJyoQwpR0N-WSrn9BhGCrK0A9_WM5uH7fXgvGnC7PKGyVN7TcEkBG6KtGTv2SdJeaZhd_L4LNRrZdyBe7SjMYkDSF4C7Xzl08Md6pjm_YDU_ObrGTkFYJ8QtRn4tj_rC2WD19msiq_6YwSA4rL8J67wDhvknuyaovYURufK9mmsbhe2DcbbeOH80dUJl-sx25wIw7NoBjEqIQ6fCJ19ZYm1C7uw-Bw2CzanRDPGzuTmB4BFhXMhvPrNWL4Be6Hs7lUE0HX8SVq_kG1-SPBvMA-ldbViMExQW0_aOrMzDHZNs7Oy7UPhokWD_uM9wbSe2JUePGwGjiXHpoPo_mzJlzO-jMMSrRq6obg4d5aXgh33xG62PNfU6DI0RFb6aV9LQ9WAHRA2fD3Jpc3QTzUfiiJAEzJfLC33g8KBjbZf1lWoUS86lQxXq88BCmAfM4YNpQFvfG1VJpd3KtQMzvIk11YFzu5kCqe63iY1LrlmVD7TTwd_JXEzK9RjfKJGYb6bvk-ycpoaEzUawJTBfzPaAb8JEvXedkp9GpEFRvokVgMq2keSKqtNAioJAIaC0d8LPEmNnHvXYQRB3E5mlpFeKAue9CRUovkyUS8XYv9n0M_EngyBg6qv94QeOlPmbLRieDD1ZC3-pa9NnPUcLQ2x-IPeaIlZJ8vlyJUNRiWYqTuHZd87V7b3_TDHG8Bek7Eg2urvfGYbLxYp_ADo2laiWK-KXw6pCCv2eA1WFUv8HCfJuT3PqEmkhTBfTRg2A_fNGCoW5PpDYHRgO0ofYQunu1eaIo3WAlWR4wQdwZDnhBLgmfkFEPdb4XKS9twP2S_5y9pvmAHt9T__FGMEI1unFjFdzLlWE-SE07ppiMwWdWpLc1607JJWSD93vVljXdMLoWz_eJAYdhO4rXEw0eTFVVKLQHIrirxklEzMAgINn-42eYSRb3Np9qG4Fh4LSgXS09J4uP4nGMx_NyxP6BWpOzhfnRUO8ll51ENoYZRJc0Jk-qhJcq2vnvzedNj0GjdzzEeJBTrec0WxtDsTFTfwKY5kY1OqnTYDXC9Gpq-hraRcvA0z5wKssJW66kMNYyqHrNP7k5bY7a_eDxWnEykWxa0GHK4vSPu9NdPxrC9085hPIqLqGKHLh5HltvG-fOQ_cKRDi3fNPry-Rs02fOrRVHtWOViezcYwHxIuhp9JJfeeUqZU013uFdr8pJwAncc-mvPOgAgQ7obIywh7VLL5PqiARmsoXZId8tNfEpkzztMQs5r_s7HY-jy4vz-aSqSCZN9j7LNjGSWORlYJz2LPWKbhlhKbgsiVfiTw05E2d-9r_OMAdXWoLzynYZAFImhAsbsNiNQAaZ-xOABbodO0XQ9BAWyHXWYib4HrGHL4Jfo_xgA3NQO1us_G5z9dhL_DBEaWwXw6f5pszpb6QP5Qp8hEpQd3xCkiyhA_w2v-44_jXVBRpbwdyzBnbyRxhbwkf-uiSDA6wY8pn7sORdY72MQGXl_8xKocn9629n-jpZsfpNbtdZLmI1yiA9fCDn-G5TsLZ4pWYmAF0LnxuKMivERnrGejJA3w5BOESkBkOVjbllOAwhVFv8Ka0TPDPfOcZ3aUllRrb6QDq5YqtxN62gFjR7Mm_6Ivd-yQAQ6Kgx2TiQC3w5UpOV0KJ-wMkX0R3Rlb2rDFQjRk5lv6LdrpBx-gHzYHdiI1v9CpDZKK59z_UXBX1yqo1c4PSH1_T100vtJVrXaL8Q1d7GbKLGengymxQYgo53UN2CVOboNoOecf_J3C46TJ4M0DOpCVqTDkQGw78BiHQ4JDNrsoKt53xO1kOhdow6xwc2dBtrqEA0Ph41huv6kzICWf2CpFaUwIa58tHX5gEEhA3Ou5Uu4GoRwL_hWeth_9K65elIeNQVx8X39XQ-qh8aletcdnMz9m8Vmm0gYlyUCNffwd6dvb6uLvsM-fQbEEJUkgal5UNhKMesWo5Hg_UG2E5qZ8xsNi0g2bVIdgYcHKn31VCbA5TCrrqMiwG7N9OVs3fGTgd944PBMfHW1k0jn83UNBWSZ6Jq7s-thnL8E5OKwkKlal3xidIagJ8V201lm1YJxS14ty05h75clx8-_g5pmhloiw_4Sfu7SOeLi3x1-04aSDgG1lK0yDPVVVIDxij6srtUry-RgRXtRsrBBxJ9ujfTku2wvEPZTJJ66; _oauth2_proxy_1=nRMpGZyasAFRNNYRsWK0eOeWb6a3Ndrnkg20TiIZKInJjesIUVIaBLb5sfImUqWtNpE8mA7uPPpRdodp3ckkZvzUcmUIfua0R3wywzU0xOYDFXTmcNk85FX_BfEIdrzjuwJPe16fjq-Q44dswEv5hDnrUNOXH-hJccpODxxjCmXwLvvEwScecFOpveU6jMDRDDnzVLeeXp0-OUtZohA_nPdutJKpdr9Dzuvh1UPeRZLQ2Ny0s_oluIOwn2VQ23Co4FcU_NXVwOkSi3rNcio-y30O4O66vUZGEdbIL3du7wbA1uS_2k89p4prtSsA7ZJQ02CiD6j19s9m-VWHdGPuZRVaba5ycUP9XokKCGWhpQ3lt_rNjDnAQGm8thuCcv7H7IX3L4FbLV_XCJ3v3I7v3mWjzOhynJe_k_cV33B6zGXUI6rjcNzjyEooyYVny6s6YUi_RlQiiLaC8aNlv5KzGsRwgsQuL1S-RYxGVqUk2RdBAPQgUS3kd1Lxvp0U-X1J4xJYDdrD0M5nPklmjRgJUQvKQTcyfjDNrhMGR5NqEhatXXs9qYXaTBmTn_ZpWRcIMT0xZQQHuD9dFnvy50Jdlkxv6KGirWjuC4jNBBSkghdblsSK-eljhgtcuF5SFOtRNEMZRce6DwazFGYzaL_yji5JG5N386Nh5fg==|1765380396|GxWidONQxE6F6WOoUQxRKk3Uw2DFaAG8NVl52g_m4mo='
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
