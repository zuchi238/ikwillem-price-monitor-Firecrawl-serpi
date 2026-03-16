"""Supabase database helper — thin wrapper around the Supabase client."""

from supabase import create_client, Client
import config


def get_client() -> Client:
    if not config.SUPABASE_URL or not config.SUPABASE_KEY:
        raise RuntimeError("SUPABASE_URL en SUPABASE_KEY moeten gezet zijn in environment")
    return create_client(config.SUPABASE_URL, config.SUPABASE_KEY)


# --------------- products ---------------

def upsert_product(client: Client, sku: str, ean: str, prijs: float):
    """Insert or update a product. Returns the upserted row."""
    return (
        client.table("products")
        .upsert(
            {"sku": sku, "ean": ean, "prijs_ikwillem": prijs, "bijgewerkt_op": "now()"},
            on_conflict="sku",
        )
        .execute()
    )


def get_active_products(client: Client):
    return (
        client.table("products")
        .select("*")
        .eq("actief", True)
        .execute()
        .data
    )


# --------------- scrape_runs ---------------

def has_in_progress_run(client: Client) -> bool:
    rows = (
        client.table("scrape_runs")
        .select("id")
        .eq("status", "in_progress")
        .execute()
        .data
    )
    return len(rows) > 0


def is_run_locked(client: Client) -> bool:
    rows = (
        client.table("scrape_runs")
        .select("id")
        .eq("run_lock", True)
        .execute()
        .data
    )
    return len(rows) > 0


def create_run(client: Client, run_type: str = "normal") -> str:
    row = (
        client.table("scrape_runs")
        .insert({"status": "in_progress", "run_type": run_type, "run_lock": True})
        .execute()
        .data[0]
    )
    return row["id"]


def complete_run(client: Client, run_id: str, status: str, coverage_pct: float):
    client.table("scrape_runs").update({
        "status": status,
        "completed_at": "now()",
        "coverage_pct": coverage_pct,
        "run_lock": False,
    }).eq("id", run_id).execute()


def get_latest_run(client: Client):
    rows = (
        client.table("scrape_runs")
        .select("*")
        .order("started_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def has_previous_runs(client: Client) -> bool:
    """Check if any completed runs exist (for baseline detection)."""
    rows = (
        client.table("scrape_runs")
        .select("id")
        .eq("status", "completed")
        .limit(1)
        .execute()
        .data
    )
    return len(rows) > 0


# --------------- price_snapshots ---------------

def insert_snapshot(client: Client, sku: str, webshop: str, prijs, scrape_status: str, run_id: str, url: str = ""):
    data = {
        "sku": sku,
        "webshop": webshop,
        "scrape_status": scrape_status,
        "run_id": run_id,
    }
    if prijs is not None:
        data["prijs"] = float(prijs)
    if url:
        data["url"] = url
    client.table("price_snapshots").insert(data).execute()


def get_previous_price(client: Client, sku: str, webshop: str, exclude_run_id: str):
    """Get the most recent found price for sku+webshop before current run."""
    rows = (
        client.table("price_snapshots")
        .select("prijs")
        .eq("sku", sku)
        .eq("webshop", webshop)
        .eq("scrape_status", "found")
        .neq("run_id", exclude_run_id)
        .order("gemeten_op", desc=True)
        .limit(1)
        .execute()
        .data
    )
    return float(rows[0]["prijs"]) if rows else None


# --------------- price_alerts ---------------

def insert_alert(client: Client, sku: str, alert_type: str, webshop: str,
                 oude_prijs, nieuwe_prijs, prijs_ikwillem: float,
                 verschil_pct: float, run_id: str, url: str = ""):
    data = {
        "sku": sku,
        "alert_type": alert_type,
        "webshop": webshop,
        "oude_prijs": float(oude_prijs) if oude_prijs is not None else None,
        "nieuwe_prijs": float(nieuwe_prijs) if nieuwe_prijs is not None else None,
        "prijs_ikwillem": float(prijs_ikwillem),
        "verschil_pct": round(verschil_pct, 2),
        "run_id": run_id,
    }
    if url:
        data["url"] = url
    client.table("price_alerts").insert(data).execute()


def get_alerts_for_run(client: Client, run_id: str):
    return (
        client.table("price_alerts")
        .select("*, products(ean)")
        .eq("run_id", run_id)
        .order("alert_type")
        .execute()
        .data
    )


def get_latest_alerts(client: Client):
    """Get alerts for the most recent completed run."""
    run = get_latest_run(client)
    if not run:
        return [], None
    return get_alerts_for_run(client, run["id"]), run


# --------------- thresholds ---------------

def get_thresholds(client: Client) -> dict:
    rows = client.table("thresholds").select("*").execute().data
    return {r["parameter"]: float(r["value"]) for r in rows}
