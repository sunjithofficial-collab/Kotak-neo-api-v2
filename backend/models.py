from pydantic import BaseModel
from typing import Optional, List

class LoginRequest(BaseModel):
    mobile_number: Optional[str] = None
    ucc: Optional[str] = None
    totp: str
    consumer_key: Optional[str] = None

class ValidateOTPRequest(BaseModel):
    mpin: str

class OrderRequest(BaseModel):
    exchange_segment: str
    product: str
    price: str
    order_type: str
    quantity: str
    validity: str
    trading_symbol: str
    transaction_type: str
    amo: str = "NO"
    disclosed_quantity: str = "0"
    market_protection: str = "0"
    pf: str = "N"
    trigger_price: str = "0"
    tag: Optional[str] = None

class CancelOrderRequest(BaseModel):
    order_id: str

class ModifyOrderRequest(BaseModel):
    order_id: str
    price: str
    quantity: str
    order_type: str
    validity: str
    product: str
    instrument_token: Optional[str] = None
    exchange_segment: Optional[str] = None
    trading_symbol: Optional[str] = None
    transaction_type: Optional[str] = None
    trigger_price: str = "0"
    amo: str = "NO"
    disclosed_quantity: str = "0"
    filled_quantity: str = "0"
    market_protection: str = "0"

class QuoteRequest(BaseModel):
    instrument_tokens: list[dict] # List of { "instrument_token": "...", "exchange_segment": "..." }
    quote_type: str = "ltp" # ltp, market_depth, etc.
    amo: str = "NO"

# Unused but kept for reference or legacy
class OTPRequest(BaseModel):
    mobile_number: str
    ucc: str
    totp: str

class AgentAnalyzeRequest(BaseModel):
    symbol: str
    ltp: float
    trend: str
    strategy: str
    expiry_date: str
    options_data: list[dict]
    model_provider: str = "deepseek" # "ollama" or "deepseek"
    model_name: str = "Deepseek-V4-Flash"#"minimax-m2.5:cloud" # e.g. "llama3", "deepseek-coder", etc.
    api_key: Optional[str] = "sk-c8e8f98bbfc747baa5b84ebd779ca501" # For deepseek if needed
