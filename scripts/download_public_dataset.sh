#!/usr/bin/env bash
# Download UCI Online Retail II (CC BY 4.0, DOI 10.24432/C5CG6D) into data/raw/ (git-ignored).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw
curl -fL --retry 3 -o data/raw/online_retail_ii.zip "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
python -c "import zipfile;zipfile.ZipFile('data/raw/online_retail_ii.zip').extractall('data/raw')"
echo "saved data/raw/online_retail_II.xlsx"
