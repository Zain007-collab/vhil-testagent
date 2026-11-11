/*
 * vhil_core.h -- virtual hardware-in-the-loop (vHIL) runtime core.
 *
 * Firmware (Arduino sketches or ESP-IDF apps) is compiled natively against
 * thin API shims that call into this core. The core owns:
 *   - virtual time (microseconds), advanced only by API calls / delays;
 *     each input or clock poll costs VHIL_POLL_COST_US (default 1 us), so
 *     busy-wait loops on an input or millis()/micros() still make progress
 *   - per-pin electrical state (mode, digital level, PWM duty + period)
 *   - 74HC595 shift-register models (configured by the Python harness)
 *   - a lock-step text protocol on stdin/stdout so the Python harness can
 *     stop the firmware at exact virtual times, inject inputs, take snapshots.
 *
 * Interrupts: each pin has one pending flag. Edges raised before the ISR runs
 * coalesce into one call, flags raised while interrupts are disabled are kept
 * until vhil_interrupts(1), and ISRs run with interrupts masked (no nesting).
 * Inputs change only at sync points, so a LOW/HIGH level interrupt fires once
 * per input change rather than continuously while the level persists.
 *
 * vhil_init() runs automatically on the first pin, serial, interrupt or time
 * operation, so VHIL_SR and VHIL_POLL_COST_US apply from the first call.
 */
#ifndef VHIL_CORE_H
#define VHIL_CORE_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define VHIL_MAX_PINS 72

enum {
    VHIL_MODE_UNSET = 0,
    VHIL_MODE_INPUT = 1,
    VHIL_MODE_OUTPUT = 2,
    VHIL_MODE_INPUT_PULLUP = 3,
    VHIL_MODE_INPUT_PULLDOWN = 4
};

enum { VHIL_EDGE_LOW = 0, VHIL_EDGE_CHANGE = 1, VHIL_EDGE_FALLING = 2, VHIL_EDGE_RISING = 3, VHIL_EDGE_HIGH = 4 };

void     vhil_init(void);
void     vhil_advance_us(uint64_t us);
uint64_t vhil_now_us(void);        /* current virtual time; free, no time cost */
uint64_t vhil_poll_time_us(void);  /* for millis()/micros() shims: returns now, then charges the poll cost */

void   vhil_pin_mode(int pin, int mode);
int    vhil_pin_get_mode(int pin);
void   vhil_write(int pin, int level);
void   vhil_pwm(int pin, double duty, double period_us);
int    vhil_read(int pin);          /* digital input level seen by the MCU; charges the poll cost */
double vhil_analog_frac(int pin);   /* analog input as fraction of full scale; charges the poll cost */
int    vhil_out_level(int pin);     /* last driven digital level */

void vhil_serial_write(const char *s, size_t n);

typedef void (*vhil_isr_t)(void *arg);
void vhil_attach_isr(int pin, vhil_isr_t fn, void *arg, int edge);
void vhil_detach_isr(int pin);
void vhil_interrupts(int enabled);

uint32_t vhil_random_u32(void);
void     vhil_random_seed(uint32_t seed);

/* Called by the scheduler shim (ESP-IDF) to hook task switching into time advance. */
typedef void (*vhil_tick_hook_t)(void);
void vhil_set_tick_hook(vhil_tick_hook_t hook);

#ifdef __cplusplus
}
#endif

#endif
