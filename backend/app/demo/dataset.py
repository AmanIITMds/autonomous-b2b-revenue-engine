"""Deterministic FICTIONAL demo universe (DEMO DATA).

All companies use the reserved `.example` TLD (RFC 2606) so no real organization is implied.
This module is the single source of truth behind the mock Apollo / Clay / website providers:
mock providers only return values that exist here and never fabricate data for unknown companies.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache

SEED = 20261209

PREFIXES = [
    "Northwind", "Bluepeak", "Quantis", "Lumora", "Veridian", "Corvex", "Halcyon", "Novaline", "Brightforge", "Ironleaf",
    "Stratus", "Kinetiq", "Auralis", "Pinecrest", "Solace", "Trellis", "Zephyr", "Obsidian", "Meridian", "Cobalt",
    "Arcadia", "Bellwether", "Cinder", "Driftwood", "Evergreen", "Foxglove", "Granite", "Harbor", "Indigo", "Juniper",
    "Keystone", "Lattice", "Monarch", "Nimbus", "Orchid", "Paragon", "Quarry", "Redwood", "Sable", "Tidewater",
    "Umber", "Vantage", "Willow", "Xylo", "Yarrow", "Zenith", "Aster", "Birch", "Cypress", "Delta",
    "Ember", "Fable", "Glacier", "Helix", "Isle", "Jasper", "Kestrel", "Lumen", "Mosaic", "Nova",
    "Onyx", "Prism", "Quill", "Ridge", "Summit", "Talon", "Unity", "Vertex", "Wren", "Atlas",
]

INDUSTRIES = {
    "Software & SaaS": ["Cloud", "Labs", "Software", "Systems"],
    "Fintech": ["Pay", "Capital", "Finance", "Ledger"],
    "Healthcare": ["Health", "Care", "Medical", "Clinics"],
    "Manufacturing": ["Manufacturing", "Industries", "Works", "Fabrication"],
    "Logistics": ["Logistics", "Freight", "Supply", "Transit"],
    "Professional Services": ["Consulting", "Advisory", "Partners", "Group"],
    "Retail & E-commerce": ["Retail", "Commerce", "Goods", "Market"],
    "Education": ["Learning", "Academy", "EdTech", "Schools"],
    "Hospitality": ["Hotels", "Hospitality", "Resorts", "Stays"],
    "Telecommunications": ["Telecom", "Networks", "Connect", "Wireless"],
}

LOCATIONS = [
    ("Austin, TX", "United States"), ("Boston, MA", "United States"), ("Chicago, IL", "United States"),
    ("Denver, CO", "United States"), ("Seattle, WA", "United States"), ("New York, NY", "United States"),
    ("London", "United Kingdom"), ("Manchester", "United Kingdom"), ("Berlin", "Germany"), ("Munich", "Germany"),
    ("Toronto", "Canada"), ("Bengaluru", "India"), ("Pune", "India"), ("Singapore", "Singapore"),
    ("Amsterdam", "Netherlands"), ("Sydney", "Australia"), ("Dublin", "Ireland"), ("Paris", "France"),
]

TECH_POOL = [
    "Slack", "Microsoft 365", "Google Workspace", "Okta", "Salesforce", "HubSpot", "NetSuite", "SAP", "ADP",
    "BambooHR", "Zoom", "Jira", "Snowflake", "AWS", "Azure", "Greenhouse", "Lever", "QuickBooks", "Zendesk", "Workday",
]

FUNDING = ["Bootstrapped", "Seed", "Series A", "Series B", "Series C", "Series D", "Private Equity", "Public"]
GROWTH = {"Seed": "early", "Series A": "early", "Series B": "growth", "Series C": "growth", "Series D": "late",
          "Private Equity": "mature", "Public": "mature", "Bootstrapped": "growth"}

FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Priya", "Ethan", "Chloe", "Lucas", "Ananya", "Oliver", "Isabella",
         "Mateo", "Zara", "Henry", "Leah", "Arjun", "Emma", "Daniel", "Hannah", "Rohan", "Grace", "Samuel", "Nora",
         "Kabir", "Ava", "Leo", "Mia", "Vikram", "Ella", "Felix", "Ines", "Omar", "Ruby", "Tariq", "Elena"]
LAST = ["Sharma", "Bennett", "Okafor", "Lindqvist", "Moreau", "Iyer", "Fischer", "Nakamura", "Costa", "Reddy", "Walsh",
        "Kowalski", "Haddad", "Brennan", "Mehta", "Novak", "Duarte", "Larsen", "Kapoor", "Schmidt", "Adeyemi", "Rossi",
        "Chen", "Hughes", "Patel", "Murphy", "Silva", "Varga", "Ahmed", "Dubois"]

DECISION_TITLES = [
    ("Chief People Officer", "c_suite", "Human Resources"), ("VP of People", "vp", "Human Resources"),
    ("Head of HR", "head", "Human Resources"), ("HR Director", "director", "Human Resources"),
    ("Head of Talent Acquisition", "head", "Human Resources"), ("CHRO", "c_suite", "Human Resources"),
]
SECONDARY_TITLES = [
    ("Chief Financial Officer", "c_suite", "Finance"), ("VP Operations", "vp", "Operations"),
    ("People Operations Manager", "manager", "Human Resources"), ("Senior Software Engineer", "individual", "Engineering"),
    ("Marketing Manager", "manager", "Marketing"), ("COO", "c_suite", "Operations"), ("HR Business Partner", "manager", "Human Resources"),
]

PRODUCTS = ["Insights", "Flow", "Connect", "Studio", "Pulse", "Hub", "Atlas", "Signal"]
CITIES_EXPANSION = ["Berlin", "Toronto", "Singapore", "Dublin", "Austin", "Bengaluru", "Amsterdam", "Sydney"]


@dataclass
class DemoPage:
    url: str
    title: str
    doc_type: str
    published_at: datetime | None
    content: str


@dataclass
class DemoContact:
    first_name: str
    last_name: str
    job_title: str
    seniority: str
    department: str
    email: str
    linkedin_url: str
    location: str


@dataclass
class DemoCompany:
    name: str
    domain: str
    industry: str
    employee_count: int
    estimated_revenue: int
    headquarters: str
    country: str
    technologies: list[str]
    funding_stage: str
    growth_stage: str
    open_roles: int
    description: str
    linkedin_url: str
    true_signals: list[str]
    contacts: list[DemoContact] = field(default_factory=list)
    pages: list[DemoPage] = field(default_factory=list)
    apollo_coverage: bool = True       # mock Apollo knows this company
    apollo_rate_limited: bool = False  # mock Apollo returns a simulated 429 (to demo fallback)
    clay_coverage: bool = True
    in_seed: bool = True               # pre-loaded into the demo org; others are discoverable via search


def _slug(s: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in s).strip("-").replace("--", "-")


@lru_cache
def demo_universe(now_iso: str | None = None) -> list[DemoCompany]:
    rng = random.Random(SEED)
    now = datetime.fromisoformat(now_iso) if now_iso else datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    companies: list[DemoCompany] = []
    industries = list(INDUSTRIES.keys())
    used_names: set[str] = set()
    for i, prefix in enumerate(PREFIXES):
        industry = industries[i % len(industries)]
        suffix = INDUSTRIES[industry][rng.randrange(4)]
        name = f"{prefix} {suffix}"
        if name in used_names:
            name = f"{prefix} {suffix} Co"
        used_names.add(name)
        domain = f"{_slug(name)}.example"
        size_band = rng.choices(["small", "mid", "large", "enterprise"], weights=[2, 4, 3, 1])[0]
        employees = {"small": rng.randint(20, 180), "mid": rng.randint(200, 900),
                     "large": rng.randint(1000, 4500), "enterprise": rng.randint(5000, 20000)}[size_band]
        revenue = int(employees * rng.randint(90, 260) * 1000)
        hq, country = LOCATIONS[rng.randrange(len(LOCATIONS))]
        funding = rng.choice(FUNDING)
        techs = sorted(rng.sample(TECH_POOL, rng.randint(3, 7)))
        signals: list[str] = []
        for cat, p in [("SALES_HIRING", 0.35), ("ENGINEERING_HIRING", 0.3), ("FUNDING", 0.25), ("GEOGRAPHIC_EXPANSION", 0.22),
                       ("PRODUCT_LAUNCH", 0.25), ("TECHNOLOGY_ADOPTION", 0.15), ("NEW_DIVISION", 0.1), ("ORGANIZATIONAL_GROWTH", 0.3)]:
            if rng.random() < p:
                signals.append(cat)
        sales_roles = rng.randint(6, 18) if "SALES_HIRING" in signals else rng.randint(0, 2)
        eng_roles = rng.randint(8, 25) if "ENGINEERING_HIRING" in signals else rng.randint(0, 3)
        other_roles = rng.randint(1, 8)
        open_roles = sales_roles + eng_roles + other_roles
        desc = (f"{name} is a {industry.lower()} company headquartered in {hq} with roughly {employees:,} employees, "
                f"serving customers across {country} and beyond.")
        c = DemoCompany(
            name=name, domain=domain, industry=industry, employee_count=employees, estimated_revenue=revenue,
            headquarters=hq, country=country, technologies=techs, funding_stage=funding, growth_stage=GROWTH[funding],
            open_roles=open_roles, description=desc, linkedin_url=f"https://linkedin.example/company/{_slug(name)}",
            true_signals=signals,
            apollo_coverage=rng.random() > 0.12, apollo_rate_limited=rng.random() < 0.08,
            clay_coverage=rng.random() > 0.15, in_seed=i < 60,
        )
        base = f"https://{domain}"
        c.pages.append(DemoPage(f"{base}/", f"{name} — Home", "homepage", None,
                                f"{desc} Our platform helps teams work smarter. Trusted by leading organizations. Built on {', '.join(techs[:3])}."))
        roles_txt = []
        if sales_roles:
            roles_txt.append(f"{sales_roles} Account Executive and Sales Development Representative roles")
        if eng_roles:
            roles_txt.append(f"{eng_roles} Software Engineer and Platform Engineer roles")
        roles_txt.append(f"{other_roles} roles across operations and support")
        c.pages.append(DemoPage(
            f"{base}/careers", f"Careers at {name}", "careers", now - timedelta(days=rng.randint(2, 20)),
            f"Join {name}. We currently have {open_roles} open positions, including " + ", ".join(roles_txt) + ". "
            + ("We are rapidly expanding our sales team to support new markets. " if sales_roles >= 6 else "")
            + ("Our engineering organization is scaling quickly. " if eng_roles >= 8 else ""),
        ))
        if "FUNDING" in signals:
            amount = rng.choice([12, 18, 25, 40, 60, 85, 120])
            rnd = funding if funding.startswith("Series") else "Series B"
            c.pages.append(DemoPage(f"{base}/news/funding", f"{name} raises ${amount}M {rnd}", "press",
                                    now - timedelta(days=rng.randint(10, 150)),
                                    f"{name} today announced it has raised ${amount} million in {rnd} funding led by Example Ventures (fictional). "
                                    f"The company plans to use the funding to double its headcount and accelerate go-to-market expansion."))
        if "GEOGRAPHIC_EXPANSION" in signals:
            city = rng.choice([x for x in CITIES_EXPANSION if x not in hq])
            c.pages.append(DemoPage(f"{base}/news/new-office-{_slug(city)}", f"{name} opens office in {city}", "press",
                                    now - timedelta(days=rng.randint(5, 120)),
                                    f"{name} announced the opening of a new office in {city}, expanding its presence into a new region. "
                                    f"The office will host sales, customer success and operations teams."))
        if "PRODUCT_LAUNCH" in signals:
            prod = f"{prefix} {rng.choice(PRODUCTS)}"
            c.pages.append(DemoPage(f"{base}/blog/introducing-{_slug(prod)}", f"Introducing {prod}", "blog",
                                    now - timedelta(days=rng.randint(3, 90)),
                                    f"Today we are launching {prod}, a new product that brings analytics and automation to our customers."))
        if "TECHNOLOGY_ADOPTION" in signals:
            tech = rng.choice(["Okta", "Snowflake", "Salesforce", "Microsoft 365"])
            c.pages.append(DemoPage(f"{base}/blog/why-we-moved-to-{_slug(tech)}", f"Why we adopted {tech}", "blog",
                                    now - timedelta(days=rng.randint(15, 160)),
                                    f"This quarter {name} completed its rollout of {tech} across the company to standardize identity and data workflows."))
        if "NEW_DIVISION" in signals:
            c.pages.append(DemoPage(f"{base}/news/new-enterprise-division", f"{name} launches enterprise division", "press",
                                    now - timedelta(days=rng.randint(20, 140)),
                                    f"{name} announced the formation of a new enterprise business division focused on large customers."))
        if "ORGANIZATIONAL_GROWTH" in signals:
            before = max(10, int(employees * rng.uniform(0.45, 0.75)))
            c.pages.append(DemoPage(f"{base}/about", f"About {name}", "about", now - timedelta(days=rng.randint(30, 200)),
                                    f"Over the past 12 months our team has grown from {before:,} to {employees:,} employees. "
                                    f"We continue to invest in our people and culture."))
        # contacts: one decision maker + one secondary
        for j, pool in enumerate([DECISION_TITLES, SECONDARY_TITLES]):
            fn, ln = rng.choice(FIRST), rng.choice(LAST)
            title, seniority, dept = rng.choice(pool)
            c.contacts.append(DemoContact(
                first_name=fn, last_name=ln, job_title=title, seniority=seniority, department=dept,
                email=f"{fn.lower()}.{ln.lower()}@{domain}",
                linkedin_url=f"https://linkedin.example/in/{fn.lower()}-{ln.lower()}-{_slug(prefix)}",
                location=hq,
            ))
        companies.append(c)
    return companies


def find_by_domain(domain: str | None) -> DemoCompany | None:
    if not domain:
        return None
    d = domain.lower().removeprefix("www.")
    for c in demo_universe():
        if c.domain == d:
            return c
    return None


def find_contact(email: str | None) -> tuple[DemoCompany, DemoContact] | None:
    if not email or "@" not in email:
        return None
    comp = find_by_domain(email.split("@", 1)[1])
    if not comp:
        return None
    for ct in comp.contacts:
        if ct.email == email.lower():
            return comp, ct
    return None
