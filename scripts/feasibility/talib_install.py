"""Test pip install of TA-Lib on serverless compute."""

import json
import subprocess
import sys

done = subprocess.run(
    [sys.executable, "-m", "pip", "install", "TA-Lib"], capture_output=True, text=True
)
result = {"pip_exit": done.returncode, "pip_tail": (done.stdout + done.stderr)[-400:]}
if done.returncode == 0:
    # A fresh interpreter, so the check does not depend on modules already loaded here.
    check = subprocess.run(
        [
            sys.executable,
            "-c",
            "import numpy as np, talib; "
            "print(talib.__version__, talib.RSI(np.arange(30.0))[-1], talib.CDLDOJI.__name__)",
        ],
        capture_output=True,
        text=True,
    )
    result["import_exit"] = check.returncode
    result["import_output"] = (check.stdout + check.stderr)[-300:]

print("RESULTS " + json.dumps(result))
if done.returncode != 0 or result.get("import_exit") != 0:
    raise SystemExit("TA-Lib check failed")
