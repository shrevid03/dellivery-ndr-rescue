"""Removes personal data from anything that leaves for a model or a log line."""
import hashlib
import logging
import re

_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d(?:[\s-]?\d){8}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)\d(?:[\s-]?\d){4,}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*")
_KEY = re.compile(r"(?i)(bearer\s+|api[_-]?key[\"'=:\s]+)[\w.\-]{8,}")
_HOUSE = re.compile(
    r"(?i)\b(?:flat|house|h\.?\s?no|plot|door|block|floor|shop|room|apartment|tower|wing|lane|street|road|"
    r"sector|gali|makan|cross|main)\b[\s.#:-]*(?:no\.?|number)?[\s.#:-]*[\w/-]*\d[\w/-]*"
)


def mask(text: str | None, known: tuple | list = ()) -> str:
    """Mask patterns, plus the exact values we already know belong to this customer."""
    if not text:
        return ""
    out = str(text)
    for value in sorted({str(v) for v in known if v and len(str(v)) >= 3}, key=len, reverse=True):
        out = re.sub(re.escape(value), "[HIDDEN]", out, flags=re.I)
    out = _KEY.sub(r"\1[KEY]", out)
    out = _EMAIL.sub("[EMAIL]", out)
    out = _PHONE.sub("[PHONE]", out)
    out = _HOUSE.sub("[ADDRESS]", out)
    return _LONG_NUMBER.sub("[NUMBER]", out)


def mask_phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return f"{digits[:2]}xxxxxx{digits[-2:]}" if len(digits) >= 6 else "hidden"


def phone_hash(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")[-10:]
    return hashlib.sha256(f"ndr:{digits}".encode()).hexdigest() if digits else ""


class MaskingFilter(logging.Filter):
    """Last line of defence: every log record is masked, whoever wrote it."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask(record.getMessage())
        record.args = ()
        return True


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(MaskingFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    # Request URLs carry AWBs and chat tokens, so the client and access logs stay quiet.
    for noisy in ("httpx", "httpcore", "uvicorn.access", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
