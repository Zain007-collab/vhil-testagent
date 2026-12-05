#!/bin/zsh
# Final release step after all runs complete: score, analyse, regenerate every
# table/figure/PDF, commit, tag phase2-final, push, and build the source ZIP.
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
$PY experiments/score_runs.py --workers 4
$PY experiments/analyze.py --workers 4
$PY experiments/make_tables.py
$PY experiments/make_latex_tables.py
$PY experiments/make_figures.py
~/.local/bin/uv run --no-project --python 3.11 --with reportlab --with matplotlib \
  python docs/build_report_pdf.py docs/phase2-technical-report.md docs/phase2-technical-report.pdf .
git add results paper/tables docs/phase2-technical-report.pdf
git commit -m "results: seed 43 and 44 repeats; final tables, figures and report

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" || true
git tag -a phase2-final -m "Phase 2 final release (SimLoop, G2-02)" 2>/dev/null || git tag -f -a phase2-final -m "Phase 2 final release (SimLoop, G2-02)"
GIT_TERMINAL_PROMPT=0 git push origin phase2-embedbench
GIT_TERMINAL_PROMPT=0 git push origin phase2-embedbench:main
GIT_TERMINAL_PROMPT=0 git push origin phase2-final
git archive --format=zip --prefix=vhil-testagent/ -o ~/Documents/SimLoop_Phase2_G2-02.zip phase2-final
echo "release complete: $(git rev-parse --short phase2-final)"
