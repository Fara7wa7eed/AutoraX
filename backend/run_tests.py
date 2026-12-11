"""Run backend tests with project-local temporary files and a hard suite timeout."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND.parent
TEMP_ROOT = PROJECT_ROOT / "tmp"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)
TIMEOUT_SECONDS = int(os.environ.get("AUTORAX_TEST_TIMEOUT_SECONDS", "240"))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="autorax-pytest-", dir=TEMP_ROOT,
                                     ignore_cleanup_errors=True) as test_temp:
        env = os.environ.copy()
        for variable in ("TMP", "TEMP", "TMPDIR"):
            env[variable] = test_temp
        # Avoid exhausting the constrained desktop when NumPy/scikit-learn
        # initializes a BLAS worker per reported CPU core.
        for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            env[variable] = "1"
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                   "--basetemp", test_temp, *sys.argv[1:]]
        try:
            result = subprocess.run(command, cwd=BACKEND, env=env, timeout=TIMEOUT_SECONDS,
                                    capture_output=True, text=True)
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            return result.returncode
        except subprocess.TimeoutExpired:
            print(f"Backend tests exceeded {TIMEOUT_SECONDS}s and were stopped.", file=sys.stderr)
            return 124


if __name__ == "__main__":
    raise SystemExit(main())
