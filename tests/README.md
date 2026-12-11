# Tests

AMPT is Fortran 77 whose routines share COMMON blocks, so almost nothing can be called on
its own. The tests are therefore of two kinds: the random number generator, through a
small Fortran driver, and short runs of the program whose output files must satisfy exact
rules. Every run happens in a scratch folder with its own `input.ampt` and `ana/`, because
a run rewrites the tracked `ana/version`.

## Running them

```bash
make ampt                       # as usual; FFLAGS defaults to -O
python3 -m pytest -m "not known_issue"
python3 -m pytest -m known_issue          # expected to fail, see below
```

Needs Python 3 with pytest (and PyYAML for the physics checks). Environment variables:

| variable | used for | default |
|---|---|---|
| `AMPT_BUILD` | folder holding `ampt` and the object files | the repository root |
| `AMPT_FC` | compiler for the random-number driver and the reference build | `gfortran` |
| `AMPT_FFLAGS` | its flags | `-O` |

(`FC` is not used on purpose: some clusters set it to a wrapper.)

## What they check

`tests/python/test_rng.py`, the generator (`RANART`, `SEEDART`, `IHASH` in `amptsub.f`):
- a Python splitmix64 reproduces the published sequence for seed 1234567;
- `RANART` gives exactly the values of that reference (top 53 bits as a double, then
  REAL, 0 and 1 resampled) for four seeds, including the one `main.f` makes from the
  default seed (`2*nseed+1`) and the largest 31-bit seed, 2000 values each;
- it stays inside (0, 1); `IHASH` equals the reference mix for pairs of integers.

`tests/python/test_runs.py`, one-event runs (p+p and O+O at 200 GeV, `NTMAX` 3 or 150,
about a second each), seed 20261211 on standard input:
- the same seed gives identical files; another seed gives another event;
- with `ihjsed 0` the seed on standard input is ignored, but the line must still be there;
- baryon number of the final hadron record (`ana/ampt.dat`) = A_proj + A_targ, exactly;
- net baryon number of the initial partons = Npart of the header, exactly (in thirds);
- quark coalescence conserves electric charge: partons before it against hadrons after it;
- Npart of the header against the participants of `ana/npart-xy.dat`;
- `ioscar 3` writes the files AMPTGenesis reads, with the columns it parses;
- `ithick 1` runs, and a deck without the `ithick` line still runs;
- the external nuclear configurations (`AMPT_NUCLEAR_CONFIG`): a small synthetic file is
  used, a file with another A is refused, a missing file is reported.

Outputs are compared only between two runs of one build, never with stored files:
another compiler may legitimately give other events.

## Known issues

Tests marked `known_issue` describe something that looks wrong and was reported; they
fail today. They run in CI in a step of their own that never blocks, and the summary
flags one that starts to pass, so it can move back into the main suite once the
behaviour is decided.

| test | what it shows |
|---|---|
| `test_final_electric_charge_is_that_of_the_nuclei` | the net electric charge of the final record differs from Z_proj + Z_targ in most events (p+p, O+O with cascade); coalescence conserves it, so the change happens in the hadronic stage |
| `test_configuration_errors_exit_with_an_error_status` | a configuration file with the wrong A, or a missing one, stops the program with `STOP`, which exits with status 0 |

## Physics checks

`tests/physics/`: longer runs whose results are measured, not judged; see its README.

## Continuous integration

`.github/workflows/`:
- `ci.yml`, on every pull request and push to `main`: build with gfortran 13 and 14, the
  tests above, the known issues (not blocking), a summary with warnings and results, and
  lint (pre-commit hooks for the test and CI files, actionlint). The job "CI result" is
  green only when all of them are.
- `physics.yml`: the physics checks, nightly, by hand, and on pull requests that change
  the Fortran, the Makefile or the checks.
- `coverage.yml`: the tests and one event per physics check built with `--coverage`, sent
  to Codecov; informational, never blocking.

`ci/summarize.py` writes the summary; `ci/actionlint.sh` downloads a pinned actionlint.
