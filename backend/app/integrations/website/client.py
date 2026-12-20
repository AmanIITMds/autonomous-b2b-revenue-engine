"""Permitted public-website reader.

- Honors robots.txt, identifies itself with a descriptive User-Agent, fetches at most a handful of pages.
- Never logs in, never bypasses paywalls or bot protection, never touches restricted platforms (e.g. LinkedIn).
- Fictional `.example` domains are served from the stored DEMO corpus instead of the network.
"""
from __future__ import annotations

import re
from datetime import datetime
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.config import settings
from app.demo import dataset
from app.integrations.base import ProviderError

BLOCKED_HOSTS = ("linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "glassdoor.com")
CANDIDATE_PATHS = ["/", "/about", "/careers", "/jobs", "/news", "/press", "/blog"]
TECH_HINTS = {
    "HubSpot": ["js.hs-scripts.com", "hubspot"], "Salesforce": ["salesforce", "pardot"], "Segment": ["cdn.segment.com"],
    "Intercom": ["intercom"], "Google Analytics": ["googletagmanager", "google-analytics"], "Zendesk": ["zendesk"],
    "Greenhouse": ["greenhouse.io"], "Lever": ["lever.co"], "Workday": ["myworkdayjobs"], "Okta": ["okta"],
}


class Page(dict):
    """{url, title, doc_type, published_at, content, is_demo}"""


def _doc_type(path: str) -> str:
    p = path.lower()
    for key, t in [("career", "careers"), ("job", "careers"), ("about", "about"), ("news", "press"), ("press", "press"), ("blog", "blog")]:
        if key in p:
            return t
    return "homepage"


class WebsiteReader:
    name = "website"
    cost_per_call = 0.0

    def __init__(self) -> None:
        self.mode = "live" if settings.website_fetch_enabled else "disabled"

    def fetch_pages(self, domain: str, max_pages: int = 5) -> list[Page]:
        demo = dataset.find_by_domain(domain) if settings.sandbox else None
        if demo or domain.endswith(".example"):
            if not demo:
                return []
            return [Page(url=p.url, title=p.title, doc_type=p.doc_type, published_at=p.published_at, content=p.content, is_demo=True)
                    for p in demo.pages]
        if not settings.website_fetch_enabled:
            raise ProviderError("website", "not_configured", "Website fetching disabled (WEBSITE_FETCH_ENABLED=false)")
        host = domain.lower().removeprefix("www.")
        if any(host.endswith(b) for b in BLOCKED_HOSTS):
            raise ProviderError("website", "bad_request", "Restricted platform; not fetched")
        base = f"https://{host}"
        rp = robotparser.RobotFileParser()
        pages: list[Page] = []
        with httpx.Client(timeout=settings.website_fetch_timeout_s, follow_redirects=False,
                          headers={"User-Agent": settings.website_user_agent}) as client:
            try:
                r = client.get(urljoin(base, "/robots.txt"))
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            for path in CANDIDATE_PATHS:
                if len(pages) >= max_pages:
                    break
                url = urljoin(base, path)
                if not rp.can_fetch(settings.website_user_agent, url):
                    continue
                try:
                    resp = client.get(url)
                except httpx.HTTPError:
                    continue
                if resp.status_code != 200 or "text/html" not in resp.headers.get("content-type", ""):
                    continue
                if urlparse(str(resp.url)).netloc.removeprefix("www.") != host:
                    continue
                pages.append(self._parse(str(resp.url), resp.text, path))
        if not pages:
            raise ProviderError("website", "not_found", f"No permitted pages retrieved for {host}")
        return pages

    @staticmethod
    def _parse(url: str, html: str, path: str) -> Page:
        soup = BeautifulSoup(html, "html.parser")
        title = (soup.title.string or "").strip()[:300] if soup.title else None
        meta = soup.find("meta", attrs={"name": "description"})
        published = None
        pm = soup.find("meta", attrs={"property": "article:published_time"})
        if pm and pm.get("content"):
            try:
                published = datetime.fromisoformat(pm["content"].replace("Z", "+00:00"))
            except ValueError:
                published = None
        scripts = " ".join(s.get("src", "") for s in soup.find_all("script"))
        for s in soup(["script", "style", "noscript"]):
            s.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()[:20000]
        if meta and meta.get("content"):
            text = meta["content"].strip() + " " + text
        techs = [t for t, hints in TECH_HINTS.items() if any(h in (scripts + html[:50000]).lower() for h in hints)]
        return Page(url=url, title=title, doc_type=_doc_type(path), published_at=published, content=text,
                    is_demo=False, detected_technologies=techs)

    def extract_company_fields(self, pages: list[Page]) -> dict:
        out: dict = {}
        home = next((p for p in pages if p["doc_type"] == "homepage"), pages[0] if pages else None)
        if home:
            first = re.split(r"(?<=[.!?])\s", home["content"], maxsplit=1)[0]
            if 30 <= len(first) <= 400:
                out["description"] = first
        careers = next((p for p in pages if p["doc_type"] == "careers"), None)
        if careers:
            m = re.search(r"(\d{1,4})\s+open (?:positions|roles|jobs)", careers["content"], re.I)
            if m:
                out["open_roles"] = int(m.group(1))
        techs = sorted({t for p in pages for t in p.get("detected_technologies", [])})
        if techs:
            out["technologies"] = techs
        return out


def get_website_reader() -> WebsiteReader:
    return WebsiteReader()
