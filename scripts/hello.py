"""Hello-world job: show that serverless compute can import the project package."""

import argparse
import platform
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True, help="Path of the src folder in the workspace")
sys.path.insert(0, parser.parse_args().src)

import ftse_trading  # noqa: E402

print(f"Hello from {ftse_trading.__name__} on Python {platform.python_version()}")
