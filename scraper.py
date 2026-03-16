"""Gecombineerde price scraper: Tweakers (primair) + FireCrawl (fallback).

Strategie:
1. Zoek product op Tweakers via modelnummer → geeft prijzen van meerdere winkels
2. Voor winkels niet gevonden via Tweakers → fallback naar FireCrawl (bol.com, mediamarkt)

PRD §9: Prijs extractie via regex/CSS-selector — NOOIT via LLM.
"""

from __future__ import annotations

import json
import re
import time
import logging
from pathlib import Path

import requests as http_requests

try:
    from firecrawl import FirecrawlApp
except Exception:
    FirecrawlApp = None  # Serper-only mode; FireCrawl niet beschikbaar

from tweakers import TweakersClient
import config

log = logging.getLogger(__name__)

# Minimum plausible price for electronics/appliances
MIN_PRICE = 10.0
MAX_PRICE = 50_000.0

# Load product model numbers (SKU → {ean, model, name})
_MODELS_FILE = Path(__file__).resolve().parent / "product_models.json"
_models: dict | None = None


def _load_models() -> dict:
    global _models
    if _models is None:
        if _MODELS_FILE.exists():
            _models = json.loads(_MODELS_FILE.read_text(encoding="utf-8"))
        else:
            _models = {}
    return _models


# ---------------------------------------------------------------------------
# Tweakers scraper (primary)
# ---------------------------------------------------------------------------

_tweakers_client: TweakersClient | None = None


def _get_tweakers_client() -> TweakersClient:
    global _tweakers_client
    if _tweakers_client is None:
        _tweakers_client = TweakersClient()
        log.info("Tweakers client initialized")
    return _tweakers_client


def scrape_tweakers(sku: str, ean: str) -> list[tuple[str, float, str, str]]:
    """Scrape prices via Tweakers Pricewatch for a single product.

    Returns list of (webshop_name, price, status, url) tuples.
    One Tweakers lookup can return prices for multiple webshops.
    """
    models = _load_models()
    model_info = models.get(sku)
    if not model_info or not model_info.get("model"):
        log.info(f"  Geen modelnummer voor SKU {sku}, Tweakers overgeslagen")
        return []

    model = model_info["model"]
    client = _get_tweakers_client()

    try:
        result = client.search_one(model)
        if not result:
            log.info(f"  Tweakers: '{model}' niet gevonden")
            return []

        # Verify EAN match if possible
        info = client.get_product_info(result.product_id)
        if info.gtin and ean not in info.gtin:
            log.warning(f"  Tweakers: EAN mismatch voor '{model}' "
                        f"(verwacht {ean}, kreeg {info.gtin})")
            return []

        # Get all shop offers
        offers = client.get_current_prices(result.product_id)
        if not offers:
            log.info(f"  Tweakers: '{model}' gevonden maar geen winkelprijzen")
            return []

        results = []
        for offer in offers:
            shop_lower = offer.shop_name.lower().strip()
            webshop = config.TWEAKERS_SHOP_MAP.get(shop_lower)
            if not webshop:
                # Unknown shop, still record it with original name
                webshop = offer.shop_name.lower().replace(" ", "_").replace(".", "_")

            if webshop in config.SKIP_WEBSHOPS:
                log.info(f"  Tweakers → {webshop}: overgeslagen (niet-NL)")
                continue

            price = offer.price
            if MIN_PRICE <= price <= MAX_PRICE:
                url = offer.url or ""
                results.append((webshop, price, "found", url))
                log.info(f"  Tweakers → {webshop}: €{price:.2f}")

        return results

    except Exception as e:
        log.error(f"  Tweakers error voor '{model}': {e}")
        return []


# ---------------------------------------------------------------------------
# FireCrawl scraper (fallback)
# ---------------------------------------------------------------------------

# Lines containing these words are not product prices
_SKIP_WORDS = ["verzending", "gratis", "boven de", "shipping", "bezorg", "retour",
               "korting op", "bespaar", "cashback", "http", "www.", ".jpg", ".png",
               "levertijd", "levering"]


def _should_skip_line(line: str) -> bool:
    low = line.lower()
    return any(w in low for w in _SKIP_WORDS)


def _parse_euro_comma(line: str) -> list[float]:
    prices = []
    for m in re.finditer(r"€\s*([\d.]+),([\d]{2})", line):
        try:
            euros = m.group(1).replace(".", "")
            price = float(f"{euros}.{m.group(2)}")
            if MIN_PRICE <= price <= MAX_PRICE:
                prices.append(price)
        except ValueError:
            continue
    return prices


def _parse_euro_dash(line: str) -> list[float]:
    prices = []
    for m in re.finditer(r"€\s*([\d.]+)[,.][-–]", line):
        try:
            euros = m.group(1).replace(".", "")
            price = float(euros)
            if MIN_PRICE <= price <= MAX_PRICE:
                prices.append(price)
        except ValueError:
            continue
    return prices


def _extract_price_bolcom(text: str) -> float | None:
    prices = []
    for m in re.finditer(r"prijs.*?'(\d+)'\s*euro\s*en\s*'(\d+)'\s*cent", text, re.IGNORECASE):
        try:
            price = float(f"{m.group(1)}.{m.group(2)}")
            if MIN_PRICE <= price <= MAX_PRICE:
                prices.append(price)
        except ValueError:
            continue
    if not prices:
        for line in text.splitlines():
            if _should_skip_line(line):
                continue
            prices.extend(_parse_euro_comma(line))
    return min(prices) if prices else None


def _extract_price_mediamarkt(text: str) -> float | None:
    prices = []
    for line in text.splitlines():
        if _should_skip_line(line):
            continue
        prices.extend(_parse_euro_comma(line))
        prices.extend(_parse_euro_dash(line))
    return min(prices) if prices else None


_FC_EXTRACTORS = {
    "bol.com": _extract_price_bolcom,
    "mediamarkt.nl": _extract_price_mediamarkt,
}


def scrape_firecrawl(ean: str, webshop: str) -> tuple[float | None, str, str]:
    """Scrape price via FireCrawl for a single EAN + webshop.

    Returns (price, scrape_status, url).
    """
    api_key = config.FIRECRAWL_API_KEY
    if not api_key:
        log.error("FIRECRAWL_API_KEY niet gezet")
        return None, "error", ""

    scrape_url = config.FIRECRAWL_URLS.get(webshop, "").format(ean=ean)
    if not scrape_url:
        return None, "error", ""

    app = FirecrawlApp(api_key=api_key)

    for attempt in range(config.FIRECRAWL_MAX_RETRIES):
        try:
            result = app.scrape(scrape_url, formats=["markdown"])

            markdown = None
            if isinstance(result, dict):
                markdown = result.get("markdown")
            elif hasattr(result, "markdown"):
                markdown = result.markdown

            if not markdown:
                if attempt < config.FIRECRAWL_MAX_RETRIES - 1:
                    wait = config.FIRECRAWL_BACKOFF_SECONDS[attempt]
                    log.info(f"  Retry {attempt+1} voor {webshop}/{ean}, wacht {wait}s")
                    time.sleep(wait)
                    continue
                return None, "not_found", scrape_url

            block_indicators = ["captcha", "robot", "blocked", "403", "access denied"]
            if any(ind in markdown.lower() for ind in block_indicators):
                log.warning(f"  Blocked door {webshop} voor EAN {ean}")
                return None, "blocked", scrape_url

            # EAN-verificatie: controleer dat het EAN op de pagina staat
            if ean not in markdown:
                log.warning(f"  FireCrawl → {webshop}: EAN {ean} niet gevonden op pagina, overgeslagen")
                return None, "not_found", scrape_url

            extractor = _FC_EXTRACTORS.get(webshop, _extract_price_mediamarkt)
            price = extractor(markdown)
            if price is not None:
                return price, "found", scrape_url
            else:
                return None, "parse_failed", scrape_url

        except Exception as e:
            log.error(f"  FireCrawl error {webshop}/{ean} (poging {attempt+1}): {e}")
            if attempt < config.FIRECRAWL_MAX_RETRIES - 1:
                wait = config.FIRECRAWL_BACKOFF_SECONDS[attempt]
                time.sleep(wait)
            else:
                return None, "error", scrape_url

    return None, "error", scrape_url


# ---------------------------------------------------------------------------
# Serper scraper (Google search API)
# ---------------------------------------------------------------------------

_SERPER_URL = "https://google.serper.dev/search"

# Map Serper result domains/shop names → our internal webshop names
_SERPER_DOMAIN_MAP = {
    "bol.com": "bol.com",
    "mediamarkt.nl": "mediamarkt.nl",
    "coolblue.nl": "coolblue.nl",
    "coolblue.com": "coolblue.nl",
    "amazon.nl": "amazon.nl",
    "expert.nl": "expert.nl",
}

# Map shop names found in Tweakers snippets ("€ 519,- bij MediaMarkt")
_SERPER_BIJ_MAP = {
    "bol": "bol.com",
    "bol.com": "bol.com",
    "mediamarkt": "mediamarkt.nl",
    "coolblue": "coolblue.nl",
    "amazon": "amazon.nl",
    "amazon.nl": "amazon.nl",
    "expert": "expert.nl",
    "expert.nl": "expert.nl",
}


def _extract_prices_from_snippet(text: str) -> list[float]:
    """Extract all prices from a Google snippet."""
    prices = []
    # Pattern: €1.234,56 or €1234,56
    for m in re.finditer(r"€\s*([\d.]+),([\d]{2})", text):
        try:
            euros = m.group(1).replace(".", "")
            price = float(f"{euros}.{m.group(2)}")
            if MIN_PRICE <= price <= MAX_PRICE:
                prices.append(price)
        except ValueError:
            continue
    # Pattern: €1234.- or €1234,- (whole euros)
    for m in re.finditer(r"€\s*([\d.]+)[,.][-–]", text):
        try:
            euros = m.group(1).replace(".", "")
            price = float(euros)
            if MIN_PRICE <= price <= MAX_PRICE:
                prices.append(price)
        except ValueError:
            continue
    return prices


def _extract_bij_prices(text: str) -> list[tuple[str, float]]:
    """Extract 'bij Shop' prices from Tweakers snippets.

    Matches patterns like: '€ 519,- bij MediaMarkt' or '€ 1.019,- bij bol'
    Returns list of (webshop, price) tuples.
    """
    results = []
    # Pattern: € price bij ShopName
    for m in re.finditer(
        r"€\s*([\d.]+)[,.][-–]\s*bij\s+(\w+(?:\.\w+)?)", text, re.IGNORECASE
    ):
        try:
            euros = m.group(1).replace(".", "")
            price = float(euros)
            shop_name = m.group(2).lower()
            webshop = _SERPER_BIJ_MAP.get(shop_name)
            if webshop and MIN_PRICE <= price <= MAX_PRICE:
                results.append((webshop, price))
        except ValueError:
            continue
    return results


def _domain_from_link(link: str) -> str:
    """Extract domain from URL, e.g. 'www.bol.com' → 'bol.com'."""
    try:
        parts = link.split("/")
        if len(parts) >= 3:
            host = parts[2]
            # Strip www.
            if host.startswith("www."):
                host = host[4:]
            return host
    except Exception:
        pass
    return ""


def scrape_serper_all(ean: str) -> list[tuple[str, float | None, str, str]]:
    """Search Google for EAN via Serper — 1 API call per EAN.

    Strategy:
    1. Search '"EAN" prijs' (broad, no site: restriction)
    2. Extract prices from organic snippets, grouped by domain
    3. Also parse Tweakers 'bij Shop' patterns for accurate shop prices
    Returns list of (webshop, price, status, url) tuples.
    """
    api_key = config.SERPER_API_KEY
    if not api_key:
        log.error("SERPER_API_KEY niet gezet")
        return [(ws, None, "error", "") for ws in config.SERPER_WEBSHOPS]

    query = f'"{ean}" prijs'

    try:
        resp = http_requests.post(
            _SERPER_URL,
            headers={
                "X-API-KEY": api_key,
                "Content-Type": "application/json",
            },
            json={
                "q": query,
                "gl": "nl",
                "hl": "nl",
                "num": 10,
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        log.error(f"  Serper API error voor EAN {ean}: {e}")
        return [(ws, None, "error", "") for ws in config.SERPER_WEBSHOPS]

    organic = data.get("organic", [])
    if not organic:
        log.info(f"  Serper: geen resultaten voor EAN {ean}")
        return [(ws, None, "not_found", "") for ws in config.SERPER_WEBSHOPS]

    # Collect prices per webshop: {webshop: (price, url)}
    shop_prices: dict[str, tuple[float, str]] = {}

    for result in organic:
        snippet = result.get("snippet", "")
        link = result.get("link", "")
        domain = _domain_from_link(link)

        # 1. Check for "bij Shop" prices (from Tweakers snippets)
        bij_prices = _extract_bij_prices(snippet)
        for webshop, price in bij_prices:
            if webshop not in shop_prices or price < shop_prices[webshop][0]:
                shop_prices[webshop] = (price, link)

        # 2. Direct domain match — extract price from snippet
        webshop = _SERPER_DOMAIN_MAP.get(domain)
        if webshop:
            prices = _extract_prices_from_snippet(snippet)
            if prices:
                best = min(prices)
                if webshop not in shop_prices or best < shop_prices[webshop][0]:
                    shop_prices[webshop] = (best, link)

    # Build results for all configured webshops
    results = []
    for ws in config.SERPER_WEBSHOPS:
        if ws in shop_prices:
            price, url = shop_prices[ws]
            log.info(f"  Serper → {ws}: €{price:.2f}")
            results.append((ws, price, "found", url))
        else:
            log.info(f"  Serper → {ws}: niet gevonden")
            results.append((ws, None, "not_found", ""))

    return results


# ---------------------------------------------------------------------------
# Combined scraper (public API)
# ---------------------------------------------------------------------------

def scrape_product(sku: str, ean: str) -> list[tuple[str, float | None, str, str]]:
    """Scrape prices for a product from all available sources.

    Strategy:
    1. Try Tweakers first (free, returns multiple shops at once)
    2. For bol.com and mediamarkt.nl not found via Tweakers → FireCrawl fallback

    Returns list of (webshop, price, status, url) tuples.
    """
    all_results = []
    found_shops = set()

    # --- Phase 1: Tweakers (free, multi-shop) ---
    tweakers_results = scrape_tweakers(sku, ean)
    for webshop, price, status, url in tweakers_results:
        all_results.append((webshop, price, status, url))
        if status == "found":
            found_shops.add(webshop)

    time.sleep(config.TWEAKERS_DELAY_SECONDS)

    # --- Phase 2: FireCrawl for bol.com/mediamarkt.nl ---
    # Altijd draaien, ook als Tweakers al een prijs heeft (cross-check)
    for webshop in config.FIRECRAWL_WEBSHOPS:
        price, status, fc_url = scrape_firecrawl(ean, webshop)

        if webshop in found_shops and status == "found":
            # Cross-check: vergelijk Tweakers prijs met directe prijs
            tw_price = next(
                (p for ws, p, s, u in all_results if ws == webshop and s == "found"),
                None,
            )
            if tw_price and abs(tw_price - price) >= 0.01:
                log.warning(
                    f"  CROSS-CHECK {webshop}: Tweakers €{tw_price:.2f} vs "
                    f"direct €{price:.2f} (verschil €{abs(tw_price - price):.2f})"
                )
                # Gebruik de laagste prijs — die is het meest relevant voor alerts
                if price < tw_price:
                    # Vervang Tweakers resultaat met lagere directe prijs
                    all_results = [
                        (ws, p, s, u) if ws != webshop
                        else (ws, price, "found", fc_url)
                        for ws, p, s, u in all_results
                    ]
                    log.info(f"  → Directe prijs €{price:.2f} is lager, overgenomen")
            else:
                log.info(f"  Cross-check {webshop}: OK (beide €{price:.2f})")
        elif webshop not in found_shops:
            # Fallback: Tweakers had deze shop niet
            all_results.append((webshop, price, status, fc_url))
            if status == "found":
                log.info(f"  FireCrawl → {webshop}: €{price:.2f}")
            else:
                log.info(f"  FireCrawl → {webshop}: {status}")

    return all_results
