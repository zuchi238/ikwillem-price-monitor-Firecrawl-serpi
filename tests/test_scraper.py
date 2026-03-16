"""Tests voor scraper.py — prijsextractie, EAN-verificatie, return formats."""

from __future__ import annotations

import pytest
import sys
from pathlib import Path

# Voeg project root toe aan sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper import (
    _extract_price_bolcom,
    _extract_price_mediamarkt,
    _parse_euro_comma,
    _parse_euro_dash,
    _should_skip_line,
)


# ---------------------------------------------------------------------------
# Prijsextractie bol.com
# ---------------------------------------------------------------------------

class TestBolcomPriceExtraction:
    """Test _extract_price_bolcom met echte voorbeelddata."""

    def test_prijs_euro_en_cent_format(self):
        """Bol.com accessibility format: prijs 'X' euro en 'Y' cent."""
        text = "De prijs van dit artikel is '599' euro en '00' cent"
        assert _extract_price_bolcom(text) == 599.00

    def test_prijs_met_centen(self):
        text = "prijs '764' euro en '99' cent"
        assert _extract_price_bolcom(text) == 764.99

    def test_euro_komma_formaat(self):
        text = "Nu voor €1.199,00 bij bol.com"
        assert _extract_price_bolcom(text) == 1199.00

    def test_meerdere_prijzen_pakt_laagste(self):
        text = """prijs '899' euro en '00' cent
        Adviesprijs: prijs '999' euro en '00' cent"""
        assert _extract_price_bolcom(text) == 899.00

    def test_geen_prijs_gevonden(self):
        text = "Dit product is helaas niet beschikbaar"
        assert _extract_price_bolcom(text) is None

    def test_verzendkosten_worden_geskipt(self):
        text = """€599,00
        Gratis verzending boven de €20,00"""
        assert _extract_price_bolcom(text) == 599.00

    def test_lege_input(self):
        assert _extract_price_bolcom("") is None


# ---------------------------------------------------------------------------
# Prijsextractie mediamarkt.nl
# ---------------------------------------------------------------------------

class TestMediamarktPriceExtraction:
    """Test _extract_price_mediamarkt."""

    def test_euro_komma(self):
        text = "Samsung Galaxy €699,00 in winkelwagen"
        assert _extract_price_mediamarkt(text) == 699.00

    def test_euro_dash(self):
        text = "Bosch vaatwasser €659,-"
        assert _extract_price_mediamarkt(text) == 659.00

    def test_euro_duizendtal(self):
        text = "OLED TV €1.299,00"
        assert _extract_price_mediamarkt(text) == 1299.00

    def test_meerdere_prijzen_laagste(self):
        text = """Normaal €999,00
        Nu slechts €849,00"""
        assert _extract_price_mediamarkt(text) == 849.00

    def test_geen_prijs(self):
        assert _extract_price_mediamarkt("Niet op voorraad") is None

    def test_skip_verzending(self):
        text = """€735,00
        Gratis verzending"""
        assert _extract_price_mediamarkt(text) == 735.00


# ---------------------------------------------------------------------------
# Skip-regels
# ---------------------------------------------------------------------------

class TestSkipLines:
    """Test dat verzend/korting regels worden overgeslagen."""

    def test_verzending(self):
        assert _should_skip_line("Gratis verzending boven €20") is True

    def test_cashback(self):
        assert _should_skip_line("€50 cashback actie") is True

    def test_retour(self):
        assert _should_skip_line("30 dagen retour") is True

    def test_normale_prijs(self):
        assert _should_skip_line("€599,00") is False

    def test_product_naam(self):
        assert _should_skip_line("Bosch SMV6ZCX49E vaatwasser") is False


# ---------------------------------------------------------------------------
# Euro parse helpers
# ---------------------------------------------------------------------------

class TestEuroParsing:
    """Test low-level euro parsing functies."""

    def test_euro_comma_enkel(self):
        assert _parse_euro_comma("€599,00") == [599.00]

    def test_euro_comma_duizendtal(self):
        assert _parse_euro_comma("€1.299,00") == [1299.00]

    def test_euro_comma_spatie(self):
        assert _parse_euro_comma("€ 599,00") == [599.00]

    def test_euro_comma_meerdere(self):
        result = _parse_euro_comma("van €999,00 voor €799,00")
        assert result == [999.00, 799.00]

    def test_euro_dash(self):
        assert _parse_euro_dash("€659,-") == [659.00]

    def test_euro_dash_lang_streepje(self):
        assert _parse_euro_dash("€659,–") == [659.00]

    def test_prijs_onder_minimum(self):
        """Prijzen onder €10 worden niet meegenomen."""
        assert _parse_euro_comma("€5,00") == []

    def test_prijs_boven_maximum(self):
        """Prijzen boven €50.000 worden niet meegenomen."""
        assert _parse_euro_comma("€55.000,00") == []
