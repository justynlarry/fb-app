#!/usr/bin/env python3
"""Stream one file out of a zip to stdout without unpacking the archive (the host has no `unzip`).

    python3 scripts/zip-member.py reference/nba_kaggle_csv.zip team_boxscores.csv | <command>
"""
import shutil
import sys
import zipfile

if len(sys.argv) != 3:
    sys.exit("usage: zip-member.py <archive.zip> <member>")
with zipfile.ZipFile(sys.argv[1]) as archive, archive.open(sys.argv[2]) as member:
    shutil.copyfileobj(member, sys.stdout.buffer, 1 << 20)
