# Physics checks

```bash
make ampt
python3 tests/physics/run_check.py --exe ./ampt --work /tmp/ampt_checks --all --report report.md
python3 tests/physics/run_check.py --exe ./ampt --work /tmp/ampt_checks conservation
python3 tests/physics/run_check.py --exe ./ampt --work /tmp/ampt_checks --all --capped  # one event each
```

Each run is one event of the repository's `input.ampt` with a few values changed
(`checks.yaml`); `run_check.py` writes a Markdown table per check and a `result.json`.
A check fails only if a run fails, an output is missing, or a quantity is outside a
tolerance of `tolerances.yaml`. That file is empty: the numbers below are measurements,
and the tolerances are for the maintainers to set.

## The checks

**conservation**: event by event,
- net baryon number of the final record (`ana/ampt.dat`) against A_proj + A_targ;
- net baryon number of the initial partons (`ana/parton-initial-afterPropagation.dat`)
  against Npart of the header;
- net electric charge of the final record against Z_proj + Z_targ;
- total energy of the final record against that of the two beams, (A_proj + A_targ) sqrt(s_NN) / 2.

Runs: p+p 200 GeV with cascade (20 seeds), O+O 200 GeV b = 2 fm without cascade (`NTMAX` 3)
and with it (10 seeds each), Au+Au 19.6 GeV b < 2 fm with `ithick` 0 and 1 (3 seeds each).

**reference**: with `ithick 0` this build against commit f5d8123, the one before finite
nuclear thickness was added, built from the history (needs a clone with history), same
seed, every file of `ana/` compared byte for byte except `version` and `input.ampt`.
That commit predates the `FFLAGS` variable, so it is built with this branch's Makefile
(same default command lines), and both builds get the same flags.
`ithick 0` is documented to reproduce standard AMPT exactly. Runs: O+O 200 GeV and
Au+Au 19.6 GeV.

## Measured on Delta (gfortran 13.3, -O, 2026-12-11; 42 s in all)

| run | events | max abs(B - A) | max abs(B partons - Npart) | events with Q != Z | Q - Z | mean E / (A sqrt(s)/2) - 1 | max abs |
|---|---|---|---|---|---|---|---|
| pp200_cascade | 20 | 0 | 0 | 13 / 20 | -2 .. +4 | -0.0081 | 0.069 |
| oo200_no_cascade | 10 | 0 | 0 | 9 / 10 | -10 .. +6 | -0.0046 | 0.0078 |
| oo200_cascade | 10 | 0 | 0 | 10 / 10 | -13 .. +5 | -0.0046 | 0.0078 |
| auau19.6_cascade | 3 | 0 | 0 | 3 / 3 | -15 .. -1 | +0.0085 | 0.0096 |
| auau19.6_thick | 3 | 0 | 0 | 3 / 3 | -15 .. +14 | -0.0032 | 0.0095 |

Reference: all 38 files identical for O+O and for Au+Au.

Baryon number is exact everywhere. Electric charge is not: it changes in most events,
and since coalescence conserves it exactly (`tests/python/test_runs.py`), the change
happens in the hadronic cascade or the decays (reported; a known-issue test). Energy is
within 1% in the nuclear runs and up to 7% in single p+p events; whether that is
expected (for instance particles that are not written, or the energy of the remnants) is
for the maintainers to say.
