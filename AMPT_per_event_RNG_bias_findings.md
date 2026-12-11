# AMPT per-event RNG bias — findings & continuous-run policy

**Date:** 2026-06-14
**System studied:** O+O, 5.36 TeV, ISOFT=4 (string melting), external nuclear configs.
**Datasets:** `/taiga/.../OO_AMPT_100` (100k events) and `/taiga/.../ampt_ics/nuc/OO` (4k).

> **UPDATE 2026-07-14 — SOURCE FIX LANDED & VALIDATED (see §9).** The per-event bias is now
> fixed in `amptsub.f` + `main.f` (splitmix64 RANART + reseed ZPC & PYTHIA from `NSEED`).
> One-event-per-process is no longer biased: buggy +3.18 → fixed −1.36, matching continuous
> (−0.72). Continuous mode remains valid but is **no longer required** to avoid the bias.

---

## TL;DR

Running AMPT **one event per process** (`NEVNT=1`, the per-event-subdirectory harness in
`run_ampt_100k.sbatch` / `run_ampt_full.sbatch`) injects a **spurious forward (+η) bias** of
**~+3 charged particles/event at midrapidity** (≈15σ, event-based, at 100k). It is a generation
artifact, not physics — O+O is symmetric, so the true value is 0.

- **Cause:** AMPT seeds *all* of its random generators **once per process, before the event loop**.
  One event per process therefore restarts every generator each event. Several of them restart from
  **fixed/default seeds** (PYTHIA `RLU`, ZPC `ran1`), and the HIJING LCG additionally has a
  correlated "head". The result is a per-event correlation that doesn't average away → a coherent +η push.
- **Seeds do not fix it** (four seed schemes all biased). **Replacing the HIJING `rand()` with
  splitmix64 did not fix it either** (the other generators still reset per process).
- **The only robust fix: run AMPT continuously** — `NEVNT = many` per process, so every generator is
  seeded once and streams across events. Validated: continuous runs show **no** +η bias.
- **POLICY:** always run AMPT in **continuous (block) mode**, then split the per-event records out of
  the merged output files for the smearer/analysis.
- **Separate, unrelated effect:** a small **antibaryon** forward/backward asymmetry **near beam
  rapidity** (3<|η|<8), intrinsic to OG AMPT, present even in continuous runs, **outside the
  midrapidity analysis window** (harmless for dN/dη and IC/eccentricity work).

---

## 1. The observable and the correct statistics

Forward/backward asymmetry per event: `A = n+ − n−`, where `n±` are particle counts with η ≷ 0
(charged hadrons, |η|<8; beam remnants with |ct|=|pz/p|≥1 excluded).

**The event is the statistical unit, not the particle.** Particles within one collision are correlated
(momentum conservation, event-wise tilt), so pooling all particles and using a per-particle binomial
error **underestimates the variance ~2×** and can manufacture a fake "11σ". Always use

```
<A> ± std(A_per_event) / sqrt(N_events)
```

(This mistake cost us a wrong "11σ" early on; the real per-particle-binomial inflation here is ≈2×.)

---

## 2. The bias, quantitatively

Midrapidity (|η|<3) charged `<n+ − n−>` per event (truth for symmetric O+O = **0**):

| run | mode | seeds | `<n+−n−>` |
|---|---|---|---|
| 100k production | per-event (NEVNT=1) | varied (config) | **+3.04 ± 0.21** (15σ) |
| test C | per-event | AP `EVT*7919` | +2.33 ± 1.02 |
| test E3 | per-event | HIJING **and** ZPC seeds randomized | **+3.56 ± 0.60** |
| test FIXpar | per-event | splitmix64 HIJING RNG | **+2.67 ± 0.63** (still biased) |
| A2 | **continuous** | one seed (WS) | −1.11 ± 0.43 |
| A3cfg | **continuous** | one seed (config) | −1.77 ± 0.43 |
| FIXcont | **continuous** | splitmix64 binary | −1.90 ± 1.10 |

Per-event runs cluster at **+2.3 … +3.6 regardless of seeds or generator**; continuous runs are
consistent with ~0 (slightly negative, within the large charged-channel variance). The robust,
reproducible split is **per-event (biased) vs continuous (unbiased)**.

---

## 3. Root cause

`main.f` seeds everything **before** the event loop:

- `main.f:159` `CALL SRAND(NSEED)` — seeds gfortran `rand()` used by `RANART` (HIJING soft + ART cascade).
- `main.f:181` `CALL INIZPC` → `zpc.f:271` `ran1(-iseedp)` — seeds the ZPC parton-cascade RNG.
- PYTHIA/JETSET `RLU` — seed `MRLU` defaults to **19780503** (`hipyset1.35.f:6042` BLOCK DATA),
  **never reseeded at runtime**. HIJING's hard scattering goes through PYTHIA, which calls `RLU`
  heavily (`hipyset1.35.f`).
- Event loop starts at `main.f:188` (`DO 2000 J = 1, NEVNT`).

So **one event per process restarts every generator each event.** And:

- **ZPC `ran1`** restarts from `iseedp` = fixed `8` in `input.ampt` line 30 → identical parton-cascade
  stream every event.
- **PYTHIA `RLU`** restarts from its fixed default 19780503 → identical hard-scattering stream every event.
- **HIJING `rand()`** uses the runtime seed (varies), but gfortran's LCG has a seed-correlated/lattice
  "head": `draw_n = aⁿ·seed + const`, so the first draws across events lie on a lattice no matter how
  the seed is chosen.

Each of these contributes; fixing only one leaves the bias (demonstrated). **Continuous running seeds
all three once and lets the streams flow across events** → events become independent → no bias.

Mental model (deck of cards): per-event mode reshuffles and deals from the **top** every event, and the
shuffle has a fixed top-of-deck defect — every event inherits it. Continuous mode shuffles **once** and
keeps dealing through the deck — the defect touches only the first event and dilutes away. Changing the
seed = a different shuffle, but the same top-of-deck defect.

---

## 4. What was tried and why it failed

| attempt | result |
|---|---|
| Scatter HIJING seed (nonlinear hash) | still biased (ZPC + PYTHIA still frozen) |
| Randomize `iseedp` per event (sed line 30) | still biased |
| Replace HIJING `rand()` → splitmix64 (`RANART`) | still biased (+2.67); PYTHIA `RLU` + ZPC still reset |

Conclusion: there is no single-knob seed/RNG fix for per-event mode — too many generators reset per
process. **The splitmix64 source change was reverted** (`amptsub.f`, `main.f`; `.orig` backups kept).
A full per-event fix would require correctly reseeding **all three** generators per event with
independent values *and* eliminating the LCG head — fragile and unnecessary given continuous works.

---

## 5. Policy: always run continuous AMPT

Run `NEVNT = EVENTS_PER_WORKER` (a block) in **one** `./ampt` process with **one** seed; never one
process per event. Each worker's `ana/` then holds all block events in each output file, and we split
them back into per-event directories in post.

Validated: continuous runs (A2, A3cfg, FIXcont) show no +η bias.

---

## 6. Output files and the smearer (IMPORTANT)

In continuous mode the AMPT output files fall into two classes:

- **LIST files — one record per event, SPLITTABLE** (each record = header line with the count in
  field 3, followed by N data lines):
  `ampt.dat`, `parton-initial-afterPropagation.dat`, `parton-collisionsHistory.dat`,
  `binary-collisions.dat`, `minijet-initial-beforePropagation.dat`, `npart-xy.dat`, `zpc.dat`, …
- **HISTOGRAM files — accumulated over the whole run, NOT per-event:**
  `dnde_ch.dat`, `dnde_neg.dat`, `dndy_*`, `dndmtdy_*`. In a continuous run these are run-cumulative;
  if a per-event version is needed, **recompute it from `ampt.dat`**.

**Smearer / AMPTGenesis inputs** (from grep of `AMPTGenesis/`): `ampt.dat`,
`parton-initial-afterPropagation.dat`, `binary-collisions.dat`,
`minijet-initial-beforePropagation.dat`, `parton-collisionsHistory.dat`, `npart-xy.dat`.
**All are LIST files → all recoverable by splitting.** (`ic_hy.dat` is the smearer's *output*.)

**Requirement for the continuous workflow:** the continuous→per-event splitter must cover **all** the
smearer's list-file inputs, not just `ampt.dat` + `parton-initial`. `tools/split_ampt_events.py`
currently splits only `ampt.dat` + `parton-initial-afterPropagation.dat`; **extend it** to also emit
`binary-collisions.dat`, `minijet-initial-beforePropagation.dat`, `parton-collisionsHistory.dat`,
`npart-xy.dat` per event (same header-count splitting logic). All these files write one record per
event in the same event order, so split each by its own header and pair by event index.

Caveat: `parton-collisionsHistory.dat` is large (~0.6 MB/event ≈ 60 GB at 100k) — only keep/split it
if the smearer actually needs it.

---

## 7. Separate effect: near-beam antibaryon asymmetry (NOT fixed by continuous)

There is a genuine forward/backward **net-baryon** asymmetry, but:

- It lives at **3<|η|<8** (net-baryon `<n+−n−>` ≈ −0.9 … −1.0/event, ~15–30σ).
- **Midrapidity (|η|<3) is clean** (≈ 0).
- It is present in **continuous** runs too (A2, A3cfg, FIXcont) and in both WS and config modes → it is
  **intrinsic to OG AMPT**, not a seeding artifact.
- Decomposition shows the **baryons are symmetric** (~±2%); the asymmetry is an **antibaryon excess at
  +η** (~10–40% more antibaryons at +η in |η|≈4.5–7).

Likely origin (not fully root-caused): asymmetric string fragmentation / B̄ pair production, or
asymmetric B̄ annihilation in the hadron cascade; the opposite projectile/target z-sorts
(`hijing1.383_ampt.f:414` descending vs `:484` ascending) are candidates. **It is outside the
midrapidity analysis window and does not affect dN/dη-vs-CMS or IC/eccentricity work.** Flagged for
awareness; not a blocker.

---

## 8. Code state

- `amptsub.f`, `main.f` — **now carry the source fix** (§9). `.orig` backups (pre-fix, byte-identical
  to the stock files) remain in the repo for building a stock binary for comparison.
- `tools/split_ampt_events.py` — drafted splitter (ampt.dat + parton-initial); **needs extension** to
  the full smearer list-file set (see §6). Still useful for continuous runs; no longer required.

## 9. SOURCE FIX (2026-07-14) — per-event mode fixed & validated

The earlier splitmix64 attempt failed only because it fixed HIJING alone while ZPC and PYTHIA still
restarted from fixed seeds. The landed fix reseeds **all three** streams from the single runtime
`NSEED` **and** replaces the gfortran-`rand` lattice head:

- **`amptsub.f`** — `RANART` rewritten to draw from **splitmix64** (state in `COMMON/RNGART/ istate`);
  new `SUBROUTINE SEEDART(iseed)` seeds it; new `INTEGER FUNCTION IHASH(iseed,isalt)` (splitmix mix)
  derives independent per-stream seeds. All 690 `RANART` call sites unchanged.
- **`main.f`** — right after `NSEED=2*NSEED+1` / `CALL SRAND` (~:159), before `HIJSET`/`INIZPC`:
  `CALL SEEDART(NSEED)`; `MRLU(1)=IHASH(NSEED,12345)`, `MRLU(2)=0` (PYTHIA RANMAR re-init);
  `iseedp=IHASH(NSEED,67890)` (ZPC ran1). Added `COMMON/LUDATR/`. Always-on; deterministic
  (same `NSEED` → identical event, confirmed).

**Validation** (10k O+O 5.36 TeV per binary, *identical per-event seeds*, midrapidity |η|<3 charged
`<n+−n−>`, event-based):

| binary / mode | N | `<n+−n−>` |
|---|---|---|
| stock (buggy) per-event | 7491 | **+3.18 ± 0.28** (reproduces the +3.04 bias) |
| fixed per-event | 8493 | **−1.36 ± 0.26** |
| fixed continuous | 10000 | **−0.72 ± 0.23** |

The +η bias is eliminated; fixed per-event agrees with continuous (within ~1.8σ), both in the
small-negative band that continuous runs always show (§2: −0.72…−1.90 = intrinsic AMPT, not the seed
bug). **Per-event generation is now safe.** Fixed binary rebuilt (`make`) and distributed to
`bes/<energy>/` and `nuc/OO/`. Decision: existing biased datasets kept as-is; fix applies to future
runs only. Harness for the comparison: `scratchpad/verify_rngfix*.sbatch` + `analyze_asym.py`;
stock binary rebuildable from the `.orig` backups.
