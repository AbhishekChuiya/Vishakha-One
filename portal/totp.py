"""Time-based one-time passwords (RFC 6238) with the standard library only: works with Google Authenticator,
Microsoft Authenticator, Authy, 1Password and every other authenticator app."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")      # 32 characters


def _key(secret):
    s = (secret or "").replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def code_for_step(secret, step, digits=DIGITS):
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(number).zfill(digits)


def current_step(now=None):
    return int((time.time() if now is None else now) // STEP)


def verify(secret, code, last_step=0, now=None, window=1):
    """The matching time step (an int) when `code` is right and has not been used before, else None.
    The previous and next 30-second steps are accepted for clock drift; a step can only be used once."""
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    step = current_step(now)
    for s in range(step - window, step + window + 1):
        if s > (last_step or 0) and hmac.compare_digest(code_for_step(secret, s), code):
            return s
    return None


def uri(secret, account, issuer="Vishakha One"):
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def grouped(secret):
    return " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))
