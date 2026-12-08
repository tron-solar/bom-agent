"""Enphase PV-5 text-layer extraction + end-to-end block wiring (user, Christian Beltran 2026-12-08).

Builds a synthetic PV-5 page that reproduces the Beltran one-line geometry (no 20 MB planset committed)
and drives it through extractor._extract_enphase -> racking_engine.enphase_block, locking:
  - micro / combiner / battery / branch-count text reads
  - breaker classification by adjacent label (PVA/RSD, BATT, PCS INTERCONNECTION) via coordinates
  - 'BATT CT' current-transformer labels are NOT read as battery breakers
  - the (E) service main (200A) is excluded from the PCS-interconnection breaker read
  - the full Solar 11-18 / Electrical 33-49 row set for a 42-micro, 5-branch, 2x 10C battery job
"""
import fitz
import pytest

from engine.extractor import PlansetExtractor
from engine import racking_engine as rk


def _build_pv5(path):
    """Synthetic PV-5 reproducing Beltran: 42 IQ8HC-DOM micros, 5 branches, 2x IQBATTERY-10C, 6C
    combiner, PVA/RSD 100A/2P, 2x BATT 40A/2P, PCS-interconnection 125A/2P, (E) 200A service main."""
    doc = fitz.open()
    pg = doc.new_page(width=850, height=1100)

    def t(x, y, s, sz=4):
        pg.insert_text((x, y), s, fontsize=sz)

    # equipment text lines (reading-order regex targets)
    t(60, 60, "WITH (42) ENPHASE IQ8HC-72-M-DOM-US (240V) MICROINVERTERS", 6)
    t(60, 75, "(02) ENPHASE: IQBATTERY-10C-1P-NA-DOM", 6)
    t(60, 90, "ENPHASE IQ COMBINER 6C", 6)
    t(60, 105, "(E) MAIN SERVICE PANEL, 200A RATED, 240V", 6)
    for i, x in enumerate([369, 396, 420, 441, 462]):
        t(x - 12, 505, "BRANCH #%d" % (i + 1))
    # branch breakers: 20A/2P over PV  (x5)
    for x in [369, 396, 420, 441, 462]:
        t(x - 10, 520, "20A/2P")
        t(x - 4, 531, "PV")
    # battery breakers: 40A/2P over BATT  (x2)
    for x in [441, 462]:
        t(x - 10, 559, "40A/2P")
        t(x - 6, 569, "BATT")
    # PVA/RSD breaker: 100A/2P
    t(386, 559, "100A/2P")
    t(380, 569, "PVA/RSD")
    # 'BATT CT' current-transformer labels — must be IGNORED (no breaker rating beside them)
    t(295, 502, "BATT"); t(315, 502, "CT1")
    t(295, 514, "BATT"); t(315, 514, "CT2")
    # PCS-interconnection breaker 125A/2P, with the (E) 200A existing main nearby
    t(235, 832, "125A/2P")
    t(238, 877, "PCS"); t(230, 889, "INTERCONNECTION"); t(238, 901, "AT MAIN PANEL")
    t(258, 875, "(E)")
    t(265, 893, "200A"); t(265, 910, "200A/2P"); t(258, 900, "(E)")
    doc.save(str(path))
    doc.close()


@pytest.fixture
def enph(tmp_path):
    p = tmp_path / "pv5.pdf"
    _build_pv5(p)
    ex = PlansetExtractor.__new__(PlansetExtractor)   # no Vision/network needed for this read
    return ex._extract_enphase(str(p), 0)


def test_equipment_text_reads(enph):
    assert enph["micro_sku"] == "IQ8HC-72-M-DOM-US"
    assert enph["micro_qty"] == 42
    assert enph["battery_sku"] == "IQBATTERY-10C-1P-NA-DOM"
    assert enph["battery_qty"] == 2
    assert enph["combiner"] == "6C"
    assert enph["num_branches"] == 5


def test_breaker_classification(enph):
    assert enph["pva_rsd"] == (100, 2)
    assert sorted(enph["batt_breakers"]) == [(40, 2), (40, 2)]   # 2 batteries, NOT the CT labels
    assert enph["poi"] == (125, 2)                                # not the (E) 200A main
    assert enph["service_main_amps"] == 200


def test_end_to_end_rows(enph):
    solar, elec, _ = rk.enphase_block(
        micro_sku=enph["micro_sku"], micro_qty=enph["micro_qty"],
        num_modules=42, num_arrays=2, num_branches=enph["num_branches"],
        combiner_sku=enph["combiner"], battery_sku=enph["battery_sku"],
        battery_qty=enph["battery_qty"],
        pva_rsd_amps=(enph["pva_rsd"][0] if enph["pva_rsd"] else 60),
        combiner_breakers=enph["batt_breakers"], poi_breaker=enph["poi"])
    assert solar == {11: 42, 14: 49, 15: 11, 16: 11, 17: 5}
    assert elec == {43: 2, 44: 1, 45: 1, 47: 1, 102: 3, 104: 2, 109: 1, 110: 1, 111: 1}
