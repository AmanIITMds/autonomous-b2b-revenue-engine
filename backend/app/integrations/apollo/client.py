"""Apollo.io adapter.

Live endpoints (https://docs.apollo.io):
  GET  /api/v1/auth/health                 connection test
  POST /api/v1/mixed_people/api_search     people search (no emails returned; master API key required)
  GET  /api/v1/organizations/enrich        organization enrichment by domain
  POST /api/v1/people/match                person enrichment (consumes credits)
Most endpoints require a paid Apollo plan.
"""
from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.demo import dataset
from app.integrations.base import ConnectionTestResult, HttpProvider, ProviderError

COMPANY_FIELDS = ["industry", "employee_count", "headquarters", "country", "linkedin_url", "estimated_revenue", "description"]


class ApolloLive(HttpProvider):
    name = "apollo"
    mode = "live"
    base_url = "https://api.apollo.io"
    cost_per_call = settings.apollo_cost_per_call_usd

    def _headers(self) -> dict:
        return {"x-api-key": settings.apollo_api_key or "", "Content-Type": "application/json", "Cache-Control": "no-cache"}

    def test_connection(self) -> ConnectionTestResult:
        data = self.request("GET", "/api/v1/auth/health")
        ok = bool(data.get("is_logged_in", data.get("healthy")))
        return ConnectionTestResult("apollo", ok, "live", "Apollo API key accepted" if ok else "Apollo rejected the key")

    def search_people(self, *, titles: list[str], industries: list[str], countries: list[str],
                      employee_min: int | None, employee_max: int | None, limit: int = 25) -> list[dict]:
        body: dict[str, Any] = {"page": 1, "per_page": min(limit, 100)}
        if titles:
            body["person_titles"] = titles
        if countries:
            body["organization_locations"] = countries
        if employee_min or employee_max:
            body["organization_num_employees_ranges"] = [f"{employee_min or 1},{employee_max or 1000000}"]
        if industries:
            body["q_keywords"] = " OR ".join(industries[:3])
        data = self.request("POST", "/api/v1/mixed_people/api_search", json=body)
        out = []
        for p in data.get("people", []):
            org = p.get("organization") or {}
            out.append({
                "first_name": p.get("first_name"), "last_name": p.get("last_name") or p.get("last_name_obfuscated"),
                "job_title": p.get("title"), "linkedin_url": p.get("linkedin_url"), "email": None,
                "company_name": org.get("name"), "domain": org.get("primary_domain"), "website": org.get("website_url"),
                "industry": org.get("industry"), "employee_count": org.get("estimated_num_employees"), "location": p.get("country"),
            })
        return out

    def enrich_company(self, domain: str) -> dict:
        data = self.request("GET", "/api/v1/organizations/enrich", params={"domain": domain})
        org = data.get("organization") or {}
        if not org:
            return {}
        hq = ", ".join([x for x in [org.get("city"), org.get("state")] if x]) or None
        return {k: v for k, v in {
            "industry": org.get("industry"), "employee_count": org.get("estimated_num_employees"),
            "estimated_revenue": org.get("annual_revenue"), "headquarters": hq, "country": org.get("country"),
            "linkedin_url": org.get("linkedin_url"), "description": org.get("short_description"),
            "technologies": org.get("technology_names") or None, "funding_stage": org.get("latest_funding_stage"),
        }.items() if v not in (None, "", [])}

    def enrich_person(self, *, email: str | None, first_name: str | None, last_name: str | None, domain: str | None) -> dict:
        body = {k: v for k, v in {"email": email, "first_name": first_name, "last_name": last_name, "domain": domain}.items() if v}
        body["reveal_personal_emails"] = False
        data = self.request("POST", "/api/v1/people/match", json=body)
        p = data.get("person") or {}
        return {k: v for k, v in {
            "job_title": p.get("title"), "seniority": p.get("seniority"), "linkedin_url": p.get("linkedin_url"),
            "email": p.get("email") if p.get("email_status") == "verified" else None,
        }.items() if v}


class ApolloMock:
    """Simulated Apollo backed only by the fictional demo universe. Unknown companies return nothing."""

    name = "apollo"
    mode = "mock"
    cost_per_call = 0.03

    def test_connection(self) -> ConnectionTestResult:
        return ConnectionTestResult("apollo", True, "mock", "Mock Apollo provider active (DEMO DATA). Set APOLLO_API_KEY for live access.")

    def search_people(self, *, titles, industries, countries, employee_min, employee_max, limit: int = 25) -> list[dict]:
        out = []
        tl = [t.lower() for t in titles]
        for c in dataset.demo_universe():
            if not c.apollo_coverage:
                continue
            if industries and c.industry not in industries:
                continue
            if countries and c.country not in countries:
                continue
            if employee_min and c.employee_count < employee_min:
                continue
            if employee_max and c.employee_count > employee_max:
                continue
            for ct in c.contacts:
                if tl and not any(t in ct.job_title.lower() or ct.job_title.lower() in t for t in tl):
                    continue
                out.append({
                    "first_name": ct.first_name, "last_name": ct.last_name, "job_title": ct.job_title,
                    "linkedin_url": ct.linkedin_url, "email": ct.email, "company_name": c.name, "domain": c.domain,
                    "website": f"https://{c.domain}", "industry": c.industry, "employee_count": c.employee_count,
                    "location": ct.location, "is_demo": True,
                })
        return out[:limit]

    def enrich_company(self, domain: str) -> dict:
        c = dataset.find_by_domain(domain)
        if not c or not c.apollo_coverage:
            return {}
        if c.apollo_rate_limited:
            raise ProviderError("apollo", "rate_limited", "Simulated 429 from mock Apollo (demo of fallback)", status=429, retryable=True)
        return {"industry": c.industry, "employee_count": c.employee_count, "headquarters": c.headquarters,
                "country": c.country, "linkedin_url": c.linkedin_url}

    def enrich_person(self, *, email, first_name, last_name, domain) -> dict:
        found = dataset.find_contact(email)
        if not found or not found[0].apollo_coverage or found[0].apollo_rate_limited:
            return {}
        _, ct = found
        return {"job_title": ct.job_title, "seniority": ct.seniority, "linkedin_url": ct.linkedin_url}


def get_apollo():
    return ApolloLive() if settings.apollo_api_key else ApolloMock()
