"""Calibrate executable EmbedBench checks against the base paper's Wokwi verdicts.

The dataset's test descriptions summarise unreleased test scripts, and their
times and values are often inexact. The base paper did release, for 10 models
plus a retrieval variant, the generated programs and per-test Wokwi verdicts
(Setting 1, with connections). Calibration:

1. traces every labelled program and the golden sketch in vHIL, under the
   task's input plan (plans.py) or, for tasks without inputs, as one timeline;
2. for each test, considers every check time at which the golden state of the
   described components is stable, uses that golden state as the expected
   value, and keeps the time whose predictions best agree with the verdicts
   (ties broken by the description's nominal time or a 0.5 s settle);
3. reports leave-one-model-out agreement, i.e. how well the reconstructed
   checks predict Wokwi verdicts for a model not used to fit them.

The result is written to data/embedbench/scenarios.json and used by
scenarios.scenario_for(). Our own agent's outputs are never used here.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterable

import httpx

from simloop.embedbench.dataset import ROOT, Task, extract_code, load_tasks
from simloop.embedbench.description import parse_test, test_time
from simloop.embedbench.plans import plan_for
from simloop.embedbench.scenario import (
    LED_ON_THRESHOLD, RGB_TOLERANCE, SERVO_TOLERANCE_DEG, Click, ClickLit, Pot, Press, Release, Wait, click_lit,
)
from simloop.vhil.netlist import build_circuit
from simloop.vhil.simulator import SEVSEG_CHARS, Simulation
from simloop.vhil.sketch import SketchBuildError, build_sketch, runtime_library

BASE_REPO = "icip-cas/EmbedAgent"
BASE_COMMIT = "877bae655797d01180b562a673a4dfdaaddbadd6"
BASE_MODELS = (
    "DeepSeek-R1-Distill-Llama-70B", "DeepSeek-R1-Distill-Qwen-32B", "Llama-3.3-70B-Instruct", "QwQ-32B",
    "Qwen2.5-32B-Instruct", "R1-retrieval", "claude-3.7-sonnet", "deepseek-chat", "deepseek-reasoner",
    "o3-mini", "starcoder2-15b",
)
BASE_DIR = ROOT / "data" / "base_paper"
SCENARIOS_PATH = ROOT / "data" / "embedbench" / "scenarios.json"
STEP_S = 0.05
STABLE_RADIUS = 4          # golden state must hold for +/- 0.2 s around a check
SETTLE_PRIOR_S = 0.5
OUTPUT_TYPES = {"led", "rgb-led", "7segment", "led-bar-graph", "servo"}


# ------------------------------------------------------------------ inputs

def fetch_base_results(dest: Path = BASE_DIR) -> dict[str, str]:
    """Download Setting-1 outputs and verdicts at the pinned commit; return SHA-256 per file."""
    hashes = {}
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        for model in BASE_MODELS:
            for name in ("with_connection.json", "with_connection_eval.jsonl"):
                path = dest / model / name
                if not path.exists():
                    url = f"https://raw.githubusercontent.com/{BASE_REPO}/{BASE_COMMIT}/eval/infer_results/{model}/{name}"
                    response = client.get(url)
                    response.raise_for_status()
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(response.content)
                hashes[f"{model}/{name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def build_corpus(base_dir: Path = BASE_DIR) -> list[dict[str, Any]]:
    tasks = load_tasks()
    items = [{"model": "golden", "id": tid, "code": t.golden_sketch, "status": "pass", "msg": [1] * len(t.tests)}
             for tid, t in tasks.items()]
    for model in BASE_MODELS:
        verdicts = {}
        for line in (base_dir / model / "with_connection_eval.jsonl").read_text().splitlines():
            row = json.loads(line)
            verdicts[row["id"]] = row
        for row in json.loads((base_dir / model / "with_connection.json").read_text()):
            verdict = verdicts.get(row["id"])
            if verdict is None:
                continue
            items.append({
                "model": model, "id": row["id"], "code": extract_code(row.get("response") or ""),
                "status": verdict["status"], "msg": verdict["msg"] if verdict["status"] != "error" else None,
            })
    return items


def has_inputs(task: Task) -> bool:
    return any(p["type"] in ("wokwi-pushbutton", "wokwi-slide-potentiometer") for p in task.diagram["parts"])


def output_types(task: Task) -> dict[str, str]:
    return {p["id"]: p["type"].replace("wokwi-", "") for p in task.diagram["parts"]
            if p["type"].replace("wokwi-", "") in OUTPUT_TYPES}


# ------------------------------------------------------------------ tracing

def observe(sim: Simulation) -> dict[str, Any]:
    snap = sim.snapshot()
    obs: dict[str, Any] = {}
    for comp in sim.circuit.components.values():
        if comp.type == "led":
            obs[comp.id] = round(sim.led(comp.id, snap), 3)
        elif comp.type == "rgb-led":
            obs[comp.id] = [round(v, 3) for v in sim.rgb(comp.id, snap)]
        elif comp.type == "7segment":
            obs[comp.id] = "".join(map(str, sim.segments(comp.id, snap)))
        elif comp.type == "led-bar-graph":
            obs[comp.id] = [round(v, 3) for v in sim.bargraph(comp.id, snap)]
        elif comp.type == "servo":
            angle = sim.servo(comp.id, snap)
            obs[comp.id] = None if angle is None else round(angle, 2)
    return obs


def _horizon(task: Task) -> float:
    times = [test_time(parse_test(t) or {}) for t in task.tests]
    return max([t for t in times if t is not None], default=10.0) + 4.0


def apply_action(sim: Simulation, action) -> None:
    if isinstance(action, Click):
        for k in range(action.times):
            if k:
                sim.wait(action.gap_s)
            sim.click(action.button, action.hold_s)
    elif isinstance(action, Pot):
        sim.set_pot(action.pot, action.value)
    elif isinstance(action, Press):
        sim.press(action.button)
    elif isinstance(action, Release):
        sim.release(action.button)
    elif isinstance(action, Wait):
        sim.wait(action.seconds)
    elif isinstance(action, ClickLit):
        click_lit(sim, action)
    else:
        raise TypeError(action)


def trace_program(item: dict[str, Any]) -> dict[str, Any]:
    task = load_tasks()[item["id"]]
    circuit = build_circuit(task.diagram)
    if not item.get("code"):
        return {"build_error": "no code"}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            firmware = build_sketch(item["code"], Path(tmp))
        except SketchBuildError as exc:
            return {"build_error": exc.diagnostics[:2000]}
        with Simulation(firmware.binary, circuit, wall_timeout_s=15) as sim:
            if not has_inputs(task):
                samples, k, horizon = [], 0, _horizon(task)
                while k * STEP_S <= horizon + 1e-9:
                    sim.run_until(k * STEP_S)
                    samples.append(observe(sim))
                    k += 1
                return {"timeline": samples, "serial": sim.serial_log, "frozen": sim.frozen}
            segments = []
            for seg in plan_for(task):
                sim.run_until(seg.start_s)
                for action in seg.actions:
                    apply_action(sim, action)
                base = sim.now_us / 1e6
                samples, k = [], 0
                while k * STEP_S <= seg.window_s + 1e-9:
                    sim.run_until(base + k * STEP_S)
                    samples.append(observe(sim))
                    k += 1
                segments.append({"case": seg.case, "base": round(base, 3), "samples": samples, "serial": sim.serial_log})
            return {"segments": segments, "frozen": sim.frozen}


def trace_corpus(items: list[dict[str, Any]], out_path: Path, workers: int = 6) -> None:
    runtime_library()
    done = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            row = json.loads(line)
            done.add((row["model"], row["id"]))
    todo = [i for i in items if (i["model"], i["id"]) not in done]
    with ProcessPoolExecutor(max_workers=workers) as pool, out_path.open("a") as out:
        futures = {pool.submit(trace_program, i): i for i in todo}
        for fut in as_completed(futures):
            item = futures[fut]
            try:
                result = fut.result()
            except Exception as exc:  # recorded, never silently dropped
                result = {"harness_error": repr(exc)}
            out.write(json.dumps({"model": item["model"], "id": item["id"], **result}) + "\n")
            out.flush()


# ------------------------------------------------------------------ matching

def expected_from(kind: str, observed: Any) -> Any:
    if kind == "led":
        return "on" if observed >= LED_ON_THRESHOLD else "off"
    if kind == "rgb-led":
        return tuple(round(v, 3) for v in observed)
    if kind == "7segment":
        char = SEVSEG_CHARS.get(tuple(int(x) for x in observed[:7]))
        return None if char is None else char + ("." if observed[7] == "1" else "")
    if kind == "led-bar-graph":
        return [1 if v >= LED_ON_THRESHOLD else 0 for v in observed]
    if kind == "servo":
        return observed
    raise KeyError(kind)


def matches(kind: str, observed: Any, expected: Any) -> bool:
    if kind == "led":
        return (observed >= LED_ON_THRESHOLD) == (expected == "on")
    if kind == "rgb-led":
        return all(abs(o - e) <= RGB_TOLERANCE for o, e in zip(observed, expected))
    if kind == "7segment":
        return expected_from(kind, observed) == expected
    if kind == "led-bar-graph":
        return expected_from(kind, observed) == list(expected)
    if kind == "servo":
        return observed is not None and expected is not None and abs(observed - expected) <= SERVO_TOLERANCE_DEG
    raise KeyError(kind)


def norm_serial(text: str) -> str:
    return "\n".join(line.strip() for line in text.replace("\r", "").strip().splitlines())


def _uses_serial(task: Task, case: int) -> bool:
    test = parse_test(task.tests[case - 1]) or {}
    state = test.get("state", test)
    return isinstance(state, dict) and "serial" in state


def _components(task: Task, named: Iterable[str]) -> dict[str, str]:
    outputs = output_types(task)
    chosen = {c: outputs[c] for c in named if c in outputs}
    return chosen or outputs


# ------------------------------------------------------------------ fitting

def _stable(samples: list[dict], idx: int, comps: dict[str, str]) -> bool:
    ref = {c: expected_from(k, samples[idx][c]) for c, k in comps.items()}
    lo, hi = max(0, idx - STABLE_RADIUS), min(len(samples) - 1, idx + STABLE_RADIUS)
    return all({c: expected_from(k, samples[j][c]) for c, k in comps.items()} == ref for j in range(lo, hi + 1))


def _samples(row: dict[str, Any], segment: int | None) -> tuple[list[dict], str] | None:
    if segment is None:
        return (row["timeline"], row.get("serial", "")) if "timeline" in row else None
    if "segments" not in row:
        return None
    seg = row["segments"][segment]
    return seg["samples"], seg["serial"]


def predict(row: dict[str, Any], segment: int | None, idx: int, comps: dict[str, str],
            expect: dict[str, Any], serial: str | None) -> int | None:
    data = _samples(row, segment)
    if data is None:
        return 0  # did not build: every test fails
    samples, serial_log = data
    if idx >= len(samples):
        return None
    for c, k in comps.items():
        if not matches(k, samples[idx][c], expect[c]):
            return 0
    if serial is not None and norm_serial(serial_log) != serial:
        return 0
    return 1


def fit_check(golden: dict, rows: list[tuple[dict, int]], segment: int | None, comps: dict[str, str],
              serial: str | None, nominal_abs: float | None) -> dict[str, Any] | None:
    """rows: (trace row, label) pairs for the test being fitted."""
    samples, _ = _samples(golden, segment)
    base = golden["segments"][segment]["base"] if segment is not None else 0.0
    best = None
    for idx in range(len(samples)):
        expect = {c: expected_from(k, samples[idx][c]) for c, k in comps.items()}
        if any(v is None for v in expect.values()) or (comps and not _stable(samples, idx, comps)):
            continue
        agree = n = 0
        for row, label in rows:
            p = predict(row, segment, idx, comps, expect, serial)
            if p is not None:
                n += 1
                agree += p == label
        t_abs = base + idx * STEP_S
        prior = -abs(t_abs - nominal_abs) if nominal_abs is not None else -abs(idx * STEP_S - SETTLE_PRIOR_S)
        if best is None or (agree, prior) > best[0]:
            best = ((agree, prior), {"index": idx, "t": round(t_abs, 3), "offset": round(idx * STEP_S, 3),
                                     "expect": expect, "agree": agree, "n": n})
    return None if best is None else best[1]


def _case_alignment(n_tests: int, n_labels: int) -> list[list[int | None]]:
    """Candidate maps from description tests to verdict positions (one test may be absent)."""
    if n_labels == n_tests:
        return [list(range(n_tests))]
    if n_labels == n_tests - 1:
        options = []
        for dropped in range(n_tests):
            mapping, pos = [], 0
            for i in range(n_tests):
                mapping.append(None if i == dropped else pos)
                pos += i != dropped
            options.append(mapping)
        return options
    return []


def calibrate_task(task: Task, rows: list[dict[str, Any]], corpus: dict, exclude_model: str | None = None
                   ) -> dict[str, Any] | None:
    golden = next((r for r in rows if r["model"] == "golden" and ("timeline" in r or "segments" in r)), None)
    if golden is None:
        return None
    labelled = [r for r in rows if r["model"] not in ("golden", exclude_model)
                and corpus[(r["model"], r["id"])]["msg"] is not None]
    n_tests = len(task.tests)
    label_lengths = Counter(len(corpus[(r["model"], r["id"])]["msg"]) for r in labelled)
    n_labels = label_lengths.most_common(1)[0][0] if label_lengths else n_tests
    plan = plan_for(task) if has_inputs(task) else None
    best = None
    for mapping in _case_alignment(n_tests, n_labels) or [list(range(n_tests))]:
        checks, total = [], 0
        for i in range(n_tests):
            pos = mapping[i]
            if pos is None:
                checks.append(None)
                continue
            usable = [(r, corpus[(r["model"], r["id"])]["msg"][pos]) for r in labelled
                      if len(corpus[(r["model"], r["id"])]["msg"]) == n_labels]
            test = parse_test(task.tests[i]) or {}
            nominal = test_time(test)
            if plan is None:
                named = [k for k in (test.get("state") or test) if isinstance(k, str)]
                comps = _components(task, named)
                serial = None
                fitted = fit_check(golden, usable, None, comps, serial, nominal)
            else:
                seg = plan[i]
                comps = _components(task, seg.components)
                serial = norm_serial(golden["segments"][i]["serial"]) if _uses_serial(task, seg.case) else None
                fitted = fit_check(golden, usable, i, comps, serial, nominal)
            if fitted is None:
                checks.append({"case": pos + 1, "segment": i if plan else None, "unfit": True})
                continue
            total += fitted["agree"]
            checks.append({"case": pos + 1, "segment": i if plan else None, "components": comps,
                           "serial": serial, **fitted})
        if best is None or total > best[0]:
            best = (total, mapping, checks)
    _, mapping, checks = best
    return {"task_id": task.id, "mode": "plan" if plan else "timeline", "n_cases": n_labels,
            "mapping": mapping, "checks": checks}


def scenario_spec(task: Task, fitted: dict[str, Any]) -> dict[str, Any]:
    """Serializable scenario: plan segments with their fitted checks, or timeline checks."""
    def enc(v):
        return list(v) if isinstance(v, tuple) else v
    spec = {"task_id": task.id, "mode": fitted["mode"], "n_cases": fitted["n_cases"], "segments": [], "checks": []}
    if fitted["mode"] == "timeline":
        for c in fitted["checks"]:
            if c and not c.get("unfit"):
                spec["checks"].append({"case": c["case"], "t": c["t"],
                                       "expect": {cid: [c["components"][cid], enc(v)] for cid, v in c["expect"].items()}})
        spec["checks"].sort(key=lambda c: c["t"])
        return spec
    for seg, c in zip(plan_for(task), fitted["checks"]):
        entry = {"start_s": seg.start_s, "window_s": seg.window_s, "actions": [_action(a) for a in seg.actions], "check": None}
        if c and not c.get("unfit"):
            entry["check"] = {"case": c["case"], "offset": c["offset"], "serial": c["serial"],
                              "expect": {cid: [c["components"][cid], enc(v)] for cid, v in c["expect"].items()}}
        spec["segments"].append(entry)
    return spec


def _action(a) -> dict[str, Any]:
    return {"type": type(a).__name__, **asdict(a)}


# ------------------------------------------------------------------ report

def agreement_report(traces: list[dict], corpus: dict, tasks: dict[int, Task]) -> tuple[dict, dict]:
    by_task: dict[int, list] = defaultdict(list)
    for row in traces:
        by_task[row["id"]].append(row)
    models = sorted({r["model"] for r in traces} - {"golden"})
    specs, per_model = {}, defaultdict(Counter)
    for tid, rows in sorted(by_task.items()):
        task = tasks[tid]
        fitted = calibrate_task(task, rows, corpus)
        if fitted is None:
            continue
        specs[tid] = scenario_spec(task, fitted)
        for m in models:
            held = next((r for r in rows if r["model"] == m), None)
            labels = corpus.get((m, tid), {}).get("msg")
            if held is None or labels is None or len(labels) != fitted["n_cases"]:
                continue
            cv = calibrate_task(task, rows, corpus, exclude_model=m)
            preds = []
            for c in cv["checks"]:
                if not c or c.get("unfit"):
                    continue
                p = predict(held, c["segment"], c["index"], c["components"], c["expect"], c["serial"])
                if p is None:
                    continue
                preds.append((c["case"], p))
                per_model[m]["tests"] += 1
                per_model[m]["test_agree"] += p == labels[c["case"] - 1]
            task_pred = int(len(preds) == fitted["n_cases"] and all(p for _, p in preds))
            task_label = int(all(labels))
            per_model[m]["tasks"] += 1
            per_model[m]["task_agree"] += task_pred == task_label
            per_model[m][f"pred{task_pred}_wokwi{task_label}"] += 1
    total = Counter()
    for c in per_model.values():
        total.update(c)
    report = {
        "method": "leave-one-model-out: checks refit without the held-out model, then used to predict its Wokwi verdicts",
        "overall": {**dict(total),
                    "test_agreement": total["test_agree"] / max(1, total["tests"]),
                    "task_agreement": total["task_agree"] / max(1, total["tasks"])},
        "per_model": {m: {**dict(c), "test_agreement": c["test_agree"] / max(1, c["tests"]),
                          "task_agreement": c["task_agree"] / max(1, c["tasks"])} for m, c in per_model.items()},
    }
    return specs, report
