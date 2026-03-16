# Deployment — Prijs Monitor Agent — ikWillem.nu

## 1. Vereisten

- Python 3.9+
- Mac mini (lokaal)
- Supabase project (EU Frankfurt)
- FireCrawl API key (fallback scraping)
- Cloudflare account (gratis) + domein

## 2. Architectuur

```
Tweakers Pricewatch (primair, gratis)
    ↓ zoek op modelnummer → prijzen van meerdere winkels
    ↓
FireCrawl (fallback, betaald)
    ↓ alleen voor bol.com + mediamarkt.nl als Tweakers die mist
    ↓
Supabase PostgreSQL ← nachtrun.py (cron 02:00 CET)
    ↓
Flask Dashboard (poort 5001) ← Cloudflare Tunnel → monitor.ikwillem.nu
```

### Scrape strategie

1. **Tweakers Pricewatch** (primair): zoekt op modelnummer, retourneert prijzen van bol.com, coolblue, mediamarkt, bemmelenkroon, amazon, etc. Gratis, geen API key nodig.
2. **FireCrawl** (fallback): alleen voor bol.com en mediamarkt.nl als Tweakers die niet vindt. Betaald per scrape.

### Bestanden

| Bestand | Functie |
|---|---|
| `nachtrun.py` | Nachtelijke scrape run (cron) |
| `scraper.py` | Gecombineerde Tweakers + FireCrawl scraper |
| `tweakers.py` | Tweakers.net Pricewatch client library |
| `config.py` | Configuratie en shop mappings |
| `db.py` | Supabase database helpers |
| `app.py` | Flask dashboard + upload UI |
| `excel_parser.py` | Excel import parser |
| `product_models.json` | SKU → modelnummer mapping voor Tweakers |
| `categories.json` | Tweakers productcategorieën |

## 3. Installatie

```bash
cd /Users/bartstevens/Desktop/Claude\ Code/Willem
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 4. Environment variabelen

Maak een `.env` bestand (NOOIT committen):

```bash
cp .env.example .env
nano .env
```

Benodigde variabelen:

```bash
SUPABASE_URL="https://jouw-project.supabase.co"
SUPABASE_KEY="jouw-service-role-key"
FIRECRAWL_API_KEY="jouw-firecrawl-key"
UPLOAD_USER="michael"
UPLOAD_PASSWORD="een-sterk-wachtwoord"
```

## 5. Database setup

1. Ga naar [dashboard.supabase.com](https://dashboard.supabase.com)
2. Open je project → **SQL Editor**
3. Plak de inhoud van `supabase_migration.sql` en klik **Run**
4. Verifieer lokaal:

```bash
source venv/bin/activate
python setup_db.py
```

## 6. Flask starten

```bash
source venv/bin/activate
python app.py
```

Open: http://localhost:5001

## 7. Crontab instellen (nachtrun 02:00 CET)

```bash
crontab -e
```

Voeg toe:

```
SUPABASE_URL=https://jouw-project.supabase.co
SUPABASE_KEY=jouw-service-role-key
FIRECRAWL_API_KEY=jouw-firecrawl-key
0 2 * * * cd /Users/bartstevens/Desktop/Claude\ Code/Willem && /Users/bartstevens/Desktop/Claude\ Code/Willem/venv/bin/python nachtrun.py >> /tmp/ikwillem-nachtrun.log 2>&1
```

Controleer: `crontab -l`

## 8. Cloudflare Tunnel

### Installatie

```bash
brew install cloudflare/cloudflare/cloudflared
```

### Tunnel aanmaken

```bash
cloudflared tunnel login
cloudflared tunnel create ikwillem-monitor
```

### Configuratie

Maak `~/.cloudflared/config.yml`:

```yaml
tunnel: ikwillem-monitor
credentials-file: /Users/bartstevens/.cloudflared/<tunnel-id>.json

ingress:
  - hostname: monitor.ikwillem.nu
    service: http://localhost:5001
  - service: http_status:404
```

### DNS instellen

```bash
cloudflared tunnel route dns ikwillem-monitor monitor.ikwillem.nu
```

### Tunnel draaien

```bash
cloudflared tunnel run ikwillem-monitor
```

### Als launchd service (automatisch starten bij boot):

```bash
sudo cloudflared service install
```

## 9. Flask als achtergrondproces (productie)

```bash
nohup /Users/bartstevens/Desktop/Claude\ Code/Willem/venv/bin/gunicorn -w 2 -b 0.0.0.0:5001 app:app >> /tmp/ikwillem-flask.log 2>&1 &
```

Of via launchd (aanbevolen):

Maak `/Library/LaunchDaemons/nu.ikwillem.monitor.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>nu.ikwillem.monitor</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/bartstevens/Desktop/Claude Code/Willem/venv/bin/gunicorn</string>
        <string>-w</string>
        <string>2</string>
        <string>-b</string>
        <string>0.0.0.0:5001</string>
        <string>app:app</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/Users/bartstevens/Desktop/Claude Code/Willem</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>SUPABASE_URL</key>
        <string>https://jouw-project.supabase.co</string>
        <key>SUPABASE_KEY</key>
        <string>jouw-service-role-key</string>
        <key>FIRECRAWL_API_KEY</key>
        <string>jouw-firecrawl-key</string>
        <key>UPLOAD_USER</key>
        <string>michael</string>
        <key>UPLOAD_PASSWORD</key>
        <string>jouw-wachtwoord</string>
    </dict>
    <key>KeepAlive</key>
    <true/>
    <key>RunAtLoad</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/ikwillem-flask.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/ikwillem-flask-error.log</string>
</dict>
</plist>
```

Laden:

```bash
sudo launchctl load /Library/LaunchDaemons/nu.ikwillem.monitor.plist
```

## 10. Nieuw product toevoegen

1. Voeg product toe via Excel upload of direct in Supabase
2. Voeg modelnummer toe in `product_models.json`:
   ```json
   "SKU": {
     "ean": "EAN_NUMMER",
     "model": "MODELNUMMER",
     "name": "Productnaam"
   }
   ```
3. Het modelnummer is wat Tweakers gebruikt om het product te zoeken

## 11. Checklist voor go-live

- [ ] `.env` gevuld met echte credentials
- [ ] SQL migratie uitgevoerd in Supabase
- [ ] `python setup_db.py` geeft OK voor alle tabellen
- [ ] `python app.py` start zonder fouten op poort 5001
- [ ] Upload werkt met test Excel
- [ ] Nachtrun test: `python nachtrun.py`
- [ ] Crontab ingesteld
- [ ] Cloudflare Tunnel draait
- [ ] `monitor.ikwillem.nu` bereikbaar

## 12. Bekende beperkingen (demo)

- robots.txt/ToS: scraping risico gedocumenteerd (PRD §10 S5)
- Max 50 SKUs
- Geen push-notificaties
- Historische prijstrend alleen in DB, niet in UI
- Tweakers vindt niet alle producten (afhankelijk van autocomplete matching)
- MediaMarkt.nl parse_failed bij veel producten (JavaScript-rendering)
