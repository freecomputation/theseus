#!/bin/sh
set -eu
cd "$(dirname "$0")"
export SOURCE_DATE_EPOCH=1798761600
export FORCE_SOURCE_DATE=1
python3 figures.py
for n in 1 2 3; do
    pdflatex -interaction=nonstopmode -halt-on-error -file-line-error continuity.tex > build.log || { tail -n 40 build.log; exit 1; }
done
if grep -E 'Overfull|undefined references|Citation .+ undefined|multiply defined|Rerun to get' continuity.log; then
    exit 1
fi
sha256sum continuity.pdf
