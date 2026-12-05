"""
Lead Enrichment Engine (Python port of leadEnricher.js).
Asynchronously crawls websites to discover verified emails and social media links.
"""

import asyncio
import random
import re
from typing import Any, Dict, List, Set
import ipaddress
import socket
from urllib.parse import urljoin, urlparse, urlunparse
import httpx
from bs4 import BeautifulSoup

# Rotating user agents to reduce simple bot rate-limiting.
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

# In-memory cache to prevent re-scraping the same domain multiple times
_enrichment_cache: Dict[str, Dict[str, Any]] = {}

BOGUS_EMAIL_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".ttf"
)
IGNORED_EMAIL_DOMAINS = (
    "sentry.io", "wixpress.com", "example.com", "domain.com", "schema.org", "test.com", "noreply"
)

EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", re.IGNORECASE
)


def is_valid_email(email: str) -> bool:
    """Validates email format and filters out static asset and junk emails."""
    if not email or len(email) > 80:
        return False
    lower = email.lower()
    for ext in BOGUS_EMAIL_EXTENSIONS:
        if lower.endswith(ext):
            return False
    for ign in IGNORED_EMAIL_DOMAINS:
        if ign in lower:
            return False
    return bool(EMAIL_REGEX.match(email))


def decode_cloudflare_email(encoded: str) -> str:
    """
    Decode a Cloudflare-obfuscated email (cfemail / email-protection).
    Format: first byte is the XOR key, remaining bytes are the email chars.
    """
    try:
        raw = bytes.fromhex(encoded.strip())
        if len(raw) < 2:
            return ""
        key = raw[0]
        decoded = "".join(chr(byte ^ key) for byte in raw[1:])
        return decoded if is_valid_email(decoded) else ""
    except (ValueError, TypeError):
        return ""


def _is_public_ip(ip: ipaddress._BaseAddress) -> bool:
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return bool(ip.is_global)


def is_public_http_url(target_url: str) -> bool:
    """True only for http(s) hosts that resolve entirely to public addresses."""
    try:
        parsed = urlparse(target_url)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith(".local") or host.endswith(".internal"):
        return False
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            return False
        addresses = []
        for info in infos:
            try:
                addresses.append(ipaddress.ip_address(info[4][0]))
            except ValueError:
                return False
    return bool(addresses) and all(_is_public_ip(ip) for ip in addresses)


async def _get_public(client: httpx.AsyncClient, target_url: str, hops: int = 0):
    if hops > 2 or not is_public_http_url(target_url):
        return None
    # Small jitter between requests reduces bursty load on target sites.
    if hops == 0:
        await asyncio.sleep(random.uniform(0.05, 0.35))
    res = await client.get(
        target_url,
        timeout=6.0,
        follow_redirects=False,
        headers={
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    if res.status_code in (301, 302, 303, 307, 308):
        location = res.headers.get("location")
        if not location:
            return None
        return await _get_public(client, urljoin(str(res.url), location), hops + 1)
    return res


async def search_email_via_ddg(client: httpx.AsyncClient, domain: str, name: str = "") -> List[str]:
    """Last-resort: search DuckDuckGo HTML results for an email on this domain."""
    emails: List[str] = []
    if not domain:
        return emails
    query = f'site:{domain} "@"'
    if name:
        query += f' "{name[:40]}"'
    try:
        res = await client.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            timeout=8.0,
            headers={"User-Agent": random.choice(USER_AGENTS)},
        )
        if res.status_code == 200:
            for em in EMAIL_REGEX.findall(res.text):
                if is_valid_email(em) and domain.split(".")[0] in em.lower():
                    emails.append(em.lower())
    except Exception:
        pass
    return list(dict.fromkeys(emails))[:5]


async def crawl_url(client: httpx.AsyncClient, target_url: str) -> Dict[str, Any]:
    """Crawls a single URL and extracts emails, social profiles, and decision maker names."""
    result: Dict[str, Any] = {
        "emails": set(),
        "socials": {},
        "decision_makers": []
    }

    try:
        res = await _get_public(client, target_url)
        if res is None or res.status_code >= 400:
            return result

        html = res.text
        soup = BeautifulSoup(html, "html.parser")

        # 1. Check mailto: links (highest accuracy)
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.lower().startswith("mailto:"):
                clean = href[7:].split("?")[0].strip()
                if is_valid_email(clean):
                    result["emails"].add(clean.lower())

            # 1b. Cloudflare email-protection links: /cdn-cgi/l/email-protection#<hex>
            cf_match = re.search(r"email-protection#?([0-9a-fA-F]{8,})", href, re.IGNORECASE)
            if cf_match:
                decoded = decode_cloudflare_email(cf_match.group(1))
                if decoded:
                    result["emails"].add(decoded.lower())

            # 1c. Cloudflare data-cfemail attributes on any tag
            cf_attr = a.get("data-cfemail")
            if cf_attr:
                decoded = decode_cloudflare_email(cf_attr)
                if decoded:
                    result["emails"].add(decoded.lower())

            # 2. Check social links (LinkedIn company or personal profile)
            lower_href = href.lower()
            if "linkedin.com/in/" in lower_href and "linkedin" not in result["socials"]:
                result["socials"]["linkedin"] = href
            elif "linkedin.com/company/" in lower_href and "linkedin" not in result["socials"]:
                result["socials"]["linkedin"] = href
            elif "facebook.com/" in lower_href and "/sharer" not in lower_href and "facebook" not in result["socials"]:
                result["socials"]["facebook"] = href
            elif "instagram.com/" in lower_href and "instagram" not in result["socials"]:
                result["socials"]["instagram"] = href
            elif ("twitter.com/" in lower_href or "x.com/" in lower_href) and "/share" not in lower_href and "twitter" not in result["socials"]:
                result["socials"]["twitter"] = href
            elif "youtube.com/" in lower_href and "youtube" not in result["socials"]:
                result["socials"]["youtube"] = href

        # 2b. Cloudflare data-cfemail on any element (spans, divs, etc.)
        for tag in soup.find_all(attrs={"data-cfemail": True}):
            decoded = decode_cloudflare_email(tag.get("data-cfemail"))
            if decoded:
                result["emails"].add(decoded.lower())

        # 2c. Cloudflare obfuscated emails inside raw HTML/scripts
        for cf_match in re.finditer(r"(?:email-protection#?|data-cfemail=[\"']?)([0-9a-fA-F]{8,})", html, re.IGNORECASE):
            decoded = decode_cloudflare_email(cf_match.group(1))
            if decoded:
                result["emails"].add(decoded.lower())

        # 3. Regex scan for emails in raw HTML body
        for em in EMAIL_REGEX.findall(html):
            if is_valid_email(em):
                result["emails"].add(em.lower())

        # 4. Extract Decision Maker Name (Doctors, Founders, Owners)
        text_content = soup.get_text(separator=" ", strip=True)
        # Match "Dr. First Last" or "Dr First Last"
        doc_matches = re.findall(r'\b(?:Dr\.?|Dr\s+)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b', text_content)
        for d in doc_matches:
            clean_d = "Dr. " + d.strip()
            if clean_d not in result["decision_makers"] and len(clean_d.split()) <= 4:
                result["decision_makers"].append(clean_d)

        # Match "Founder: First Last" or "Owner: First Last"
        lead_matches = re.findall(r'\b(?:Founder|Co-Founder|Owner|Director|CEO)[:\s]+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b', text_content)
        for lm in lead_matches:
            clean_lm = lm.strip()
            if clean_lm not in result["decision_makers"] and len(clean_lm.split()) <= 4:
                result["decision_makers"].append(clean_lm)

    except Exception:
        # Non-fatal if target domain fails to load or times out
        pass

    return result


async def enrich_single_lead(client: httpx.AsyncClient, lead: Dict[str, Any]) -> Dict[str, Any]:
    """
    Enriches a single lead dictionary with email, email_list, and social accounts.
    """
    website = lead.get("website") or (f"http://{lead.get('domain')}" if lead.get("domain") else "")
    if not website:
        lead["email"] = ""
        lead["all_emails"] = []
        return lead

    if not (website.startswith("http://") or website.startswith("https://")):
        website = f"https://{website}"
    if not is_public_http_url(website):
        lead["email"] = ""
        lead["all_emails"] = []
        return lead

    parsed = urlparse(website)
    # Google Maps appends tracking params (utm_*, y_source, sc_cid, ...).
    # Strip them so sites serve their canonical page (with footer email).
    website = urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
    parsed = urlparse(website)
    cache_key = parsed.netloc.replace("www.", "")

    if cache_key in _enrichment_cache:
        cached = _enrichment_cache[cache_key]
        lead.update(cached)
        return lead

    # 1. Crawl Homepage
    scraped = await crawl_url(client, website)

    # 2. If no email found on homepage, discover real contact/about links from the
    #    homepage HTML instead of guessing fixed paths (which are often 404).
    if not scraped["emails"] or not scraped.get("decision_makers"):
        origin = f"{parsed.scheme}://{parsed.netloc}"
        candidates = ["/contact", "/contact-us", "/about", "/about-us"]
        # Deep location pages (/location/..., /locations/...) rarely carry an
        # email — the clinic's root domain contact page usually does.
        deep_path = (parsed.path or "").lower()
        if any(k in deep_path for k in ("/location", "/locations", "/clinic", "/branch")):
            candidates = ["/contact", "/contact-us", "/about", "/about-us"] + candidates

        # Discover actual internal links whose text/href mentions contact/about/email.
        try:
            home_res = await _get_public(client, website)
            if home_res is not None and home_res.status_code < 400:
                home_soup = BeautifulSoup(home_res.text, "html.parser")
                for a in home_soup.find_all("a", href=True):
                    href = a["href"].strip()
                    label = (a.get_text(" ", strip=True) or "").lower()
                    haystack = f"{href} {label}".lower()
                    # Cloudflare email-protection links contain hex payloads, not
                    # real pages — crawling them just produces 404 noise.
                    if "cdn-cgi" in haystack or "email-protection" in haystack or "javascript:" in haystack:
                        continue
                    if any(k in haystack for k in ("contact", "about", "email", "enquiry", "reach-us")):
                        full = urljoin(str(home_res.url), href)
                        if is_public_http_url(full) and full not in candidates:
                            candidates.append(full)
        except Exception:
            pass

        for candidate in candidates:
            contact_url = urljoin(origin, candidate) if candidate.startswith("/") else candidate
            sub_res = await crawl_url(client, contact_url)
            scraped["emails"].update(sub_res["emails"])
            for dm in sub_res.get("decision_makers", []):
                if dm not in scraped.setdefault("decision_makers", []):
                    scraped["decision_makers"].append(dm)
            for soc_k, soc_v in sub_res["socials"].items():
                if soc_k not in scraped["socials"]:
                    scraped["socials"][soc_k] = soc_v
            if scraped["emails"] and scraped.get("decision_makers"):
                break

    # Step 6: last-resort fallbacks for JS-rendered or hidden emails.
    if not scraped["emails"]:
        browser_res = await enrich_with_browser(client, website, cache_key)
        for em in browser_res["emails"]:
            scraped["emails"].add(em)
        for k, v in browser_res["socials"].items():
            scraped["socials"].setdefault(k, v)
        for dm in browser_res["decision_makers"]:
            if dm not in scraped.setdefault("decision_makers", []):
                scraped["decision_makers"].append(dm)

    if not scraped["emails"]:
        found = await search_email_via_ddg(client, cache_key, lead.get("name", ""))
        for em in found:
            scraped["emails"].add(em)

    all_emails = sorted(list(scraped["emails"]))
    primary_email = all_emails[0] if all_emails else ""
    dm_name = scraped.get("decision_makers", [""])[0] if scraped.get("decision_makers") else ""

    # Check if business name itself contains doctor or owner name
    if not dm_name:
        b_name = lead.get("name", "")
        if b_name.lower().startswith("dr.") or b_name.lower().startswith("dr "):
            dm_name = b_name.split("-")[0].split("|")[0].strip()

    enriched_data = {
        "email": primary_email,
        "all_emails": all_emails,
        "facebook": scraped["socials"].get("facebook", ""),
        "instagram": scraped["socials"].get("instagram", ""),
        "twitter": scraped["socials"].get("twitter", ""),
        "linkedin": scraped["socials"].get("linkedin", ""),
        "linkedin_url": scraped["socials"].get("linkedin", ""),
        "youtube": scraped["socials"].get("youtube", ""),
        "decision_maker_name": dm_name,
        "is_enriched": True,
    }

    _enrichment_cache[cache_key] = enriched_data
    lead.update(enriched_data)
    return lead


async def enrich_with_browser(client: httpx.AsyncClient, website: str, domain: str) -> Dict[str, Any]:
    """Fallback for JS-rendered sites: run a headless browser and parse rendered DOM."""
    result: Dict[str, Any] = {"emails": set(), "socials": {}, "decision_makers": []}
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return result
    browser = None
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
            page = await browser.new_page(user_agent=random.choice(USER_AGENTS))
            await page.goto(website, wait_until="domcontentloaded", timeout=12000)
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            html = await page.content()
            parsed = await crawl_url(client, website)
            # Re-parse the JS-rendered HTML with the same extraction logic.
            soup = BeautifulSoup(html, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if href.lower().startswith("mailto:"):
                    em = href[7:].split("?")[0].strip()
                    if is_valid_email(em):
                        result["emails"].add(em.lower())
            for em in EMAIL_REGEX.findall(html):
                if is_valid_email(em):
                    result["emails"].add(em.lower())
            # Carry over social links / decision makers from the static parse.
            for k, v in parsed.get("socials", {}).items():
                result["socials"].setdefault(k, v)
            for dm in parsed.get("decision_makers", []):
                if dm not in result["decision_makers"]:
                    result["decision_makers"].append(dm)
    except Exception:
        pass
    finally:
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
    return result


async def enrich_leads_batch(leads: List[Dict[str, Any]], concurrency: int = 10) -> List[Dict[str, Any]]:
    """
    Concurrently enriches a batch of leads using an async HTTP client.
    """
    if not leads:
        return []

    limits = httpx.Limits(max_keepalive_connections=20, max_connections=concurrency)
    async with httpx.AsyncClient(limits=limits, verify=True) as client:
        tasks = [enrich_single_lead(client, lead) for lead in leads]
        return await asyncio.gather(*tasks)


def run_enrichment_sync(leads: List[Dict[str, Any]], concurrency: int = 3) -> List[Dict[str, Any]]:
    """Synchronous wrapper for Django views."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        # If in an already running loop (e.g. Jupyter or ASGI)
        import nest_asyncio
        nest_asyncio.apply()
        return loop.run_until_complete(enrich_leads_batch(leads, concurrency))
    else:
        return loop.run_until_complete(enrich_leads_batch(leads, concurrency))
