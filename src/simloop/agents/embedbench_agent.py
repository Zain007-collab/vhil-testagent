"""SimLoop agent for EmbedBench Setting 1 (programming with given connections).

Pipeline: [Gap 2] derive acceptance tests from the problem text -> generate
firmware with the base-paper prompt [+ Gap 3 component knowledge] -> compile
and run the agent's own tests in the sandboxed vHIL simulator -> [Gap 1] feed
compiler errors and observed-vs-expected failures back for repair. Each
component can be switched off for ablation. The benchmark's hidden evaluation
scenarios are never visible to the agent.
"""

from __future__ import annotations

import hashlib
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from simloop.agents import component_knowledge
from simloop.agents.intention import IntentionSuite, intention_messages, parse_suite, to_steps
from simloop.embedbench.dataset import Task, base_paper_prompt, extract_code
from simloop.embedbench.scenario import Observation, Wait, run_scenario
from simloop.vhil.netlist import build_circuit
from simloop.vhil.simulator import Simulation, SimulationError
from simloop.vhil.sketch import SketchBuildError, build_sketch

SMOKE_TIMES_S = (0.5, 2.0, 5.0)


@dataclass(frozen=True)
class AgentConfig:
    name: str
    knowledge: bool      # Gap 3
    intention: bool      # Gap 2
    repair: bool         # Gap 1
    max_attempts: int = 3


CONFIGS = {
    "single_shot": AgentConfig("single_shot", knowledge=False, intention=False, repair=False, max_attempts=1),
    "full": AgentConfig("full", knowledge=True, intention=True, repair=True),
    "no_repair": AgentConfig("no_repair", knowledge=True, intention=False, repair=False, max_attempts=1),
    "no_intention": AgentConfig("no_intention", knowledge=True, intention=False, repair=True),
    "no_knowledge": AgentConfig("no_knowledge", knowledge=False, intention=True, repair=True),
}


class LLM(Protocol):
    def complete(self, messages: list[dict[str, str]]) -> Any: ...
    def settings(self) -> dict[str, Any]: ...


def generation_messages(task: Task, knowledge: bool) -> list[dict[str, str]]:
    messages = base_paper_prompt(task)
    if knowledge:
        user = messages[1]["content"]
        block = component_knowledge.retrieve(task.components) + "\n"
        head, sep, tail = user.partition("### Task\n")
        messages = [messages[0], {"role": "user", "content": head + block + sep + tail}]
    return messages


def _llm_event(purpose: str, messages: list[dict[str, str]], completion: Any) -> dict[str, Any]:
    return {
        "type": "llm", "purpose": purpose, "messages": messages,
        "response": completion.text, "reasoning": completion.thoughts,
        "model": completion.model, "model_version": completion.model_version,
        "finish_reason": completion.finish_reason, "prompt_tokens": completion.prompt_tokens,
        "output_tokens": completion.output_tokens, "thought_tokens": completion.thought_tokens,
        "latency_s": round(completion.latency_s, 3), "api_attempts": completion.attempts,
    }


def verify(task: Task, code: str | None, suite: IntentionSuite | None, work_dir: Path) -> dict[str, Any]:
    """Compile and run the agent's own checks (or a smoke run) in the sandbox."""
    result: dict[str, Any] = {"type": "verify", "compiled": False, "tests": [], "failures": []}
    if not code:
        result["failures"].append("No ```arduino code block was found in the response.")
        return result
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        try:
            firmware = build_sketch(code, Path(tmp))
        except SketchBuildError as exc:
            lines = exc.diagnostics.splitlines()
            result["build_error"] = "\n".join(lines[:40])
            result["failures"].append("Compilation failed:\n" + "\n".join(lines[:25]))
            return result
        result["compiled"] = True
        circuit = build_circuit(task.diagram)
        if suite is not None and suite.usable:
            for test in suite.tests:
                try:
                    with Simulation(firmware.binary, circuit) as sim:
                        steps = to_steps(test)
                        cases = run_scenario(sim, steps, 1)
                        frozen = sim.frozen
                except SimulationError as exc:
                    result["tests"].append({"name": test["name"], "passed": False, "error": str(exc)})
                    result["failures"].append(f"Test '{test['name']}': simulator error {exc}")
                    continue
                checks = cases[0].checks
                passed = cases[0].passed
                result["tests"].append({"name": test["name"], "passed": passed, "checks": checks, "frozen": frozen})
                if not passed:
                    result["failures"].append(_describe_failure(test, checks, frozen))
        else:
            try:
                with Simulation(firmware.binary, circuit) as sim:
                    states = []
                    for t in SMOKE_TIMES_S:
                        sim.run_until(t)
                        states.append(Observation(sim, {}).to_dict())
                    frozen = sim.frozen
                result["smoke"] = states
                if frozen:
                    result["failures"].append(
                        f"The firmware stopped responding ({frozen}) before {sim.now_us / 1e6:.1f} s of simulated time."
                    )
            except SimulationError as exc:
                result["failures"].append(f"Simulator error: {exc}")
    result["elapsed_s"] = round(time.monotonic() - started, 3)
    return result


def _describe_failure(test: dict[str, Any], checks: list[dict[str, Any]], frozen: str | None) -> str:
    lines = [f"Test '{test['name']}' failed. Steps: {test['steps']}"]
    for check in checks:
        if check["passed"]:
            continue
        observed = {k: v for k, v in check["observed"].items() if k in check["expect"] or k == "t"}
        lines.append(f"  at t={check['t']} s expected {check['expect']} but observed {observed}")
    if frozen:
        lines.append(f"  The firmware stopped responding ({frozen}).")
    return "\n".join(lines)[:2500]


def run_agent(task: Task, llm: LLM, config: AgentConfig, work_dir: Path) -> dict[str, Any]:
    trajectory: dict[str, Any] = {
        "task_id": task.id, "config": asdict(config), "llm": llm.settings(), "events": [],
        "started": time.time(),
    }
    events = trajectory["events"]
    suite: IntentionSuite | None = None
    gen_messages = generation_messages(task, config.knowledge)

    if config.intention:
        messages = intention_messages(gen_messages)
        completion = llm.complete(messages)
        events.append(_llm_event("intention", messages, completion))
        suite = parse_suite(completion.text, task)
        events.append({"type": "intention_suite", "tests": suite.tests, "errors": suite.errors})

    candidates: list[dict[str, Any]] = []
    messages = gen_messages
    for attempt in range(1, config.max_attempts + 1):
        completion = llm.complete(messages)
        events.append(_llm_event("generate" if attempt == 1 else "repair", messages, completion))
        code = extract_code(completion.text)
        report = verify(task, code, suite, work_dir)
        report["attempt"] = attempt
        report["code_sha256"] = hashlib.sha256(code.encode()).hexdigest() if code else None
        events.append(report)
        n_pass = sum(t["passed"] for t in report["tests"])
        candidates.append({"attempt": attempt, "code": code, "compiled": report["compiled"],
                           "tests_passed": n_pass, "failures": len(report["failures"])})
        if not report["failures"] or not config.repair or attempt == config.max_attempts:
            break
        feedback = "\n\n".join(report["failures"])
        messages = gen_messages + [
            {"role": "assistant", "content": completion.text},
            {"role": "user", "content": (
                "The code above was compiled and run in a circuit simulator and failed verification:\n\n"
                f"{feedback}\n\nFix the problems and return the complete corrected program in a single "
                "```arduino code block."
            )},
        ]
    best = max(candidates, key=lambda c: (c["code"] is not None, c["compiled"], c["tests_passed"], -c["failures"], c["attempt"]))
    trajectory.update(
        final_code=best["code"], final_attempt=best["attempt"], attempts=len(candidates),
        self_verified=bool(candidates[best["attempt"] - 1]["failures"] == 0),
        llm_calls=sum(e["type"] == "llm" for e in events),
        prompt_tokens=sum(e.get("prompt_tokens") or 0 for e in events if e["type"] == "llm"),
        output_tokens=sum(e.get("output_tokens") or 0 for e in events if e["type"] == "llm"),
        thought_tokens=sum(e.get("thought_tokens") or 0 for e in events if e["type"] == "llm"),
        llm_latency_s=round(sum(e.get("latency_s") or 0 for e in events if e["type"] == "llm"), 3),
        finished=time.time(),
    )
    return trajectory
