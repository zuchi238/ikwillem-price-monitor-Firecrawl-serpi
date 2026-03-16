#!/usr/bin/env python3
"""Nachtelijke scrape run — PRD §11 Run Management.

Draait om 02:00 CET via cron. Bevat:
- Dubbele cron guard (in_progress check)
- Baseline detectie (eerste run → geen alerts)
- Coverage tracking
- Run timeout (4 uur)
- Alert generatie op basis van thresholds

Scrape strategie:
1. Tweakers Pricewatch (gratis, meerdere winkels per product)
2. FireCrawl fallback (bol.com, mediamarkt.nl)
"""

import sys
import logging
import signal

import db
import config
from scraper import scrape_product

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

# Run timeout: 4 uur (PRD §9)
TIMEOUT_SECONDS = config.RUN_TIMEOUT_HOURS * 3600


def _timeout_handler(signum, frame):
    raise TimeoutError("Run timeout bereikt (4 uur)")


def generate_alerts(client, run_id: str, products: list):
    """Genereer alerts op basis van huidige vs vorige snapshots + ikWillem prijs."""
    thresholds = db.get_thresholds(client)
    marge_pct = thresholds.get("marge_alert_pct", 25)
    min_verschil = thresholds.get("min_verschil_eur", 5)

    snapshots = (
        client.table("price_snapshots")
        .select("*")
        .eq("run_id", run_id)
        .eq("scrape_status", "found")
        .execute()
        .data
    )

    product_map = {p["sku"]: p for p in products}

    for snap in snapshots:
        sku = snap["sku"]
        product = product_map.get(sku)
        if not product:
            continue

        prijs_ikwillem = float(product["prijs_ikwillem"])
        concurrent_prijs = float(snap["prijs"])
        webshop = snap["webshop"]
        snap_url = snap.get("url", "") or ""

        oude_prijs = db.get_previous_price(client, sku, webshop, run_id)

        verschil = prijs_ikwillem - concurrent_prijs
        verschil_pct = (verschil / prijs_ikwillem) * 100 if prijs_ikwillem > 0 else 0

        # Alert logica (PRD §5)
        if concurrent_prijs < prijs_ikwillem and abs(verschil) >= min_verschil:
            # Concurrent goedkoper → ACTIE VEREIST
            db.insert_alert(
                client, sku, "actie_vereist", webshop,
                oude_prijs, concurrent_prijs, prijs_ikwillem,
                verschil_pct, run_id, snap_url,
            )
        elif verschil_pct > marge_pct:
            # ikWillem >25% goedkoper → MARGE CHECK
            db.insert_alert(
                client, sku, "marge_check", webshop,
                oude_prijs, concurrent_prijs, prijs_ikwillem,
                verschil_pct, run_id, snap_url,
            )
        elif oude_prijs is not None and abs(concurrent_prijs - oude_prijs) >= 0.01:
            # Prijswijziging bij concurrent, Willem nog goedkoopst → INFO
            if concurrent_prijs >= prijs_ikwillem:
                db.insert_alert(
                    client, sku, "info", webshop,
                    oude_prijs, concurrent_prijs, prijs_ikwillem,
                    verschil_pct, run_id, snap_url,
                )


def main():
    log.info("=== Nachtrun gestart ===")
    client = db.get_client()

    # §11: Dubbele cron guard
    if db.has_in_progress_run(client):
        log.warning("Er draait al een run (in_progress). Overslaan.")
        sys.exit(0)

    # §11: Baseline detectie
    is_baseline = not db.has_previous_runs(client)
    run_type = "baseline" if is_baseline else "normal"
    if is_baseline:
        log.info("Eerste run gedetecteerd → baseline run (geen alerts)")

    # Run aanmaken
    run_id = db.create_run(client, run_type)
    log.info(f"Run {run_id} aangemaakt (type={run_type})")

    # Timeout instellen
    signal.signal(signal.SIGALRM, _timeout_handler)
    signal.alarm(TIMEOUT_SECONDS)

    try:
        products = db.get_active_products(client)
        if not products:
            log.warning("Geen actieve producten gevonden")
            db.complete_run(client, run_id, "completed", 0.0)
            return

        total_snapshots = 0
        found_snapshots = 0

        for product in products:
            sku = product["sku"]
            ean = product["ean"]
            log.info(f"Scraping SKU={sku} EAN={ean}")

            # Combined scraper: Tweakers + FireCrawl fallback
            results = scrape_product(sku, ean)

            for webshop, price, status, url in results:
                total_snapshots += 1
                if status == "found":
                    found_snapshots += 1

                db.insert_snapshot(client, sku, webshop, price, status, run_id, url)

        # Coverage berekenen
        coverage = (found_snapshots / total_snapshots * 100) if total_snapshots > 0 else 0
        log.info(f"Coverage: {coverage:.1f}% ({found_snapshots}/{total_snapshots})")

        # Alerts genereren (niet bij baseline)
        if not is_baseline:
            generate_alerts(client, run_id, products)
            log.info("Alerts gegenereerd")
        else:
            log.info("Baseline run — geen alerts gegenereerd")

        db.complete_run(client, run_id, "completed", coverage)
        log.info(f"=== Run {run_id} voltooid ===")

    except TimeoutError:
        log.error("Run timeout na 4 uur")
        db.complete_run(client, run_id, "timeout", 0.0)
        sys.exit(1)

    except Exception as e:
        log.error(f"Run gefaald: {e}")
        db.complete_run(client, run_id, "failed", 0.0)
        sys.exit(1)

    finally:
        signal.alarm(0)  # Timer resetten


if __name__ == "__main__":
    main()
