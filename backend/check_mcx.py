import pandas as pd
import requests
import io
import json

url = "https://mis.kotaksecurities.com/script-details/1.0/masterscrip/file-paths"
headers = {
    "Authorization": "c2575a27-dc25-46ba-9138-51a77350024b",
    "Content-Type": "application/x-www-form-urlencoded"
}

try:
    r = requests.get(url, headers=headers)
    data = r.json()["data"]
    mcx_url = [f for f in data["filesPaths"] if "mcx_fo" in f][0]
    csv_r = requests.get(mcx_url)
    df = pd.read_csv(io.StringIO(csv_r.text))
    df = df.rename(columns=lambda x: x.strip())
    
    matches = df[df["pTrdSymbol"].str.contains("CRUDEOILM16JUL26", na=False)]
    print("Matches for CRUDEOILM16JUL26:")
    print(matches[["pSymbol", "pTrdSymbol", "iLotSize", "lLotSize"]])
    
    exact_match = df[df["pTrdSymbol"] == "CRUDEOILM16JUL267000CE"]
    print("\nExact match for CRUDEOILM16JUL267000CE:")
    print(exact_match)
except Exception as e:
    print("Error:", e)
