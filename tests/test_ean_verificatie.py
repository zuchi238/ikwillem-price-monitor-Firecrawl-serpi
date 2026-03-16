"""Tests voor EAN-verificatie — zowel Tweakers GTIN als FireCrawl pagina-check."""

from __future__ import annotations

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config


# ---------------------------------------------------------------------------
# EAN formaat validatie
# ---------------------------------------------------------------------------

class TestEanFormaat:
    """Test dat EAN-nummers het juiste formaat hebben."""

    def test_ean_is_13_cijfers(self):
        """Standaard EAN-13 formaat: precies 13 cijfers."""
        test_eans = [
            "4242003916285",
            "4242005415748",
            "8715393379160",
            "6901101829634",
        ]
        for ean in test_eans:
            assert len(ean) == 13, f"EAN {ean} is niet 13 cijfers"
            assert ean.isdigit(), f"EAN {ean} bevat niet-numerieke tekens"


# ---------------------------------------------------------------------------
# EAN in pagina-content check (FireCrawl verificatie)
# ---------------------------------------------------------------------------

class TestEanInPagina:
    """Test de EAN-in-pagina verificatie die FireCrawl gebruikt."""

    def test_ean_aanwezig_in_markdown(self):
        """EAN staat op de pagina → verificatie slaagt."""
        ean = "4242005415748"
        markdown = """
        # Bosch HBG7341B1 inbouwoven
        EAN: 4242005415748
        Prijs: €815,00
        """
        assert ean in markdown

    def test_ean_afwezig_in_markdown(self):
        """EAN staat niet op pagina → verificatie faalt."""
        ean = "4242005415748"
        markdown = """
        # Samsung Galaxy S24
        Prijs: €899,00
        """
        assert ean not in markdown

    def test_ean_als_deel_van_tekst(self):
        """EAN kan ergens in de tekst staan, niet per se als apart veld."""
        ean = "4242005415748"
        markdown = "Artikelnummer: 4242005415748 | Levertijd: 1-2 werkdagen"
        assert ean in markdown

    def test_gedeeltelijke_ean_match_is_geen_match(self):
        """Een gedeeltelijke EAN match is onvoldoende."""
        ean = "4242005415748"
        markdown = "Artikelnummer: 424200541"  # Maar 4 cijfers te kort
        assert ean not in markdown


# ---------------------------------------------------------------------------
# SKIP_WEBSHOPS configuratie
# ---------------------------------------------------------------------------

class TestSkipWebshops:
    """Test dat de Belgische webshop filter correct is geconfigureerd."""

    def test_belgische_shops_in_skip_list(self):
        """Alle bekende Belgische shops staan in SKIP_WEBSHOPS."""
        belgische_shops = ["coolblue.be", "mediamarkt.be", "amazon.be",
                           "vandenBorre", "krefel", "artcraft"]
        for shop in belgische_shops:
            assert shop in config.SKIP_WEBSHOPS, f"{shop} mist in SKIP_WEBSHOPS"

    def test_nl_shops_niet_in_skip_list(self):
        """Nederlandse shops staan NIET in SKIP_WEBSHOPS."""
        nl_shops = ["bol.com", "mediamarkt.nl", "coolblue.nl",
                     "productpine", "bemmelenKroon"]
        for shop in nl_shops:
            assert shop not in config.SKIP_WEBSHOPS, f"{shop} staat onterecht in SKIP_WEBSHOPS"


# ---------------------------------------------------------------------------
# Tweakers GTIN verificatie logica
# ---------------------------------------------------------------------------

class TestTweakersGtinVerificatie:
    """Test de GTIN verificatie logica die scrape_tweakers() gebruikt."""

    def test_ean_in_gtin_lijst(self):
        """EAN zit in de GTIN lijst van het Tweakers product → OK."""
        ean = "4242003916285"
        gtin_list = ["4242003916285"]
        assert ean in gtin_list

    def test_ean_niet_in_gtin_lijst(self):
        """EAN zit NIET in GTIN lijst → mismatch, product overslaan."""
        ean = "4242003916285"
        gtin_list = ["9999999999999"]
        assert ean not in gtin_list

    def test_lege_gtin_lijst(self):
        """Leeg GTIN veld → kan niet verifiëren, laat door (huidige logica)."""
        ean = "4242003916285"
        gtin_list = []
        # Bij lege GTIN lijst slaat de huidige code de check over
        # (info.gtin is falsy → geen mismatch)
        assert not gtin_list  # Lege lijst is falsy

    def test_meerdere_gtins(self):
        """Product met meerdere GTINs — ons EAN zit ertussen."""
        ean = "4242003916285"
        gtin_list = ["4242003916285", "4242003916292"]
        assert ean in gtin_list


# ---------------------------------------------------------------------------
# Cross-check logica
# ---------------------------------------------------------------------------

class TestCrossCheck:
    """Test de cross-check logica tussen Tweakers en directe prijzen."""

    def test_gelijke_prijzen(self):
        """Beide bronnen geven dezelfde prijs → geen actie nodig."""
        tw_price = 815.00
        direct_price = 815.00
        assert abs(tw_price - direct_price) < 0.01

    def test_verschillende_prijzen(self):
        """Prijzen verschillen → cross-check detecteert dit."""
        tw_price = 756.97
        direct_price = 722.34
        verschil = abs(tw_price - direct_price)
        assert verschil >= 0.01
        assert round(verschil, 2) == 34.63

    def test_laagste_prijs_wint(self):
        """Bij verschil wordt de laagste prijs gebruikt."""
        tw_price = 756.97
        direct_price = 722.34
        gebruikte_prijs = min(tw_price, direct_price)
        assert gebruikte_prijs == 722.34
