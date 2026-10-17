/*
 * ESP32 7-Segment Display Golden Reference (ESP-IDF v5.1+)
 * Task: case_003_seven_segment
 */

#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"

static const gpio_num_t SEG_PINS[7] = {
    GPIO_NUM_12, GPIO_NUM_13, GPIO_NUM_14, GPIO_NUM_27,
    GPIO_NUM_26, GPIO_NUM_25, GPIO_NUM_33
};

// Common cathode encoding for digits 0-9 (Segments A through G)
static const uint8_t DIGIT_MAP[10] = {
    0b00111111, // 0
    0b00000110, // 1
    0b01011011, // 2
    0b01001111, // 3
    0b01100110, // 4
    0b01101101, // 5
    0b01111101, // 6
    0b00000111, // 7
    0b01111111, // 8
    0b01101111  // 9
};

static void display_digit(uint8_t num) {
    uint8_t pattern = DIGIT_MAP[num % 10];
    for (int i = 0; i < 7; i++) {
        gpio_set_level(SEG_PINS[i], (pattern >> i) & 1);
    }
}

void app_main(void) {
    // Configure all 7 segment pins as output
    uint64_t pin_mask = 0;
    for (int i = 0; i < 7; i++) {
        pin_mask |= (1ULL << SEG_PINS[i]);
    }

    gpio_config_t io_conf = {
        .pin_bit_mask = pin_mask,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE
    };
    gpio_config(&io_conf);

    uint8_t count = 0;
    while (1) {
        display_digit(count);
        count = (count + 1) % 10;
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
