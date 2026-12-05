# Paper template (Phase 2)

An IEEEtran two-column template for the SimLoop paper. It contains structure,
tables, figures, references and paragraph plans, and **no paper text**: the
Phase 2 brief requires the paper to be written by the group in its own words
and checks it with Turnitin's AI-writing report.

## Layout

| File | Content |
|---|---|
| `Phase2_G2-02_23I-0700.tex` | Preamble, title page, section includes, bibliography |
| `sections/00-abstract.tex` … `11-conclusion.tex` | One file per required section |
| `tables/*.tex` | Generated from `results/` by `experiments/make_latex_tables.py` |
| `references.bib` | 17 starter references (DOIs checked); add your Phase 1 papers |
| `check_paper.py` | Pre-submission checks |

## Writing workflow

1. Split the section files between both members; each commits their own.
2. In each file, a yellow **PLAN** box describes one paragraph: what to say,
   the numbers and the files they come from, the rubric criterion, and a
   word budget. Replace the red `\writehere` under it with your paragraph,
   then delete the box.
3. Cite with `\cite{key}`; add every 2025–2026 paper from your Phase 1 review
   to `references.bib` with its DOI (25–30 references in total).
4. Build: `tectonic Phase2_G2-02_23I-0700.tex` (or upload this folder and `../results/figures/`
   to Overleaf and adjust `\graphicspath`).
5. Check: `python paper/check_paper.py --build`. It lists remaining plan
   boxes, title placeholders, missing or uncited references, the word count
   (target about 5,500–6,500 own words) and the page count (8–10). It must
   report no problems before you submit.
6. After the seed 43/44 repeats, regenerate the tables and figures
   (`python experiments/make_latex_tables.py && python experiments/make_figures.py`)
   and update any number that changed.

## Submission names

`Phase2_G2-02_23I-0700_Paper.pdf`, `Phase2_G2-02_23I-0700_Similarity.pdf`,
`Phase2_G2-02_23I-0700_AIReport.pdf`, the LaTeX source as a ZIP, and the
repository and `phase2-final` links.
