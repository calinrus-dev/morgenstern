"""Benchmark reproducible con archivos temporales y caché de disco caliente."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import tempfile
import time
from pathlib import Path

from herramientas.utils.hash_utils import hash_archivo, hash_archivos
from herramientas.utils.native_runtime import native_binary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=16)
    parser.add_argument("--mib", type=int, default=8, help="MiB por archivo")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.files <= 128 or not 1 <= args.mib <= 64 or not 1 <= args.runs <= 30:
        parser.error("Usa 1–128 archivos, 1–64 MiB y 1–30 repeticiones")
    if native_binary() is None:
        parser.error("Compila el núcleo nativo o define MORGENSTERN_NATIVE_BIN")
    with tempfile.TemporaryDirectory(prefix="morgenstern-benchmark-") as directory:
        files = [Path(directory) / f"fuente-{i}.dat" for i in range(args.files)]
        block = bytes(range(256)) * (args.mib * 4096)
        for path in files:
            path.write_bytes(block)
        del block
        expected = {p: hash_archivo(p) for p in files}
        measurements = {}
        for name, operation in (
            ("python", lambda: {p: hash_archivo(p) for p in files}),
            ("rust", lambda: hash_archivos(files)),
        ):
            assert operation() == expected
            samples = []
            for _ in range(args.runs):
                start = time.perf_counter()
                result = operation()
                samples.append(time.perf_counter() - start)
                if result != expected:
                    raise RuntimeError("Los hashes no coinciden")
            measurements[name] = round(statistics.median(samples) * 1000, 2)
        print(
            json.dumps(
                {
                    "platform": platform.platform(),
                    "batch_mib": args.files * args.mib,
                    "files": args.files,
                    "runs": args.runs,
                    "rust_threads": os.getenv("MORGENSTERN_HASH_CONCURRENCY", "2"),
                    "warm_cache_median_ms": measurements,
                    "sha256_equal": True,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
