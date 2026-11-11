import unittest

from simloop.harness.mutant_generator import (
    apply_debounce_removal,
    apply_pin_swap,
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


class PinSwapTests(unittest.TestCase):
    def test_swaps_two_distinct_arduino_pin_constants(self):
        source = "const int BUTTON_PIN = 2;\nconst int LED_PIN    = 13;\nvoid loop() { digitalRead(BUTTON_PIN); }\n"
        mutants = apply_pin_swap(source)
        self.assertEqual(len(mutants), 1)
        self.assertEqual(mutants[0].operator, "pin_swap")
        self.assertIn("const int BUTTON_PIN = 13;", mutants[0].mutated_code)
        self.assertIn("const int LED_PIN    = 2;", mutants[0].mutated_code)

    def test_swaps_define_pins(self):
        mutants = apply_pin_swap("#define LED_PIN 13\n#define BUTTON_PIN 2\n")
        self.assertEqual(mutants[0].mutated_code, "#define LED_PIN 2\n#define BUTTON_PIN 13\n")

    def test_single_or_identical_pins_produce_no_mutant(self):
        self.assertEqual(apply_pin_swap("const int LED_PIN = 13;\nvoid loop() {}\n"), [])
        self.assertEqual(apply_pin_swap("const int A_PIN = 13;\nconst int B_PIN = 13;\n"), [])
        self.assertEqual(apply_pin_swap("gpio_set_level(GPIO_NUM_4, 1); gpio_set_level(GPIO_NUM_4, 0);"), [])

    def test_esp_gpio_tokens_are_still_swapped(self):
        mutants = apply_pin_swap("int a = GPIO_NUM_12; int b = GPIO_NUM_13;")
        self.assertEqual(mutants[0].mutated_code, "int a = GPIO_NUM_13; int b = GPIO_NUM_12;")


if __name__ == "__main__":
    unittest.main()
