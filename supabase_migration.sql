-- ============================================================
-- Prijs Monitor Agent — ikWillem.nu — Supabase Migration
-- PRD v0.4 §7 Database Schema
-- ============================================================

-- 7.1 products
CREATE TABLE IF NOT EXISTS products (
    sku              VARCHAR PRIMARY KEY,
    ean              VARCHAR(13) NOT NULL CHECK (length(ean) = 13),
    prijs_ikwillem   DECIMAL(10,2) NOT NULL CHECK (prijs_ikwillem > 0),
    actief           BOOLEAN DEFAULT TRUE,
    aangemaakt_op    TIMESTAMPTZ DEFAULT NOW(),
    bijgewerkt_op    TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_products_ean ON products(ean);
CREATE INDEX IF NOT EXISTS idx_products_actief ON products(actief);

-- 7.2 scrape_runs
CREATE TABLE IF NOT EXISTS scrape_runs (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    started_at       TIMESTAMPTZ DEFAULT NOW(),
    completed_at     TIMESTAMPTZ,
    status           VARCHAR NOT NULL CHECK (status IN
                     ('in_progress','completed','failed','skipped','timeout')),
    run_type         VARCHAR CHECK (run_type IN ('normal','baseline')),
    coverage_pct     DECIMAL(5,2),
    run_lock         BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_scrape_runs_status ON scrape_runs(status);
CREATE INDEX IF NOT EXISTS idx_scrape_runs_started ON scrape_runs(started_at DESC);

-- 7.3 price_snapshots
CREATE TABLE IF NOT EXISTS price_snapshots (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku              VARCHAR NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    webshop          VARCHAR NOT NULL,
    prijs            DECIMAL(10,2),
    scrape_status    VARCHAR NOT NULL CHECK (scrape_status IN
                     ('found','not_found','parse_failed','error',
                      'blocked','timeout')),
    gemeten_op       TIMESTAMPTZ DEFAULT NOW(),
    run_id           UUID NOT NULL REFERENCES scrape_runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_snapshots_sku ON price_snapshots(sku);
CREATE INDEX IF NOT EXISTS idx_snapshots_run ON price_snapshots(run_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_webshop ON price_snapshots(webshop);

-- 7.4 price_alerts
CREATE TABLE IF NOT EXISTS price_alerts (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku              VARCHAR NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    alert_type       VARCHAR NOT NULL CHECK (alert_type IN
                     ('actie_vereist','info','marge_check')),
    webshop          VARCHAR NOT NULL,
    oude_prijs       DECIMAL(10,2),
    nieuwe_prijs     DECIMAL(10,2),
    prijs_ikwillem   DECIMAL(10,2),
    verschil_pct     DECIMAL(5,2),
    run_id           UUID NOT NULL REFERENCES scrape_runs(id) ON DELETE CASCADE,
    aangemaakt_op    TIMESTAMPTZ DEFAULT NOW(),
    gezien           BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_alerts_run ON price_alerts(run_id);
CREATE INDEX IF NOT EXISTS idx_alerts_type ON price_alerts(alert_type);
CREATE INDEX IF NOT EXISTS idx_alerts_sku ON price_alerts(sku);

-- 7.5 thresholds
CREATE TABLE IF NOT EXISTS thresholds (
    parameter        VARCHAR PRIMARY KEY,
    value            DECIMAL(10,2) NOT NULL
);

-- Seed thresholds
INSERT INTO thresholds (parameter, value) VALUES
    ('marge_alert_pct', 25),
    ('min_verschil_eur', 5)
ON CONFLICT (parameter) DO NOTHING;

-- ============================================================
-- Row Level Security (PRD §10 S2)
-- ============================================================

ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE price_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE price_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE thresholds ENABLE ROW LEVEL SECURITY;

-- Service role kan alles (onze backend)
CREATE POLICY "service_all_products" ON products
    FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "service_all_scrape_runs" ON scrape_runs
    FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "service_all_price_snapshots" ON price_snapshots
    FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "service_all_price_alerts" ON price_alerts
    FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "service_all_thresholds" ON thresholds
    FOR ALL USING (auth.role() = 'service_role');

-- Anon kan lezen (voor dashboard)
CREATE POLICY "anon_read_products" ON products
    FOR SELECT USING (auth.role() = 'anon');
CREATE POLICY "anon_read_scrape_runs" ON scrape_runs
    FOR SELECT USING (auth.role() = 'anon');
CREATE POLICY "anon_read_price_snapshots" ON price_snapshots
    FOR SELECT USING (auth.role() = 'anon');
CREATE POLICY "anon_read_price_alerts" ON price_alerts
    FOR SELECT USING (auth.role() = 'anon');
CREATE POLICY "anon_read_thresholds" ON thresholds
    FOR SELECT USING (auth.role() = 'anon');
