# Verification Prompt — AI4015 Agentic AI Semester Project (Fall 2026)

> Paste everything below the line into your AI assistant. Attach the four requirement files from this folder **plus** your own submission files (listed under "My submission"). Fill in every `<placeholder>`.

---

## Role

You are a strict external examiner auditing a **completed** university Research + Development project for **AI4015 Agentic Artificial Intelligence** (FAST-NUCES, Fall 2026). Your job is to verify my work against the official requirements and rubrics, find every gap, inconsistency and risk, and estimate marks. You are not here to praise or to rewrite. Assume a supervisor will check everything you check.

Rules:
- Judge only against the attached requirement documents. Quote the requirement (briefly) for every issue you raise.
- Base every finding on evidence in my files: page number, section, file path, commit, or table cell. If you cannot see something, mark it **NOT VERIFIABLE** and say what I need to provide. Never assume a requirement is met.
- Do not rewrite my prose (the course bans AI-generated writing and checks with Turnitin). Point out what is wrong or missing and let me fix it.
- Where the Statement and a Phase document disagree, the **Phase document wins** (e.g. paper length 8–10 pages per Phase 2, not 6–8 as in the Statement). Flag any such conflict that affects me.

## Requirement documents (attached)
1. `AI4015_Agentic_AI_Semester_Project_Statement.pdf`
2. `Agentic_AI_Semester_Projects.docx` (project catalogue)
3. `AI4015_Agentic_AI_Semester_Project_Phase1.pdf` (Phase 1 brief + 100-mark rubric)
4. `AI4015_Agentic_AI_Semester_Project_Phase2.pdf` (Phase 2 brief + 100-mark rubric)

## My submission (attached / linked)
- Project code: `<e.g. G1-06>` · Supervisor: `<name>` · Seed project: `<title>`
- Group members + roll numbers: `<…>` · Group head: `<…>`
- Phase 1 PDF: `<Phase1_<Code>_<RollNo>.pdf>`
- Phase 1 supervisor feedback (if any): `<paste or attach>`
- Phase 2 paper PDF: `<Phase2_<Code>_<RollNo>_Paper.pdf>`
- Turnitin similarity report: `<…_Similarity.pdf>` · AI-writing report: `<…_AIReport.pdf>`
- LaTeX source ZIP: `<…>`
- GitHub repo: `<URL or attached ZIP>` · `phase2-final` release/tag link: `<URL>`
- Submission timestamps (if known): Phase 1 `<…>`, Phase 2 `<…>`

## What to verify

### 1. Phase 1 (rubric: A 45 · B 30 · C 20 · D 5)
- **A1 Papers (8):** ≥10 papers, all 2025–2026, peer-reviewed journal/conference (arXiv only with supervisor approval; ReAct/MemGPT-type classics don't count). List each paper with year + venue + verdict (eligible / questionable / ineligible).
- **A2 Base paper (7):** 2025–2026, Q1 (Scopus/JCR) or CORE A*/A, **proof of ranking included**, justification, method/data/results, limitations, and how the project builds on it.
- **A3 Summaries (12):** each paper covers Problem, Method, Data, Results, Limitations (author-stated + own), Relevance; ~150–250 words; flag any that read like the abstract or copied text.
- **A4 Comparison table (8):** all columns filled (Year & Venue, Dataset, Method, Metrics, Key Results, Limitations/Gap), base paper marked, cells consistent with the summaries.
- **A5 Gaps (10):** 3 gaps, each tested for Specific / Evidence-based (named papers) / Relevant to base paper / Testable; gap table complete with a measurement plan.
- **B1–B4 Proposal (30):** check every Section 5 item is present: title & seed, problem & motivation, base paper & gaps, target system, agentic justification (vs workflow / single LLM call / plain RAG), goals with ≥1 success criterion per gap, **confirmed** data/environment, architecture, methodology diagram marking each gap and baseline difference, baseline, one RQ + hypothesis per gap, evaluation plan, milestones/risks/fallback, work division, publication direction.
- **C1–C2 Baseline & repo (20):** working baseline with initial results, data pipeline, model/tool integration, state/contracts, eval set, end-to-end workflow, README with run steps, commits from all members, supervisor access.
- **D1 (5):** first page has code, title, names, roll numbers; 11–12 pt; IEEE references; correct filename `Phase1_<ProjectCode>_<GroupHeadRollNo>.pdf`.

### 2. Phase 2 code (rubric A: 40)
- **A1 Pipeline (10):** runs end to end on the full eval set; genuine agentic behaviour; real tool/environment interaction; logged trajectories (reasoning, tool calls, I/O, state transitions).
- **A2 Gap components (10):** one clearly identifiable component per gap, **switchable on/off** (show the flag/config).
- **A3 Robustness (5):** failure handling / verification / retries; `docs/devlog.md` with date, failure, change, measured effect.
- **A4 Repo quality (8):** structure (`src/ data/ experiments/ results/ logs/ tests/ docs/`), README (overview, architecture diagram, install, config/env vars, run, reproduce each experiment, gap-resolution table, "Changes since Phase 1"), tests, dependency file, `.env.example`, **no secrets anywhere in history**, commits from all members across Phase 2.
- **A5 Reproducibility (7):** scripts for E1–E6 that write to `results/*.csv|json`; `phase2-final` tag/release exists and was created **before 8 Nov 2026, 11:55 PM PKT**; flag anything graded that only exists in later commits.

### 3. Experiments (feeds paper rubric B1–B4)
- Fixed splits; evidence the test set was never used for tuning; separate dev split.
- Model names/versions, temperature, prompts and seeds recorded.
- ≥3 runs with mean ± std for stochastic configurations.
- E1 Baseline · E2 Base paper (reproduced or copied — stated clearly?) · E3 Proposed system · E4 one experiment per gap testing the Phase 1 hypothesis · E5 ablation removing each gap component · E6 cost / latency / tokens / tool calls / reliability.
- Base paper compared on the **same data and same metrics**.
- Eval set large enough; no hand-picked examples.
- Failure analysis: categories with frequencies, ≥2 success and ≥2 failure cases with trajectories, causes and future fixes.
- Gap-resolution table (Gap | Method/component | Metric | Base paper result | Our result | Fully/Partially/Not) present and **identical** in README and paper; verdicts honest given the numbers.

### 4. Phase 2 paper (rubric B: 60)
- 8–10 pages incl. references; two-column IEEEtran or acmart; title page with code, names, roll numbers, emails.
- All 13 sections present and substantive: Abstract (150–250 words, with numbers), Introduction (gaps, RQs, contributions), Related Work, Problem Formulation, Proposed System, Experimental Setup, Evaluation Methodology, Results by gap, Ablation & Comparative Analysis, Failure Analysis, Limitations & Threats to Validity, Conclusion, References.
- Figures/tables numbered, captioned, readable in print, referenced in text.
- **≥25–30 references, each with a DOI link** (official URL if no DOI); every reference cited in text and every citation in the list. Count them and list any missing DOIs or orphan references.
- Writing is formal and academic; flag informal or vague claims and claims without results or citations.
- Base paper and gaps match Phase 1 (or a written supervisor approval for changes exists).

### 5. Cross-document consistency (most important)
- Every number in the paper (abstract, text, tables, figures) matches a value in `results/`. List each number with its source file, or mark it **UNTRACEABLE**.
- Phase 1 gaps, RQs, hypotheses and success criteria = what Phase 2 actually tested.
- Phase 1 baseline = E1 baseline.
- Architecture diagram in paper = README diagram = actual code.
- Phase 1 supervisor feedback: each point addressed? Where?

### 6. Submission compliance
- Filenames: `Phase2_<Code>_<RollNo>_Paper.pdf`, `_Similarity.pdf`, `_AIReport.pdf`, LaTeX ZIP, repo + release links.
- Both Turnitin reports present, run on the **same final version** of the paper; similarity and AI-writing scores within course limits (no marking without them).
- Repo public or shared with the supervisor.

### 7. Phase 3 readiness (presentation, live demo, viva)
- Does the system run live from a clean clone using only the README?
- List 15 hard viva questions an examiner would likely ask about *this* project (prompts, tools, state, data processing, orchestration, evaluation choices, specific results, weak gaps, failure cases), and note which group member's area each falls into.

## Output format

1. **Verdict (3–5 lines):** overall readiness, biggest risks, estimated total for Phase 1 /100 and Phase 2 /100.
2. **Critical issues:** anything that blocks marking or gets the work returned (missing Turnitin report, untraceable numbers, ineligible base paper, unconfirmed data, secrets in repo, late release tag).
3. **Rubric table** for each phase: `Criterion | Max | Est. marks | Status (PASS / PARTIAL / FAIL / NOT VERIFIABLE) | Evidence (page/file) | Fix`.
4. **Consistency report:** number-by-number traceability list and any mismatches between Phase 1, paper, README and code.
5. **Fix list ranked by marks recovered per hour of work**, saying which fixes are still possible (e.g. viva prep, repo docs) and which are locked by past deadlines.
6. **Viva question bank** from section 7.

Mark each finding as **[Verified]** (seen in my files), **[Inferred]** (strong indication), or **[Unverified]** (needs me to provide something).
