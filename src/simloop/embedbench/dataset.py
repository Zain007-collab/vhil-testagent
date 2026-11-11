"""Load pinned EmbedBench tasks, build base-paper prompts, and extract code."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from simloop.embedbench import base_prompt

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "data" / "embedbench" / "EmbedBench.json"
SPLIT = ROOT / "data" / "splits" / "embedbench-v1.json"
DATASET_SHA256 = "5d49f503db84f1a42630c5ae0baa84ff1af74d35ab226ed31315b185bde60d41"
PLATFORM = "Arduino Mega"
SYSTEM_PROMPT = "You are an expert in embeded system design."  # verbatim, including the typo
HARDWARE_INDEX = {
    "led": 0, "pushbutton": 1, "rgb-led": 2, "7segment": 3, "led-bar-graph": 4,
    "slide-potentiometer": 5, "resistor": 6, "74hc595": 7, "servo": 8,
}


@dataclass(frozen=True)
class Task:
    id: int
    problem: str
    diagram: dict
    golden_sketch: str
    tests: tuple[str, ...]

    @property
    def components(self) -> list[dict]:
        return base_prompt.get_hardwares(self.diagram)

    @property
    def hardware_lst(self) -> list[int]:
        counts = [0] * 9
        for part in self.diagram["parts"]:
            kind = part["type"].replace("wokwi-", "")
            if kind in HARDWARE_INDEX:
                counts[HARDWARE_INDEX[kind]] += 1
        return counts


@lru_cache(maxsize=1)
def load_tasks() -> dict[int, Task]:
    raw = DATASET.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != DATASET_SHA256:
        raise ValueError(f"EmbedBench checksum mismatch: {digest}")
    tasks = {}
    for row in json.loads(raw):
        diagram = ast.literal_eval(row["diagram"])[PLATFORM]
        tasks[row["id"]] = Task(row["id"], row["problem"], diagram, row["sketch"], tuple(row["test"]))
    return tasks


@lru_cache(maxsize=1)
def load_split() -> dict[str, list[int]]:
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    if split.get("dataset_sha256") != DATASET_SHA256:
        raise ValueError("Split was created for a different dataset revision")
    return {"development": list(split["development"]), "test": list(split["test"])}


def base_paper_prompt(task: Task) -> list[dict[str, str]]:
    """Setting 1 (with connections) messages exactly as in the base paper's infer.py."""
    prompt = base_prompt.generate_prompt(task.problem, task.diagram, task.hardware_lst, "with_connection", PLATFORM)
    prompt = prompt.replace("uno", "mega")
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]


_FENCE = re.compile(r"```(arduino|cpp|c\+\+|ino|c)?[ \t]*\n(.*?)```", re.S | re.I)


def extract_code(response: str) -> str | None:
    """Code from a model response: the last ```arduino block, else the last fenced block.

    Matches the base paper's extract_code(response, ..., "arduino") for the
    common case, with a fallback for other fence languages.
    """
    text = response.split("</think>")[-1]
    blocks = _FENCE.findall(text)
    if not blocks and text.count("```") % 2 == 1:
        blocks = _FENCE.findall(text + "```")
    if not blocks:
        return None
    arduino = [code for lang, code in blocks if lang.lower() == "arduino"]
    code = (arduino or [code for _, code in blocks])[-1]
    return code.strip("\n") + "\n" if code.strip() else None
