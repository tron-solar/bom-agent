"""Enphase IQ8 micro + IQ-10C battery BOM block rules (user Q1-Q5, 2026-12-08). Engine logic only;
extraction of micro/combiner/battery SKUs + branch count is wired separately."""
from engine import racking_engine as rk


def test_micro_row_mapping():
    assert rk.enphase_micro_row("IQ8HC-72-M-DOM-US") == 11
    assert rk.enphase_micro_row("IQ8PLUS-72-M-US") == 12
    assert rk.enphase_micro_row("IQ8HC-72-M-US") == 13
    assert rk.enphase_micro_row("SOMETHING-ELSE") is None


def test_combiner_row_mapping():
    assert rk.enphase_combiner_row("X-IQ-AM1-240-6C") == 44
    assert rk.enphase_combiner_row("X-IQ-AM1-240-5C-HDK") == 35
    assert rk.enphase_combiner_row("X-IQ-AM1-240-5-HDK") == 33


def test_beltran_shape():
    solar, elec, flags = rk.enphase_block(
        micro_sku="IQ8HC-72-M-DOM-US", micro_qty=42, num_modules=42, num_arrays=2, num_branches=3,
        combiner_sku="X-IQ-AM1-240-6C", battery_sku="IQBATTERY-10C-1P-NA-DOM", battery_qty=2)
    assert solar[11] == 42                 # IQ8HC-DOM micro
    assert solar[14] == 42 + 3 + 2         # trunk = modules + strings + arrays
    assert solar[15] == 7 and solar[16] == 7   # terminators = seals = 3*2+1
    assert solar[17] == 3                  # female connectors = branches
    assert 18 not in solar                 # male connector skipped
    assert elec[44] == 1                   # IQ Combiner 6C
    assert elec[43] == 2                   # 10C batteries
    assert elec[45] == 1 and elec[47] == 1 # meter collar + control cable
    assert 41 not in elec and 48 not in elec and 49 not in elec   # no controller/holddown/CT
    assert elec[102] == 3                  # 3 branches -> BR220 x3
    assert not flags


def test_five_branches_use_quad_breaker():
    _, elec, _ = rk.enphase_block(micro_sku="IQ8HC-DOM", micro_qty=40, num_modules=40,
                                  num_arrays=1, num_branches=5)
    assert elec[102] == 3 and elec[111] == 1


def test_pva_rsd_60_is_factory_skipped():
    _, elec, _ = rk.enphase_block(micro_sku="IQ8HC-DOM", micro_qty=10, num_branches=2, pva_rsd_amps=60)
    assert 106 not in elec                 # 60A/2P would be row 106 if wrongly added


def test_pva_rsd_nonfactory_maps_to_br():
    _, elec, _ = rk.enphase_block(micro_sku="IQ8HC-DOM", micro_qty=10, num_branches=2, pva_rsd_amps=40)
    assert elec[104] == 1                   # 40A/2P -> BR row 104


def test_extra_combiner_breakers_map_to_br():
    _, elec, _ = rk.enphase_block(micro_sku="IQ8HC-DOM", micro_qty=10, num_branches=2,
                                  combiner_breakers=[(40, 2), (100, 2)])
    assert elec[104] == 1 and elec[109] == 1


def test_non_10c_battery_flags():
    _, _, flags = rk.enphase_block(micro_sku="IQ8HC-DOM", micro_qty=10, num_branches=1,
                                   battery_sku="IQBATTERY-5P-1P-NA-DOM", battery_qty=3)
    assert any(f["item"] == "enphase_battery_unmapped" for f in flags)
