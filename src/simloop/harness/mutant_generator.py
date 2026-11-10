"""Mutant Generator for Embedded Firmware — Muhammad Asif (23I-0648).

Section B.8 & Gap 2: Generates synthetic code mutants to measure test suite quality
and evaluate the false-green rate. Implements the 5 mutation operators defined in the proposal:
1. Constant Change: alter numerical literals (timing, loop bounds, pin numbers).
2. Boundary Shift: change relational operators (< to <=, > to >=).
3. Delay Removal: comment out or bypass blocking/FreeRTOS delays.
4. Pin Swap: exchange two GPIO pin assignments.
5. Debounce Removal: bypass software debounce condition checks.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class FirmwareMutant(NamedTuple):
    mutant_id: str
    operator: str
    description: str
    mutated_code: str


def apply_constant_change(code: str) -> list[FirmwareMutant]:
    """Operator 1: Mutate numerical constants."""
    mutants = []
    matches = list(re.finditer(r"\b(1000|500|2000|100)\b", code))
    for i, m in enumerate(matches[:2]):
        orig = m.group(1)
        replacement = str(int(orig) // 2)
        mutated = code[:m.start()] + replacement + code[m.end():]
        mutants.append(
            FirmwareMutant(
                mutant_id=f"MUT_CONST_{i+1}",
                operator="constant_change",
                description=f"Altered timing constant {orig} -> {replacement}",
                mutated_code=mutated
            )
        )
    return mutants


def apply_boundary_shift(code: str) -> list[FirmwareMutant]:
    """Operator 2: Mutate boundary conditionals (< -> <=, >= -> >)."""
    mutants = []
    if " < " in code:
        mutated = code.replace(" < ", " <= ", 1)
        mutants.append(
            FirmwareMutant(
                mutant_id="MUT_BOUND_1",
                operator="boundary_shift",
                description="Shifted boundary condition: '<' to '<='",
                mutated_code=mutated
            )
        )
    elif " > " in code:
        mutated = code.replace(" > ", " >= ", 1)
        mutants.append(
            FirmwareMutant(
                mutant_id="MUT_BOUND_1",
                operator="boundary_shift",
                description="Shifted boundary condition: '>' to '>='",
                mutated_code=mutated
            )
        )
    return mutants


def apply_delay_removal(code: str) -> list[FirmwareMutant]:
    """Operator 3: Remove delay statements to simulate timing faults."""
    mutants = []
    for pattern, name in [(r"vTaskDelay\([^;]+\);", "vTaskDelay"), (r"delay\([^;]+\);", "delay")]:
        match = re.search(pattern, code)
        if match:
            mutated = code[:match.start()] + f"/* REMOVED: {match.group(0)} */" + code[match.end():]
            mutants.append(
                FirmwareMutant(
                    mutant_id=f"MUT_DELAY_{name}",
                    operator="delay_removal",
                    description=f"Commented out timing delay {name}()",
                    mutated_code=mutated
                )
            )
            break
    return mutants


def apply_debounce_removal(code: str) -> list[FirmwareMutant]:
    """Operator 5: Bypass a time-based software debounce guard."""
    pattern = re.compile(
        r"(?m)^(?P<indent>[ \t]*)if\s*\("
        r"(?=[^\n]*(?:\bmillis\s*\(|\bDEBOUNCE\b))"
        r"[^\n]*\)\s*\{"
    )
    match = pattern.search(code)
    if not match:
        return []

    mutated = (
        code[:match.start()]
        + f"{match.group('indent')}if (true) {{"
        + code[match.end():]
    )
    return [
        FirmwareMutant(
            mutant_id="MUT_DEBOUNCE_1",
            operator="debounce_removal",
            description="Bypassed a time-based debounce condition",
            mutated_code=mutated,
        )
    ]


def apply_pin_swap(code: str) -> list[FirmwareMutant]:
    """Operator 4: Swap two pin identifiers to simulate incorrect hardware mapping."""
    mutants = []
    pin_match = list(re.finditer(r"GPIO_NUM_(\d+)|PIN_(\w+)", code))
    if len(pin_match) >= 2:
        p1, p2 = pin_match[0], pin_match[1]
        s1, s2 = p1.group(0), p2.group(0)
        # Swap first and second pin occurrences
        mutated = code[:p1.start()] + s2 + code[p1.end():p2.start()] + s1 + code[p2.end():]
        mutants.append(
            FirmwareMutant(
                mutant_id="MUT_PIN_SWAP_1",
                operator="pin_swap",
                description=f"Swapped hardware pin definitions: {s1} <-> {s2}",
                mutated_code=mutated
            )
        )
    return mutants


def generate_mutants(source_code: str) -> list[FirmwareMutant]:
    """Generate a suite of mutants using all 5 operators."""
    mutants: list[FirmwareMutant] = []
    mutants.extend(apply_constant_change(source_code))
    mutants.extend(apply_boundary_shift(source_code))
    mutants.extend(apply_delay_removal(source_code))
    mutants.extend(apply_pin_swap(source_code))
    mutants.extend(apply_debounce_removal(source_code))
    return mutants
