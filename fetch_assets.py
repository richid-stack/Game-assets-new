#!/usr/bin/env python3
"""Entry point: python fetch_assets.py {list,fetch,fetch-url,add,pull,catalog} --help"""
import sys

from assetlib.cli import main

if __name__ == "__main__":
    sys.exit(main())
