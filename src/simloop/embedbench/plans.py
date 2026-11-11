"""Action plans for EmbedBench tasks.

A plan is one segment per test case: the inputs that case applies, taken from
its description (state fields such as "pressed twice" or "pot1: max", and
relative times such as "after pressing btn2"), followed by an observation
window. During calibration each check is placed inside its window and its
expected state is taken from the golden sketch (see experiments/calibrate_evaluator.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from simloop.embedbench.dataset import Task
from simloop.embedbench.description import parse_test, test_state, test_time
from simloop.embedbench.interpret import ORDINALS, Unsupported, _resolve, button_action, pot_value
from simloop.embedbench.scenario import Click, ClickLit, Pot, Press, Release, Step, Wait

DEFAULT_WINDOW_S = 2.5
ORDINAL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
                 "eighth": 8, "ninth": 9, "tenth": 10}
OUTPUT_TYPES = {"led", "rgb-led", "7segment", "led-bar-graph", "servo"}


@dataclass
class Segment:
    case: int
    start_s: float                       # absolute time at which the actions begin
    actions: list[Step] = field(default_factory=list)
    window_s: float = DEFAULT_WINDOW_S   # observation window after the actions finish
    components: list[str] = field(default_factory=list)  # outputs the description names


def _types(task: Task) -> dict[str, str]:
    return {p["id"]: p["type"].replace("wokwi-", "") for p in task.diagram["parts"]}


def _count(word: str) -> int:
    word = word.lower()
    if word.isdigit():
        return int(word)
    return ORDINALS.get(word) or ORDINAL_WORDS.get(word) or 0


def time_actions(task: Task, text: str, presses: dict[str, int], stated: set[str]) -> tuple[list[Step], float]:
    """Actions and delay implied by a relative time such as 'after pressing btn2'."""
    types = _types(task)
    buttons = [cid for cid, t in types.items() if t == "pushbutton"]
    pots = [cid for cid, t in types.items() if t == "slide-potentiometer"]
    text_l = text.lower()
    actions: list[Step] = []
    delays = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:s\b|sec|second)", text_l)]
    delay = max(delays) if delays else 0.0

    def single_button(name: str | None) -> str | None:
        if name:
            for cid in buttons:
                if cid.lower() == name.lower() or cid.lower() == name.lower().replace("button", "btn"):
                    return cid
        return buttons[0] if len(buttons) == 1 else None

    # "after 6 additional clicks on btn2", "after 8 more button presses", "after 5 button presses"
    match = re.search(r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(more|additional)?\s*"
                      r"(?:button\s+)?(?:press(?:es)?|clicks?)(?:\s+(?:on|of)\s+(\w+))?", text_l)
    ordinal = re.search(r"(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+"
                        r"(?:button\s+)?(?:press|click)", text_l)
    pressing = re.search(r"(?:pressing|press(?:ed)?|clicking)\s+(?:the\s+)?(btn\w*|button\s*\d*|k\d+)", text_l) or \
        re.search(r"\b(button\d+|btn\d+|k\d+)\s+press", text_l)
    if match:
        cid = single_button(match.group(3))
        if cid and cid not in stated:
            n = _count(match.group(1))
            n = n if match.group(2) else n - presses.get(cid, 0)
            if n > 0:
                actions.append(Click(cid, times=n))
                presses[cid] = presses.get(cid, 0) + n
    elif ordinal:
        cid = single_button(None)
        if cid and cid not in stated:
            n = ORDINAL_WORDS[ordinal.group(1)] - presses.get(cid, 0)
            if n > 0:
                actions.append(Click(cid, times=n))
                presses[cid] = presses.get(cid, 0) + n
    elif pressing:
        name = pressing.group(1).replace(" ", "")
        cid = single_button(name if name not in ("button", "btn") else None)
        if cid and cid not in stated:
            actions.append(Click(cid))
            presses[cid] = presses.get(cid, 0) + 1
    pot_move = re.search(r"moving\s+(?:the\s+)?(?:potentiometer|pot\d*|slider)\s+to\s+(\d+(?:\.\d+)?)", text_l)
    if pot_move and len(pots) == 1 and pots[0] not in stated:
        actions.append(Pot(pots[0], pot_value(float(pot_move.group(1))) or 0.0))
    return actions, delay


_COUNT_WORDS = r"(\d+|once|twice|thrice|one|two|three|four|five|six|seven|eight|nine|ten)"


def description_actions(task: Task, text: str, presses: dict[str, int]) -> list[Step]:
    """Button clicks stated only in a test's prose.

    Counts with "more"/"additional" are relative; ordinals ("second button
    press") and plain counts ("three button presses", "pressing btn1 twice")
    are cumulative totals for that button; a bare "pressed" is one click.
    """
    types = _types(task)
    buttons = {cid.lower(): cid for cid, t in types.items() if t == "pushbutton"}
    single = next(iter(buttons.values())) if len(buttons) == 1 else None
    for clause in re.split(r"[.;]|\bwhile\b", text.lower()):
        if not re.search(r"press|click|increment|decrement", clause):
            continue
        if re.search(r"(already|previously)\s+(?:been\s+)?pressed|is\s+not\s+pressed|remains?\s+(?:un)?pressed", clause):
            continue
        mention = re.search(r"\b(btn\s*\d+|button\s*\d+|k\d+)\b", clause)
        if mention:
            cid = buttons.get(mention.group(1).replace(" ", "").replace("button", "btn")) or single
        else:
            cid = single if re.search(r"\bbutton\b", clause) else None
        if cid is None:
            continue
        done = presses.get(cid, 0)
        rel = re.search(_COUNT_WORDS + r"\s+(?:more|additional)\b", clause)
        ordinal = re.search(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+(?:button\s+)?(?:press|click)", clause)
        plain = re.search(_COUNT_WORDS + r"\s+(?:button\s+)?(?:presses|clicks|increments|decrements|times)\b", clause)
        adverb = re.search(r"\b(once|twice|thrice)\b", clause)
        if rel:
            n = _count(rel.group(1))
        elif ordinal:
            n = ORDINAL_WORDS[ordinal.group(1)] - done
        elif plain or adverb:
            word = (plain or adverb).group(1)
            total = {"once": 1, "twice": 2, "thrice": 3}.get(word) or _count(word)
            n = total - done
        else:
            n = 1
        if n <= 0:
            return []
        presses[cid] = done + n
        return [Click(cid, times=n)]
    return []


def draft_plan(task: Task, click_gap_s: float = 0.15) -> list[Segment]:
    segments: list[Segment] = []
    presses: dict[str, int] = {}
    last_pressed: set[str] = set()   # buttons whose previous description said "pressed"
    previous_time = 0.0
    clock = 0.0
    for index, text in enumerate(task.tests, 1):
        test = parse_test(text)
        if test is None:
            raise Unsupported(f"test {index} is not parseable")
        nominal = test_time(test)
        raw_time = test.get("time")
        actions: list[Step] = []
        outputs: list[str] = []
        stated: set[str] = set()
        now_pressed: set[str] = set()
        for key, value in test_state(test).items():
            pairs = [(k, v) for k, v in value.items()] if isinstance(value, dict) else [(key, value)]
            for k, v in pairs:
                for cid, kind in _resolve(task, k):
                    if kind == "slide-potentiometer":
                        stated.add(cid)
                        pv = pot_value(v)
                        if pv is not None:
                            actions.append(Pot(cid, pv))
                    elif kind == "pushbutton":
                        stated.add(cid)
                        action = button_action(v)
                        if action is None:
                            continue
                        if action == ("click", 1) and cid in last_pressed:
                            now_pressed.add(cid)
                            continue  # the same "pressed" state carried into a later test
                        if action[0] == "click":
                            now_pressed.add(cid)
                        if action[0] == "hold":
                            actions += [Press(cid), Wait(action[1]), Release(cid)]
                            presses[cid] = presses.get(cid, 0) + 1
                        else:
                            n = int(action[1] - presses.get(cid, 0)) if action[0] == "total" else int(action[1])
                            if n > 0:
                                actions.append(Click(cid, times=n, gap_s=click_gap_s))
                                presses[cid] = presses.get(cid, 0) + n
                    elif kind in OUTPUT_TYPES:
                        outputs.append(cid)
        last_pressed = now_pressed
        # Inputs are set before buttons are pressed.
        actions = [a for a in actions if isinstance(a, Pot)] + [a for a in actions if not isinstance(a, Pot)]
        delay = 0.0
        if nominal is None and isinstance(raw_time, str):
            extra, delay = time_actions(task, raw_time, presses, stated)
            actions = extra + actions
        has_buttons = any(t == "pushbutton" for t in _types(task).values())
        if has_buttons and not any(isinstance(a, (Click, Press)) for a in actions) and not any(
                _types(task).get(c) == "pushbutton" for c in stated):
            actions += description_actions(task, str(test.get("description", "")), presses)
        if nominal is not None:
            start = previous_time
            window = max(0.5, nominal - start + 1.0)
            previous_time = nominal
        else:
            start = clock
            window = max(DEFAULT_WINDOW_S, delay + 1.5)
        segments.append(Segment(index, start, actions, window, outputs))
        clock = start + action_duration(actions, click_gap_s) + window
        if nominal is None:
            previous_time = clock
    return segments


def action_duration(actions: list[Step], click_gap_s: float = 0.15) -> float:
    total = 0.0
    for a in actions:
        if isinstance(a, Click):
            total += a.times * a.hold_s + (a.times - 1) * a.gap_s
        elif isinstance(a, ClickLit):
            total += 0.15
        elif isinstance(a, Wait):
            total += a.seconds
    return total


def plan_task0(task: Task) -> list[Segment]:
    """Reaction game: press the button matching the randomly lit LED."""
    pairs = {"led_red": "btn_stop", "led_yellow": "btn_back", "led_green": "btn_forward"}
    right, wrong = ClickLit(pairs), ClickLit(pairs, wrong=True)
    return [
        Segment(1, 0.0, [], 3.5, ["led_red", "led_yellow", "led_green", "sevseg1"]),
        Segment(2, 4.0, [right], 2.0, ["led_red", "led_yellow", "led_green", "sevseg1"]),
        Segment(3, 6.5, [], 7.5, []),
        Segment(4, 14.5, [wrong, Wait(0.4), wrong, Wait(0.4), right], 2.0, ["led_red", "led_yellow", "led_green", "sevseg1"]),
        Segment(5, 17.5, [Wait(0.6), right, Wait(0.6), Wait(0.6), right], 4.0, ["sevseg1"]),
    ]


def plan_task3(task: Task) -> list[Segment]:
    """RGB cycling with hold/resume/off buttons, in the order the test descriptions use."""
    return [
        Segment(1, 0.0, [], 2.0, ["led1"]),
        Segment(2, 2.0, [Click("k3")], 2.0, ["led1"]),
        Segment(3, 4.5, [Click("k2")], 3.0, ["led1"]),
        Segment(4, 8.0, [Click("k1")], 3.0, ["led1"]),
    ]


MANUAL_PLANS = {0: plan_task0, 3: plan_task3}


def plan_for(task: Task) -> list[Segment]:
    if task.id in MANUAL_PLANS:
        return MANUAL_PLANS[task.id](task)
    return draft_plan(task)
