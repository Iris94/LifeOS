"""Deterministic ProCredit Bank BiH SMS parser (zero LLM tokens).

Patterns below are from the documented message shapes; ATM wording in
particular should be confirmed against a real (anonymised) ATM SMS when
phone automation is wired up, and extended there.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Europe/Sarajevo")

_DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\s+u\s+(\d{1,2}):(\d{2})")
_AMOUNT_RE = re.compile(r"iznosu od\s*([0-9][0-9.,]*)\s*([A-Z]{3})")
_BALANCE_RE = re.compile(r"Raspolozivo stanje[^0-9]*([0-9][0-9.,]*)")
_MERCHANT_RE = re.compile(r"Mjesto:\s*(.+?)\.\s*Raspolozivo", re.DOTALL)


@dataclass
class ParsedSms:
    status: str  # ok | ignored | unparsed
    type: str | None = None  # expense | income | atm_withdrawal
    occurred_at: datetime | None = None
    amount: Decimal | None = None
    currency: str | None = None
    merchant: str | None = None
    balance_after_bam: Decimal | None = None


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_marks.lower()


def _decimal(value: str) -> Decimal | None:
    cleaned = value.strip().replace(" ", "")
    try:
        if "," in cleaned and "." in cleaned:
            # 1.234,56 (thousands dot, decimal comma) or 1,234.56
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            cleaned = cleaned.replace(",", ".")
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_sms(raw_text: str) -> ParsedSms:
    normalized = _normalize(raw_text)
    if "dinamicka lozinka" in normalized or "autorizaciju transakcije" in normalized:
        return ParsedSms(status="ignored")

    date_match = _DATE_RE.search(raw_text)
    amount_match = _AMOUNT_RE.search(raw_text)
    if not date_match or not amount_match:
        return ParsedSms(status="unparsed")

    amount = _decimal(amount_match.group(1))
    if amount is None:
        return ParsedSms(status="unparsed")
    currency = amount_match.group(2)
    day, month, year, hour, minute = (int(group) for group in date_match.groups())
    try:
        occurred_at = datetime(year, month, day, hour, minute, tzinfo=LOCAL_TZ)
    except ValueError:
        return ParsedSms(status="unparsed")

    balance_match = _BALANCE_RE.search(raw_text)
    balance = _decimal(balance_match.group(1)) if balance_match else None

    if "ostvarili priliv" in normalized or "priliv na vas racun" in normalized:
        return ParsedSms(
            status="ok",
            type="income",
            occurred_at=occurred_at,
            amount=amount,
            currency=currency,
            merchant="Bank Transfer / Income",
            balance_after_bam=balance,
        )

    merchant_match = _MERCHANT_RE.search(raw_text)
    merchant = merchant_match.group(1).strip() if merchant_match else None
    if "ostvarena je transakcija" in normalized or "bankomat" in normalized:
        tx_type = "atm_withdrawal"
        merchant = merchant or "Cash / ATM"
    elif "izvrsena je transakcija" in normalized:
        tx_type = "expense"
    else:
        return ParsedSms(status="unparsed")

    return ParsedSms(
        status="ok",
        type=tx_type,
        occurred_at=occurred_at,
        amount=amount,
        currency=currency,
        merchant=merchant,
        balance_after_bam=balance,
    )
