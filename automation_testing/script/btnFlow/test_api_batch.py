import pandas as pd
import requests
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
import time

# Lock for thread-safe operations
print_lock = Lock()

def send_api_request(row_data):
    """
    Send API request for a single question

    Args:
        row_data: Dictionary containing row information

    Returns:
        Dictionary with row data and API response
    """
    url = "https://hrchatbot-d.fusoai.daimlertruck.com/api/flow/answer"

    payload = json.dumps({
        "lang": "en",
        "category": row_data['Category'],
        "subcategory": row_data['subcategory'],
        "question": row_data['Question']
    })

    headers = {
        'accept': 'application/json',
        'accept-language': 'en-GB,en-US;q=0.9,en;q=0.8',
        'content-type': 'application/json',
        'origin': 'https://hrchatbot-d.fusoai.daimlertruck.com',
        'priority': 'u=1, i',
        'referer': 'https://hrchatbot-d.fusoai.daimlertruck.com/ja',
        'sec-ch-ua': '"Google Chrome";v="143", "Chromium";v="143", "Not A(Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"macOS"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-origin',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36',
        'x-session-id': 'de69086081bc',
        'x-user-id': '5eceffa9-01be-4554-bb85-59369685d533',
        'Cookie': 'oauth2_proxy_0=ZzvCuA0z4HwWAOhMcB_-FhKJXAcmF7lvmfCsGNEWX-eFIzt9QMpZHo3p0Zoo55gSpWJkkzr0t-tJSA7JNKY6Pg7iUaCmwHu_26oBoR5pa8ZaZe6Wev6xUcnD8v-eQ7prvTWiBxY0iH1IW0zmGzc317e9oi4zwrKWfihxcAmLVVMl5KmGxZciPx9JRWp_hVSt40K722k3d_QfVaFXxF5-eJ4wqA0rypRoNNV1SGv9jA8yFzqUosl1PE4adsCxefn3MOaiX48YyqqihKRAHkRcaMZ6czqP2E4_U7ihMdEoy_E60aTd21NAW3gTg0HrFhbeKR7Z6hDwenxsy0AUItgTVEU62kZlIXRfxmRaNh-8h6UR7FE8IuI4c6vhjTL4G07RSXXK1xwwN6e103ScGbe72oBOEAKqCc4WxPyInAwgf_otiaaVjzU8erUzNqjpD1w-I9Do_cKDtHQ_ewZbJ55ghK9F5ofDzgRhx40xCXPfW8XqWtoTfWsxHZjmZgUZSMWC0rU6nNGPo45Mw7X135C3TnnAIquYTjT-UrySQryMehHlacD5ssTdtQ40Z54eIfOpLGQ7p8cfynbFzL0YUuVxuvIgiao-EO2x0wsKogBulJhf6VitycMwNi1v5wwQJVYuSzO3aP9Bq249rVhDFl0N_pxv5OTnTp8Nj9RXfu3jzlXawduxo7qQ8PR83osI4IKjIRidlJ3jI5h8gn-xlK1Fu4snl6zhxFnCaAfBxWaxgo6GK3SFh8RhIHr47EPu83ZybTtuzRhMyZc6Z8WjZvs0t09btI0CvrOK8U1o93OWwCN7QycnBxJCfXNKnZnJUs9dxnQiYT25C3ne5xCE8piezGtjnO6OSaYUZNKchwmiE3bOhyyoVXjdboi0RWxPjabWO6blTFEpLfI8B-vaWghZkVB0-Ql4dSjQmnidyOzgIQF9XeeO6KYfBfwYCWQqbeV1fWGqR5sZLLUMfZ026Tyf2b3ddb4Q2bh2USeTIMaHcQVBnEOUWwTkYRIUf0CYq1TdwwWr9ylEhCz33h2bJBb9NAlUR3GIzQQ06Q6NIBE9uScyQiwae84hgP3oDpWTijvKV36HMt3MMKHjN979ITDIKzMHjvwIJm5-GqDWT_IvdojKc_ECFyVeCfLgcPz9jJjWGeMUhwzYAsE-4-mrVfzH0Vh1YqgDJb-ROndWtyqSYmPtjPQALOpK6H3IhP7rNLIS7C1SBvQyN-BSP2nJNt7umB3HZXBLKBSo8jdwBT2JNNRvslD66XGH_J7xQWQmwa8KSOsnlLcKDZi7jyKcHxMxRp1QcQjglrz42HmkgDJewetvLFr9GXIgSOYTm2-5eIgeF60X5IyGkNgo-zTrK0ZE_pPh7oXmJOWQ54fPYv0nGWxJuF_QNWYjHrKDRisr94TuzGzObh4K3z2dLkb5MBAcoF0CxjGwlxIuVv3iEIkmra30xtxYGFqZGbaP18smbPgbpojquG_Y4xxJy1WGOCeeSQ38njMIp2mQavskWd6xlY0U4hndLmTyhJr_u5ZoO5VStdpogSVgzQjOED1lf8MrU1DZODIXa6wi2kuToioJSF5NPhLtPRN3BDBGpjqH-CZ1f8mQKWRqblhuHxgRtI3x5BbEGpZNU1TmmPe-m-xrWfTmfyrMUOWoHHfmB9GOc67Ga7KeeKAf6_PtXlJOR43vdT0oi-yzv4E_DMUVnZaraJqneWcDhHSYZIk9jUw1crQQG9d5zLJyoQwpR0N-WSrn9BhGCrK0A9_WM5uH7fXgvGnC7PKGyVN7TcEkBG6KtGTv2SdJeaZhd_L4LNRrZdyBe7SjMYkDSF4C7Xzl08Md6pjm_YDU_ObrGTkFYJ8QtRn4tj_rC2WD19msiq_6YwSA4rL8J67wDhvknuyaovYURufK9mmsbhe2DcbbeOH80dUJl-sx25wIw7NoBjEqIQ6fCJ19ZYm1C7uw-Bw2CzanRDPGzuTmB4BFhXMhvPrNWL4Be6Hs7lUE0HX8SVq_kG1-SPBvMA-ldbViMExQW0_aOrMzDHZNs7Oy7UPhokWD_uM9wbSe2JUePGwGjiXHpoPo_mzJlzO-jMMSrRq6obg4d5aXgh33xG62PNfU6DI0RFb6aV9LQ9WAHRA2fD3Jpc3QTzUfiiJAEzJfLC33g8KBjbZf1lWoUS86lQxXq88BCmAfM4YNpQFvfG1VJpd3KtQMzvIk11YFzu5kCqe63iY1LrlmVD7TTwd_JXEzK9RjfKJGYb6bvk-ycpoaEzUawJTBfzPaAb8JEvXedkp9GpEFRvokVgMq2keSKqtNAioJAIaC0d8LPEmNnHvXYQRB3E5mlpFeKAue9CRUovkyUS8XYv9n0M_EngyBg6qv94QeOlPmbLRieDD1ZC3-pa9NnPUcLQ2x-IPeaIlZJ8vlyJUNRiWYqTuHZd87V7b3_TDHG8Bek7Eg2urvfGYbLxYp_ADo2laiWK-KXw6pCCv2eA1WFUv8HCfJuT3PqEmkhTBfTRg2A_fNGCoW5PpDYHRgO0ofYQunu1eaIo3WAlWR4wQdwZDnhBLgmfkFEPdb4XKS9twP2S_5y9pvmAHt9T__FGMEI1unFjFdzLlWE-SE07ppiMwWdWpLc1607JJWSD93vVljXdMLoWz_eJAYdhO4rXEw0eTFVVKLQHIrirxklEzMAgINn-42eYSRb3Np9qG4Fh4LSgXS09J4uP4nGMx_NyxP6BWpOzhfnRUO8ll51ENoYZRJc0Jk-qhJcq2vnvzedNj0GjdzzEeJBTrec0WxtDsTFTfwKY5kY1OqnTYDXC9Gpq-hraRcvA0z5wKssJW66kMNYyqHrNP7k5bY7a_eDxWnEykWxa0GHK4vSPu9NdPxrC9085hPIqLqGKHLh5HltvG-fOQ_cKRDi3fNPry-Rs02fOrRVHtWOViezcYwHxIuhp9JJfeeUqZU013uFdr8pJwAncc-mvPOgAgQ7obIywh7VLL5PqiARmsoXZId8tNfEpkzztMQs5r_s7HY-jy4vz-aSqSCZN9j7LNjGSWORlYJz2LPWKbhlhKbgsiVfiTw05E2d-9r_OMAdXWoLzynYZAFImhAsbsNiNQAaZ-xOABbodO0XQ9BAWyHXWYib4HrGHL4Jfo_xgA3NQO1us_G5z9dhL_DBEaWwXw6f5pszpb6QP5Qp8hEpQd3xCkiyhA_w2v-44_jXVBRpbwdyzBnbyRxhbwkf-uiSDA6wY8pn7sORdY72MQGXl_8xKocn9629n-jpZsfpNbtdZLmI1yiA9fCDn-G5TsLZ4pWYmAF0LnxuKMivERnrGejJA3w5BOESkBkOVjbllOAwhVFv8Ka0TPDPfOcZ3aUllRrb6QDq5YqtxN62gFjR7Mm_6Ivd-yQAQ6Kgx2TiQC3w5UpOV0KJ-wMkX0R3Rlb2rDFQjRk5lv6LdrpBx-gHzYHdiI1v9CpDZKK59z_UXBX1yqo1c4PSH1_T100vtJVrXaL8Q1d7GbKLGengymxQYgo53UN2CVOboNoOecf_J3C46TJ4M0DOpCVqTDkQGw78BiHQ4JDNrsoKt53xO1kOhdow6xwc2dBtrqEA0Ph41huv6kzICWf2CpFaUwIa58tHX5gEEhA3Ou5Uu4GoRwL_hWeth_9K65elIeNQVx8X39XQ-qh8aletcdnMz9m8Vmm0gYlyUCNffwd6dvb6uLvsM-fQbEEJUkgal5UNhKMesWo5Hg_UG2E5qZ8xsNi0g2bVIdgYcHKn31VCbA5TCrrqMiwG7N9OVs3fGTgd944PBMfHW1k0jn83UNBWSZ6Jq7s-thnL8E5OKwkKlal3xidIagJ8V201lm1YJxS14ty05h75clx8-_g5pmhloiw_4Sfu7SOeLi3x1-04aSDgG1lK0yDPVVVIDxij6srtUry-RgRXtRsrBBxJ9ujfTku2wvEPZTJJ66; _oauth2_proxy_1=nRMpGZyasAFRNNYRsWK0eOeWb6a3Ndrnkg20TiIZKInJjesIUVIaBLb5sfImUqWtNpE8mA7uPPpRdodp3ckkZvzUcmUIfua0R3wywzU0xOYDFXTmcNk85FX_BfEIdrzjuwJPe16fjq-Q44dswEv5hDnrUNOXH-hJccpODxxjCmXwLvvEwScecFOpveU6jMDRDDnzVLeeXp0-OUtZohA_nPdutJKpdr9Dzuvh1UPeRZLQ2Ny0s_oluIOwn2VQ23Co4FcU_NXVwOkSi3rNcio-y30O4O66vUZGEdbIL3du7wbA1uS_2k89p4prtSsA7ZJQ02CiD6j19s9m-VWHdGPuZRVaba5ycUP9XokKCGWhpQ3lt_rNjDnAQGm8thuCcv7H7IX3L4FbLV_XCJ3v3I7v3mWjzOhynJe_k_cV33B6zGXUI6rjcNzjyEooyYVny6s6YUi_RlQiiLaC8aNlv5KzGsRwgsQuL1S-RYxGVqUk2RdBAPQgUS3kd1Lxvp0U-X1J4xJYDdrD0M5nPklmjRgJUQvKQTcyfjDNrhMGR5NqEhatXXs9qYXaTBmTn_ZpWRcIMT0xZQQHuD9dFnvy50Jdlkxv6KGirWjuC4jNBBSkghdblsSK-eljhgtcuF5SFOtRNEMZRce6DwazFGYzaL_yji5JG5N386Nh5fg==|1765380396|GxWidONQxE6F6WOoUQxRKk3Uw2DFaAG8NVl52g_m4mo='
    }

    try:
        response = requests.post(url, headers=headers, data=payload, timeout=30)

        # Extract answer from response
        if response.status_code == 200:
            try:
                response_data = response.json()
                # Assuming the API returns answer in 'answer' field, adjust if needed
                chatbot_answer = response_data.get('answer', response.text)
            except json.JSONDecodeError:
                chatbot_answer = response.text
        else:
            chatbot_answer = f"Error: Status {response.status_code}"

        with print_lock:
            print(f"Processed Q{row_data['qno']}: {row_data['Question'][:50]}...")

        return {
            'qno': row_data['qno'],
            'chatbot_answer': chatbot_answer,
            'status': 'success'
        }

    except Exception as e:
        with print_lock:
            print(f"Error processing Q{row_data['qno']}: {str(e)}")

        return {
            'qno': row_data['qno'],
            'chatbot_answer': f"Error: {str(e)}",
            'status': 'error'
        }

def process_excel_with_api(input_excel, output_excel, batch_size=50, max_workers=10):
    """
    Process Excel file and send API requests in batches with multithreading

    Args:
        input_excel: Path to input Excel file
        output_excel: Path to output Excel file
        batch_size: Number of questions to process in each batch
        max_workers: Maximum number of concurrent threads
    """
    # Read Excel file
    print(f"Reading Excel file: {input_excel}")
    df = pd.read_excel(input_excel)

    print(f"Total questions to process: {len(df)}")

    # Add new column for chatbot answer
    df['Answer from chatbot'] = ''

    # Process in batches
    total_questions = len(df)

    for batch_start in range(0, total_questions, batch_size):
        batch_end = min(batch_start + batch_size, total_questions)
        batch_df = df.iloc[batch_start:batch_end]

        print(f"\n{'='*60}")
        print(f"Processing batch: Questions {batch_start + 1} to {batch_end}")
        print(f"{'='*60}")

        # Prepare batch data
        batch_data = []
        for idx, row in batch_df.iterrows():
            batch_data.append({
                'qno': row['qno'],
                'Category': row['Category'],
                'subcategory': row['subcategory'],
                'Question': row['Question'],
                'index': idx
            })

        # Process batch with multithreading
        results = {}
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_qno = {executor.submit(send_api_request, data): data for data in batch_data}

            for future in as_completed(future_to_qno):
                result = future.result()
                results[result['qno']] = result['chatbot_answer']

        # Update DataFrame with results
        for data in batch_data:
            qno = data['qno']
            idx = data['index']
            df.at[idx, 'Answer from chatbot'] = results.get(qno, 'No response')

        print(f"Batch {batch_start // batch_size + 1} completed!")

        # Small delay between batches to avoid overwhelming the server
        if batch_end < total_questions:
            print("Waiting 2 seconds before next batch...")
            time.sleep(2)

    # Save to Excel
    print(f"\n{'='*60}")
    print(f"Saving results to: {output_excel}")
    df.to_excel(output_excel, index=False, engine='openpyxl')
    print(f"Processing complete! Total questions processed: {len(df)}")
    print(f"{'='*60}")

if __name__ == "__main__":
    input_file = "/Users/abhishek/Desktop/HR-chatbot/automation_testing/script/btnFlow/flow_jp.xlsx"
    output_file = "/Users/abhishek/Desktop/HR-chatbot/automation_testing/script/btnFlow/flow_jp_with_responses.xlsx"

    # Process with batch size of 50 and 10 concurrent threads
    process_excel_with_api(input_file, output_file, batch_size=50, max_workers=10)
