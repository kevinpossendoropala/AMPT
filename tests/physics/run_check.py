#!/usr/bin/env python3
"""Run the physics checks of AMPT (tests/physics/README.md).

    run_check.py --exe ./ampt --work /tmp/ampt-physics --all
    run_check.py --exe ./ampt --work /tmp/ampt-physics conservation
    run_check.py --exe ./ampt --work /tmp/ampt-physics --all --capped     (coverage)

Every check runs AMPT (tests/ampt_tools.py: one folder per run, input.ampt with the values
of checks.yaml changed) and compares what it writes with what it should conserve, or with
another build. The numbers go to <work>/<check>/result.json, a Markdown report to --report
(default: standard output).

A check fails only if AMPT fails, an output is missing or malformed, or a quantity is
outside a tolerance of tests/physics/tolerances.yaml. That file is empty: every comparison
is measured and shown, not judged.

--capped makes one event per system and judges nothing; the coverage build uses it.
"""

import argparse
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import io
import time

import yaml

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ampt_tools as at  # noqa: E402

REPO = at.REPO


class CheckFailed(Exception):
    pass


def changes_for(spec_run):
    """A run of checks.yaml: {system: name, ...values of input.ampt}."""
    run = dict(spec_run)
    return dict(at.SYSTEMS[run.pop("system")], **run)


def one_event(exe, folder, changes, seed, deck_text=None):
    r = at.run_ampt(exe, folder, changes, seed=str(seed), deck_text=deck_text)
    if r.returncode != 0:
        raise CheckFailed(f"AMPT exited with {r.returncode} in {folder}")
    events = at.read_ampt_dat(r.ana / "ampt.dat")
    if len(events) != 1:
        raise CheckFailed(f"{folder}: expected one event in ampt.dat, found {len(events)}")
    return r, events[0]


def table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        out.append(
            "| " + " | ".join(f"{v:.4g}" if isinstance(v, float) else str(v) for v in row) + " |"
        )
    return "\n".join(out)


# --------------------------------------------------------------------- the checks
def check_conservation(exe, work, spec, capped):
    """Baryon number, electric charge and energy of the final record, event by event."""
    result, rows = {}, []
    for name, run in spec["runs"].items():
        changes = changes_for(run)
        run_seeds = spec["seeds"][name][:1] if capped else spec["seeds"][name]
        a = changes["IAP"] + changes["IAT"]
        z = changes["IZP"] + changes["IZT"]
        e_beam = a * changes["EFRM"] / 2  # total energy in the centre-of-mass frame
        events = []
        for seed in run_seeds:
            r, (head, hadrons) = one_event(exe, work / f"{name}_{seed}", changes, seed)
            _, partons = at.read_partons(r.ana / "parton-initial-afterPropagation.dat")
            b3, q3 = at.totals(h[0] for h in hadrons)
            pb3, pq3 = at.totals(int(p[0]) for p in partons)
            h = at.header(head)
            events.append(
                {
                    "seed": seed,
                    "b": h["b"],
                    "npart": h["np"] + h["nt"],
                    "baryon_number_minus_A": b3 / 3 - a,
                    "charge_minus_Z": q3 / 3 - z,
                    "parton_baryon_number_minus_npart": pb3 / 3 - (h["np"] + h["nt"]),
                    "parton_charge": pq3 / 3,
                    "energy_over_beams": at.total_energy(hadrons) / e_beam,
                }
            )
            shutil.rmtree(r.folder / "ana", ignore_errors=True)  # keep only the log and deck
        dq = [e["charge_minus_Z"] for e in events]
        de = [e["energy_over_beams"] - 1 for e in events]
        summary = {
            "events": len(events),
            "largest_abs_baryon_number_minus_A": max(
                abs(e["baryon_number_minus_A"]) for e in events
            ),
            "largest_abs_parton_baryon_number_minus_npart": max(
                abs(e["parton_baryon_number_minus_npart"]) for e in events
            ),
            "mean_charge_minus_Z": sum(dq) / len(dq),
            "events_with_charge_change": sum(1 for v in dq if v != 0),
            "smallest_charge_minus_Z": min(dq),
            "largest_charge_minus_Z": max(dq),
            "mean_energy_change": sum(de) / len(de),
            "largest_abs_energy_change": max(abs(v) for v in de),
        }
        result[name] = {"summary": summary, "events": events}
        rows.append(
            [
                name,
                len(events),
                summary["largest_abs_baryon_number_minus_A"],
                summary["largest_abs_parton_baryon_number_minus_npart"],
                f"{summary['events_with_charge_change']} / {len(events)}",
                f"{summary['smallest_charge_minus_Z']:+g} .. {summary['largest_charge_minus_Z']:+g}",
                summary["mean_energy_change"],
                summary["largest_abs_energy_change"],
            ]
        )
    text = table(
        rows,
        [
            "run",
            "events",
            "max abs(B - A)",
            "max abs(B partons - Npart)",
            "events with Q != Z",
            "Q - Z",
            "mean E / (A sqrt(s)/2) - 1",
            "max abs",
        ],
    )
    return result, text


def build_commit(commit, folder, fflags, fc):
    """Build AMPT at `commit` of this repository's history in `folder`, with compiler `fc`.

    A Makefile older than the FFLAGS variable compiles everything with a fixed `-O`, so
    it would silently ignore other flags (coverage, for instance) and the comparison
    would be between two optimisation levels. Such a commit is built with this
    repository's Makefile instead, whose default command lines are the same.
    """
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", commit], capture_output=True, check=False
    )
    if archive.returncode != 0:
        raise CheckFailed(
            f"git archive {commit} failed (is the history fetched?): {archive.stderr[-300:]}"
        )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(folder)
    if "FFLAGS" not in (folder / "Makefile").read_text():
        shutil.copyfile(REPO / "Makefile", folder / "Makefile")
    make = subprocess.run(
        ["make", "-C", str(folder), "ampt", f"F77={fc}", f"FFLAGS={fflags}"],
        capture_output=True,
        text=True,
    )
    if make.returncode != 0:
        raise CheckFailed(f"building {commit} failed: {make.stdout[-500:]}{make.stderr[-500:]}")
    return folder / "ampt"


def check_reference(exe, work, spec, capped):
    """This build with ithick 0 against an older commit built here, byte for byte."""
    fflags = os.environ.get("AMPT_FFLAGS", "-O")
    fc = os.environ.get("AMPT_FC", "gfortran")
    ref_exe = build_commit(spec["commit"], work / "reference_build", fflags, fc)
    ref_deck = subprocess.run(
        ["git", "-C", str(REPO), "show", f"{spec['commit']}:input.ampt"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    result, rows = {}, []
    for name, run in spec["runs"].items():
        changes = changes_for(run)
        old_changes = {k: v for k, v in changes.items() if k != "ithick"}
        seed = spec["seed"]
        a, _ = one_event(exe, work / f"{name}_this", changes, seed)
        b, _ = one_event(
            ref_exe,
            work / f"{name}_reference",
            None,
            seed,
            deck_text=at.deck(old_changes, base=ref_deck),
        )
        files = sorted(p.name for p in a.ana.iterdir() if p.name not in ("version", "input.ampt"))
        differ = [f for f in files if not (b.ana / f).exists() or a.read(f) != b.read(f)]
        result[name] = {"files": len(files), "differ": differ}
        rows.append([name, len(files), ", ".join(differ) if differ else "none"])
    text = f"Reference: {spec['commit']}\n\n" + table(
        rows, ["run", "files compared", "files that differ"]
    )
    return result, text


KINDS = {"conservation": check_conservation, "reference": check_reference}


def judge(name, result, tolerances):
    """Apply tests/physics/tolerances.yaml: <check>: {<a.b.quantity>: <largest allowed value>}."""
    failures = []
    for quantity, limit in (tolerances or {}).get(name, {}).items():
        value = result
        for part in quantity.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value is None:
            failures.append(f"{quantity}: not measured")
        elif value > limit:
            failures.append(f"{quantity} = {value:.3g} > {limit}")
    return failures


def to_json(obj):
    if isinstance(obj, dict):
        return {k: to_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_json(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("checks", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--exe", required=True, help="the ampt executable")
    parser.add_argument("--work", required=True, help="directory for the runs")
    parser.add_argument(
        "--capped", action="store_true", help="one event per system, nothing judged"
    )
    parser.add_argument("--report", help="write the Markdown report here (appended)")
    args = parser.parse_args(argv)

    settings = yaml.safe_load((HERE / "checks.yaml").read_text())
    tolerances = yaml.safe_load((HERE / "tolerances.yaml").read_text()) or {}
    names = list(settings["checks"]) if args.all else args.checks
    unknown = [n for n in names if n not in settings["checks"]]
    if unknown or not names:
        parser.error(f"unknown or no checks: {unknown}; known: {list(settings['checks'])}")
    exe = pathlib.Path(args.exe).resolve()
    work = pathlib.Path(args.work).resolve()
    commit = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()

    report = [f"## AMPT physics checks{' (capped)' if args.capped else ''}", ""]
    failed = []
    for name in names:
        spec = settings["checks"][name]
        t0 = time.time()
        try:
            result, text = KINDS[spec["kind"]](exe, work / name, spec, args.capped)
            problems = [] if args.capped else judge(name, result, tolerances)
            status = "failed: " + "; ".join(problems) if problems else "measured"
        except CheckFailed as e:
            result, text, status = {}, None, f"failed: {e}"
        if status.startswith("failed"):
            failed.append(name)
        (work / name).mkdir(parents=True, exist_ok=True)
        record = {
            "check": name,
            "status": status,
            "seconds": time.time() - t0,
            "commit": commit,
            "capped": args.capped,
            "result": result,
        }
        (work / name / "result.json").write_text(json.dumps(to_json(record), indent=1))
        report += [f"### {name}: {status}", "", spec.get("about", ""), ""]
        if text:
            report += [text, ""]
        print(f"{name}: {status} ({time.time() - t0:.0f} s)", file=sys.stderr)

    text = "\n".join(report) + "\n"
    if args.report:
        with open(args.report, "a") as f:
            f.write(text)
    else:
        print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
