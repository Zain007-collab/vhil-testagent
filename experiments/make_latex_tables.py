#!/usr/bin/env python3
"""LaTeX tables for the paper (paper/tables/*.tex), generated from results/.

Gap verdict rule (fixed here, applied mechanically):
  Gap 1 primary test: first vs final attempt within the full run (McNemar).
  Gap 2 primary test: false-green rate, full vs no_intention (Fisher exact, one-sided: full lower).
  Gap 3 primary test: pass@1, full vs no_knowledge (McNemar).
  Fully = predicted direction and p < 0.05; Partially = predicted direction, p >= 0.05;
  Not = no improvement in the predicted direction.
"""

import json
import re
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
TABLES = ROOT / "paper" / "tables"
LABELS = {"single_shot": "Baseline B0 (E1)", "full": "SimLoop full (E3)", "no_repair": "w/o repair",
          "no_intention": "w/o test intention", "no_knowledge": "w/o knowledge"}


def load(path):
    p = RESULTS / path
    return json.loads(p.read_text()) if p.exists() else None


def esc(text) -> str:
    """Escape LaTeX specials that are not already escaped (cells may contain $...$ math)."""
    return re.sub(r"(?<!\\)([&%_#])", r"\\\1", str(text))


def write(name, caption, label, header, rows, spec, wide=False):
    env = "table*" if wide else "table"
    lines = [rf"\begin{{{env}}}[t]", r"\centering", r"\footnotesize", rf"\caption{{{caption}}}", rf"\label{{{label}}}",
             r"\resizebox{\linewidth}{!}{%", rf"\begin{{tabular}}{{{spec}}}", r"\toprule",
             " & ".join(header) + r" \\", r"\midrule"]
    lines += [" & ".join(esc(c) for c in r) + r" \\" for r in rows]
    lines += [r"\bottomrule", r"\end{tabular}}", rf"\end{{{env}}}"]
    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / f"{name}.tex").write_text("\n".join(lines) + "\n")


def fisher_less(a, n1, b, n2):
    """One-sided Fisher exact p that group 1's rate (a/n1) is lower than group 2's (b/n2)."""
    total, k = n1 + n2, a + b
    def hyper(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(total, k)
    return sum(hyper(x) for x in range(max(0, k - n2), a + 1))


def verdict(improved, p):
    if not improved:
        return "Not"
    return "Fully" if p < 0.05 else "Partially"


def main():
    agreement = load("evaluator_agreement.json")
    if agreement:
        rows = [[m, v["tests"], f"{100 * v['test_agreement']:.1f}", v["tasks"], f"{100 * v['task_agreement']:.1f}"]
                for m, v in sorted(agreement["per_model"].items())]
        o = agreement["overall"]
        rows.append(["All", o["tests"], f"{100 * o['test_agreement']:.1f}", o["tasks"], f"{100 * o['task_agreement']:.1f}"])
        write("evaluator_agreement", "Leave-one-model-out agreement of the reconstructed tests with the base paper's Wokwi verdicts (\\%).",
              "tab:agreement", ["Model", "Tests", "Test agr.", "Tasks", "Task agr."], rows, "lrrrr")
    e2 = load("e2/e2_base_paper.json")
    if e2:
        rows = [[r["model"], r["paper_table4_all126"], r["wokwi_pass_at_1_test"], r["vhil_pass_at_1_test"], r["cohen_kappa"]]
                for r in sorted(e2["rows"], key=lambda r: -r["wokwi_pass_at_1_test"])]
        write("e2_base_paper", "E2: pass@1 (\\%) of the base paper's released programs on the 100 test tasks. Table 4 values are over all 126 tasks; Wokwi values use the released verdicts; vHIL values re-score the same programs.",
              "tab:e2", ["Model", "Table 4", "Wokwi", "vHIL", "$\\kappa$"], rows, "lrrrr")
    analysis = load("analysis_test.json")
    if not analysis:
        return
    rows = []
    for config, label in LABELS.items():
        agg = analysis["by_config"].get(config)
        runs = [r for r in analysis["runs"] if r["config"] == config]
        if not agg or not runs:
            continue
        pa = f"{100 * agg['pass_at_1_mean']:.1f}" + (f" $\\pm$ {100 * agg['pass_at_1_std']:.1f}" if agg["pass_at_1_std"] is not None else "")
        rows.append([label, agg["runs"], pa, f"{100 * sum(r['test_pass_rate'] for r in runs) / len(runs):.1f}",
                     f"{100 * sum(r['compile_rate'] for r in runs) / len(runs):.0f}",
                     f"{100 * sum(r['false_green_rate'] for r in runs) / len(runs):.1f}"])
    write("configurations", "pass@1 and related measures on the 100 hidden test tasks (Gemini 3.5 Flash-Lite, temperature 0). Mean $\\pm$ s.d. over seeds where repeated.",
          "tab:configs", ["Configuration", "Runs", "pass@1", "Test cases", "Compile", "False green"], rows, "lrrrrr")
    paired = analysis.get("paired_comparisons", {})
    rows = [[k.replace("full_vs_", "full vs "), v["tasks"], v["b_pass"], v["a_pass"], v["b_only"], v["a_only"], f"{v['p_value']:.4f}"]
            for k, v in paired.items()]
    g1 = analysis.get("gap1_first_vs_final_attempt")
    if g1:
        rows.append(["final vs first attempt", g1["tasks"], g1["b_pass"], g1["a_pass"], g1["b_only"], g1["a_only"], f"{g1['p_value']:.4f}"])
    write("paired_tests", "Paired comparisons over tasks (exact two-sided McNemar test). A = full system (last row: final attempt); B = the other configuration (last row: first attempt).",
          "tab:paired", ["Comparison", "Tasks", "A pass", "B pass", "Only A", "Only B", "$p$"], rows, "lrrrrrr")
    rows = [[LABELS.get(r["config"], r["config"]), r["seed"], r["mean_llm_calls"], r["mean_prompt_tokens"], r["mean_output_tokens"],
             r["mean_llm_latency_s"], r["mean_wall_s"]] for r in analysis["runs"]]
    write("efficiency", "E6: mean cost per task (LLM latency includes API retries).", "tab:efficiency",
          ["Configuration", "Seed", "Calls", "Prompt tok.", "Output tok.", "LLM s", "Wall s"], rows, "lrrrrrr", wide=True)
    fa = analysis.get("failure_analysis")
    if fa:
        rows = [[k, v["count"], f"{100 * v['share']:.0f}"] for k, v in fa["categories"].items()]
        write("failures", f"Failure categories of the full system ({fa['failures']} failing test tasks, first failing check).",
              "tab:failures", ["Category", "Tasks", "Share (\\%)"], rows, "lrr")
    comps = analysis.get("by_component")
    if comps:
        names = {"7segment": "7-segment", "74hc595": "Shift register", "servo": "Servo", "pushbutton": "Push button",
                 "rgb-led": "RGB LED", "led-bar-graph": "LED bar graph", "slide-potentiometer": "Slide potentiometer", "led": "LED"}
        rows = [[names[k], v["tasks"], v.get("single_shot", ""), v["full"], v.get("no_knowledge", ""),
                 f"{v['full_vs_no_knowledge']['p_value']:.3f}" if "full_vs_no_knowledge" in v else ""] for k, v in comps.items()]
        write("by_component", "Passed test tasks by part type (a task counts once per part type it contains); $p$: McNemar, full vs w/o knowledge.",
              "tab:components", ["Part type", "Tasks", "E1", "Full", "w/o know.", "$p$"], rows, "lrrrrr")
    adequacy = load("e4/test_adequacy.json")
    if adequacy:
        names = {"human": "Human-authored (base paper)", "automated": "Automated (from descriptions)", "agent": "Agent (test intention)"}
        rows = [[names[k], s["tasks_with_suite"], f"{100 * s['validity']:.0f}", s["mutants"], f"{100 * s['mutation_score']:.1f}",
                 f"{100 * s['real_fault_recall']:.1f}", f"{100 * s['real_specificity']:.1f}"] for k, s in adequacy["summary"].items()]
        write("test_adequacy", "E4: fault detection by three test-suite sources. Validity = accepts the golden sketch; mutation score on seeded faults and recall/specificity on the base paper's real programs are computed over valid suites only.",
              "tab:adequacy", ["Suite", "Tasks", "Valid", "Mutants", "Mut. score", "Recall", "Specificity"], rows, "lrrrrrr", wide=True)
    # Gap-resolution table
    full = next((r for r in analysis["runs"] if r["config"] == "full" and r["seed"] == 42), None)
    noint = next((r for r in analysis["runs"] if r["config"] == "no_intention" and r["seed"] == 42), None)
    rows = []
    if g1:
        rows.append(["Gap 1: simulator-in-the-loop repair", "compile + own-test simulation + repair", "pass@1, first vs final attempt",
                     "single-shot only; DeepSeek-R1 58, DeepSeek-V3 38 (Wokwi, taken)", f"{g1['a_pass']} $\\rightarrow$ {g1['b_pass']} ($p$={g1['p_value']:.3f})",
                     verdict(g1["b_pass"] > g1["a_pass"], g1["p_value"])])
    if full and noint:
        runs_dir = RESULTS / "runs"
        def fg_counts(name):
            rows_ = [json.loads(p.read_text()) for p in (runs_dir / name / "tasks").glob("task_*.json")]
            sv = [r for r in rows_ if r.get("self_verified") and "hidden" in r]
            return sum(r["hidden"]["status"] != "pass" for r in sv), len(sv)
        a, n1 = fg_counts("full-test-seed42")
        b, n2 = fg_counts("no_intention-test-seed42")
        p = fisher_less(a, n1, b, n2)
        rows.append(["Gap 2: test intention", "acceptance tests from the problem text", "false-green rate",
                     "no agent-side verification", f"{100 * a / n1:.1f}\\% vs {100 * b / n2:.1f}\\% w/o ($p$={p:.4f})",
                     verdict(a / n1 < b / n2, p)])
    nk = paired.get("full_vs_no_knowledge")
    if nk:
        rows.append(["Gap 3: knowledge grounding", "pinned notes for the circuit's parts", "pass@1, full vs w/o",
                     "DeepSeek-R1 58 $\\rightarrow$ 65 with retrieval (Wokwi, taken)",
                     f"{nk['b_pass']} vs {nk['a_pass']} of {nk['tasks']} ($p$={nk['p_value']:.3f})",
                     verdict(nk["b_pass"] > nk["a_pass"], nk["p_value"])])
    write("gap_resolution", "Gap-resolution table (verdict rule in experiments/make\\_latex\\_tables.py).", "tab:gaps",
          ["Gap", "Method / component", "Metric", "Base paper result", "Our result", "Addressed?"], rows,
          "p{2.3cm}p{2.6cm}p{2.2cm}p{3.2cm}p{3.4cm}l", wide=True)
    print("wrote", sorted(p.name for p in TABLES.glob("*.tex")))


if __name__ == "__main__":
    main()
