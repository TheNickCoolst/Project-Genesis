"""Shared argparse base class for uniform GENESIS CLI errors.

Every usage error prints one line on stderr with a hint to `genesis --help`
and exits with code 2.
"""
from __future__ import annotations

import argparse
import sys


class GenesisArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        print(f"genesis: error: {message} (try 'genesis --help')", file=sys.stderr)
        raise SystemExit(2)
