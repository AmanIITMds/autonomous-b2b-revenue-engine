"""Data normalization & validation helpers used by ingestion and enrichment."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from email_validator import EmailNotValidError, validate_email

ROLE_PREFIXES = {"info", "sales", "admin", "support", "contact", "hello", "hr", "jobs", "careers", "office", "team", "noreply", "no-reply"}
DISPOSABLE_DOMAINS = {"mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "yopmail.com", "trashmail.com"}
FREE_DOMAINS = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "aol.com"}

SENIORITY_RULES = [
    (r"\b(chief|cxo|ceo|cfo|coo|cto|chro|cpo)\b", "c_suite"),
    (r"\b(vp|vice president)\b", "vp"),
    (r"\bhead of\b", "head"),
    (r"\bdirector\b", "director"),
    (r"\bmanager|lead\b", "manager"),
]

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def clean_text(value, max_len: int = 300) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)  # strip control chars
    s = re.sub(r"<[^>]*>", "", s)  # strip HTML tags (defense-in-depth vs stored XSS)
    if not s:
        return None
    return s[:max_len]


def normalize_domain(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip().lower()
    if "@" in v and "/" not in v:
        v = v.split("@", 1)[1]
    if not v.startswith(("http://", "https://")):
        v = "http://" + v
    host = urlparse(v).hostname or ""
    host = host.removeprefix("www.")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+", host):
        return None
    return host


def normalize_url(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if not v.lower().startswith(("http://", "https://")):
        v = "https://" + v
    p = urlparse(v)
    if p.scheme not in ("http", "https") or not p.hostname:
        return None
    return v[:500]


def normalize_email(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def email_quality(email: str | None, company_domain: str | None = None) -> str:
    """valid | risky | invalid | unknown (syntax + heuristics; no SMTP probing)."""
    if not email:
        return "unknown"
    norm = normalize_email(email)
    if not norm:
        return "invalid"
    local, domain = norm.split("@", 1)
    if domain in DISPOSABLE_DOMAINS:
        return "invalid"
    if local in ROLE_PREFIXES or domain in FREE_DOMAINS:
        return "risky"
    if company_domain and domain != company_domain and not domain.endswith("." + company_domain):
        return "risky"
    return "valid"


def infer_seniority(title: str | None) -> str | None:
    if not title:
        return None
    t = title.lower()
    for pat, level in SENIORITY_RULES:
        if re.search(pat, t):
            return level
    return "individual"


def split_name(full: str | None) -> tuple[str | None, str | None]:
    if not full:
        return None, None
    parts = full.strip().split()
    if len(parts) == 1:
        return parts[0], None
    return parts[0], " ".join(parts[1:])


def csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection on export."""
    if value is None:
        return ""
    s = str(value)
    return "'" + s if s.startswith(FORMULA_PREFIXES) or s.lstrip().startswith(FORMULA_PREFIXES) else s


def parse_int(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except ValueError:
        return None


def company_size_band(employees: int | None) -> str | None:
    if employees is None:
        return None
    if employees < 200:
        return "smb"
    if employees < 1000:
        return "mid-market"
    if employees < 5000:
        return "large"
    return "enterprise"
