"""Quick diagnostic script to check what search_scrip returns for nse_fo"""
import requests
import json

# Use the running backend to query search_scrip for SBIN on nse_fo
# to inspect the pExpiryDate format and dStrikePrice keys

BASE = "http://localhost:8000"

# Test 1: Search SBIN on nse_fo via backend's search endpoint
print("=" * 60)
print("TEST 1: Search SBIN on nse_fo")
print("=" * 60)
res = requests.get(f"{BASE}/search", params={"symbol": "SBIN", "exchange_segment": "nse_fo"})
data = res.json()
print(f"Response type: {type(data)}, length: {len(data) if isinstance(data, list) else 'N/A'}")

if isinstance(data, list) and len(data) > 0:
    # Show first 3 items to inspect keys
    for i, item in enumerate(data[:3]):
        print(f"\nItem {i}: {json.dumps(item, indent=2, default=str)}")
    
    # Show all unique pExpiryDate values
    expiries = set()
    for item in data:
        exp = item.get('pExpiryDate')
        if exp:
            expiries.add(str(exp))
    print(f"\nUnique pExpiryDate values ({len(expiries)}): {sorted(list(expiries))[:5]}")
    
    # Check dStrikePrice key names
    sample = data[0]
    strike_keys = [k for k in sample.keys() if 'strike' in k.lower()]
    print(f"\nStrike-related keys in response: {strike_keys}")
    print(f"All keys: {list(sample.keys())}")
else:
    print(f"Raw response: {data}")

# Test 2: Direct search_scrip via debug endpoint to see raw API response
print("\n" + "=" * 60)
print("TEST 2: Debug scrip master info for nse_fo")
print("=" * 60)
res2 = requests.get(f"{BASE}/debug/scrip_master_info", params={"exchange_segment": "nse_fo"})
data2 = res2.json()
print(f"Debug response: {json.dumps(data2, indent=2, default=str)[:2000]}")
