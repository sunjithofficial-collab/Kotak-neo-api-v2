import sys
import os
import json
import asyncio
from datetime import datetime

# Ensure the root directory is in python path to import neo_api_client
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from neo_api_client import NeoAPI
from neo_api_client.api.quotes_neo_symbol_api import QuotesAPI
from backend.models import LoginRequest, OTPRequest, ValidateOTPRequest, OrderRequest, CancelOrderRequest, QuoteRequest, ModifyOrderRequest, AgentAnalyzeRequest
import requests
# from backend.agent import AnalystAgent

app = FastAPI()
# Reload Trigger 3 (Search Fix Applied)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global client instance
client = None
active_sockets = set()
cached_fno_symbols = None

def on_message(message):
    print("WS Message:", message)
    try:
        with open("websocket_debug.log", "a") as f:
            f.write(f"WS Message: {json.dumps(message)}\n")
    except:
        pass
    for sock in list(active_sockets):
        try:
            asyncio.create_task(sock.send_text(json.dumps(message)))
        except Exception:
            pass

def on_error(error):
    print("WS Error:", error)

def on_close(message):
    print("WS Close:", message)

def on_open(message):
    print("WS Open:", message)



# Hardcoded Credentials (as requested)
HC_MOBILE = "+917907996758"
HC_UCC = "ZQKAB"
HC_CONSUMER_KEY = "c2575a27-dc25-46ba-9138-51a77350024b"

def get_active_client():
    return client

# Initialize Agent
# agent = AnalystAgent(get_active_client)

@app.on_event("startup")
async def startup_event():
    pass
    # Start the agent loop in the background
    # It will simply sleep and wait until 'client' is populated by login
    # asyncio.create_task(agent.run_loop(symbol="NIFTY 50", interval=30))  # Check every 30s

# @app.get("/agent/signals")
# async def get_agent_signals():
#     # Return the latest results
#     if not agent.latest_result:
#         return {"active": True, "count": 0, "signals": []}
#         
#     # Convert dict to list
#     signals_list = list(agent.latest_result.values())
#     
#     # Sort: "BUY"/"SELL" signals first, then by RSI deviation from 50
#     def sort_key(item):
#         is_signal = 1 if item.get("signal") in ["BUY", "SELL"] else 0
#         rsi_dev = abs(item.get("rsi", 50) - 50)
#         return (is_signal, rsi_dev)
#         
#     signals_list.sort(key=sort_key, reverse=True)
#     
#     return {
#         "active": True,
#         "count": len(signals_list),
#         "signals": signals_list
#     }



# ... (Global client instance section) ...

# RE-WRITING THE CORRECT FUNCTION
@app.post("/login/totp")
def login_totp(request: LoginRequest):
    global client, cached_fno_symbols
    cached_fno_symbols = None
    
    # Use provided values or fallback to hardcoded
    mobile = request.mobile_number or HC_MOBILE
    ucc = request.ucc or HC_UCC
    c_key = request.consumer_key or HC_CONSUMER_KEY
    totp = request.totp

    try:
        client = NeoAPI(environment='prod', consumer_key=c_key) 
        
        res = client.totp_login(mobile_number=mobile, ucc=ucc, totp=totp)
        print(f"DEBUG: totp_login response: {res}")
        return res
    except Exception as e:
        # Check if it's the specific "module not found" or other SDK init error
        print(f"Login Error: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/login/validate")
def validate_totp(request: ValidateOTPRequest):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Client not initialized. Call /login/totp first.")
    
    try:
        res = client.totp_validate(mpin=request.mpin)
        print(f"DEBUG: totp_validate response: {res}")
        return res
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

def validate_neo_response(res):
    """Checks for session expiry or errors in Neo API response"""
    if isinstance(res, dict):
        if res.get('stCode') == 100010 or res.get('stat') == 'invalid session token' or 'Session Expired' in str(res.get('errMsg', '')):
            print("Server: Session Expired (Detected via stCode/stat)")
            raise HTTPException(status_code=401, detail="Session Expired")
    return res

def check_neo_response_for_error(res, action_name="Action"):
    """Checks the Neo API response for errors and raises HTTP 400 with details if found."""
    if isinstance(res, dict):
        try:
            with open("order_debug.log", "a") as f:
                f.write(f"DEBUG {action_name}: response = {json.dumps(res)}\n")
        except Exception:
            pass

        # 1. Check if the SDK returned an Error exception key
        if 'Error' in res:
            error_detail = str(res['Error'])
            print(f"ERROR in {action_name}: {error_detail}")
            raise HTTPException(status_code=400, detail=error_detail)
        
        # 2. Check if the SDK returned a validation Error Message
        if 'Error Message' in res:
            error_detail = str(res['Error Message'])
            print(f"ERROR in {action_name}: {error_detail}")
            raise HTTPException(status_code=400, detail=error_detail)

        # 3. Check if the API returned an error response (stat is not Ok/OK)
        stat = res.get('stat')
        if stat and stat.upper() != 'OK':
            err_msg = res.get('errMsg') or res.get('message') or "Unknown error from Neo API"
            print(f"ERROR in {action_name}: stat is {stat}, errMsg: {err_msg}")
            raise HTTPException(status_code=400, detail=str(err_msg))
            
        # 4. Check if there is an error code or list of errors in the response
        if 'error' in res:
            errors = res['error']
            if isinstance(errors, list) and len(errors) > 0:
                err_msg = errors[0].get('message') or "Validation/API error"
                print(f"ERROR in {action_name}: {errors}")
                raise HTTPException(status_code=400, detail=str(err_msg))
            elif isinstance(errors, str):
                print(f"ERROR in {action_name}: {errors}")
                raise HTTPException(status_code=400, detail=errors)
    return res

@app.get("/orders")
def get_orders():
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    res = client.order_report()
    print(f"DEBUG: order_report response: {res}")
    validate_neo_response(res)
    return res

@app.get("/positions")
def get_positions():
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    res = client.positions()
    print(f"DEBUG: positions response: {res}")
    validate_neo_response(res)
    return res

@app.get("/holdings")
def get_holdings():
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    res = client.holdings()
    validate_neo_response(res)
    return res

@app.get("/limits")
def get_limits():
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    res = client.limits()
    validate_neo_response(res)
    return res


@app.post("/order/place")
def place_order(order: OrderRequest):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    print(f"DEBUG: Placing order with data: {order}")

    # Sanitize prices to ensure valid formatting (e.g. "0.00")
    try:
        sanitized_price = "{:.2f}".format(float(order.price)) if order.price else "0.00"
    except ValueError:
        sanitized_price = "0.00"

    try:
        sanitized_trigger_price = "{:.2f}".format(float(order.trigger_price)) if order.trigger_price else "0.00"
    except ValueError:
        sanitized_trigger_price = "0.00"

    try:
        res = client.place_order(
            exchange_segment=order.exchange_segment,
            product=order.product,
            price=sanitized_price,
            order_type=order.order_type,
            quantity=order.quantity,
            validity=order.validity,
            trading_symbol=order.trading_symbol,
            transaction_type=order.transaction_type,
            amo=order.amo,
            trigger_price=sanitized_trigger_price
        )
        print(f"DEBUG: place_order response: {res}")
        
        check_neo_response_for_error(res, "place_order")
             
        return res
    except HTTPException:
        raise
    except Exception as e:
        print(f"EXCEPTION in place_order: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/order/modify")
def modify_order(request: ModifyOrderRequest):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    print(f"DEBUG: Modifying order with data: {request}")

    # Sanitize prices
    try:
        sanitized_price = "{:.2f}".format(float(request.price)) if request.price else "0.00"
    except ValueError:
        sanitized_price = "0.00"

    try:
        sanitized_trigger_price = "{:.2f}".format(float(request.trigger_price)) if request.trigger_price else "0.00"
    except ValueError:
        sanitized_trigger_price = "0.00"

    try:
        res = client.modify_order(
            order_id=request.order_id,
            price=sanitized_price,
            quantity=request.quantity,
            order_type=request.order_type,
            validity=request.validity,
            product=request.product,
            instrument_token=request.instrument_token,
            exchange_segment=request.exchange_segment,
            trading_symbol=request.trading_symbol,
            transaction_type=request.transaction_type,
            trigger_price=sanitized_trigger_price,
            amo=request.amo,
            disclosed_quantity=request.disclosed_quantity,
            filled_quantity=request.filled_quantity,
            market_protection=request.market_protection
        )
        print(f"DEBUG: modify_order response: {res}")
        
        check_neo_response_for_error(res, "modify_order")
        
        return res
    except HTTPException:
        raise
    except Exception as e:
        print(f"EXCEPTION in modify_order: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/order/cancel")
def cancel_order(request: CancelOrderRequest):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    try:
        print(f"DEBUG: Cancelling order {request.order_id}")
        # Fixed: passed 'amo="NO"' instead of relying on missing request.amo field
        res = client.cancel_order(order_id=request.order_id, amo="NO")
        print(f"DEBUG: cancel_order response: {res}")
        
        check_neo_response_for_error(res, "cancel_order")
        
        return res
    except HTTPException:
        raise
    except Exception as e:
        print(f"Cancel Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/quotes")
def get_quotes(request: QuoteRequest):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    try:
        # Expected instrument_tokens format: [{"instrument_token": "...", "exchange_segment": "..."}]
        print(f"DEBUG: Quotes Request Tokens: {request.instrument_tokens} Type: {request.quote_type}")
        res = client.quotes(instrument_tokens=request.instrument_tokens, quote_type=request.quote_type)
        print(f"DEBUG: Quotes Response: {res}")
        return res
    except Exception as e:
        print(f"Quotes Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/search")
def search_scrip(
    symbol: str, 
    exchange_segment: str = "all",
    expiry: str = "",
    option_type: str = "",
    strike_price: str = ""
):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    # Parse symbol for possible Strike Price (e.g., "SILVERM 250000")
    # If explicit strike_price is not provided, try to extract from symbol
    if not strike_price and symbol and " " in symbol:
        parts = symbol.split(" ")
        # Check if the last part is numeric (strike price)
        if parts[-1].isdigit():
             strike_price = parts[-1]
             symbol = " ".join(parts[:-1]) # Remaining part is the symbol name
        # Also handle "26291500" case if user typed weirdly, but usually space separated
    
    # Determine segments to search
    if exchange_segment == "all" or not exchange_segment:
        segments = ["nse_cm", "nse_fo", "bse_cm", "bse_fo", "mcx_fo"]
    else:
        segments = [exchange_segment]

    combined_res = []
    
    for seg in segments:
        try:
            # Filter out empty strings
            params = {
                "exchange_segment": seg,
                "symbol": symbol,
                "expiry": expiry,
                "option_type": option_type,
                "strike_price": strike_price
            }
            clean_params = {k: v for k, v in params.items() if v}
            
            print(f"DEBUG: Search Params for {seg}: {clean_params}")
            res = client.search_scrip(**clean_params)
            
            if isinstance(res, list):
                combined_res.extend(res)
            elif isinstance(res, dict) and 'error' not in res and 'Error' not in res and 'message' not in res:
                combined_res.append(res)
        except Exception as e:
            print(f"Search error for segment {seg}: {e}")
            continue

    try:
        filtered_res = []
        seen_symbols = set()

        for scrip in combined_res:
            seg = scrip.get('pExchSeg', '').lower()
            
            # MCX Filtering: Keep only options (CE/PE) and allowed whitelisted symbols
            if seg == 'mcx_fo':
                if scrip.get('pOptionType') not in ['CE', 'PE']:
                    continue
                sym_name = (scrip.get('pSymbolName') or '').upper().strip()
                allowed_mcx = {"GOLDM", "CRUDEOIL", "CRUDEOILM", "SILVERM", "SILVERMIC", "NATGASMINI", "NATURALGAS"}
                if sym_name not in allowed_mcx:
                    continue
            
            # BSE FNO Filtering: Keep only SENSEX index, ignore other stock FNOs
            if seg == 'bse_fo' and (scrip.get('pSymbolName') or '').upper() != 'SENSEX':
                continue
            
            # Cash Segment Filtering: Keep only 'EQ' group
            if seg in ['nse_cm', 'bse_cm'] and scrip.get('pGroup') != 'EQ':
                continue
            
            # Deduplication by pSymbol (Exchange Token)
            p_symbol = scrip.get('pSymbol')
            if p_symbol in seen_symbols:
                continue
            seen_symbols.add(p_symbol)

            # Payload Reduction: Keep only essential keys
            filtered_scrip = {
                'pSymbol': scrip.get('pSymbol'),
                'pTrdSymbol': scrip.get('pTrdSymbol'),
                'pSymbolName': scrip.get('pSymbolName'),
                'pDesc': scrip.get('pDesc'),
                'pExchSeg': scrip.get('pExchSeg'),
                'pOptionType': scrip.get('pOptionType'),
                'dStrikePrice;': scrip.get('dStrikePrice;'),
                'dLotSize;': scrip.get('dLotSize;') or scrip.get('dLotSize') or scrip.get('pLotSize') or scrip.get('iLotSize'),
                'pExpiryDate': scrip.get('pExpiryDate')
            }
            filtered_res.append(filtered_scrip)
        
        # Sort by Expiry Date (Nearest First) then Strike Price
        from datetime import datetime
        def get_sort_key(x):
            # 1. Expiry Date
            date_str = x.get('pExpiryDate')
            expiry_date = datetime.max
            if date_str:
                try:
                    # Title case to handle "30JAN2025" -> "30Jan2025" for %b match
                    expiry_date = datetime.strptime(date_str.title(), "%d%b%Y")
                except:
                    pass
            
            # 2. Strike Price (Handle various key names and types)
            strike = x.get('dStrikePrice;') or x.get('dStrikePrice') or 0
            try:
                strike_val = float(strike)
            except:
                strike_val = float('inf') # Put invalid strikes at end or 0

            # 3. Apply Sort Tuple (Expiry Date, Strike Price)
            return (expiry_date, strike_val)

        filtered_res.sort(key=get_sort_key)
        return filtered_res
        
    except Exception as e:
        print(f"Search processing error: {e}")
        return []

@app.get("/debug/scrip_master_info")
async def debug_scrip_master(exchange_segment: str = "nse_cm"):
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    try:
        # Run a wildcard search "A" to inspect result keys
        res = client.search_scrip(exchange_segment=exchange_segment, symbol="A")
        
        print(f"DEBUG: Scrip Master Inspection for {exchange_segment}")
        if isinstance(res, list) and len(res) > 0:
            print(f"DEBUG: First Record Keys: {list(res[0].keys())}")
            print(f"DEBUG: First Record Values: {res[0]}")
            return {"status": "success", "columns": list(res[0].keys()), "sample": res[0]}
        else:
            print(f"DEBUG: Search 'A' returned: {res}")
            return {"status": "empty", "response": res}

    except Exception as e:
        print(f"Debug Error: {e}")
        return {"error": str(e)}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global client, active_sockets
    await websocket.accept()
    active_sockets.add(websocket)
    
    if client:
        client.on_message = on_message
        client.on_error = on_error
        client.on_close = on_close
        client.on_open = on_open
        
    try:
        while True:
            data = await websocket.receive_text()
            if client:
                try:
                    # Attempt to parse as JSON for segment-specific subscriptions
                    msg = json.loads(data)
                    action = msg.get("action")
                    tokens = msg.get("tokens")
                    if action == "subscribe" and tokens:
                        cleaned_tokens = []
                        for t in tokens:
                            cleaned_tokens.append({
                                "instrument_token": str(t.get("instrument_token")),
                                "exchange_segment": t.get("exchange_segment")
                            })
                        log_msg = f"DEBUG WS: Subscribing to {cleaned_tokens}\n"
                        print(log_msg.strip())
                        try:
                            with open("websocket_debug.log", "a") as f:
                                f.write(log_msg)
                        except:
                            pass
                        client.subscribe(instrument_tokens=cleaned_tokens)
                    elif action == "unsubscribe" and tokens:
                        cleaned_tokens = []
                        for t in tokens:
                            cleaned_tokens.append({
                                "instrument_token": str(t.get("instrument_token")),
                                "exchange_segment": t.get("exchange_segment")
                            })
                        log_msg = f"DEBUG WS: Unsubscribing from {cleaned_tokens}\n"
                        print(log_msg.strip())
                        try:
                            with open("websocket_debug.log", "a") as f:
                                f.write(log_msg)
                        except:
                            pass
                        client.un_subscribe(instrument_tokens=cleaned_tokens)
                except json.JSONDecodeError:
                    # Fallback to legacy string format
                    if data.startswith("subscribe:"):
                        tokens = [{"instrument_token": t, "exchange_segment": "nse_cm"} for t in data.split(":")[1].split(",")]
                        client.subscribe(instrument_tokens=tokens)
                    elif data.startswith("unsubscribe:"):
                        tokens = [{"instrument_token": t, "exchange_segment": "nse_cm"} for t in data.split(":")[1].split(",")]
                        client.un_subscribe(instrument_tokens=tokens)

    except WebSocketDisconnect:
        active_sockets.discard(websocket)

@app.get("/fno/symbols")
def get_fno_symbols():
    """Get all unique F&O underlying symbols from nse_fo scrip master."""
    global client, cached_fno_symbols
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    if cached_fno_symbols:
        print("DEBUG: Returning cached F&O symbols list")
        return cached_fno_symbols
    
    try:
        # Get all NIFTY options to extract the full F&O universe
        # We search for common F&O symbols and deduplicate by underlying name
        fno_underlyings = set()
        
        # The Kotak scrip master has all F&O symbols. We search for FUT contracts
        # to find all unique underlying names
        common_fno = [
            "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY",
            "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "SBIN",
            "BHARTIARTL", "ITC", "KOTAKBANK", "LT", "AXISBANK",
            "MARUTI", "TATAMOTORS", "SUNPHARMA", "WIPRO", "HCLTECH",
            "ASIANPAINT", "BAJFINANCE", "BAJAJFINSV", "TITAN", "ULTRACEMCO",
            "NESTLEIND", "TECHM", "POWERGRID", "NTPC", "ONGC",
            "TATASTEEL", "ADANIENT", "ADANIPORTS", "JSWSTEEL", "GRASIM",
            "HINDALCO", "CIPLA", "DRREDDY", "DIVISLAB", "APOLLOHOSP",
            "BPCL", "COALINDIA", "EICHERMOT", "HEROMOTOCO", "INDUSINDBK",
            "M&M", "SBILIFE", "TATACONSUM", "BRITANNIA", "SHRIRAMFIN",
            "HINDUNILVR", "BAJAJ-AUTO", "HAL", "TRENT", "ZOMATO",
            "JIOFIN", "IRFC", "PNB", "BANKBARODA", "CANBK",
            "IDFCFIRSTB", "VEDL", "SAIL", "NMDC", "GAIL",
            "IOC", "PEL", "MOTHERSON", "DLF", "GODREJCP",
            "AMBUJACEM", "ACC", "HAVELLS", "PIDILITIND", "BERGEPAINT",
            "MUTHOOTFIN", "CHOLAFIN", "MANAPPURAM", "LTIM", "PERSISTENT",
            "MPHASIS", "COFORGE", "LICI", "SBICARD", "RECLTD",
            "PFC", "NHPC", "IRCTC", "INDIGO", "TATAPOWER",
            "ABCAPITAL", "ABFRL", "MRF", "PAGEIND", "VOLTAS",
            "PIIND", "DALBHARAT", "RAMCOCEM", "BEL", "BHEL",
            "EXIDEIND", "IDEA", "BIOCON", "AUROPHARMA", "LUPIN",
            "LAURUSLABS", "IPCALAB", "LICHSGFIN", "FEDERALBNK", "BANDHANBNK",
            "AUBANK", "CUB", "RBLBANK", "GMRINFRA", "INDIACEM",
            "NATIONALUM", "HINDPETRO", "PETRONET", "IGL", "MGL",
            "DEEPAKNTR", "ATUL", "NAVINFLUOR", "GNFC", "CHAMBLFERT",
            "BALRAMCHIN", "TATACOMM", "CUMMINSIND", "ASHOKLEY", "M&MFIN",
            "CANFINHOME", "ASTRAL", "POLYCAB", "CONCOR", "OBEROIRLTY",
            "PRESTIGE", "GODREJPROP", "PHOENIXLTD"
        ]

        # Index symbols that use display names for nse_cm quotes
        index_map = {
            "NIFTY": "Nifty 50",
            "BANKNIFTY": "Nifty Bank",
            "FINNIFTY": "Nifty Fin Service",
            "MIDCPNIFTY": "NIFTY MID SELECT"
        }

        results = []
        
        # Resolve equity tokens for each symbol via search
        for sym in common_fno:
            try:
                if sym in index_map:
                    results.append({
                        "symbol": sym,
                        "token": index_map[sym],
                        "segment": "nse_cm",
                        "isIndex": True
                    })
                else:
                    res = client.search_scrip(exchange_segment="nse_cm", symbol=sym)
                    if isinstance(res, list):
                        for item in res:
                            if item.get("pTrdSymbol") == f"{sym}-EQ":
                                results.append({
                                    "symbol": sym,
                                    "token": str(item.get("pSymbol")),
                                    "segment": "nse_cm",
                                    "isIndex": False
                                })
                                break
                        else:
                            # If -EQ not found, use first EQ group result
                            eq_items = [x for x in res if x.get("pGroup") == "EQ"]
                            if eq_items:
                                results.append({
                                    "symbol": sym,
                                    "token": str(eq_items[0].get("pSymbol")),
                                    "segment": "nse_cm",
                                    "isIndex": False
                                })
            except Exception as e:
                print(f"Failed to resolve {sym}: {e}")
                continue
        
        cached_fno_symbols = results
        return results
    except Exception as e:
        print(f"FNO symbols error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/fno/scanner")
def fno_scanner(request: QuoteRequest):
    """Fetch LTP + OHLC for given tokens and return computed change%."""
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    try:
        tokens = request.instrument_tokens
        
        # Fetch LTP quotes
        ltp_res = client.quotes(instrument_tokens=tokens, quote_type="ltp")
        # Fetch OHLC quotes (for previous close)
        ohlc_res = client.quotes(instrument_tokens=tokens, quote_type="ohlc")
        
        # Normalize to lists
        ltp_list = ltp_res if isinstance(ltp_res, list) else [ltp_res] if isinstance(ltp_res, dict) and 'fault' not in ltp_res else []
        ohlc_list = ohlc_res if isinstance(ohlc_res, list) else [ohlc_res] if isinstance(ohlc_res, dict) and 'fault' not in ohlc_res else []
        
        # Build OHLC lookup by token
        ohlc_map = {}
        for item in ohlc_list:
            key = item.get("exchange_token") or item.get("instrument_token", "")
            ohlc_data = item.get("ohlc", {})
            ohlc_map[str(key)] = {
                "open": ohlc_data.get("open", "0"),
                "high": ohlc_data.get("high", "0"),
                "low": ohlc_data.get("low", "0"),
                "close": ohlc_data.get("close", "0")
            }
        
        # Merge LTP + OHLC and compute change%
        results = []
        for item in ltp_list:
            token = str(item.get("exchange_token") or item.get("instrument_token", ""))
            ltp = float(item.get("ltp", 0))
            ohlc = ohlc_map.get(token, {})
            prev_close = float(ohlc.get("close", 0))
            open_price = float(ohlc.get("open", 0))
            high = float(ohlc.get("high", 0))
            low = float(ohlc.get("low", 0))
            
            change_pct = 0.0
            if prev_close > 0:
                change_pct = round(((ltp - prev_close) / prev_close) * 100, 2)
            
            results.append({
                "token": token,
                "display_symbol": item.get("display_symbol", ""),
                "ltp": ltp,
                "prev_close": prev_close,
                "open": open_price,
                "high": high,
                "low": low,
                "change_pct": change_pct
            })
        
        return results
    except Exception as e:
        print(f"FNO Scanner error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agent/analyze")
def analyze_options(request: AgentAnalyzeRequest):
    # Construct the prompt
    prompt = f"""You are an expert institutional F&O quantitative trader.
Analyze the following Naked Option Selling setup and provide a highly professional, beautifully structured Markdown report.

### Context
* **Current Date**: {datetime.now().strftime('%d-%b-%Y')}
* **Symbol**: {request.symbol}
* **LTP**: ₹{request.ltp}
* **Trend**: {request.trend}
* **Strategy**: {request.strategy}
* **Expiry Date**: {request.expiry_date}

### Option Chain Data (Nearest Expiry)
{json.dumps(request.options_data, indent=2)}

### Task
Create an elegant, clean, and professional analysis report formatted in Markdown. 
Do NOT include conversational filler, generic disclaimers, or introductory text. Just output the report.
Use the following exact structure:

### 🎯 Trade Setup Analysis
Provide a brief 1-2 sentence summary of the current market setup and directional bias.

### ⚠️ Risk Assessment
Use bullet points to identify the primary risks (e.g., Gamma risk, IV crush, directional exposure).

### 💡 Optimal Strike Selection
Recommend the BEST strike from the provided data to sell. Explain why based on its Delta (prefer < 0.20), Theta, and Premium.

### 🛡️ Risk Management
Suggest a strict stop-loss approach or hedging strategy (e.g., buying a far OTM wing to convert to a credit spread).
"""

    if request.model_provider.lower() == "ollama":
        try:
            res = requests.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": request.model_name,
                    "prompt": prompt,
                    "stream": False
                },
                timeout=120
            )
            res.raise_for_status()
            data = res.json()
            return {"analysis": data.get("response", "No response from Ollama.")}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Ollama API Error: {str(e)}. Make sure Ollama is running and model {request.model_name} exists.")
            
    elif request.model_provider.lower() == "deepseek":
        if not request.api_key:
            raise HTTPException(status_code=400, detail="API key is required for DeepSeek")
        try:
            res = requests.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {request.api_key}"},
                json={
                    "model": request.model_name,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2
                },
                timeout=120
            )
            res.raise_for_status()
            data = res.json()
            return {"analysis": data["choices"][0]["message"]["content"]}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"DeepSeek API Error: {str(e)}")
            
    else:
        raise HTTPException(status_code=400, detail="Invalid model provider")

import math

def norm_cdf(x):
    return (1.0 + math.erf(x / math.sqrt(2.0))) / 2.0

def norm_pdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)

def calculate_black_scholes_price(S, K, T, r, v, option_type):
    if T <= 0: return max(0.0, S - K) if option_type == 'CE' else max(0.0, K - S)
    d1 = (math.log(S / K) + (r + 0.5 * v**2) * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    if option_type == 'CE':
        return S * norm_cdf(d1) - K * math.exp(-r * T) * norm_cdf(d2)
    else:
        return K * math.exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)

def find_implied_volatility(target_price, S, K, T, r, option_type='CE', initial_guess=0.2, max_iterations=100, tolerance=1e-5):
    v = initial_guess
    for _ in range(max_iterations):
        price = calculate_black_scholes_price(S, K, T, r, v, option_type)
        diff = price - target_price
        if abs(diff) < tolerance:
            return v
        d1 = (math.log(S / K) + (r + 0.5 * v**2) * T) / (v * math.sqrt(T))
        vega = S * norm_pdf(d1) * math.sqrt(T)
        if vega == 0:
            break
        v = v - diff / vega
        v = max(0.001, v)
    return v

NIFTY_50 = [
    "HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "ITC", "TCS", "LT", 
    "SBIN", "BHARTIARTL", "BAJFINANCE", "KOTAKBANK", "AXISBANK", 
    "M&M", "MARUTI", "SUNPHARMA"
]

@app.get("/fno/iv_scanner")
def iv_scanner():
    global client
    if not client:
        raise HTTPException(status_code=400, detail="Not logged in")
    
    results = []
    scan_list = NIFTY_50
    
    def parse_expiry(val):
        """Parse pExpiryDate which can be a date string like '24Jul2026' or a Unix timestamp integer."""
        if val is None:
            return None
        if isinstance(val, str):
            try:
                return datetime.strptime(val, "%d%b%Y")
            except:
                pass
            try:
                return datetime.strptime(val.title(), "%d%b%Y")
            except:
                pass
        # Try as Unix timestamp (int or float or numeric string)
        try:
            ts = float(val)
            if ts > 1000000000:  # Looks like a Unix timestamp
                return datetime.fromtimestamp(ts)
        except:
            pass
        return None
    
    def get_strike(scrip):
        """Get strike price from a scrip dict, handling both 'dStrikePrice;' and 'dStrikePrice' keys."""
        val = scrip.get('dStrikePrice;') or scrip.get('dStrikePrice')
        if val is None or val == -1:
            return None
        try:
            return float(val)
        except:
            return None
    
    for sym in scan_list:
        try:
            res = client.search_scrip(exchange_segment="nse_fo", symbol=sym)
            if not isinstance(res, list):
                print(f"IV_SCAN [{sym}]: search_scrip returned non-list: {type(res)}")
                continue
            
            print(f"IV_SCAN [{sym}]: Got {len(res)} scrips from nse_fo")
            
            # Parse all expiry dates and find the nearest future one
            expiry_map = {}  # datetime -> raw_value
            now = datetime.now()
            for s in res:
                raw_exp = s.get('pExpiryDate')
                if raw_exp is None:
                    continue
                parsed = parse_expiry(raw_exp)
                if parsed and parsed > now:
                    expiry_map[parsed] = raw_exp
            
            if not expiry_map:
                print(f"IV_SCAN [{sym}]: No future expiries found")
                continue
            
            nearest_expiry_dt = min(expiry_map.keys())
            nearest_expiry_raw = expiry_map[nearest_expiry_dt]
            days_to_expiry = max(1, (nearest_expiry_dt - now).days)
            t_years = days_to_expiry / 365.0
            
            print(f"IV_SCAN [{sym}]: Nearest expiry = {nearest_expiry_dt.strftime('%d%b%Y')}, DTE={days_to_expiry}, raw={nearest_expiry_raw}")
            
            # Get spot price from equity segment
            eq_res = client.search_scrip(exchange_segment="nse_cm", symbol=sym)
            if not isinstance(eq_res, list) or len(eq_res) == 0:
                print(f"IV_SCAN [{sym}]: No equity scrip found")
                continue
            
            eq_items = [x for x in eq_res if x.get("pGroup") == "EQ"]
            if not eq_items:
                print(f"IV_SCAN [{sym}]: No EQ group items")
                continue
            eq_token = str(eq_items[0].get('pSymbol'))
            
            eq_quote = client.quotes(instrument_tokens=[{"instrument_token": eq_token, "exchange_segment": "nse_cm"}], quote_type="ltp")
            spot_price = float(eq_quote[0].get("ltp", 0)) if isinstance(eq_quote, list) and len(eq_quote) > 0 else 0
            if spot_price == 0:
                print(f"IV_SCAN [{sym}]: Spot price is 0")
                continue
            
            print(f"IV_SCAN [{sym}]: Spot = {spot_price}")
            
            # Filter options for nearest expiry with valid strike prices
            opts = []
            for s in res:
                raw_exp = s.get('pExpiryDate')
                # Match expiry: compare raw values OR compare parsed datetimes
                parsed_exp = parse_expiry(raw_exp)
                if parsed_exp is None:
                    continue
                # Check if this is the nearest expiry (within 1 day tolerance for timestamp precision)
                if abs((parsed_exp - nearest_expiry_dt).total_seconds()) > 86400:
                    continue
                strike = get_strike(s)
                if strike is None or strike <= 0:
                    continue
                opts.append(s)
            
            if not opts:
                print(f"IV_SCAN [{sym}]: No options with valid strikes for nearest expiry")
                continue
            
            print(f"IV_SCAN [{sym}]: {len(opts)} options for nearest expiry")
            
            # Find ATM strike (closest to spot)
            opts.sort(key=lambda x: abs(get_strike(x) / 100 - spot_price))
            atm_strike = get_strike(opts[0]) / 100
            
            # Find ATM CE and PE
            atm_ce = next((s for s in opts if abs(get_strike(s) / 100 - atm_strike) < 0.01 and s.get('pOptionType') == 'CE'), None)
            atm_pe = next((s for s in opts if abs(get_strike(s) / 100 - atm_strike) < 0.01 and s.get('pOptionType') == 'PE'), None)
            
            if not atm_ce or not atm_pe:
                print(f"IV_SCAN [{sym}]: ATM CE/PE not found (atm_strike={atm_strike})")
                continue
            
            print(f"IV_SCAN [{sym}]: ATM strike={atm_strike}, CE token={atm_ce.get('pSymbol')}, PE token={atm_pe.get('pSymbol')}")
            
            # Get option LTP quotes
            tokens = [
                {"instrument_token": str(atm_ce.get('pSymbol')), "exchange_segment": "nse_fo"},
                {"instrument_token": str(atm_pe.get('pSymbol')), "exchange_segment": "nse_fo"}
            ]
            opt_quotes = client.quotes(instrument_tokens=tokens, quote_type="ltp")
            if not isinstance(opt_quotes, list):
                print(f"IV_SCAN [{sym}]: Option quotes returned non-list: {type(opt_quotes)}")
                continue
            
            ce_ltp = 0
            pe_ltp = 0
            for q in opt_quotes:
                q_token = str(q.get('instrument_token', ''))
                if q_token == str(atm_ce.get('pSymbol')):
                    ce_ltp = float(q.get('ltp', 0))
                elif q_token == str(atm_pe.get('pSymbol')):
                    pe_ltp = float(q.get('ltp', 0))
            
            if ce_ltp <= 0 or pe_ltp <= 0:
                print(f"IV_SCAN [{sym}]: Option LTP invalid (CE={ce_ltp}, PE={pe_ltp}). Quotes: {opt_quotes}")
                continue
            
            print(f"IV_SCAN [{sym}]: CE LTP={ce_ltp}, PE LTP={pe_ltp}")
            
            iv_ce = find_implied_volatility(ce_ltp, spot_price, atm_strike, t_years, 0.07, 'CE')
            iv_pe = find_implied_volatility(pe_ltp, spot_price, atm_strike, t_years, 0.07, 'PE')
            avg_iv = (iv_ce + iv_pe) / 2.0 * 100
            
            print(f"IV_SCAN [{sym}]: IV_CE={iv_ce*100:.1f}%, IV_PE={iv_pe*100:.1f}%, AVG={avg_iv:.1f}%")
            
            results.append({
                "symbol": sym,
                "spot": spot_price,
                "atm_strike": atm_strike,
                "iv": round(avg_iv, 2),
                "ce_price": ce_ltp,
                "pe_price": pe_ltp,
                "dte": days_to_expiry,
                "strategy": "IV Mean Reversion Analysis"
            })
            
        except Exception as e:
            import traceback
            print(f"Error processing IV for {sym}: {e}")
            traceback.print_exc()
            continue
            
    results.sort(key=lambda x: x['iv'], reverse=True)
    print(f"IV_SCAN: Final results count = {len(results)}")
    return results

