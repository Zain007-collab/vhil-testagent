#!/usr/bin/env python3
"""Live demo: run one agent configuration on one EmbedBench task and show its trajectory.

  python experiments/demo.py --task 7               # full system
  python experiments/demo.py --task 7 --config single_shot

Prints the agent's own tests, every attempt (compile result, own-test results,
feedback), and finally the hidden-test verdict. Requires GEMINI_API_KEY.
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import click  # noqa: E402

from simloop.agents.embedbench_agent import CONFIGS, run_agent  # noqa: E402
from simloop.agents.gemini import GeminiClient  # noqa: E402
from simloop.embedbench.dataset import load_tasks  # noqa: E402
from simloop.embedbench.evaluate import evaluate_sketch  # noqa: E402


@click.command()
@click.option("--task", "task_id", type=int, required=True)
@click.option("--config", "config_name", type=click.Choice(sorted(CONFIGS)), default="full", show_default=True)
@click.option("--save", type=click.Path(dir_okay=False, path_type=Path), help="Write the full trajectory as JSON")
def main(task_id, config_name, save):
    task = load_tasks()[task_id]
    click.secho(f"Task {task_id} ({config_name})", bold=True)
    click.echo(task.problem.split("**Detail Rules**")[0].replace("**Task**:", "").strip())
    with tempfile.TemporaryDirectory() as tmp:
        trajectory = run_agent(task, GeminiClient(), CONFIGS[config_name], Path(tmp))
        for e in trajectory["events"]:
            if e["type"] == "llm":
                click.secho(f"\n[LLM {e['purpose']}] {e['output_tokens']} output tokens, {e['latency_s']} s", fg="cyan")
            elif e["type"] == "intention_suite":
                click.echo(f"  own tests: {[t['name'] for t in e['tests']]}")
            elif e["type"] == "verify":
                own = f"{sum(t['passed'] for t in e['tests'])}/{len(e['tests'])}" if e["tests"] else "smoke run"
                click.secho(f"  attempt {e['attempt']}: compiled={e['compiled']} own tests={own}",
                            fg="green" if not e["failures"] else "yellow")
                for failure in e["failures"][:3]:
                    click.echo("    " + failure.replace("\n", "\n    ")[:600])
        result = evaluate_sketch(task, trajectory["final_code"], work_dir=Path(tmp))
    click.secho(f"\nHidden tests: {result['status']} {result['msg']}", bold=True,
                fg="green" if result["status"] == "pass" else "red")
    click.echo(f"LLM calls {trajectory['llm_calls']}, tokens {trajectory['prompt_tokens']} + {trajectory['output_tokens']}")
    if save:
        save.write_text(json.dumps({"trajectory": trajectory, "hidden": result}, indent=1, default=str))
        click.echo(f"trajectory saved to {save}")


if __name__ == "__main__":
    main()
