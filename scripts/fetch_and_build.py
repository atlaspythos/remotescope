#!/usr/bin/env python3
"""
RemoteScope automated feed aggregator and static digest builder.

Uses Python 3 standard library only (zero pip installs required).
Fetches public, no-auth remote job APIs/RSS feeds, deduplicates listings,
normalizes categories/salaries/dates, and outputs:
  - data/jobs.json
  - feed.xml        (valid RSS 2.0 feed for free RSS-to-email automation)
  - sitemap.xml     (auto-updated lastmod date)
  - index.html      (with pre-rendered SEO job cards + embedded JSON bootstrap)
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
DATA_DIR = ROOT / "data"
JOBS_JSON = DATA_DIR / "jobs.json"
INDEX_HTML = ROOT / "index.html"
FEED_XML = ROOT / "feed.xml"
SITEMAP_XML = ROOT / "sitemap.xml"

USER_AGENT = "RemoteScope-Digest/1.0 (automated static feed aggregator; +https://github.com)"

CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CAD": "C$",
    "AUD": "A$",
    "CHF": "CHF ",
}


def load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def fetch_url(url: str, timeout: int = 18) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def clean_text(raw: Any, limit: int = 180) -> str:
    if raw is None:
        return ""
    text = html.unescape(str(raw))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def parse_iso_date(raw: Any) -> str:
    now_iso = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if raw is None or raw == "":
        return now_iso
    if isinstance(raw, (int, float)):
        try:
            return dt.datetime.fromtimestamp(float(raw), tz=dt.timezone.utc).replace(microsecond=0).isoformat()
        except Exception:
            return now_iso
    s = str(raw).strip()
    # Try ISO formats first
    try:
        iso = s.replace("Z", "+00:00")
        d = dt.datetime.fromisoformat(iso)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()
    except Exception:
        pass
    # Try RFC 2822 (RSS pubDate)
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()
    except Exception:
        return now_iso


def format_salary_range(lo: Any, hi: Any, currency: str = "USD") -> str:
    try:
        lo_n = float(lo or 0)
        hi_n = float(hi or 0)
    except Exception:
        return ""
    if lo_n <= 0 and hi_n <= 0:
        return ""
    sym = CURRENCY_SYMBOLS.get((currency or "USD").upper(), f"{currency} ")

    def fmt_one(v: float) -> str:
        if v >= 1000:
            k = v / 1000.0
            return f"{sym}{k:.0f}k" if abs(k - round(k)) < 0.05 else f"{sym}{k:.1f}k"
        return f"{sym}{v:,.0f}"

    if lo_n > 0 and hi_n > 0 and hi_n > lo_n:
        return f"{fmt_one(lo_n)}–{fmt_one(hi_n)}"
    if lo_n > 0:
        return f"{fmt_one(lo_n)}+"
    return f"Up to {fmt_one(hi_n)}"


def normalize_category(raw_cat: str, title: str, tags: list[str]) -> str:
    t = (title or "").lower()
    blob = " ".join([raw_cat or "", t, " ".join(tags or [])]).lower()

    # Check specific title roles first so broad words in tags/categories don't misroute
    if any(k in t for k in ["sales development", "sdr", "bdr", "account executive", "account manager", "customer success", "onboarding specialist"]):
        return "Sales & Support"
    if any(k in t for k in ["financial analyst", "finops", "accountant", "accounting", "controller", "bookkeeper", "legal", "counsel", "recruiter", "hr ", "people ops", "project manager", "program manager"]):
        return "Ops & Finance"
    if any(k in t for k in ["instructional designer", "product designer", "ux", "ui designer", "graphic designer", "motion designer", "brand designer", "visual designer"]):
        return "Design"
    if any(k in t for k in ["product manager", "product owner", "head of product", "vp product"]):
        return "Product"
    if any(k in t for k in ["campaign manager", "marketing", "seo ", "growth ", "demand gen", "paid media", "social media"]):
        return "Marketing"
    if any(k in t for k in ["copywriter", "writer", "technical writer", "editor ", "journalist"]):
        return "Writing & Content"
    if any(k in t for k in ["engineer", "developer", "devops", "sre", "backend", "frontend", "full-stack", "fullstack", "programmer", "software", "cybersecurity", "security analyst", "data scientist", "tech lead", "coding"]):
        return "Engineering"

    # Fallback to combined category + tags blob
    if any(k in blob for k in ["design", "ux", "ui ", "graphic", "creative", "brand", "figma"]):
        return "Design"
    if any(k in blob for k in ["sales", "support", "customer success", "partnerships"]):
        return "Sales & Support"
    if any(k in blob for k in ["finance", "finops", "accountant", "legal", "hr ", "operations", "project manager"]):
        return "Ops & Finance"
    if any(k in blob for k in ["market", "seo", "growth", "demand gen", "social media"]):
        return "Marketing"
    if any(k in blob for k in ["writer", "copywrit", "editor", "journalist", "content"]):
        return "Writing & Content"
    if any(k in blob for k in ["product management", "product manager", "product owner"]):
        return "Product"
    if any(k in blob for k in ["engineer", "developer", "devops", "backend", "frontend", "software", "python", "golang", "react", "node", "ios", "android"]):
        return "Engineering"
    return "Other"


def normalize_job_type(raw: Any) -> str:
    if isinstance(raw, list):
        raw = ", ".join(str(x) for x in raw if x)
    s = clean_text(raw, 40).lower().replace("_", " ").replace("-", " ")
    if not s:
        return "Unspecified"
    if "contract" in s or "freelance" in s or "consult" in s:
        return "Contract"
    if "part time" in s:
        return "Part-Time"
    if "intern" in s:
        return "Internship"
    if "full time" in s:
        return "Full-Time"
    return clean_text(raw, 30).title()


def is_worldwide(location: str) -> bool:
    s = (location or "").lower()
    if any(k in s for k in ["anywhere", "worldwide", "global", "remote - global", "all countries"]):
        return True
    if s.strip() in {"remote", ""}:
        return True
    # Multi-region listings count as broadly international
    if sum(1 for r in ["usa", "europe", "apac", "latam", "canada"] if r in s) >= 3:
        return True
    return False


def make_id(source: str, url: str, title: str, company: str) -> str:
    digest = hashlib.sha1(f"{source}|{url}|{company}|{title}".encode("utf-8")).hexdigest()[:12]
    return f"{source}-{digest}"


def parse_remotive(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    data = json.loads(fetch_url(cfg["url"]))
    out = []
    for j in data.get("jobs", []):
        title = clean_text(j.get("title"), 120)
        company = clean_text(j.get("company_name"), 80)
        url = (j.get("url") or "").strip()
        if not title or not url:
            continue
        tags = [clean_text(t, 28) for t in (j.get("tags") or []) if t][:5]
        location = clean_text(j.get("candidate_required_location") or "Worldwide", 90)
        salary = clean_text(j.get("salary"), 50)
        out.append({
            "id": make_id("remotive", url, title, company),
            "title": title,
            "company": company or "Unknown Company",
            "category": normalize_category(j.get("category", ""), title, tags),
            "jobType": normalize_job_type(j.get("job_type")),
            "location": location,
            "worldwide": is_worldwide(location),
            "salary": salary,
            "tags": tags,
            "dateIso": parse_iso_date(j.get("publication_date")),
            "source": cfg["name"],
            "sourceKey": "remotive",
            "sourceUrl": cfg["attributionUrl"],
            "url": url,
        })
    return out


def parse_jobicy(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    data = json.loads(fetch_url(cfg["url"]))
    out = []
    for j in data.get("jobs", []):
        title = clean_text(j.get("jobTitle"), 120)
        company = clean_text(j.get("companyName"), 80)
        url = (j.get("url") or "").strip()
        if not title or not url:
            continue
        ind = j.get("jobIndustry") or []
        raw_cat = ind[0] if isinstance(ind, list) and ind else str(ind)
        tags = [clean_text(t, 28) for t in ([j.get("jobLevel")] + (ind if isinstance(ind, list) else [])) if t][:4]
        location = clean_text(j.get("jobGeo") or "Anywhere", 90)
        salary = format_salary_range(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency") or "USD")
        out.append({
            "id": make_id("jobicy", url, title, company),
            "title": title,
            "company": company or "Unknown Company",
            "category": normalize_category(raw_cat, title, tags),
            "jobType": normalize_job_type(j.get("jobType")),
            "location": location,
            "worldwide": is_worldwide(location),
            "salary": salary,
            "tags": tags,
            "dateIso": parse_iso_date(j.get("pubDate")),
            "source": cfg["name"],
            "sourceKey": "jobicy",
            "sourceUrl": cfg["attributionUrl"],
            "url": url,
        })
    return out


def parse_wwr_rss(cfg: dict[str, Any], source_key: str = "wwr") -> list[dict[str, Any]]:
    xml_bytes = fetch_url(cfg["url"])
    root = ET.fromstring(xml_bytes)
    out = []
    for item in root.findall("./channel/item"):
        raw_title = clean_text(item.findtext("title"), 160)
        url = (item.findtext("link") or item.findtext("guid") or "").strip()
        if not raw_title or not url:
            continue
        if ":" in raw_title and source_key == "wwr":
            parts = raw_title.split(":", 1)
            company = parts[0].strip()
            title = parts[1].strip()
        else:
            company = clean_text(item.findtext("author") or cfg["name"], 80)
            title = raw_title
        raw_cat = clean_text(item.findtext("category"), 60)
        skills_raw = item.findtext("skills") or ""
        tags = [clean_text(t, 28) for t in skills_raw.split(",") if t.strip()][:5]
        if raw_cat and raw_cat not in tags and len(tags) < 5:
            tags.insert(0, raw_cat)
        location = clean_text(item.findtext("region") or "Anywhere in the World", 90)
        out.append({
            "id": make_id(source_key, url, title, company),
            "title": title,
            "company": company or "Unknown Company",
            "category": normalize_category(raw_cat, title, tags),
            "jobType": normalize_job_type(item.findtext("type")),
            "location": location,
            "worldwide": is_worldwide(location),
            "salary": "",
            "tags": tags,
            "dateIso": parse_iso_date(item.findtext("pubDate")),
            "source": cfg["name"],
            "sourceKey": source_key,
            "sourceUrl": cfg["attributionUrl"],
            "url": url,
        })
    return out


def parse_remoteok(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    data = json.loads(fetch_url(cfg["url"]))
    out = []
    for j in data:
        if not isinstance(j, dict) or not j.get("position"):
            continue
        title = clean_text(j.get("position"), 120)
        company = clean_text(j.get("company"), 80)
        url = (j.get("url") or j.get("apply_url") or "").strip()
        if not title or not url:
            continue
        tags = [clean_text(t, 28) for t in (j.get("tags") or []) if t][:5]
        location = clean_text(j.get("location") or "Worldwide", 90)
        salary = format_salary_range(j.get("salary_min"), j.get("salary_max"), "USD")
        job_type = "Contract" if any(t.lower() in {"contract", "freelance"} for t in tags) else "Full-Time"
        out.append({
            "id": make_id("remoteok", url, title, company),
            "title": title,
            "company": company or "Unknown Company",
            "category": normalize_category("", title, tags),
            "jobType": job_type,
            "location": location,
            "worldwide": is_worldwide(location),
            "salary": salary,
            "tags": tags,
            "dateIso": parse_iso_date(j.get("date") or j.get("epoch")),
            "source": cfg["name"],
            "sourceKey": "remoteok",
            "sourceUrl": cfg["attributionUrl"],
            "url": url,
        })
    return out


def parse_arbeitnow(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    data = json.loads(fetch_url(cfg["url"]))
    out = []
    for j in data.get("data", []):
        if not j.get("remote"):
            continue
        title = clean_text(j.get("title"), 120)
        company = clean_text(j.get("company_name"), 80)
        url = (j.get("url") or "").strip()
        if not title or not url:
            continue
        tags = [clean_text(t, 28) for t in (j.get("tags") or []) if t][:5]
        location = clean_text(j.get("location") or "Remote", 90)
        out.append({
            "id": make_id("arbeitnow", url, title, company),
            "title": title,
            "company": company or "Unknown Company",
            "category": normalize_category("", title, tags),
            "jobType": normalize_job_type(j.get("job_types")),
            "location": location,
            "worldwide": is_worldwide(location),
            "salary": "",
            "tags": tags,
            "dateIso": parse_iso_date(j.get("created_at")),
            "source": cfg["name"],
            "sourceKey": "arbeitnow",
            "sourceUrl": cfg["attributionUrl"],
            "url": url,
        })
    return out


def dedupe_and_sort(jobs: list[dict[str, Any]], max_jobs: int) -> list[dict[str, Any]]:
    # Sort newest first, preferring entries that have salary data when tied/duped
    jobs_sorted = sorted(
        jobs,
        key=lambda j: (j.get("dateIso", ""), 1 if j.get("salary") else 0),
        reverse=True,
    )
    seen: dict[str, dict[str, Any]] = {}
    for job in jobs_sorted:
        norm_key = re.sub(r"[^a-z0-9]+", "", f"{job['company'].lower()}|{job['title'].lower()}")
        if norm_key in seen:
            existing = seen[norm_key]
            # Upgrade existing entry if the duplicate carries salary info
            if not existing.get("salary") and job.get("salary"):
                existing["salary"] = job["salary"]
            continue
        seen[norm_key] = job
    result = list(seen.values())
    result.sort(key=lambda j: j.get("dateIso", ""), reverse=True)
    return result[:max_jobs]


def build_payload(jobs: list[dict[str, Any]], feed_status: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, Any]:
    by_category: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for j in jobs:
        by_category[j["category"]] = by_category.get(j["category"], 0) + 1
        by_source[j["source"]] = by_source.get(j["source"], 0) + 1

    return {
        "siteName": cfg["siteName"],
        "updatedAt": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "totalJobs": len(jobs),
        "withSalary": sum(1 for j in jobs if j.get("salary")),
        "worldwide": sum(1 for j in jobs if j.get("worldwide")),
        "contracts": sum(1 for j in jobs if j.get("jobType") == "Contract"),
        "byCategory": dict(sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))),
        "bySource": dict(sorted(by_source.items(), key=lambda kv: (-kv[1], kv[0]))),
        "feeds": feed_status,
        "jobs": jobs,
    }


def write_rss(payload: dict[str, Any], cfg: dict[str, Any]) -> None:
    site_url = cfg["siteUrl"].rstrip("/") + "/"
    now_rfc = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
    items_xml = []
    for j in payload["jobs"][:40]:
        try:
            d = dt.datetime.fromisoformat(j["dateIso"])
            pub = email.utils.format_datetime(d)
        except Exception:
            pub = now_rfc
        desc_bits = [f"{j['company']} · {j['location']}"]
        if j.get("jobType") and j["jobType"] != "Unspecified":
            desc_bits.append(j["jobType"])
        if j.get("salary"):
            desc_bits.append(j["salary"])
        desc_bits.append(f"via {j['source']}")
        desc = " | ".join(desc_bits)
        items_xml.append(
            "    <item>\n"
            f"      <title>{html.escape(j['title'] + ' — ' + j['company'])}</title>\n"
            f"      <link>{html.escape(j['url'])}</link>\n"
            f"      <guid isPermaLink=\"false\">{html.escape(j['id'])}</guid>\n"
            f"      <category>{html.escape(j['category'])}</category>\n"
            f"      <pubDate>{html.escape(pub)}</pubDate>\n"
            f"      <description>{html.escape(desc)}</description>\n"
            "    </item>"
        )

    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{html.escape(cfg['siteName'])} — Daily Remote Jobs Digest</title>\n"
        f"    <link>{html.escape(site_url)}</link>\n"
        f"    <description>{html.escape(cfg['tagline'])}</description>\n"
        "    <language>en-us</language>\n"
        f"    <lastBuildDate>{html.escape(now_rfc)}</lastBuildDate>\n"
        f'    <atom:link href="{html.escape(site_url + "feed.xml")}" rel="self" type="application/rss+xml" />\n'
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )
    FEED_XML.write_text(rss, encoding="utf-8")


def write_sitemap(cfg: dict[str, Any]) -> None:
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    site_url = cfg["siteUrl"].rstrip("/") + "/"
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{html.escape(site_url)}</loc>\n"
        f"    <lastmod>{today}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )
    SITEMAP_XML.write_text(xml, encoding="utf-8")


def render_static_cards(jobs: list[dict[str, Any]]) -> str:
    """Pre-render top 25 job cards into index.html for instant paint & SEO crawlability."""
    cards = []
    for j in jobs[:25]:
        date_short = j["dateIso"][:10]
        badges = [f'<span class="pill">{html.escape(j["category"])}</span>']
        if j.get("jobType") and j["jobType"] != "Unspecified":
            badges.append(f'<span class="pill pill-muted">{html.escape(j["jobType"])}</span>')
        if j.get("salary"):
            badges.append(f'<span class="pill pill-salary">{html.escape(j["salary"])}</span>')
        cards.append(
            '<article class="job-card">'
            '  <div class="job-main">'
            f'    <h3 class="job-title"><a href="{html.escape(j["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(j["title"])}</a></h3>'
            f'    <div class="job-meta"><strong>{html.escape(j["company"])}</strong> · {html.escape(j["location"])} · <time datetime="{html.escape(j["dateIso"])}">{date_short}</time></div>'
            f'    <div class="pill-row">{"".join(badges)}</div>'
            "  </div>"
            '  <div class="job-side">'
            f'    <a class="apply-btn" href="{html.escape(j["url"])}" target="_blank" rel="noopener noreferrer">View role</a>'
            f'    <a class="source-link" href="{html.escape(j["sourceUrl"])}" target="_blank" rel="noopener noreferrer">via {html.escape(j["source"])}</a>'
            "  </div>"
            "</article>"
        )
    return "\n".join(cards)


def inject_into_index_html(payload: dict[str, Any]) -> None:
    if not INDEX_HTML.exists():
        print("[WARN] index.html not found; skipped HTML injection.")
        return
    content = INDEX_HTML.read_text(encoding="utf-8")

    # Inject pre-rendered job cards between marker comments
    ssr_html = render_static_cards(payload["jobs"])
    content, n1 = re.subn(
        r"<!-- SSR_JOBS_START -->.*?<!-- SSR_JOBS_END -->",
        f"<!-- SSR_JOBS_START -->\n{ssr_html}\n<!-- SSR_JOBS_END -->",
        content,
        flags=re.S,
    )

    # Inject safe JSON bootstrap (escape </script>)
    boot_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    content, n2 = re.subn(
        r'<script id="jobs-bootstrap" type="application/json">.*?</script>',
        f'<script id="jobs-bootstrap" type="application/json">{boot_json}</script>',
        content,
        flags=re.S,
    )

    if n1 == 0 or n2 == 0:
        print(f"[WARN] HTML markers missing (ssr={n1}, bootstrap={n2}); data/jobs.json still updated.")
    INDEX_HTML.write_text(content, encoding="utf-8")


def main() -> int:
    offline = "--offline" in sys.argv
    cfg = load_config()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if offline:
        if not JOBS_JSON.exists():
            print("[ERROR] --offline passed but data/jobs.json does not exist.", file=sys.stderr)
            return 1
        payload = json.loads(JOBS_JSON.read_text(encoding="utf-8"))
        write_rss(payload, cfg)
        write_sitemap(cfg)
        inject_into_index_html(payload)
        print(f"[OK] Rebuilt HTML/RSS/sitemap offline from {payload['totalJobs']} cached jobs.")
        return 0

    parsers = {
        "remotive": parse_remotive,
        "jobicy": parse_jobicy,
        "wwr": parse_wwr_rss,
        "remoteok": parse_remoteok,
        "arbeitnow": parse_arbeitnow,
    }

    collected: list[dict[str, Any]] = []
    feed_status: list[dict[str, Any]] = []

    for key, fcfg in cfg.get("feeds", {}).items():
        if not fcfg.get("enabled"):
            continue
        parser = parsers.get(key)
        if not parser:
            continue
        try:
            items = parser(fcfg)
            collected.extend(items)
            feed_status.append({"key": key, "name": fcfg["name"], "status": "ok", "count": len(items), "url": fcfg["attributionUrl"]})
            print(f"[OK] {fcfg['name']}: fetched {len(items)} items")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ET.ParseError, OSError) as exc:
            feed_status.append({"key": key, "name": fcfg["name"], "status": "error", "error": str(exc)[:140], "count": 0, "url": fcfg["attributionUrl"]})
            print(f"[WARN] {fcfg['name']} failed: {exc}", file=sys.stderr)

    # Custom user-added RSS feeds from config.json
    for idx, rcfg in enumerate(cfg.get("customRssFeeds", [])):
        if not rcfg.get("enabled", True) or not rcfg.get("url"):
            continue
        skey = f"custom{idx+1}"
        try:
            items = parse_wwr_rss(
                {
                    "name": rcfg.get("name", f"Custom Feed {idx+1}"),
                    "url": rcfg["url"],
                    "attributionUrl": rcfg.get("attributionUrl", rcfg["url"]),
                },
                source_key=skey,
            )
            collected.extend(items)
            feed_status.append({"key": skey, "name": rcfg.get("name", skey), "status": "ok", "count": len(items), "url": rcfg.get("attributionUrl", rcfg["url"])})
            print(f"[OK] Custom RSS ({rcfg.get('name', skey)}): fetched {len(items)} items")
        except Exception as exc:
            feed_status.append({"key": skey, "name": rcfg.get("name", skey), "status": "error", "error": str(exc)[:140], "count": 0, "url": rcfg.get("attributionUrl", rcfg["url"])})
            print(f"[WARN] Custom RSS {rcfg.get('name', skey)} failed: {exc}", file=sys.stderr)

    if not collected:
        if JOBS_JSON.exists():
            print("[WARN] All live feeds failed; keeping existing cached data/jobs.json.", file=sys.stderr)
            return 0
        print("[ERROR] All feeds failed and no cache exists.", file=sys.stderr)
        return 1

    deduped = dedupe_and_sort(collected, int(cfg.get("maxJobs", 220)))
    payload = build_payload(deduped, feed_status, cfg)

    JOBS_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_rss(payload, cfg)
    write_sitemap(cfg)
    inject_into_index_html(payload)

    print(
        f"[DONE] Saved {payload['totalJobs']} unique jobs "
        f"({payload['withSalary']} with salary, {payload['worldwide']} worldwide, "
        f"{payload['contracts']} contract) from {sum(1 for f in feed_status if f['status']=='ok')} feeds."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
