#!/usr/bin/env python3
"""Convert a TRENTo-style HDF5 nuclear-configuration file into a flat ASCII
position pool that the (modified) AMPT/HIJING can read.

The HDF5 file has dataset ``/configs`` of shape (Nconfig, A, 3): pre-sampled
nucleon (x, y, z) positions in fm, in a body-fixed frame.

This script writes a random subset of NCONF configurations, each centered on
its center-of-mass, in the format expected by HIJING's external-config reader:

    NCONF A                 <- header
    x y z                   <- NCONF * A coordinate lines (fm), config-major
    ...

Positions are written RAW (un-rotated): the modified HIJING applies an
independent uniform random 3D rotation per nucleus per event (tied to the AMPT
seed), so the body-fixed orientation in the file is randomized at run time.

Usage:
    convert_nuclear_config.py <input.hdf> <output.dat> [--nconfigs N] [--seed S]
"""
import argparse
import sys

import numpy as np
import h5py


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="input HDF5 config file (dataset /configs)")
    ap.add_argument("output", help="output ASCII pool file")
    ap.add_argument("--nconfigs", type=int, default=20000,
                    help="number of configurations to emit (default 20000)")
    ap.add_argument("--seed", type=int, default=12345,
                    help="RNG seed for the random subset selection (default 12345)")
    ap.add_argument("--dataset", default="configs", help="HDF5 dataset name (default 'configs')")
    args = ap.parse_args()

    with h5py.File(args.input, "r") as f:
        if args.dataset not in f:
            sys.exit(f"ERROR: dataset '{args.dataset}' not found in {args.input}")
        dset = f[args.dataset]
        ntot, A, ndim = dset.shape
        if ndim != 3:
            sys.exit(f"ERROR: expected last dim 3 (x,y,z), got shape {dset.shape}")

        n = min(args.nconfigs, ntot)
        rng = np.random.default_rng(args.seed)
        idx = np.sort(rng.choice(ntot, size=n, replace=False))   # sorted for fast HDF read
        configs = np.asarray(dset[idx], dtype=np.float64)         # (n, A, 3)

    # center each configuration on its center of mass
    configs -= configs.mean(axis=1, keepdims=True)

    with open(args.output, "w") as out:
        out.write(f"{n} {A}\n")
        for c in configs:
            for x, y, z in c:
                out.write(f"{x:.6f} {y:.6f} {z:.6f}\n")

    rms = np.sqrt((configs ** 2).sum(axis=2).mean())
    print(f"Wrote {n} configs of A={A} nucleons to {args.output}")
    print(f"  source: {args.input} ({ntot} total configs)")
    print(f"  selection seed: {args.seed}   <r_rms> = {rms:.3f} fm")


if __name__ == "__main__":
    main()
