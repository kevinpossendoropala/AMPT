"""Running AMPT in a scratch folder and reading what it writes.

Shared by the pytest tests (tests/python) and the physics checks (tests/physics).

AMPT reads input.ampt from its working directory and writes into ./ana/. A run here
happens in a folder of its own with a copy of the repository's input.ampt in which some
values are changed, so that nothing in the repository is touched (a run in the repository
rewrites the tracked ana/version).
"""

import math
import os
import pathlib
import shutil
import subprocess
from dataclasses import dataclass, field

REPO = pathlib.Path(__file__).resolve().parent.parent

# Line of each value in input.ampt (0-based), in the order AMPT reads them.
DECK = {
    "EFRM": 0, "FRAME": 1, "PROJ": 2, "TARG": 3, "IAP": 4, "IZP": 5, "IAT": 6, "IZT": 7,
    "NEVNT": 8, "BMIN": 9, "BMAX": 10, "ISOFT": 11, "NTMAX": 12, "DT": 13,
    "PARJ41": 14, "PARJ42": 15, "popcorn": 16, "PARJ5": 17, "shadowing": 18,
    "quenching": 19, "dEdx": 20, "p0": 21, "mu": 22, "IZPC": 23, "alpha": 24,
    "dpcoal": 25, "drcoal": 26, "ihjsed": 27, "hijing_seed": 28, "zpc_seed": 29,
    "K0s_decays": 30, "phi_decays": 31, "pi0_decays": 32, "ioscar": 33,
    "deuteron": 34, "deuteron_factor": 35, "deuteron_xsec": 36, "minijet_pt": 37,
    "maxmiss": 38, "radiation": 39, "kt_kick": 40, "embedding": 41,
    "embed_p": 42, "embed_x": 43, "embed_s": 44, "shadow_modify": 45,
    "shadow_factor": 46, "iphirp": 47, "ithick": 48,
}  # fmt: skip

# Systems used by the tests: projectile and target (name, A, Z), energy, impact parameter.
SYSTEMS = {
    "pp200": dict(PROJ="P", TARG="P", IAP=1, IZP=1, IAT=1, IZT=1, EFRM=200, BMIN=0.0, BMAX=0.0),
    "oo200": dict(PROJ="A", TARG="A", IAP=16, IZP=8, IAT=16, IZT=8, EFRM=200, BMIN=2.0, BMAX=2.0),
    "auau19.6": dict(
        PROJ="A", TARG="A", IAP=197, IZP=79, IAT=197, IZT=79, EFRM=19.6, BMIN=0.0, BMAX=2.0
    ),
}


def deck(changes, base=None):
    """The text of input.ampt (the repository's, or `base`) with `changes` {name: value} applied."""
    lines = (base or (REPO / "input.ampt").read_text()).split("\n")
    for name, value in changes.items():
        i = DECK[name]
        if value is None:  # drop the line (only ithick may be left out)
            lines[i] = None
            continue
        _, bang, comment = lines[i].partition("!")
        lines[i] = f"{value!s:<16}{bang}{comment}"
    return "\n".join(line for line in lines if line is not None)


@dataclass
class Run:
    folder: pathlib.Path
    returncode: int
    log: str
    files: dict = field(default_factory=dict)

    @property
    def ana(self):
        return self.folder / "ana"

    def read(self, name):
        return (self.ana / name).read_text()


def run_ampt(exe, folder, changes=None, seed="20261211", env=None, deck_text=None, timeout=1800):
    """Run AMPT in `folder` (emptied first) with input.ampt + changes and `seed` on stdin."""
    folder = pathlib.Path(folder).resolve()
    if folder.exists():
        shutil.rmtree(folder)
    (folder / "ana").mkdir(parents=True)
    text = deck_text if deck_text is not None else deck(changes or {})
    (folder / "input.ampt").write_text(text)
    shutil.copy(folder / "input.ampt", folder / "ana" / "input.ampt")
    stdin = "" if seed is None else f"{seed}\n"
    proc = subprocess.run(
        [str(pathlib.Path(exe).resolve())],
        cwd=folder,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=dict(os.environ, **(env or {})),
    )
    (folder / "nohup.out").write_text(proc.stdout + proc.stderr)
    return Run(folder, proc.returncode, proc.stdout + proc.stderr)


# ------------------------------------------------------------------ outputs
def read_ampt_dat(path):
    """Events of ampt.dat: list of (header tokens, rows [pid, px, py, pz, m, x, y, z, t])."""
    events, lines = [], pathlib.Path(path).read_text().split("\n")
    i = 0
    while i < len(lines) and lines[i].strip():
        head = lines[i].split()
        n = int(head[2])
        rows = [lines[i + 1 + k].split() for k in range(n)]
        events.append((head, [[int(r[0])] + [float(v) for v in r[1:9]] for r in rows]))
        i += n + 1
    return events


def header(head):
    """The named values of an ampt.dat event header (AMPT's readme)."""
    names = ["event", "test", "n", "b", "np", "nt", "npe", "npi", "nte", "nti", "phi"]
    conv = [int, int, int, float, int, int, int, int, int, int, float]
    return {k: f(v) for k, f, v in zip(names, conv, head)}


def read_partons(path):
    """parton-initial-afterPropagation.dat: header tokens and rows [pid, px..t, ...]."""
    lines = pathlib.Path(path).read_text().split("\n")
    head = lines[0].split()
    rows = [line.split() for line in lines[1:] if line.strip()]
    return head, rows


def read_npart_xy(path):
    """npart-xy.dat: header tokens and rows (x, y, nucleon index, status, ...)."""
    lines = pathlib.Path(path).read_text().split("\n")
    return lines[0].split(), [line.split() for line in lines[1:] if line.strip()]


# ------------------------------------------------------------------ quantum numbers
QUARK_CHARGE3 = {1: -1, 2: 2, 3: -1, 4: 2, 5: -1, 6: 2}  # three times the charge
# In thirds: photon, K0L, K0S, charged leptons, and AMPT's code 42 for the deuteron.
SPECIAL = {22: (0, 0), 130: (0, 0), 310: (0, 0), 11: (0, -3), 13: (0, -3), 15: (0, -3), 42: (6, 3)}
NEUTRINOS = {12, 14, 16}


def quantum_numbers(pid):
    """(baryon number, 3 x electric charge) of a PDG code: quarks, hadrons, leptons, photon."""
    a, sign = abs(pid), (1 if pid > 0 else -1)
    if a in QUARK_CHARGE3:  # a quark: baryon number 1/3 is returned as 1 (in thirds)
        return sign * 1, sign * QUARK_CHARGE3[a]
    if a == 21 or a in NEUTRINOS:
        return 0, 0
    if a in SPECIAL:
        b, q = SPECIAL[a]
        return sign * b, sign * q
    q1, q2, q3 = (a // 1000) % 10, (a // 100) % 10, (a // 10) % 10
    if a < 100 or q2 == 0 or q3 == 0:
        raise ValueError(f"PDG code {pid} is not handled")
    if q1:  # baryon q1 q2 q3
        return sign * 3, sign * sum(QUARK_CHARGE3[q] for q in (q1, q2, q3))
    # meson: q2 down-type -> (q3, anti-q2), up-type -> (q2, anti-q3)
    c = QUARK_CHARGE3[q3] - QUARK_CHARGE3[q2] if q2 % 2 else QUARK_CHARGE3[q2] - QUARK_CHARGE3[q3]
    return 0, sign * c


def totals(pids):
    """3 x (net baryon number, net electric charge) of a list of hadrons or partons."""
    b = q = 0
    for pid in pids:
        db, dq = quantum_numbers(pid)
        b, q = b + db, q + dq
    return b, q


def total_energy(rows):
    return math.fsum(math.sqrt(r[4] ** 2 + r[1] ** 2 + r[2] ** 2 + r[3] ** 2) for r in rows)
