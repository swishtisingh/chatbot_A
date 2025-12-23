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
        'Cookie': '_oauth2_proxy_0=_lrkO_4KcxaqJTOUv7_xX2aCo4LqHf42p115HJvKBsszm41d8AkvP59Xd_irXx7_DYx1nW3e6EKFHje9TEGSPPsK1hIsMNbNkar6XatJ5qL7LTYzGYZca0gXMFmAdQPApXKwYOnaqEXowVtKjnvBYQM9ShSrBGzwD6RWaISN6zYgICpGdyIyZt1XhWi37gQtZ4Qu-LLCjqLbfErNbOfZj_nlultbMxb-o8O5z1UMeGvFMPLXv92hixOWLOEJSOaBGKDFer4ESEfIqZsctJ9Ro_DAR4sz5YXzrTdV3blxusx35t5Wj4czB1wWNNDn4fKs0oo-Q0Mp0trgx66Do5BvnVGJEXHGagoy0g9Iv-oJlY88t--wYEBq_A4shvr_XH-sEMfgYOiRBlJE7zXiSfzIvGz-psmc5oCyuiv59lzrcVpvVglypv1PDfcZu4kJZoZK3u51tLIRSJ-X1hsZJYLYzUPsGl7aL8NkE439X_rOK55069Tj9cMAcyaNa-bhk9gzd-bOedjMUMtrg6ui_Vs7aqm4nLyvGFJmAPo8KySArFsDOh0gxCxqmedf5ZBmOwyeV-3IUcDw1APJp3zpMti7DvvJtkhr6f7afUVFDydtgUrpr6yjEGoGtSRDs_RNAIyo9k14shnEgexW3gYpAKHO0LBr7vVwzWW1LGktLQKR6mdFt_ng1jIU3O-11b-SuNWTQJ3slx0BMh1oK7WU3BIQZavENLNLH2iSfyfiwIkIk8KVXDfqkqabc9PGHI1x0BWZTXpPrnD1kPaMXxrUFP5AJyyl4-dgRsXWAIACWkQrhfSrTit3U3ro3jJrHsjGQGvxApRXg9a3oSWXVLVxiMJaSTZqxxANSqei3VFJisf_jxru6iTiUk7YyxByQmqoDaBhtXlHF9NK1Th28SXYS_zfhx83R0TI6tMyTqsnv650viZ97osTNixywND4wnNz5ACK3IYBtpnpHlEPNHiXpwEiuTEGCTWijE04flHaR6qK7WP1xZWWMuugNS1h_6QCkM2-738cQuGKt4lG_-T4KxD99G31bJXAkr2s37V8RUb9Rk-n-JZZDmOfQ3RGvOb_ulbTV08UC7p1pptBSv5qbxltKWezTIovtyDA2CEgH3V77rkebtd83BUv87wQwiCXUj2d_ZDkegVUKI51uYLqJQZFskhkmSlpn4pJVuF5z_zD5w5Ul87Yx3aXppq4LH99ilvdih4_WMVhLX0df6DY1cI9mLTTgwOmPS6Rcx8qS53KbZoWh6UJ59kwsFb8Z76vVBIIcEQQ-AMAdj2B3LU2-6MDj2CGKwX_N-w6NUSPDs8shh2HWH5TI-Ru_zXQhIzmI4WVwUEQLKCUFSHm2wzNfuIRxDKL2T189tvDy3-ujLNFmEpXUFXHpQe881pSYY7DWoQOWM7qqrtesVN548HzHcSOy_-lt_UXCG_DaNhB3iKr-EfAqhhjVfcPGEN1refoD71d-M4JX9oS1FCj-B6162WFIbd1286jZdih9zcVCAUQgpTwDKrvIJ8eVDk4_ECCuW4RyyXQg4bsJmnowrlMr8Kml9LTLnomKHWG-PgU4drepbeCx3dIQSk01fRGARPsdeJje5ntb9FKbE-8ro34Mzym3YFY0j4UWVqHo6tAYu_yLlLC3sVkBsGsM2YDtptouTJkmMDHnuCYoF9pjEiAmmpCFoVWGr6vzrx8jus3WMgL5X95UV8VmQGDOnL4wc54RA-3LkBt9PUrOFOclIqto8xV4sY4l5ZNh-lzKM2dKoyjaLpnUAxF2F_DBjz98q4UOxGifKJeh7-hdBb1Vvb3UeH_7MKgeZEuWLIRoEtghXS7xWS6Z1doFdbjdppSXpXnrc2rCRUwoQvs6UQxRZ9bOR0hnyT7po0Y8mE1sDrpj7xeu7FCCdbruXVvJzfrHP4nR2wLh4t0Swjo6MyPF02XIY24mj3adedLWeU2dQ5XO3EM9Q-yHcsS_GeIYrzI92ls0woAcybj75t-CtMUirxlSpVzuVSzg5_hDkDLRvcLaNVa_x6Zlvz5JfeUS-FYYG3NgGApVryOVYKXodeZ6E6zY_yAMLM08t3uw5r9GtzO0Q3PEGZ7FtMyn_eB3r_Zs-ovM2BfxxAi0eyAWg2e72pqSkWJBikn7R-0N_0uiuXyH0zLfhrMGXdWc1pghwDb14JFBHg4hczufLqpjenj1va7it-_so5vC2fgUs6odDaPjedhJawvav1yZ-M_h50GRaOCQiFBX3WP9BpO5pj3GGCapVB-pmG1JqzV7Mu1n6KmeiSww50XzixOOSxqAO7nUdvpHHYInrna1kFUvE3PyYpqPus88zfyW6kJdH1YWZcE_b_szzLfjNsPKjUpjabZNVIx4w87coG_JQuqW3xJ9DqAXp24yhFn_m8O_pJncR9JAZNNxBRFPQ8EINg4X0Qkp_i7REKrNVQ_v9qxpmfoEgx2JBUuiThE95cY7ZzhVbrh-wg0Ge-JfADS3_U8t0tc6u32FuQK0twC9moSd5ieQ4dE-oojtq8P0e-PpQyFthUh_VcP0OwsBWjQ0WZus152K3-rtM-E7PfsU-EthWJskXj1Hb4lumdWqUIADDoODTsRqvup4cyB6bCDuO04wFFWKnW8h1PG2UtP3-5-sVAyyD59KS0EjDtWGxrIWpfywFMRf9jP2j7D7RqmJdnkDOAZnlkErbsan02v63LbcrUH5XUV2QCW5SI9f9daQzTPfaDETsR2v-Zn0ywgJBgPJPyhX-F6rAtke_95zXFEL-ytIJjpn_UU85kAYvopuTpTuosjgNMuGJi66-KdpxCWWag348pNG1tFCzelb1MtPykpkSy2DtpISbYci2GSCbxiOrVKFyExFQdWwZ3hiu4vrDHDYZLJOkWQ-7fvOud6-sfBVPXyAEbCMhB-nLrFJL5D68pupa1z3xuKChFywkx8SON3VOCAIFtDdJO98Lg_lHLV6ueFu-m6L8U6EwNuwlI3dEwCHc5EzN1GY4dcfaAr8Iz1n_6IJUy8YCew2iN5AsRbMlnr6xqdGQvNxeP2ehaq4VKTkcwowZHn2r6PUF77ivWEmc93FNz75txydxyAoTsJ9ftae6ER7DVGNfmZ7niUHcmNPIxiKJbGhkNRLIsqZ7hDV6wMCQD0uNARJuZynhOp1k2YKmVpDqzHSM50bXUIjud0ZFXxw4Nj5mX0rT4Tcmf2RNEXcqkEzQc6GSHzqdhkWFMNssP1f_FHW9XKNdLSbTtptAxqoSkKuaduiwiaHvSNHCvSqruPnp2UwakAYGRQKeVewqtErwth0uc4qN6ZCjAXPKXWpXbzvH_ZVulHBKW4OtEsBUObodZtOVRXXLAHPu6Lfuh1F4RLWyBnp5NB2i7qaIAeIHKRKKoI6BGQXhcyfgXU-WhXBSoybSl7ufmmn7kdgiwccO4VFHeYl9kxr8T7c_cqCtDKUEoUFE0tCKUlKJ96LSNriOQVPjX762qu7MxnKiNA1sCVIYryXG_8G5MsehL4Ohab7Vvt73XcjXh_zKCI2WFx4Sc3fR7fHepnE0Wva6XKm-e1HKAVLwrS7LBhdUYyNGea2Qp8_XudjHXGEyUAnx6F8voGhe0Lman8EvDQAEGjdcP73qjWu1bCo6ShFj-OEKLQXTqYKUEeIzhUqHo6PMCRL_yr9Epe-bcXV5Un1gNJzoUz9etMk68GL1iJGS5QwW2AMTogCULi566jtXUh4qayn4KDNzoP95DjsR0kRQKsDSYC17byNOj3KrFaLPf_0iz_T_IIrLAQVvuXIpvBG0LJSelfIuUUY6rtrjn66ztHI4V1FP4sAMrxPkCkxRP-9snnH53_-wVNZ7aAZR_To6xLls6v-8Essulwxj1sXMJhqZRmSmWd-jYeeJWl3isRTZfwiJMeWwjNuvx3hjJaN-nY0Gk_PycUpTX_BKE; _oauth2_proxy_1=wCsLEX9j04HYLnQmq6OeZCcC9c-LTx0qSPsjBjs-ihaMmQh3CKgtf85i6p1G3UMzhM_SL2_2F4a_rXC03eDFR2Vt6jYkvgMSwkUAxD82gHAqGD0goU4Puu2j-hWT6vQaGCSJMat6FnTOC_bQBi_7DD8muiOubY_FgItMKEb333aNzXjU6pa2k9luhgaG1Xtqm3tuLa_XW2_Cxu7E3aQgE2I_1JB4JvgudUMDQzWKUDnK_7Guaez8FXvXOUNuoGNInT2WjkddaB5zvcM5ocRZHoND-xuY5CsoMCrleBCZ4TOCpYMIrLFqqwmG3LzxAH4-3tDimH0cWmYzpNsS51BYx5hph7FRPk90yU1yH5nJUNsIBSP3Sl5QbHLd8g4NqTcQ18Fn0dyazrtcj3pHYfyejkuLL-MyJLb5w0laQ_Uj065sFI7rPVbDmcxJm3L4rKg0KDt9id_R2WDYKcFNVuH_0xplN1yDRsrXJFJvxw-YNF1GU2n6NvmduFGzLVUA2axV1YROwepZoC2b0O8cz2PshgpjROybDSUFuoDk7yWY7jypwhcepcl_u5X31VWDYfusbprfPmVOTLg_TIEk12pvGXf7GKsknHqIP7Dy_LoeCfNkVTCBLT5yBNq9zuxYE_hrEPAO9rOgiT4BRGazuCRRSXM6t0-paIEOH4mwYAKmRGDnfPZ8H_Kg-mYNKumxyJXFfL-O60A_7Aq_YhPdGlIiLt-4xvQcu0YKC6OOJnvv8xVAyp8c5djFFhLFlpo0jp6sAiJ1Y9rdBE3j9OP53D2Q98LXBMByiEPUveEPq4mRi32vgTdqSHcgW6YF0aM58rTJtQhxOyNzUOcMgNG_1kk5puM3HJ_3ttHKYPkybZbqSPA3qnW8U8lJR057C09EoZq5Y_7kriprWCw3hrSft41s8SjpSubQ-wVvs6ZczoMorkm459A==|1765557592|hlJjj7JGExnDh3fH_fMLgEtRT8SzyKZnBi5ppBqdM7M='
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
    input_file = Path("/Users/abhishek/Desktop/HR-chatbot/automation_testing/script/ingestFlow/common_questions.xlsx")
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
