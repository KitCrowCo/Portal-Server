# scan_guard.py - slows down sources that probe for missing paths (vulnerability scanners) without touching signed-in users or exempt LANs.
import os, time, math, ipaddress
from fastapi.responses import PlainTextResponse
from jose import jwt, JWTError
from .auth import SECRET_KEY, ALGORITHM

THRESHOLD, HALF_LIFE = float(os.getenv("SCAN_THRESHOLD", "8")), float(os.getenv("SCAN_HALF_LIFE_S", "600"))
EXEMPT = [ipaddress.ip_network(n.strip(), strict=False) for n in os.getenv("SCAN_EXEMPT", "").split(",") if n.strip()]
_SCORES: dict = {}
CLIENT_HEADER = os.getenv("SCAN_CLIENT_HEADER", "").strip().lower()

def _exempt(addr: str) -> bool:
    try: ip = ipaddress.ip_address(addr)
    except ValueError: return False
    return ip.is_loopback or any(ip in n for n in EXEMPT)

def _score(addr: str, add: float = 0.0) -> float:
    s, t = _SCORES.get(addr, (0.0, time.time()))
    s = s * 0.5 ** ((time.time() - t) / HALF_LIFE) + add
    if s < 0.05: _SCORES.pop(addr, None)
    else: _SCORES[addr] = [s, time.time()]
    if len(_SCORES) > 20000: _prune()
    return s

def _prune():
    now = time.time()
    for a, (s, t) in list(_SCORES.items()):
        if s * 0.5 ** ((now - t) / HALF_LIFE) < 0.05: del _SCORES[a]

def _signed_in(request) -> bool:
    token = request.cookies.get("access_token") or (request.headers.get("authorization", "")[7:] if request.headers.get("authorization", "").startswith("Bearer ") else "")
    if not token: return False
    try: return bool(jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM]).get("sub"))
    except JWTError: return False

def _client(request) -> str: return (request.headers.get(CLIENT_HEADER, "").split(",")[0].strip() if CLIENT_HEADER else "") or (request.client.host if request.client else "")

def install(app):
    @app.middleware("http")
    async def scan_guard(request, call_next):
        addr = _client(request)
        if not addr or _exempt(addr) or _signed_in(request): return await call_next(request)
        if (s0 := _score(addr)) >= THRESHOLD:
            s = _score(addr, 1.0)
            if s0 < THRESHOLD + 1: print(f"[SCAN] {addr} refused (score {s:.1f}): too many requests for paths that do not exist", flush=True)
            return PlainTextResponse("Too many requests for missing pages - try again later.", status_code=429, headers={"Retry-After": str(int(HALF_LIFE * math.log2(s / THRESHOLD)) + 1)})
        response = await call_next(request)
        if response.status_code == 404 and not getattr(request.state, "user", None): _score(addr, 1.0)
        return response
