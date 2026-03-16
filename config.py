import os
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY")
UPLOAD_USER = os.environ.get("UPLOAD_USER")
UPLOAD_PASSWORD = os.environ.get("UPLOAD_PASSWORD")
SERPER_API_KEY = os.environ.get("SERPER_API_KEY")

# --- Tweakers (primary source, free, no API key needed) ---
# Maps Tweakers shop names → our internal webshop names
TWEAKERS_SHOP_MAP = {
    "bol.com": "bol.com",
    "bol plaza": "bol.com",
    "bol belgië": "bol.com",
    "bol plaza belgië": "bol.com",
    "coolblue": "coolblue.nl",
    "coolblue.nl": "coolblue.nl",
    "coolblue.be": "coolblue.be",
    "mediamarkt": "mediamarkt.nl",
    "mediamarkt.nl": "mediamarkt.nl",
    "mediamarkt.be": "mediamarkt.be",
    "bemmelenkroon": "bemmelenKroon",
    "bemmelenkroon.nl": "bemmelenKroon",
    "amazon.nl": "amazon.nl",
    "amazon.com.be": "amazon.be",
    "expert.nl": "expert.nl",
    "vanden borre": "vandenBorre",
    "krëfel": "krefel",
    "productpine": "productpine",
    "art & craft": "artcraft",
    "art & craft belgië": "artcraft",
}

# --- FireCrawl (fallback for shops not on Tweakers) ---
FIRECRAWL_WEBSHOPS = ["bol.com", "mediamarkt.nl"]

FIRECRAWL_URLS = {
    "bol.com": "https://www.bol.com/nl/nl/s/?searchtext={ean}",
    "mediamarkt.nl": "https://www.mediamarkt.nl/nl/search.html?query={ean}",
}

FIRECRAWL_MAX_RETRIES = 3
FIRECRAWL_BACKOFF_SECONDS = [5, 15, 45]

# --- General ---
RUN_TIMEOUT_HOURS = 4
TWEAKERS_DELAY_SECONDS = 2  # Rate limiting between Tweakers requests

# Webshops die we NIET willen monitoren (Belgische shops)
SKIP_WEBSHOPS = {"coolblue.be", "mediamarkt.be", "amazon.be", "vandenBorre", "krefel", "artcraft"}

# --- Serper (Google search API for EAN-based price lookup) ---
SERPER_WEBSHOPS = ["bol.com", "mediamarkt.nl", "coolblue.nl", "amazon.nl"]

SERPER_DOMAINS = {
    "bol.com": "bol.com",
    "mediamarkt.nl": "mediamarkt.nl",
    "coolblue.nl": "coolblue.nl",
    "amazon.nl": "amazon.nl",
}
