import os, hmac, hashlib, json, urllib.parse
from fastapi import Header, HTTPException

def validate_init_data(init_data: str, bot_token: str):
    parsed = dict(urllib.parse.parse_qsl(init_data))
    hash_val = parsed.pop("hash", None)
    if not hash_val:
        raise ValueError("missing hash")
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, hash_val):
        raise ValueError("invalid hash")
    user = json.loads(parsed["user"]) if "user" in parsed else {}
    return user

async def get_current_user(x_telegram_init_data: str = Header(default=""), authorization: str = Header(default="")):
    if os.getenv("DEV_AUTH","").lower()=="true":
        return {"id": 1, "first_name": "Dev", "username": "dev"}
    init = x_telegram_init_data or (authorization.replace("tma ","") if authorization.startswith("tma ") else "")
    if not init:
        return {"id": 0, "first_name": "Guest", "username": "guest"}
    token = os.getenv("BOT_TOKEN","")
    if not token:
        return {"id": 0, "first_name": "Guest", "username": "guest"}
    try:
        return validate_init_data(init, token)
    except Exception as e:
        raise HTTPException(401, f"Invalid initData: {e}")
