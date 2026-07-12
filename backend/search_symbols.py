import os
import json
import logging
from neo_api_client import NeoAPI

# Set up credentials path
cred_path = r"c:\Users\sunju\AntiGravityProjects\kotakapi\Kotak-neo-api-v2\backend\cred.json"
with open(cred_path, "r") as f:
    cred = json.load(f)

client = NeoAPI(
    consumer_key=cred["consumer_key"],
    consumer_secret=cred["consumer_secret"],
    environment=cred["environment"]
)

# Login
client.login(
    mobilenumber=cred["mobile_number"],
    password=cred["password"]
)
client.session_2fa(OTP=cred["mpin"])

symbols = ["RELIANCE", "SBIN", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "TATAMOTORS", "ITC", "BHARTIARTL", "AXISBANK", "LT", "M&M"]
results = {}

for sym in symbols:
    try:
        res = client.search_scrip(exchange_segment="nse_cm", symbol=sym)
        # Find the one where pTrdSymbol == sym + "-EQ"
        target_eq = sym + "-EQ"
        token = None
        for item in res:
            if item.get("pTrdSymbol") == target_eq:
                token = item.get("pSymbol")
                pGroup = item.get("pGroup")
                pDesc = item.get("pDesc")
                print(f"Found: {sym} -> Token: {token}, Group: {pGroup}, Desc: {pDesc}")
                results[sym] = token
                break
    except Exception as e:
        print(f"Error searching {sym}: {e}")

print("FINAL RESULTS MAPPING:")
print(json.dumps(results, indent=2))
