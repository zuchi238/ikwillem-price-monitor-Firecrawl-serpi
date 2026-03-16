"""Tests voor alert logica — verschil_pct berekening en alert types."""

from __future__ import annotations

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def bereken_verschil_pct(prijs_ikwillem: float, concurrent_prijs: float) -> float:
    """Kopie van de alert-berekening uit nachtrun.py."""
    verschil = prijs_ikwillem - concurrent_prijs
    return (verschil / prijs_ikwillem) * 100 if prijs_ikwillem > 0 else 0


def bepaal_alert_type(
    prijs_ikwillem: float,
    concurrent_prijs: float,
    oude_prijs: float | None,
    min_verschil: float = 5.0,
    marge_pct: float = 25.0,
) -> str | None:
    """Kopie van de alert-logica uit nachtrun.py generate_alerts()."""
    verschil = prijs_ikwillem - concurrent_prijs
    verschil_pct = bereken_verschil_pct(prijs_ikwillem, concurrent_prijs)

    if concurrent_prijs < prijs_ikwillem and abs(verschil) >= min_verschil:
        return "actie_vereist"
    elif verschil_pct > marge_pct:
        return "marge_check"
    elif oude_prijs is not None and abs(concurrent_prijs - oude_prijs) >= 0.01:
        if concurrent_prijs >= prijs_ikwillem:
            return "info"
    return None


# ---------------------------------------------------------------------------
# Verschil percentage berekening
# ---------------------------------------------------------------------------

class TestVerschilPct:
    """Test de verschil_pct berekening."""

    def test_concurrent_goedkoper(self):
        """Concurrent €500, ikWillem €600 → verschil = 16.67%."""
        pct = bereken_verschil_pct(600.0, 500.0)
        assert round(pct, 2) == 16.67

    def test_concurrent_duurder(self):
        """Concurrent €700, ikWillem €600 → verschil = -16.67%."""
        pct = bereken_verschil_pct(600.0, 700.0)
        assert round(pct, 2) == -16.67

    def test_gelijke_prijs(self):
        """Zelfde prijs → verschil = 0%."""
        pct = bereken_verschil_pct(500.0, 500.0)
        assert pct == 0.0

    def test_ikwillem_nul(self):
        """ikWillem prijs = 0 → geen deling door nul."""
        pct = bereken_verschil_pct(0.0, 500.0)
        assert pct == 0


# ---------------------------------------------------------------------------
# Alert type bepaling
# ---------------------------------------------------------------------------

class TestAlertTypes:
    """Test welk alert type wordt gegenereerd."""

    def test_actie_vereist_concurrent_goedkoper(self):
        """Concurrent €500, ikWillem €600, verschil €100 ≥ €5 → actie_vereist."""
        result = bepaal_alert_type(600.0, 500.0, None)
        assert result == "actie_vereist"

    def test_geen_alert_klein_verschil(self):
        """Concurrent €597, ikWillem €600, verschil €3 < €5 → geen alert."""
        result = bepaal_alert_type(600.0, 597.0, None)
        assert result is None

    def test_marge_check_ikwillem_veel_duurder_klein_bedrag(self):
        """Marge_check: ikWillem duurder (pct > 25%) maar verschil < €5.
        ikWillem €10, concurrent €7 → verschil €3 < €5, pct = 30% > 25% → marge_check.
        """
        result = bepaal_alert_type(10.0, 7.0, None)
        assert result == "marge_check"

    def test_geen_marge_check_onder_drempel(self):
        """ikWillem €1000, concurrent €800, verschil 20% < 25% → geen marge_check.
        Maar concurrent is goedkoper dus actie_vereist. Test met concurrent duurder.
        """
        # ikWillem €500, concurrent €600 → verschil_pct = (500-600)/500 = -20%
        # Negatief, concurrent is duurder, geen marge_check
        result = bepaal_alert_type(500.0, 600.0, None)
        assert result is None

    def test_info_prijswijziging_concurrent_duurder(self):
        """Concurrent was €650, nu €700, ikWillem €600, concurrent nog steeds duurder → info."""
        result = bepaal_alert_type(600.0, 700.0, 650.0)
        # verschil_pct = -16.67%, geen marge_check (< 25%)
        # concurrent >= ikwillem en prijs gewijzigd → info
        assert result == "info"

    def test_geen_info_zonder_prijswijziging(self):
        """Prijs niet gewijzigd → geen info alert."""
        result = bepaal_alert_type(600.0, 700.0, 700.0)
        assert result is None

    def test_actie_vereist_heeft_voorrang_op_info(self):
        """Concurrent goedkoper (actie_vereist) heeft voorrang, ook als prijs gewijzigd."""
        result = bepaal_alert_type(600.0, 500.0, 550.0)
        assert result == "actie_vereist"

    def test_grenswaarde_min_verschil(self):
        """Verschil exact €5 → actie_vereist (>= 5)."""
        result = bepaal_alert_type(600.0, 595.0, None)
        assert result == "actie_vereist"

    def test_grenswaarde_marge_pct_exact_25(self):
        """Verschil exact 25% → geen marge_check (> 25, niet >=).
        verschil_pct = (ikwillem - concurrent) / ikwillem * 100
        ikWillem €600, concurrent €800 → (600-800)/600 = -33% (negatief, geen marge)
        ikWillem €800, concurrent €600 → (800-600)/800 = 25% (exact 25, niet >25)
        """
        result = bepaal_alert_type(800.0, 600.0, None)
        # verschil_pct = 25.0, check is > 25, dus GEEN marge_check
        # maar concurrent is goedkoper → actie_vereist (verschil €200 >= €5)
        assert result == "actie_vereist"

    def test_grenswaarde_marge_pct_net_boven_25(self):
        """Marge_check treedt op als pct > 25 maar verschil < min_verschil (€5).
        ikWillem €10, concurrent €6 → verschil €4 < €5 (geen actie_vereist)
        pct = (10-6)/10 = 40% > 25 → marge_check.
        """
        result = bepaal_alert_type(10.0, 6.0, None)
        assert result == "marge_check"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestAlertEdgeCases:
    """Edge cases voor alert logica."""

    def test_concurrent_prijs_gelijk_aan_ikwillem(self):
        """Exact gelijke prijs → geen alert."""
        result = bepaal_alert_type(599.00, 599.00, None)
        assert result is None

    def test_concurrent_1_cent_goedkoper(self):
        """€0.01 verschil < €5 min_verschil → geen alert."""
        result = bepaal_alert_type(599.00, 598.99, None)
        assert result is None

    def test_heel_hoog_verschil(self):
        """Concurrent veel goedkoper → actie_vereist."""
        result = bepaal_alert_type(1000.0, 200.0, None)
        assert result == "actie_vereist"
