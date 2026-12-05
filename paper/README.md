# Paper kit (Phase 2)

`main.tex` is an IEEEtran two-column skeleton with all 13 required sections,
generated tables (`tables/`), figures (from `results/figures/`) and starter
references (`references.bib`). It contains **no paper text**: the Phase 2
brief requires the paper to be written by the group in its own words and
checks it with Turnitin's AI-writing report. Each section has LaTeX comments
(invisible in the PDF) listing what the brief requires and where each number
comes from.

Build: `tectonic main.tex`, or upload this folder plus `../results/figures/`
to Overleaf (then change `\graphicspath`).

Before submitting:
- Replace every "WRITE IN YOUR OWN WORDS" and the title/author placeholders.
- Regenerate tables and figures after the final runs:
  `python experiments/make_latex_tables.py && python experiments/make_figures.py`.
- Add the 2025–2026 papers from your Phase 1 review to `references.bib`
  (25–30 references in total, each with a DOI or official URL), cite every
  entry in the text, and remove `\nocite{*}`.
- 8–10 pages including references (the Phase 2 brief overrides the
  Statement's 6–8).
- File names: `Phase2_G2-02_23I-0700_Paper.pdf`, `..._Similarity.pdf`,
  `..._AIReport.pdf`, plus the LaTeX source as a ZIP.
