# Finite nuclear thickness string initialization (`ithick`)

Implements the string-initialization scheme of **Wang, Ma, Lin & Fu,
arXiv:2102.06937**, Sec. II (see also the AMPT review, arXiv:2110.02989).

## The problem

Standard AMPT produces every excited string at `z = 0, t = 0`
([hijing1.383_ampt.f](hijing1.383_ampt.f), `GZAR(NATT)=0. / FTAR(NATT)=0.`).
That is the instantaneous-collision limit. It is fine when the nuclei cross
quickly, but the crossing time is

    dt = 2 R_A / sinh(y_CM)

| sqrt(s_NN) | 7.7 | 11.5 | 19.6 | 27 | 39 | 62.4 | 200 |
|---|---|---|---|---|---|---|---|
| dt (fm/c) | 3.21 | 2.11 | 1.23 | 0.89 | 0.61 | 0.38 | 0.12 |

At 7.7 GeV the nuclei need 3.2 fm/c to pass through each other, yet all the
matter is present at t = 0. It then has the full hydro start time to build
transverse flow. Measured consequence in the current production setup: the
smeared IC hands the hydro ~2.4x more radial pre-flow at 7.7/11.5 GeV
(<u_T> ~ 0.15-0.20) than at 62.4/200 GeV (<u_T> ~ 0.065). This inflates v_n at
low energy while leaving eccentricities untouched.

## What the option does

`ithick = 1` (last line of `input.ampt`; string melting only, ISOFT=3/4/5):

1. A nucleon at transverse position `r` punches a rest-frame chord
   `l = 2*sqrt(R_other^2 - r^2)` through the other nucleus (their Eq. 2).
2. It enters at `t_e` and takes `dt_n = l / (2 sinh y_CM)` to cross.
3. All parent hadrons from that nucleon are produced at a single time `t_H`
   sampled from the beta profile (their Eq. 4, n = 4):
   `dE_T/dt_H ~ [(t_H - t_e)(t_e + dt_n - t_H)]^n`, i.e.
   `t_H = t_e + dt_n * Beta(n+1, n+1)`.
4. `z_H` follows the nucleon on a straight line (their Eq. 5).
5. Transverse coordinates are unchanged (already the nucleon positions).
6. Partons then form after `t_f = E_H / m_T,H^2` (their Eq. 6) and are placed
   by straight-line propagation from the parent hadron.

`t = 0` is the moment the two nuclei touch; `tau = sqrt(t^2 - z^2)`.

## Two places where I did not copy the paper literally

Both are flagged because they change the answer and should be checked against
the typeset paper:

1. **Eq. (3) (`t_e`).** The printed form,
   `t_e = [sqrt(R^2 - b^2/4) - (l/2 +/- z_i)] / (2 sinh y_CM)`, does not put
   `t_e = 0` for a nucleon on the projectile's leading surface, i.e. it is not
   consistent with `t = 0` at contact. I derived `t_e` from the surface-contact
   geometry instead:

       t_e = [R_P + R_T - l/2 -/+ z_i] / (2 sinh y_CM)

   This differs from the printed equation by a constant reference length, and it
   reproduces **both** durations the papers quote: `dt_n = l/(2 sinh y_CM)` per
   nucleon, and `2 R_A / sinh y_CM` for the full b = 0 crossing.

2. **Eq. (5) (`z_H`).** As printed, `z_H = z_i +/- t_H sinh y_CM` is spacelike
   (`|z_H| > t_H`, since `sinh y > 1`). Read consistently with Eqs. (2)-(3),
   where lengths are rest-frame, dividing by `cosh y_CM` gives the CM-frame

       z_H = z_i/cosh(y_CM) +/- t_H * tanh(y_CM)

   which is just the contracted initial position plus beta*t. That is what is
   implemented.

A third, smaller choice: an independent string spans one projectile and one
target nucleon, which have different `(t_H, z_H)`. The code uses their
**midpoint**, matching the existing transverse convention
(`GXAR = 0.5*(YP + YT)`).

## Beam rapidity

The geometry needs each beam's rapidity, Lorentz factor and velocity. These are
**not** recomputed from `sqrt(s_NN)` and an assumed nucleon mass -- HIJING has
already worked them out for the active `FRAME` from the real beam masses
`HINT1(8)`/`HINT1(9)`:

    y_proj = HINT1(4)      y_targ = HINT1(5)

so the code takes `gamp = cosh(y_proj)`, `betp = tanh(y_proj)` and likewise
`gamt`, `bett` for the target. Consequences:

* **Asymmetric beams are handled.** Projectile and target get their own
  contraction and velocity throughout: the entry time uses the closing speed
  `betp + bett`, each nucleus is contracted by its own gamma, and each nucleon's
  crossing duration uses the chord of the *other* nucleus contracted by *its*
  gamma. For symmetric A+A this collapses to `l/(2 sinh y_CM)`, the value the
  papers quote.
* **`FRAME = 'LAB'` is not silently wrong.** There `HINT1(5) = 0` (target at
  rest), and the formulas degenerate correctly to a contracted projectile
  ploughing through a stationary, uncontracted target. It is derived but
  **not validated** -- the run prints a warning. Everything tested here is
  `FRAME = 'CMS'`.
* Radii are already per-nucleus (`Rpthk`, `Rtthk`), captured from
  `COMMON/WOOD/` after each `HIJWDS` call.

An earlier version of this patch hardcoded `cosh y_CM = sqrt(s_NN)/(2*0.9383)`
and used one rapidity for both beams. For Au+Au at 7.7 GeV that shifted the
median formation time by 0.3% (1.927 -> 1.933 fm/c); it would have been simply
wrong for p+A, A+B, or a LAB-frame run.

## Where the code changed

| File | Change |
|---|---|
| `main.f` | reads `ithick` as the last deck entry, via `END=/ERR=` so decks without the line still work (default 0) |
| `hijing1.383_ampt.f` | `HIJSET`: captures `R_P`, `R_T` from `COMMON/WOOD/` and per-beam `cosh/tanh` from `HINT1(4)`/`HINT1(5)`; auto-disables for p+A or stationary beams, warns in LAB frame. `HIJING`: calls `thkini` once per event; sets `FTAR`/`GZAR` at the two string sites |
| `linana.f` | `HTOP`: `ft0 = ftime + FTAR(i)`, and positions pre-shifted by `-v_H*FTAR(i)` so ZPC's existing `g += vxp0*ft0` lands at `hadron_pos + v_H*t_f`. New `thkini` and `betas` routines |
| `input.ampt` | new documented line (template only; `bes/*/input.ampt` untouched) |

No change to `zpc.f`.

## Validation performed

- **Regression.** With the flag absent or 0, `ana/ampt.dat` is **byte-identical**
  to a binary built from the pre-patch sources (7.7 GeV, 3 events, same seed).
- **7.7 GeV, flag on.** Median parton production time moves 0.26 -> 1.75 fm/c and
  median `tau` 0.19 -> 1.68 fm/c; 90% of partons are produced by 2.64 fm/c
  against the expected 3.21 fm/c crossing. **Zero** partons outside the light
  cone.
- **200 GeV.** Median production time shifts by +0.10 fm/c against an expected
  0.12 fm/c crossing, i.e. the effect correctly vanishes at high energy.
  (Weak test: the stock deck is minimum-bias and the RNG stream diverges once
  `thkini` draws, so the two samples are not the same events.)

## Not yet done

- No tuning. Enabling this **will** change dN/deta, <p_T> and v_n at low energy,
  so `K`, `sigma_r`, `sigma_eta` must be re-tuned per energy afterwards.
- Not compared against the paper's Fig. 2 (parton density vs proper time). That
  is the check that would confirm the `t_e` convention above.
- Hard-sphere vs Woods-Saxon: the paper specifies a hard-sphere radius `R` for
  the chord geometry. This uses HIJING's Woods-Saxon `R` parameter
  (6.38 fm for Au), which is the value reproducing the papers' quoted
  `dt = 0.5 fm/c` at 50 GeV. Nucleon positions remain Woods-Saxon sampled.

## Enabling it

Insert after the `iphirp` line (line 48 in the BES decks):

    sed -i '49i 1\t\t! ithick' bes/<E>/input.ampt
