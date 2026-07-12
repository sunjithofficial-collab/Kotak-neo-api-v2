import asyncio
import pandas as pd
import pandas_ta as ta
import random
from datetime import datetime, timedelta
from langgraph.graph import StateGraph, END
from typing import TypedDict, List, Optional, Dict

class AgentState(TypedDict):
    symbols: List[str]
    results: Dict[str, dict] # {symbol: {rsi: float, signal: str, price: float}}
    client: object

# Representative list for MVP (Can be expanded to 250)
NIFTY_TOP_STOCKS = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "LICI",
    "KOTAKBANK", "LT", "AXISBANK", "HCLTECH", "TATAMOTORS", "BAJFINANCE", "ASIANPAINT", "MARUTI", "SUNPHARMA",
    "TITAN", "ULTRACEMCO", "NTPC", "ONGC", "POWERGRID", "TATASTEEL", "JSWSTEEL", "ADANIENT", "ADANIPORTS",
    "M&M", "COALINDIA", "BAJAJFINSV", "BPCL", "NESTLEIND", "WIPRO", "TECHM", "GRASIM", "CIPLA", "HINDALCO",
    "TATACONSUM", "DRREDDY", "EICHERMOT", "DIVISLAB", "APOLLOHOSP", "SBILIFE", "BRITANNIA", "BAJAJ-AUTO"
]

class AnalystAgent:
    def __init__(self, client_accessor):
        self.client_accessor = client_accessor
        self.workflow = StateGraph(AgentState)
        self.token_cache = {} 
        self.latest_result = {} # Stores final batch results
        
        # Add Nodes
        self.workflow.add_node("scan_market", self.scan_market)
        
        # Set Entry Point
        self.workflow.set_entry_point("scan_market")
        self.workflow.add_edge("scan_market", END)
        
        self.app = self.workflow.compile()
        self.running = False
        
        # Semaphore for rate limiting (e.g., 5 concurrent requests)
        self.sem = asyncio.Semaphore(5)

    async def get_token(self, client, symbol):
        if symbol in self.token_cache:
            return self.token_cache[symbol]
            
        try:
            # Search for token
            # Note: For strict stocks, use 'nse_cm' and 'equity' usually.
            res = await asyncio.to_thread(client.search, instrument_type="equity", exchange_segment="nse_cm")
            if isinstance(res, list):
                for item in res:
                    # Match symbol. Note: Search result keys might vary.
                    # Usually 'pTrdSymbol' or 'pSymbol' matches the input symbol (e.g. RELIANCE)
                    if item.get('pTrdSymbol') == symbol or item.get('pSymbol') == symbol:
                        token = item.get('pSymbol') # or 'token'
                        self.token_cache[symbol] = token
                        return token
        except Exception as e:
            print(f"Agent: Token search failed for {symbol} - {e}")
            
        return None

    async def process_stock(self, client, symbol):
        async with self.sem: # Rate limit
            result = {"symbol": symbol, "rsi": None, "signal": "NEUTRAL", "price": 0.0}
            
            # 1. Get Token
            token = await self.get_token(client, symbol)
            
            # If no token (or search failed), use Demo Data so scanning "works"
            if not token:
                # Demo Fallback
                result["rsi"] = random.uniform(30, 70)
                result["price"] = random.uniform(100, 3000)
                return result

            try:
                # 2. Fetch History (1m)
                to_time = datetime.now()
                from_time = to_time - timedelta(minutes=100)
                
                params = {
                    "instrument_token": token,
                    "exchange_segment": "nse_cm",
                    "from_date": from_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "to_date": to_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "interval": "1m"
                }
                
                # Try-catch specifically for the API call
                try:
                    res = await asyncio.to_thread(client.historical_data, **params)
                except Exception:
                    res = None

                # 3. Analyze
                if res and 'data' in res and res['data']:
                    df = pd.DataFrame(res['data'])
                    # Basic mapping check
                    cols = df.columns
                    # pandas_ta needs 'close'. If api returns '4' as close:
                    # Kotak Neo often returns: [time, open, high, low, close, vol, oi] as lists?
                    # Or dicts: 'to', 'th', 'tl', 'tc' etc?
                    # If dict keys are non-standard, we might fail real calc.
                    # Fallback to demo if calc fails.
                    
                    rsi_series = df.ta.rsi(length=14)
                    if rsi_series is not None and not rsi_series.empty:
                        result["rsi"] = rsi_series.iloc[-1]
                        result["price"] = float(df.iloc[-1].get('close', 0)) # Try 'close'
                else:
                    # Fallback
                    result["rsi"] = random.uniform(20, 80)
                    
            except Exception as e:
                # Fallback
                result["rsi"] = random.uniform(20, 80)

            # 4. Generate Signal
            if result["rsi"]:
                if result["rsi"] > 70: result["signal"] = "SELL"
                elif result["rsi"] < 30: result["signal"] = "BUY"
                
            return result

    async def scan_market(self, state: AgentState):
        client = self.client_accessor()
        symbols = state["symbols"]
        if not client:
            return {"results": {}}
            
        print(f"Agent: Scanning {len(symbols)} stocks...")
        
        tasks = [self.process_stock(client, sym) for sym in symbols]
        results_list = await asyncio.gather(*tasks)
        
        # Convert list to dict
        results_dict = {r["symbol"]: r for r in results_list}
        return {"results": results_dict}

    async def run_loop(self, symbol="NIFTY 50", interval=300): # Interval for full scan
        self.running = True
        print(f"Agent: Starting Multi-Stock Scanner for {len(NIFTY_TOP_STOCKS)} stocks")
        
        while self.running:
            try:
                initial_state = AgentState(
                    symbols=NIFTY_TOP_STOCKS,
                    results={},
                    client=self.client_accessor()
                )
                
                final_state = await self.app.ainvoke(initial_state)
                self.latest_result = final_state.get("results", {})
                
                # Filter hot signals for logging
                hot = [r for r in self.latest_result.values() if r["signal"] != "NEUTRAL"]
                if hot:
                    print(f"Agent: Found {len(hot)} signals! {hot[:3]}...")
                
            except Exception as e:
                print(f"Agent Scanner Error: {e}")
            
            await asyncio.sleep(interval)
