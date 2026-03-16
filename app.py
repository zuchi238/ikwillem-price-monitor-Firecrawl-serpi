#!/usr/bin/env python3
"""Flask applicatie — Dashboard + Upload UI.

PRD §10 S1: Upload achter Basic Auth.
PRD §6: Flask op poort 5001 (macOS AirPlay blokkeert 5000).
"""

import os
import tempfile
import logging
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, Response, jsonify,
)

import db
from excel_parser import parse_file
from scraper import scrape_serper_all
import config

app = Flask(__name__)
app.secret_key = os.urandom(32)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


# ── Basic Auth (PRD §10 S1) ──

def check_auth(username, password):
    return (
        username == config.UPLOAD_USER
        and password == config.UPLOAD_PASSWORD
    )


def auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return Response(
                "Toegang geweigerd. Log in om te uploaden.",
                401,
                {"WWW-Authenticate": 'Basic realm="ikWillem Upload"'},
            )
        return f(*args, **kwargs)
    return decorated


# ── Dashboard (publiek) ──

@app.route("/")
def dashboard():
    client = db.get_client()
    alerts, run = db.get_latest_alerts(client)

    # Coverage en status
    coverage = float(run["coverage_pct"]) if run and run.get("coverage_pct") else None
    run_status = run["status"] if run else None
    last_run_at = run["started_at"] if run else None
    run_type = run.get("run_type") if run else None

    # Rode banner triggers
    show_error_banner = False
    error_message = ""
    if run_status == "failed":
        show_error_banner = True
        error_message = "Laatste run is GEFAALD. Controleer de logs."
    elif run_status == "timeout":
        show_error_banner = True
        error_message = "Laatste run heeft TIMEOUT bereikt (4 uur)."
    elif coverage is not None and coverage < 80:
        show_error_banner = True
        error_message = f"Coverage is {coverage:.0f}% — onder de 80% drempel."

    # Alert statistieken
    alert_counts = {"actie_vereist": 0, "marge_check": 0, "info": 0}
    for a in alerts:
        t = a.get("alert_type", "")
        if t in alert_counts:
            alert_counts[t] += 1

    return render_template(
        "dashboard.html",
        alerts=alerts,
        run=run,
        coverage=coverage,
        run_status=run_status,
        last_run_at=last_run_at,
        run_type=run_type,
        show_error_banner=show_error_banner,
        error_message=error_message,
        alert_counts=alert_counts,
    )


# ── Upload (achter Basic Auth) ──

@app.route("/upload", methods=["GET"])
@auth_required
def upload_page():
    client = db.get_client()
    locked = db.is_run_locked(client)
    return render_template("upload.html", locked=locked, results=None)


@app.route("/upload", methods=["POST"])
@auth_required
def upload_file():
    client = db.get_client()

    # §11: run_lock check
    if db.is_run_locked(client):
        flash("Upload geblokkeerd: nachtrun is bezig. Probeer later opnieuw.", "error")
        return render_template("upload.html", locked=True, results=None)

    file = request.files.get("excel_file")
    if not file or not file.filename:
        flash("Geen bestand geselecteerd.", "error")
        return render_template("upload.html", locked=False, results=None)

    allowed = (".xlsx", ".xls", ".csv")
    if not file.filename.lower().endswith(allowed):
        flash("Alleen .xlsx, .xls of .csv bestanden zijn toegestaan.", "error")
        return render_template("upload.html", locked=False, results=None)

    # Opslaan in temp directory met juiste extensie
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower()
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name

    try:
        results = parse_file(tmp_path)
    finally:
        os.unlink(tmp_path)

    if not results:
        flash("Geen data gevonden in het bestand.", "error")
        return render_template("upload.html", locked=False, results=None)

    # Geldige rijen importeren
    ok_count = 0
    fail_count = 0
    for r in results:
        if r.ok:
            try:
                db.upsert_product(client, r.sku, r.ean, r.prijs)
                ok_count += 1
            except Exception as e:
                r.ok = False
                r.errors.append(f"Database fout: {e}")
                fail_count += 1
        else:
            fail_count += 1

    flash(
        f"Import klaar: {ok_count} succesvol, {fail_count} fouten.",
        "success" if fail_count == 0 else "warning",
    )

    return render_template("upload.html", locked=False, results=results)


# ── Serper tab ──

@app.route("/serper")
def serper_page():
    client = db.get_client()
    products = db.get_active_products(client)

    # Get latest serper run results if available
    serper_run = (
        client.table("scrape_runs")
        .select("*")
        .eq("run_type", "serper")
        .eq("status", "completed")
        .order("started_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    serper_run = serper_run[0] if serper_run else None

    serper_results = []
    if serper_run:
        snaps = (
            client.table("price_snapshots")
            .select("*")
            .eq("run_id", serper_run["id"])
            .execute()
            .data
        )
        # Group by SKU
        snap_map = {}
        for s in snaps:
            if s["sku"] not in snap_map:
                snap_map[s["sku"]] = {}
            snap_map[s["sku"]][s["webshop"]] = s

        for p in products:
            row = {
                "sku": p["sku"],
                "ean": p["ean"],
                "prijs_ikwillem": float(p["prijs_ikwillem"]),
                "shops": {},
            }
            for ws in config.SERPER_WEBSHOPS:
                snap = snap_map.get(p["sku"], {}).get(ws)
                if snap and snap["scrape_status"] == "found":
                    row["shops"][ws] = {
                        "prijs": float(snap["prijs"]),
                        "url": snap.get("url", ""),
                        "status": "found",
                    }
                elif snap:
                    row["shops"][ws] = {
                        "prijs": None,
                        "url": snap.get("url", ""),
                        "status": snap["scrape_status"],
                    }
                else:
                    row["shops"][ws] = {"prijs": None, "url": "", "status": "pending"}
            serper_results.append(row)

    return render_template(
        "serper.html",
        products=serper_results,
        serper_run=serper_run,
        webshops=config.SERPER_WEBSHOPS,
        has_key=bool(config.SERPER_API_KEY),
    )


@app.route("/serper/run", methods=["POST"])
@auth_required
def serper_run():
    if not config.SERPER_API_KEY:
        flash("SERPER_API_KEY is niet ingesteld. Voeg deze toe aan je .env bestand.", "error")
        return redirect(url_for("serper_page"))

    client = db.get_client()
    products = db.get_active_products(client)

    if not products:
        flash("Geen actieve producten gevonden.", "error")
        return redirect(url_for("serper_page"))

    # Create a serper-type run
    run_id = db.create_run(client, "serper")

    total = 0
    found = 0
    try:
        for product in products:
            sku = product["sku"]
            ean = product["ean"]
            results = scrape_serper_all(ean)

            for webshop, price, status, url in results:
                total += 1
                if status == "found":
                    found += 1
                db.insert_snapshot(client, sku, webshop, price, status, run_id, url)

        coverage = (found / total * 100) if total > 0 else 0
        db.complete_run(client, run_id, "completed", coverage)
        flash(
            f"Serper scan voltooid: {found}/{total} prijzen gevonden ({coverage:.0f}% coverage).",
            "success",
        )
    except Exception as e:
        log.error(f"Serper run error: {e}")
        db.complete_run(client, run_id, "failed", 0.0)
        flash(f"Serper scan gefaald: {e}", "error")

    return redirect(url_for("serper_page"))


# ── Health check ──

@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
