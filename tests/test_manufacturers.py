"""`app.manufacturers.normalize` and the names it lets resolve.

Measured on production 2026-12-10: "Guilin Woodpecker Medical Instrument Co.,
Ltd." (doc 385) and "Ultradent Products, Inc" resolved to nothing because of a
final period alone. Ignoring every period would instead merge two different
BC suppliers, SAN.KO.M (310) and SANKOM (10164), so only a trailing period is
dropped.
"""
import pathlib

import pytest

from app import manufacturers, playbooks

PLAYBOOKS = pathlib.Path(__file__).resolve().parents[1] / "playbooks"


@pytest.mark.parametrize("printed, stored", [
    ("Guilin Woodpecker Medical Instrument Co., Ltd.", "Guilin Woodpecker Medical Instrument Co.,Ltd"),
    ("Ultradent Products, Inc", "Ultradent Products, Inc."),
    ("GC Europe N.V", "GC EUROPE N.V."),
    ("Wipak Oy.", "Wipak Oy"),
    ("Wipak Oy . ", "Wipak Oy"),
])
def test_a_trailing_period_does_not_change_the_name(printed, stored):
    assert manufacturers.normalize(printed) == manufacturers.normalize(stored)


@pytest.mark.parametrize("a, b", [
    ("SAN.KO.M", "SANKOM"),
    ("DENTSPLY Implants N.V.", "DENTSPLY Implants Manufacturing GmbH"),
    ("Co.,Ltd", "Co Ltd"),
])
def test_a_period_inside_the_name_still_counts(a, b):
    assert manufacturers.normalize(a) != manufacturers.normalize(b)


def test_a_name_of_only_periods_folds_to_nothing():
    assert manufacturers.normalize(" . . ") == ""


def test_the_woodpecker_certificate_resolves_through_its_alias(conn):
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES ('Guilin Woodpecker Medical Instrument Co.,Ltd', 'WOODPECKER', 'playbook')")
    assert manufacturers.resolve_canonicals(
        conn, "Guilin Woodpecker Medical Instrument Co., Ltd.") == ["WOODPECKER"]


def _playbook(manufacturer):
    found = [pb for pb in playbooks.load_playbooks(PLAYBOOKS) if pb.manufacturer == manufacturer]
    assert len(found) == 1, manufacturer
    return found[0]


def test_sopro_is_an_acteon_name():
    """SOPRO S.A. (La Ciotat, siren 310558770) is the ACTEON group's imaging
    company. Documents print the bare brand "SOPRO" (5 on Review, 2026-12-10)."""
    assert "SOPRO" in _playbook("SASU ACTEON DISTRIBUTION").aliases


def test_ormco_corporation_is_ormco_under_bc_code_299():
    pb = _playbook("ORMCO")
    assert "Ormco Corporation" in pb.aliases
    assert [c.code for c in pb.bc_codes] == ["299"]
