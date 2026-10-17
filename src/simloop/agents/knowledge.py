"""Knowledge Retrieval Agent — Muhammad Asif (23I-0648).

Section B.8 & Gap 3: Retrieves version-pinned SDK documentation, platform headers,
pinout constraints, and driver snippets to eliminate hallucinated or mismatched APIs.
Directly targets the 41.9% ESP-IDF syntax error rate identified in the EmbedAgent base paper.
"""

from __future__ import annotations

import logging
from typing import Any
from simloop.state import AgentState, Platform

logger = logging.getLogger(__name__)

# Pinned Knowledge Base Repository
PINNED_SDK_DOCS: dict[str, dict[str, Any]] = {
    Platform.ESP32.value: {
        "version": "ESP-IDF v5.1.2 (LTS)",
        "headers": [
            "#include <stdio.h>",
            "#include \"freertos/FreeRTOS.h\"",
            "#include \"freertos/task.h\"",
            "#include \"driver/gpio.h\"",
            "#include \"esp_log.h\"",
        ],
        "api_references": {
            "gpio_config": (
                "gpio_config_t io_conf = {\n"
                "    .pin_bit_mask = (1ULL << GPIO_NUM_4),\n"
                "    .mode = GPIO_MODE_OUTPUT,\n"
                "    .pull_up_en = GPIO_PULLUP_DISABLE,\n"
                "    .pull_down_en = GPIO_PULLDOWN_DISABLE,\n"
                "    .intr_type = GPIO_INTR_DISABLE\n"
                "};\n"
                "gpio_config(&io_conf);"
            ),
            "gpio_set_level": "esp_err_t gpio_set_level(gpio_num_t gpio_num, uint32_t level);",
            "gpio_get_level": "int gpio_get_level(gpio_num_t gpio_num);",
            "vTaskDelay": "vTaskDelay(pdMS_TO_TICKS(1000)); // Delay for 1 second",
        },
        "gotchas": [
            "Use gpio_reset_pin(pin) before reconfiguring default JTAG/UART pins.",
            "Never use Arduino-style delay() or pinMode() in raw ESP-IDF C projects.",
            "Ensure GPIO_NUM_X enum is used, not bare integer constants.",
        ],
    },
    Platform.AVR_ATMEGA328P.value: {
        "version": "Arduino Core AVR v1.8.6 / avr-gcc 7.3.0",
        "headers": ["#include <Arduino.h>"],
        "api_references": {
            "pinMode": "void pinMode(uint8_t pin, uint8_t mode); // INPUT, OUTPUT, INPUT_PULLUP",
            "digitalWrite": "void digitalWrite(uint8_t pin, uint8_t val); // HIGH, LOW",
            "digitalRead": "int digitalRead(uint8_t pin);",
            "millis": "unsigned long millis(void);",
        },
        "snippets": {
            "software_debounce": (
                "// Non-blocking debounce snippet\n"
                "static unsigned long last_debounce = 0;\n"
                "int reading = digitalRead(BUTTON_PIN);\n"
                "if ((millis() - last_debounce) > 50) {\n"
                "    if (reading != button_state) {\n"
                "        button_state = reading;\n"
                "        // Handle state change\n"
                "    }\n"
                "    last_debounce = millis();\n"
                "}"
            ),
            "seven_segment_lut": (
                "// Common Cathode 7-Segment Digit Map (A-G)\n"
                "const uint8_t DIGIT_MAP[10] = {\n"
                "    0b00111111, // 0\n"
                "    0b00000110, // 1\n"
                "    0b01011011, // 2\n"
                "    0b01001111, // 3\n"
                "    0b01100110, // 4\n"
                "    0b01101101, // 5\n"
                "    0b01111101, // 6\n"
                "    0b00000111, // 7\n"
                "    0b01111111, // 8\n"
                "    0b01101111  // 9\n"
                "};"
            )
        },
        "gotchas": [
            "Pin D0 and D1 are reserved for Hardware Serial on ATmega328P (Uno/Nano).",
            "Internal pull-ups require pinMode(pin, INPUT_PULLUP).",
        ],
    },
    Platform.RP2040.value: {
        "version": "Raspberry Pi Pico MicroPython v1.22.0",
        "headers": ["from machine import Pin", "import time"],
        "api_references": {
            "Pin_init": "led = Pin(25, Pin.OUT)",
            "Pin_value": "led.value(1); val = led.value()",
            "time_sleep": "time.sleep_ms(500)",
        },
        "gotchas": [
            "Pico onboard LED is GPIO 25 on Pico, but 'LED' on Pico W.",
        ],
    },
}


def retrieve_documentation(platform: str, components: list[str]) -> dict[str, Any]:
    """Retrieve relevant version-pinned API docs, headers, and code snippets."""
    platform_key = platform.lower()
    base_info = PINNED_SDK_DOCS.get(platform_key, PINNED_SDK_DOCS[Platform.AVR_ATMEGA328P.value])

    docs = {
        "platform": platform_key,
        "sdk_version": base_info.get("version"),
        "required_headers": base_info.get("headers", []),
        "api_signatures": base_info.get("api_references", {}),
        "guidelines": base_info.get("gotchas", []),
        "snippets": {},
    }

    # Add component-specific snippets
    component_types = [c.lower() for c in components]
    snippets = base_info.get("snippets", {})

    if any("button" in c for c in component_types) and "software_debounce" in snippets:
        docs["snippets"]["software_debounce"] = snippets["software_debounce"]

    if any("segment" in c for c in component_types) and "seven_segment_lut" in snippets:
        docs["snippets"]["seven_segment_lut"] = snippets["seven_segment_lut"]

    return docs


def run(state: AgentState) -> AgentState:
    """Populate state.knowledge_context from external pinned knowledge sources.

    Inputs:  state.task_spec (platform, components, requirements)
    Outputs: state.knowledge_context (dict with docs, examples, api_refs)
    """
    comp_types = [c.type for c in state.task_spec.components]
    logger.info(
        "KnowledgeAgent: Retrieving pinned SDK docs for platform=%s, components=%s",
        state.task_spec.platform.value,
        comp_types,
    )
    docs = retrieve_documentation(state.task_spec.platform.value, comp_types)
    state.knowledge_context = docs
    state.touch()
    return state
