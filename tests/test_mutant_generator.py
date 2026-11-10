import unittest

from simloop.harness.mutant_generator import (
    apply_debounce_removal,
    generate_mutants,
)


class DebounceRemovalTests(unittest.TestCase):
    def test_bypasses_time_based_debounce_guard(self):
        source = """\
void loop() {
    if ((millis() - lastChangeTime) >= DEBOUNCE_MS) {
        ledState = !ledState;
    }
}
"""

        mutants = apply_debounce_removal(source)

        self.assertEqual(len(mutants), 1)
        self.assertEqual(mutants[0].operator, "debounce_removal")
        self.assertIn("if (true) {", mutants[0].mutated_code)
        self.assertNotIn("millis() - lastChangeTime", mutants[0].mutated_code)
        self.assertIn("ledState = !ledState;", mutants[0].mutated_code)

    def test_does_not_mutate_source_without_debounce_guard(self):
        source = """\
void loop() {
    if (buttonPressed) {
        ledState = !ledState;
    }
}
"""

        self.assertEqual(apply_debounce_removal(source), [])

    def test_debounce_operator_is_included_in_mutant_suite(self):
        source = """\
void loop() {
    if ((millis() - lastChangeTime) >= DEBOUNCE_MS) {
        ledState = !ledState;
    }
}
"""

        mutants = generate_mutants(source)

        self.assertIn("debounce_removal", {mutant.operator for mutant in mutants})


if __name__ == "__main__":
    unittest.main()
