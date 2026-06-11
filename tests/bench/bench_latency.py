"""Latency benchmark (issue #15): cold vs warm completion wall time.

Run directly:  python tests/bench/bench_latency.py
Or via pytest: pytest tests/bench/ -s
Soft target: warm p50 <= 80ms. The hard assert is a generous sanity bound so
CI flakiness doesn't block merges; read the printed numbers.
"""

import os
import statistics
import subprocess
import sys
import tempfile
import textwrap
import time

ENGINE = [sys.executable, "-m", "py_args_autocomplete"]


def run_once(words, cword, cwd, env):
    start = time.perf_counter()
    subprocess.run(
        ENGINE + ["complete", "--shell", "bash", "--cword", str(cword), "--"] + words,
        capture_output=True,
        cwd=cwd,
        env=env,
        timeout=60,
    )
    return (time.perf_counter() - start) * 1000


def bench():
    with tempfile.TemporaryDirectory() as tmp:
        script = os.path.join(tmp, "tool.py")
        with open(script, "w") as f:
            f.write(
                textwrap.dedent(
                    """\
                    import argparse
                    p = argparse.ArgumentParser()
                    for i in range(40):
                        p.add_argument(f'--option-{i}', help=f'option number {i}')
                    p.add_argument('--mode', choices=['fast', 'slow'])
                    p.parse_args()
                    """
                )
            )
        env = dict(os.environ, PYAC_CACHE_DIR=os.path.join(tmp, "cache"))
        words = ["python3", "tool.py", "--"]

        cold = run_once(words, 2, tmp, env)
        warm = [run_once(words, 2, tmp, env) for _ in range(20)]
        p50 = statistics.median(warm)
        p95 = sorted(warm)[int(len(warm) * 0.95) - 1]

        print(f"\ncold (uncached, runs --help): {cold:7.1f} ms")
        print(f"warm p50 (cache hit):         {p50:7.1f} ms   (soft target <= 80 ms)")
        print(f"warm p95 (cache hit):         {p95:7.1f} ms")
        return cold, p50, p95


def test_warm_latency_sane():
    _cold, p50, _p95 = bench()
    assert p50 < 500, f"warm completion implausibly slow: {p50:.0f} ms"


if __name__ == "__main__":
    bench()
