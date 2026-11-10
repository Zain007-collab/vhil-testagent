"""Conservative local repair for a narrow literal-delay blink pattern."""

import re
from pathlib import Path


class BlinkDelayRepair:
    """Supply one sketch, then optionally repair two identical literal delays."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._source: str | None = None
        self._attempted = False

    def next_candidate(self, feedback: str | None) -> str | None:
        if self._source is None:
            if feedback is not None:
                raise ValueError("Initial candidate cannot have prior feedback")
            self._source = self.path.read_text(encoding="utf-8")
            return self._source
        if self._attempted:
            return None
        self._attempted = True
        if not feedback or not re.fullmatch(r"dwell interval \d+ outside tolerance: \d+ us", feedback):
            return None
        pattern = re.compile(r"(?m)^[ \t]*delay[ \t]*\([ \t]*(\d+)[ \t]*\)[ \t]*;[ \t]*$")
        matches = list(pattern.finditer(self._source))
        if len(matches) != 2 or len(re.findall(r"\bdelay\s*\(", self._source)) != 2:
            return None
        if matches[0].group(1) != matches[1].group(1) or int(matches[0].group(1)) == 500:
            return None
        updated = self._source
        for match in reversed(matches):
            start, end = match.span(1)
            updated = updated[:start] + "500" + updated[end:]
        return updated
