"""Short AMPT runs (string melting, one event each) and what their files must satisfy.

Each run happens once per session, in a folder of its own (conftest.py). Systems:
p+p and O+O at 200 GeV (b = 2 fm), with the hadron cascade off (NTMAX 3) or on (150).
"""

import math
import re

import pytest

import ampt_tools as at

PP = dict(at.SYSTEMS["pp200"], NTMAX=3, ioscar=3)
OO = dict(at.SYSTEMS["oo200"], NTMAX=3, ioscar=3)
OO_CASCADE = dict(OO, NTMAX=150)
RUNS = {"pp": PP, "oo": OO, "oo_cascade": OO_CASCADE}


def finished(r):
    assert r.returncode == 0, r.log[-2000:]
    events = at.read_ampt_dat(r.ana / "ampt.dat")
    assert len(events) == 1, "expected one event in ampt.dat"
    return events[0]


def nucleons(changes):
    return changes["IAP"] + changes["IAT"], changes["IZP"] + changes["IZT"]


# ------------------------------------------------------------------ repeatability
def test_the_same_seed_gives_the_same_files(run):
    a, b = run("oo", OO), run("oo_again", OO)
    finished(a), finished(b)
    names = sorted(p.name for p in a.ana.iterdir())
    assert names == sorted(p.name for p in b.ana.iterdir())
    for name in names:
        assert a.read(name) == b.read(name), name


def test_another_seed_gives_another_event(run):
    a, b = run("oo", OO), run("oo_seed_1", OO, seed="1")
    finished(a), finished(b)
    assert a.read("ampt.dat") != b.read("ampt.dat")


def test_the_seed_on_standard_input_is_ignored_when_ihjsed_is_0(run):
    a = run("ihjsed0_a", dict(OO, ihjsed=0), seed="5")
    b = run("ihjsed0_b", dict(OO, ihjsed=0), seed="6")
    finished(a), finished(b)
    assert a.read("ampt.dat") == b.read("ampt.dat")


def test_a_seed_line_is_read_even_when_ihjsed_is_0(run):
    r = run("ihjsed0_no_stdin", dict(OO, ihjsed=0), seed=None)
    assert r.returncode != 0


# ------------------------------------------------------------------ conservation
@pytest.mark.parametrize("name", RUNS)
def test_final_baryon_number_is_that_of_the_nuclei(run, name):
    head, rows = finished(run(name, RUNS[name]))
    b3, _ = at.totals(r[0] for r in rows)
    assert b3 == 3 * nucleons(RUNS[name])[0]


@pytest.mark.parametrize("name", ["pp", "oo"])
def test_initial_partons_carry_the_baryon_number_of_the_participants(run, name):
    r = run(name, RUNS[name])
    h = at.header(finished(r)[0])
    _, partons = at.read_partons(r.ana / "parton-initial-afterPropagation.dat")
    b3, _ = at.totals(int(p[0]) for p in partons)
    assert b3 == 3 * (h["np"] + h["nt"])  # totals() counts in thirds


@pytest.mark.parametrize("name", ["pp", "oo"])
def test_coalescence_conserves_electric_charge(run, name):
    r = run(name, RUNS[name])
    finished(r)
    _, partons = at.read_partons(r.ana / "parton-initial-afterPropagation.dat")
    _, q_initial = at.totals(int(p[0]) for p in partons)
    quarks, hadrons = 0, {}
    for line in r.read("parton-after-coalescence.dat").split("\n")[1:]:
        f = line.split()
        if len(f) >= 7:
            quarks += at.quantum_numbers(int(f[0]))[1]
            hadrons[int(f[5])] = int(f[6])
    q_hadrons = sum(at.quantum_numbers(pid)[1] for pid in hadrons.values())
    assert quarks == q_initial
    assert q_hadrons == q_initial


# The hadronic stage after coalescence changes the net electric charge, even with the
# cascade nearly off (NTMAX 3): p+p goes from 2 to 5 in this event (coalescence itself
# conserves it, see above). Measured over more events in the physics checks.
@pytest.mark.known_issue
@pytest.mark.parametrize("name", ["pp", "oo_cascade"])
def test_final_electric_charge_is_that_of_the_nuclei(run, name):
    head, rows = finished(run(name, RUNS[name]))
    _, q3 = at.totals(r[0] for r in rows)
    assert q3 == 3 * nucleons(RUNS[name])[1]


# ------------------------------------------------------------------ files
def test_npart_of_the_header_counts_the_nucleons_that_interacted(run):
    r = run("oo", OO)
    h = at.header(finished(r)[0])
    _, rows = at.read_npart_xy(r.ana / "npart-xy.dat")
    projectile = [x for x in rows if int(x[2]) > 0]
    target = [x for x in rows if int(x[2]) < 0]
    assert len(projectile) == OO["IAP"] and len(target) == OO["IAT"]
    assert sum(int(x[3]) > 0 for x in projectile) == h["np"]
    assert sum(int(x[3]) > 0 for x in target) == h["nt"]


def test_ioscar_3_writes_the_files_amptgenesis_reads(run):
    r = run("oo", OO)
    finished(r)
    head, partons = at.read_partons(r.ana / "parton-initial-afterPropagation.dat")
    n = int(head[2])
    assert n == len(partons) > 0
    assert all(len(p) >= 9 for p in partons)
    [float(v) for p in partons for v in p[1:9]]
    lines = r.read("parton-collisionsHistory.dat").rstrip("\n").split("\n")
    assert int(lines[0].split()[1]) == n
    body = lines[1:]
    assert len(body) % 5 == 0 and body
    for i in range(0, len(body), 5):
        tag = body[i].split()
        assert tag[0] == "event,miss,iscat,jscat="
        assert 1 <= int(tag[3]) <= n and 1 <= int(tag[4]) <= n
        assert all(len(body[i + k].split()) >= 9 for k in range(1, 5))


def test_finite_nuclear_thickness_runs(run):
    r = run("oo_thick", dict(OO, ithick=1))
    head, rows = finished(r)
    assert at.totals(x[0] for x in rows)[0] == 3 * nucleons(OO)[0]


def test_the_ithick_line_may_be_left_out(run):
    a = run("oo", OO)
    b = run("oo_no_ithick_line", None, deck_text=at.deck(dict(OO, ithick=None)))
    finished(a), finished(b)
    assert a.read("ampt.dat") == b.read("ampt.dat")


# ------------------------------------------------------------------ external nuclei
def configurations(path, n_configs, a, radius):
    """n_configs configurations of `a` nucleons, all at distance `radius` from the centre."""
    lines = [f"{n_configs} {a}"]
    for c in range(n_configs):
        for i in range(a):
            # points spread over the sphere (a spiral), different for each configuration
            z = 1 - 2 * (i + 0.5) / a
            phi = 2.39996323 * i + c
            rho = (1 - z * z) ** 0.5
            x, y = radius * rho * math.cos(phi), radius * rho * math.sin(phi)
            lines.append(f"{x:.6f} {y:.6f} {radius * z:.6f}")
    path.write_text("\n".join(lines) + "\n")


def test_external_configurations_are_used(run, tmp_path_factory):
    cfg = tmp_path_factory.mktemp("nuclei") / "o16.dat"
    configurations(cfg, 2, 16, 2.0)
    r = run("oo_external", OO, env={"AMPT_NUCLEAR_CONFIG": str(cfg)})
    h = at.header(finished(r)[0])
    assert re.search(r"HICONF: loaded\s+2\s+configs, A=\s+16", r.log), r.log[-2000:]
    # every nucleon sits at 2 fm from the centre of its nucleus, so at most 2 fm
    # transversely from it (npart-xy.dat: projectile at +b/2, target at -b/2, 3 decimals)
    _, rows = at.read_npart_xy(r.ana / "npart-xy.dat")
    for x, y, index, *_ in rows:
        centre = h["b"] / 2 if int(index) > 0 else -h["b"] / 2
        assert ((float(x) - centre) ** 2 + float(y) ** 2) ** 0.5 <= 2.0 + 2e-3


def test_external_configurations_with_another_a_are_refused(run, tmp_path_factory):
    cfg = tmp_path_factory.mktemp("nuclei_a12") / "c12.dat"
    configurations(cfg, 2, 12, 2.0)
    r = run("oo_external_wrong_a", OO, env={"AMPT_NUCLEAR_CONFIG": str(cfg)})
    assert "HICONF: A mismatch" in r.log
    assert at.read_ampt_dat(r.ana / "ampt.dat") == []


def test_a_missing_configuration_file_is_reported(run, tmp_path_factory):
    missing = tmp_path_factory.mktemp("nuclei_none") / "none.dat"
    r = run("oo_external_missing", OO, env={"AMPT_NUCLEAR_CONFIG": str(missing)})
    assert "HICONF: cannot open AMPT_NUCLEAR_CONFIG" in r.log


# HICONF stops with STOP after its error messages, which exits with status 0: a script
# running AMPT cannot tell that no event was made.
@pytest.mark.known_issue
@pytest.mark.parametrize("case", ["oo_external_wrong_a", "oo_external_missing"])
def test_configuration_errors_exit_with_an_error_status(run, tmp_path_factory, case):
    if case == "oo_external_wrong_a":
        test_external_configurations_with_another_a_are_refused(run, tmp_path_factory)
    else:
        test_a_missing_configuration_file_is_reported(run, tmp_path_factory)
    assert run(case).returncode != 0
