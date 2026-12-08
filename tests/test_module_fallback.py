"""Regression: module model recovered from PV-3/PV-9 text when the cover read is empty.
User case: Lee Byerly 2026-12-07 — plans show HANWHA Q-CELLS Q.TRON BLK M-G2.C+ 435W (Solar row 10),
but the cover sheet didn't carry the module, so the module line was dropped."""
from engine import extractor as ex
from engine import electrical_engine as ee

PV3 = "MODULE TYPE = HANWHA Q-CELLS Q.TRON BLK M-G2.C+ 435W MONO MODULES  MODULE WEIGHT = 46.7 LBS"
PV9 = "MANUFACTURER / MODEL # HANWHA Q-CELLS Q.TRON BLK M-G2.C+ 435W MODULE VMP"


def test_model_from_pv3_module_type():
    assert ex._module_model_from_text(PV3) == "HANWHA Q-CELLS Q.TRON BLK M-G2.C+ 435W"


def test_model_from_pv9_skips_powerwall_line():
    txt = "MANUFACTURER / MODEL # TESLA: POWERWALL 3 NOMINAL AC POWER\n" + PV9
    got = ex._module_model_from_text(txt)
    assert "POWERWALL" not in got.upper() and "Q.TRON" in got.upper()


def test_recovered_model_routes_to_row_10():
    got = ex._module_model_from_text(PV3)
    rows, _flags, special = ee.solar_module(got, 33)
    assert rows == {10: 33}
    assert special.get(10) == ("Q.TRON BLK M-G2.C+ 435W", "QCELLS 435W MODULES")


def test_blank_when_no_module_text():
    assert ex._module_model_from_text("roof plan, no module callout here") == ""


# ---- Cover page detection (user, Lee Byerly 2026-12-07): page 0 may be a revision letter ----
import os, tempfile
import pymupdf
from engine.extractor import PlansetExtractor


def _make_pdf(pages):
    doc = pymupdf.open()
    for words in pages:
        pg = doc.new_page(width=1224, height=792)
        for xf, yf, txt in words:
            pg.insert_text((xf * 1224, yf * 792), txt, fontsize=8)
    fd, path = tempfile.mkstemp(suffix=".pdf"); os.close(fd)
    doc.save(path); doc.close()
    return path


def test_cover_finder_skips_revision_letter():
    ex = PlansetExtractor.__new__(PlansetExtractor)
    p = _make_pdf([
        [(0.1, 0.1, "RE:"), (0.2, 0.1, "REVISION"), (0.3, 0.1, "LETTER")],
        [(0.1, 0.1, "PROJECT"), (0.85, 0.95, "PV-1")],
    ])
    assert ex._find_cover_page(p) == 1


def test_cover_finder_page_zero_when_normal():
    ex = PlansetExtractor.__new__(PlansetExtractor)
    p = _make_pdf([[(0.1, 0.1, "COVER"), (0.85, 0.95, "PV-1")]])
    assert ex._find_cover_page(p) == 0


def test_cover_finder_none_when_no_pv1():
    ex = PlansetExtractor.__new__(PlansetExtractor)
    p = _make_pdf([[(0.1, 0.1, "NO"), (0.2, 0.1, "SHEET")]])
    assert ex._find_cover_page(p) is None
