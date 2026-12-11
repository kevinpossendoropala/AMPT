"""RANART, SEEDART and IHASH (amptsub.f) against splitmix64 written out in Python."""

import os
import shutil
import subprocess

import numpy as np
import pytest

import ampt_tools as at

M64 = (1 << 64) - 1
GOLDEN = 0x9E3779B97F4A7C15


def mix(z):
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
    return z ^ (z >> 31)


def splitmix64(seed, n):
    state = seed & M64
    for _ in range(n):
        state = (state + GOLDEN) & M64
        yield mix(state)


def ranart(seed, n):
    """What RANART should return: the top 53 bits as a double in [0, 1), rounded to REAL."""
    out, gen = [], splitmix64(seed, 10**9)
    while len(out) < n:
        x = np.float32((next(gen) >> 11) / 2.0**53)
        if 0.0 < x < 1.0:  # RANART draws again on 0 and 1
            out.append(float(x))
    return out


def ihash(seed, salt):
    return mix(((seed & M64) + (salt & M64) * GOLDEN) & M64) & 0x7FFFFFFF


def test_reference_is_splitmix64():
    # the published first outputs of splitmix64 for seed 1234567 (Vigna, xoshiro.di.unimi.it)
    assert list(splitmix64(1234567, 5)) == [
        6457827717110365317,
        3203168211198807973,
        9817491932198370423,
        4593380528125082431,
        16408922859458223821,
    ]


@pytest.fixture(scope="module")
def driver(build_dir, tmp_path_factory):
    """tests/rng/rng_driver.f linked with AMPT's objects (all but main.o)."""
    objects = [
        build_dir / f
        for f in (
            "amptsub.o",
            "art1f.o",
            "hijing1.383_ampt.o",
            "hipyset1.35.o",
            "zpc.o",
            "linana.o",
        )
    ]
    missing = [o.name for o in objects if not o.exists()]
    if missing:
        pytest.fail(f"objects missing in {build_dir}: {missing}; run `make ampt` first")
    fc = os.environ.get("AMPT_FC", "gfortran")
    if not shutil.which(fc):
        pytest.fail(f"no Fortran compiler {fc}")
    flags = os.environ.get("AMPT_FFLAGS", "-O").split()
    out = tmp_path_factory.mktemp("rng") / "rng_driver"
    source = at.REPO / "tests" / "rng" / "rng_driver.f"
    subprocess.run([fc, *flags, "-o", str(out), str(source), *map(str, objects)], check=True)
    return out


def call(driver, text):
    return subprocess.run(
        [str(driver)], input=text, capture_output=True, text=True, check=True
    ).stdout


@pytest.mark.parametrize("seed", [1, 40523623, 2 * 20261211 + 1, 2147483647])
def test_ranart_is_splitmix64(driver, seed):
    got = [float(v) for v in call(driver, f"{seed} 2000\n").split()]
    assert got == ranart(seed, 2000)


def test_ranart_stays_inside_the_open_interval(driver):
    got = np.array([float(v) for v in call(driver, "7 20000\n").split()])
    assert got.min() > 0.0 and got.max() < 1.0


def test_ihash(driver):
    pairs = [(12345, 67890), (0, 0), (-7, 3), (2147483647, 12345), (40523623, 67890)]
    text = "1 0\n" + "".join(f"{a} {b}\n" for a, b in pairs)
    got = [int(v) for v in call(driver, text).split()]
    assert got == [ihash(a, b) for a, b in pairs]
