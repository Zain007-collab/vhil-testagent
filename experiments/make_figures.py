#!/usr/bin/env python3
"""Paper figures (PDF + PNG) from results/*.json, sized for one IEEE column (3.5 in).

Colours follow a validated categorical palette (slot 1 blue, slot 2 orange);
the second series also carries a hatch so pairs remain distinct in grayscale.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#d9d8d4"
WIDTH = 3.5
SHORT = {
    "DeepSeek-R1-Distill-Llama-70B": "R1-Dist-Llama", "DeepSeek-R1-Distill-Qwen-32B": "R1-Dist-Qwen",
    "Llama-3.3-70B-Instruct": "Llama-3.3", "QwQ-32B": "QwQ", "Qwen2.5-32B-Instruct": "Qwen2.5",
    "R1-retrieval": "R1+retrieval", "claude-3.7-sonnet": "Claude 3.7", "deepseek-chat": "DeepSeek-V3",
    "deepseek-reasoner": "DeepSeek-R1", "o3-mini": "o3-mini", "starcoder2-15b": "StarCoder2",
}
CONFIG_SHORT = {"single_shot": "Baseline\n(E1)", "full": "Full\n(E3)", "no_repair": "−repair",
                "no_intention": "−intention", "no_knowledge": "−knowledge"}

plt.rcParams.update({
    "font.size": 7, "axes.titlesize": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "legend.fontsize": 6.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "text.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True,
    "pdf.fonttype": 42, "font.family": "DejaVu Sans",
})


def save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(pad=0.4)
    for ext in ("pdf", "png"):
        fig.savefig(FIGURES / f"{name}.{ext}", dpi=300)
    plt.close(fig)
    print("wrote", FIGURES / f"{name}.pdf")


def load(name):
    path = RESULTS / name
    return json.loads(path.read_text()) if path.exists() else None


def agreement_figure(data):
    models = sorted(data["per_model"], key=lambda m: data["per_model"][m]["task_agreement"])
    fig, ax = plt.subplots(figsize=(WIDTH, 2.4))
    y = range(len(models))
    vals = [100 * data["per_model"][m]["task_agreement"] for m in models]
    ax.barh(list(y), vals, color=BLUE, height=0.6, edgecolor="white", linewidth=0.8)
    for i, v in zip(y, vals):
        ax.text(v + 0.8, i, f"{v:.0f}", va="center", fontsize=6, color=MUTED)
    ax.set_yticks(list(y), [SHORT.get(m, m) for m in models])
    ax.set_xlim(0, 105)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Task verdict agreement with Wokwi (%, held-out model)")
    save(fig, "evaluator_agreement")


def e2_figure(data):
    rows = sorted(data["rows"], key=lambda r: r["wokwi_pass_at_1_test"])
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6))
    h = 0.38
    for i, r in enumerate(rows):
        ax.barh(i + h / 2, r["wokwi_pass_at_1_test"], height=h, color=BLUE, edgecolor="white", linewidth=0.6,
                label="Wokwi (released verdicts)" if i == 0 else None)
        ax.barh(i - h / 2, r["vhil_pass_at_1_test"], height=h, color=ORANGE, hatch="////", edgecolor="white",
                linewidth=0.6, label="vHIL (re-scored)" if i == 0 else None)
    ax.set_yticks(range(len(rows)), [SHORT.get(r["model"], r["model"]) for r in rows])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("pass@1 on the 100-task test split (%)")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, borderaxespad=0.2)
    save(fig, "e2_wokwi_vs_vhil")


def config_figure(analysis):
    order = [c for c in CONFIG_SHORT if c in analysis["by_config"]]
    means = [100 * analysis["by_config"][c]["pass_at_1_mean"] for c in order]
    stds = [100 * (analysis["by_config"][c]["pass_at_1_std"] or 0) for c in order]
    fig, ax = plt.subplots(figsize=(WIDTH, 2.0))
    ax.bar(range(len(order)), means, yerr=stds, color=BLUE, width=0.6, edgecolor="white", linewidth=0.8,
           error_kw={"elinewidth": 0.8, "capsize": 2, "ecolor": INK})
    for i, (m, s) in enumerate(zip(means, stds)):
        ax.text(i, m + s + 1, f"{m:.0f}", ha="center", fontsize=6, color=MUTED)
    ax.set_xticks(range(len(order)), [CONFIG_SHORT[c] for c in order])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("pass@1 on hidden tests (%)")
    ax.set_ylim(0, max(means) + max(stds) + 10)
    save(fig, "pass_at_1_by_config")


def failure_figure(analysis):
    cats = analysis.get("failure_analysis", {}).get("categories")
    if not cats:
        return
    names = list(cats)[::-1]
    fig, ax = plt.subplots(figsize=(WIDTH, 1.8))
    vals = [cats[n]["count"] for n in names]
    ax.barh(range(len(names)), vals, color=BLUE, height=0.6, edgecolor="white", linewidth=0.8)
    for i, v in enumerate(vals):
        ax.text(v + 0.3, i, str(v), va="center", fontsize=6, color=MUTED)
    ax.set_yticks(range(len(names)), names)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Failing test tasks of the full system")
    save(fig, "failure_categories")


def efficiency_figure(analysis):
    runs = {}
    for r in analysis["runs"]:
        runs.setdefault(r["config"], r)
    order = [c for c in CONFIG_SHORT if c in runs]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 1.8))
    tokens = [(runs[c]["mean_prompt_tokens"] or 0) + (runs[c]["mean_output_tokens"] or 0) + (runs[c]["mean_thought_tokens"] or 0)
              for c in order]
    calls = [runs[c]["mean_llm_calls"] or 0 for c in order]
    for ax, vals, label in ((axes[0], calls, "LLM calls per task"), (axes[1], [t / 1000 for t in tokens], "Tokens per task (k)")):
        ax.bar(range(len(order)), vals, color=BLUE, width=0.6, edgecolor="white", linewidth=0.8)
        ax.set_xticks(range(len(order)), [CONFIG_SHORT[c].split("\n")[0] for c in order], rotation=45, ha="right")
        ax.grid(axis="x", visible=False)
        ax.set_title(label, loc="left")
    save(fig, "efficiency_by_config")


def main(split="test"):
    agreement = load("evaluator_agreement.json")
    if agreement:
        agreement_figure(agreement)
    e2 = load("e2/e2_base_paper.json")
    if e2:
        e2_figure(e2)
    analysis = load(f"analysis_{split}.json")
    if analysis:
        config_figure(analysis)
        failure_figure(analysis)
        efficiency_figure(analysis)


if __name__ == "__main__":
    main(*sys.argv[1:])
