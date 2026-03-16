#!/usr/bin/env python3
"""Voer de Supabase migratie uit via de REST API.

Gebruik: python setup_db.py

Leest supabase_migration.sql en voert elk statement uit via de
Supabase client. Seed de thresholds tabel automatisch.

NOOT: Voor de initiele tabelcreatie moet je de SQL uitvoeren via
de Supabase SQL Editor (dashboard.supabase.com → SQL Editor).
Dit script doet alleen de seed en verificatie.
"""

import sys
import db


def main():
    print("=== Supabase Setup & Verificatie ===\n")

    client = db.get_client()

    # Test connectie door thresholds te lezen
    try:
        thresholds = db.get_thresholds(client)
        print(f"Thresholds gevonden: {thresholds}")
    except Exception as e:
        print(f"Kan thresholds niet lezen: {e}")
        print("\nZorg dat je eerst de SQL uit supabase_migration.sql")
        print("uitvoert in de Supabase SQL Editor.")
        sys.exit(1)

    # Controleer of seed data aanwezig is
    if "marge_alert_pct" not in thresholds:
        print("Seeding thresholds...")
        client.table("thresholds").upsert([
            {"parameter": "marge_alert_pct", "value": 25},
            {"parameter": "min_verschil_eur", "value": 5},
        ]).execute()
        print("Thresholds geseeded: marge_alert_pct=25, min_verschil_eur=5")
    else:
        print("Thresholds al aanwezig — geen seed nodig")

    # Controleer tabellen
    tables = ["products", "scrape_runs", "price_snapshots", "price_alerts", "thresholds"]
    print("\nTabel verificatie:")
    for table in tables:
        try:
            result = client.table(table).select("*", count="exact").limit(0).execute()
            count = result.count if hasattr(result, 'count') else '?'
            print(f"  {table}: OK ({count} rijen)")
        except Exception as e:
            print(f"  {table}: FOUT — {e}")

    print("\n=== Setup voltooid ===")


if __name__ == "__main__":
    main()
