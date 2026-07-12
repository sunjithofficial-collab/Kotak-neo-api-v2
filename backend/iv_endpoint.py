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
    
    for sym in scan_list:
        try:
            res = client.search_scrip(exchange_segment="nse_fo", symbol=sym)
            if not isinstance(res, list): continue
            
            expiries = sorted(list(set(s.get('pExpiryDate') for s in res if s.get('pExpiryDate'))), 
                              key=lambda x: datetime.strptime(x, "%d%b%Y") if x else datetime.now())
            if not expiries: continue
            nearest_expiry = expiries[0]
            
            expiry_dt = datetime.strptime(nearest_expiry, "%d%b%Y")
            days_to_expiry = max(1, (expiry_dt - datetime.now()).days)
            t_years = days_to_expiry / 365.0
            
            eq_res = client.search_scrip(exchange_segment="nse_cm", symbol=sym)
            if not isinstance(eq_res, list) or len(eq_res) == 0: continue
            
            eq_items = [x for x in eq_res if x.get("pGroup") == "EQ"]
            if not eq_items: continue
            eq_token = str(eq_items[0].get('pSymbol'))
            
            eq_quote = client.quotes(instrument_tokens=[{"instrument_token": eq_token, "exchange_segment": "nse_cm"}], quote_type="ltp")
            spot_price = float(eq_quote[0].get("ltp", 0)) if isinstance(eq_quote, list) and len(eq_quote) > 0 else 0
            if spot_price == 0: continue
            
            opts = [s for s in res if s.get('pExpiryDate') == nearest_expiry and (s.get('dStrikePrice;') is not None or s.get('dStrikePrice') is not None)]
            if not opts: continue
            
            opts.sort(key=lambda x: abs(float(x.get('dStrikePrice;') or x.get('dStrikePrice') or 0)/100 - spot_price))
            atm_strike = float(opts[0].get('dStrikePrice;') or opts[0].get('dStrikePrice') or 0) / 100
            
            atm_ce = next((s for s in opts if float(s.get('dStrikePrice;') or s.get('dStrikePrice') or 0)/100 == atm_strike and s.get('pOptionType') == 'CE'), None)
            atm_pe = next((s for s in opts if float(s.get('dStrikePrice;') or s.get('dStrikePrice') or 0)/100 == atm_strike and s.get('pOptionType') == 'PE'), None)
            
            if not atm_ce or not atm_pe: continue
            
            tokens = [
                {"instrument_token": str(atm_ce.get('pSymbol')), "exchange_segment": "nse_fo"},
                {"instrument_token": str(atm_pe.get('pSymbol')), "exchange_segment": "nse_fo"}
            ]
            opt_quotes = client.quotes(instrument_tokens=tokens, quote_type="ltp")
            if not isinstance(opt_quotes, list): continue
            
            ce_ltp = float(next((q.get('ltp',0) for q in opt_quotes if str(q.get('instrument_token')) == str(atm_ce.get('pSymbol'))), 0))
            pe_ltp = float(next((q.get('ltp',0) for q in opt_quotes if str(q.get('instrument_token')) == str(atm_pe.get('pSymbol'))), 0))
            
            if ce_ltp <= 0 or pe_ltp <= 0: continue
            
            iv_ce = find_implied_volatility(ce_ltp, spot_price, atm_strike, t_years, 0.07, 'CE')
            iv_pe = find_implied_volatility(pe_ltp, spot_price, atm_strike, t_years, 0.07, 'PE')
            avg_iv = (iv_ce + iv_pe) / 2.0 * 100
            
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
            print(f"Error processing IV for {sym}: {e}")
            continue
            
    results.sort(key=lambda x: x['iv'], reverse=True)
    return results
