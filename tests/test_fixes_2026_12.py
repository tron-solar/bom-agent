"""Regression tests for the 2026-12 BOM error-sweep fixes (user error doc 'BOM Agent Errors — Fix Queue').

Each test encodes the governing rule for one reported error so the error class cannot silently recur.
Grouped by fix; the project record IDs are in the docstrings for traceability.
"""
from app import planset_confirm as pc
from engine import electrical_engine as ee


# ---- Fix: Special Order MSP leak — non-panel SKUs must never land on row 79 ----
# Dean Durbin #1150869, Dylan Green #1097031, Nathan Lotz #1146234 (RSD switch PE69-3020);
# Jennifer Reif #1003080, Megan Gibson #1035264, Patricia Stewart #988376 (module ELNSM54M-HC-N-450).

def test_msp_rejects_rsd_switch_pe69():
    rows, flags, so = ee.main_service_panel(True, "PE69-3020")
    assert 79 not in rows, "RSD switch must not populate Special Order MSP row 79"
    assert not so
    assert any(f.get("item") == "msp_pn_not_a_panel" for f in flags)


def test_msp_rejects_pv_module_sku():
    rows, flags, so = ee.main_service_panel(True, "ELNSM54M-HC-N-450")
    assert 79 not in rows, "PV module must not populate Special Order MSP row 79"
    assert not so
    assert any(f.get("item") == "msp_pn_not_a_panel" for f in flags)


def test_msp_unknown_panel_still_special_orders():
    """Guard is conservative: a genuinely unknown NEW panel SKU still routes to row 79."""
    rows, flags, so = ee.main_service_panel(True, "GE PowerMark Plus TLM1212RCUP")
    assert rows.get(79) == 1
    assert so.get(79)
    assert any(f.get("item") == "msp_pn_unmapped" for f in flags)


def test_msp_known_panel_unchanged():
    rows, flags, so = ee.main_service_panel(True, "HOM3060M200PC")
    assert rows == {76: 1}
    assert not so


# ---- Fix: planset name match — trailing project-number token in filename ----
# Byron Hodge #874723 ("Byron Hodge 2 REVC.pdf"), Jennifer Reif #2 #1003077.

def _pdf(name, size=100):
    return {"name": name, "url": f"https://x/{size}.pdf",
            "metaData": {"extention": ".pdf", "mimeType": "application/pdf", "size": size},
            "isArchived": False}


def test_second_project_filename_matches_byron_hodge():
    cp = pc.select_planset([_pdf("Byron Hodge 2 REVC.pdf")], "Byron Hodge #2")
    assert cp.revision == "C"
    assert cp.name == "Byron Hodge 2 REVC.pdf"


def test_second_project_filename_matches_reif():
    cp = pc.select_planset([_pdf("Jennifer Reif 2 REVB.pdf")], "Jennifer Reif #2")
    assert cp.revision == "B"


def test_plain_name_still_matches():
    cp = pc.select_planset([_pdf("Byron Hodge REVA.pdf")], "Byron Hodge")
    assert cp.revision == "A"


def test_wrong_surname_still_rejected():
    """The digit-strip must not loosen matching: a different surname still fails."""
    import pytest
    with pytest.raises(pc.PlansetNotConfirmed):
        pc.select_planset([_pdf("Joseph Dare 2 REVA.pdf")], "Byron Hodge")


# ---- Fix: B-hub formula 1x per disconnect (Q5) ----
def test_bhub_one_per_disconnect():
    rows, _ = ee.ac_disconnects([{"amp": 60, "fused": False}, {"amp": 60, "fused": False}])
    assert rows.get(13) == 2  # two 60A disconnects -> B075 qty 2 (was 4 at the old 2x)


def test_bhub_single_disconnect():
    rows, _ = ee.ac_disconnects([{"amp": 100, "fused": False}])
    assert rows.get(14) == 1  # one 100A -> B125 qty 1


# ---- Fix: Square D QO no longer mis-read as Homeline (Q2/Q3) ----
def test_square_d_qo_not_homeline():
    assert ee._mfr_in("NEW SQUARE D QO LOAD CENTER") is None
    assert ee.poi_panel_mfr(note_text="POI breaker lands in new Square D QO panel") is None


def test_explicit_homeline_still_detected():
    assert ee._mfr_in("NEW HOMELINE MSP") == "homeline"
    assert ee._mfr_in("HOM3060M200PC") == "homeline"


def test_unknown_panel_breaker_highlights():
    rows, flags, special = ee.poi_breaker(60, None, 1, "PW3 landing")
    assert ee.POI_UNKNOWN_ROW in rows      # highlighted row 115
    assert special                          # carries the FIND-SKU text for the reviewer
    assert any(f["item"] == "poi_breaker_mfr_unknown" for f in flags)


# ---- Fix: detectors + H-frame pad (Q1, refined 2026-12-03) ----
def test_heat_detector_interior_from_pv2():
    rows, _ = ee.detectors_and_pads(note_text="", pv2_text="(N) TESLA POWERWALL 3 (INTERIOR)",
                                    battery_count=2)
    assert rows.get(153) == 1


def test_heat_detector_interior_from_note_second_source():
    rows, _ = ee.detectors_and_pads(note_text="batteries internal per design notes", pv2_text="",
                                    battery_count=1)
    assert rows.get(153) == 1


def test_smoke_or_co_populate_155_never_154():
    rows, _ = ee.detectors_and_pads(note_text="AHJ requires smoke and CO detectors", pv2_text="",
                                    battery_count=2)
    assert rows.get(155) == 1
    assert 154 not in rows


def test_co_only_still_populates_155():
    rows, _ = ee.detectors_and_pads(note_text="CO detector required by AHJ", pv2_text="", battery_count=2)
    assert rows.get(155) == 1 and 154 not in rows


def test_hframe_pad_per_battery_from_pv2():
    rows, _ = ee.detectors_and_pads(note_text="", pv2_text="(N) TESLA POWERWALL 3 EXPANSION (H-FRAME)",
                                    battery_count=3)
    assert rows.get(156) == 3


def test_detectors_need_a_battery():
    rows, _ = ee.detectors_and_pads(note_text="", pv2_text="(INTERIOR) (H-FRAME)", battery_count=0)
    assert 153 not in rows and 156 not in rows


def test_no_detectors_when_silent():
    rows, _ = ee.detectors_and_pads(note_text="standard rooftop PV", pv2_text="exterior wall mount",
                                    battery_count=1)
    assert rows == {}


# ---- Fix: heat-detector false-fire scoping (Cherrel Beck, Lindsey Zike 2026-12-08) ----
# "interior/internal" must describe the battery, not conduit/label boilerplate in the master note.
def test_no_heat_detector_from_conduit_internal_note():
    # Cherrel Beck: "CONDUIT WILL BE MOUNTED INTERNALLY THROUGH ATTIC SPACE WHERE STRUCTURALLY FEASIBLE"
    note = "CONDUIT WILL BE MOUNTED INTERNALLY THROUGH ATTIC SPACE WHERE STRUCTURALLY FEASIBLE"
    rows, _ = ee.detectors_and_pads(note_text=note, pv2_text="(N) TESLA POWERWALL 3", battery_count=2)
    assert 153 not in rows


def test_no_heat_detector_from_label_location_note():
    # Cherrel Beck + Lindsey Zike: "LABEL LOCATION: INTERIOR AND EXTERIOR PV CONDUIT EVERY 10 FT..."
    note = ("POWER SOURCE LABEL LOCATION: INTERIOR AND EXTERIOR PV CONDUIT EVERY 10 FT, AT EACH TURN, "
            "ABOVE AND BELOW PENETRATIONS, ON EVERY JB/PULL BOX CONTAINING PV CIRCUITS.")
    rows, _ = ee.detectors_and_pads(note_text=note, pv2_text="(N) TESLA POWERWALL 3", battery_count=1)
    assert 153 not in rows


def test_heat_detector_still_fires_on_genuine_interior_battery():
    # Both boilerplate notes present, but a genuine interior battery leader on PV-2 must still fire.
    note = ("LABEL LOCATION: INTERIOR AND EXTERIOR PV CONDUIT. CONDUIT MOUNTED INTERNALLY THROUGH ATTIC. "
            "DESIGN NOTES: BATTERIES LOCATED INTERIOR IN GARAGE.")
    rows, _ = ee.detectors_and_pads(note_text=note,
                                    pv2_text="(N) TESLA POWERWALL 3 - INTERIOR GARAGE WALL MOUNT",
                                    battery_count=2)
    assert rows.get(153) == 1


def test_interior_access_panel_does_not_fire():
    # "ACCESS" must not trip the ESS token; an interior rapid-shutdown note isn't a battery mount.
    rows, _ = ee.detectors_and_pads(note_text="RAPID SHUTDOWN ACCESS PANEL LOCATED INTERIOR NEAR MSP",
                                    pv2_text="", battery_count=1)
    assert 153 not in rows
