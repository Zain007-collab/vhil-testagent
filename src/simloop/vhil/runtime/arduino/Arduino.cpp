/*
 * Arduino.cpp -- Arduino Mega API on the vHIL core. Timing costs approximate
 * the ATmega2560 Arduino core at 16 MHz; random() reproduces avr-libc.
 */
#include "Arduino.h"

namespace {

/* Approximate execution costs on a 16 MHz AVR, in microseconds. */
const uint64_t kDigitalWriteUs = 4;
const uint64_t kAnalogReadUs = 112;
const uint64_t kAnalogWriteUs = 6;
const uint64_t kLoopOverheadUs = 2;

bool is_pwm_pin(uint8_t pin) { return (pin >= 2 && pin <= 13) || (pin >= 44 && pin <= 46); }

double pwm_period_us(uint8_t pin) { return (pin == 4 || pin == 13) ? 1024.0 : 2040.8; }

int interrupt_pin(uint8_t num) {
    static const int pins[] = {2, 3, 21, 20, 19, 18};
    return num < 6 ? pins[num] : -1;
}

void isr_trampoline(void *fn) { ((void (*)(void))fn)(); }

uint32_t g_random_state = 1;

int32_t avr_random() {
    /* avr-libc do_random(): Park-Miller minimal standard via Schrage. */
    int32_t x = (int32_t)g_random_state;
    if (x == 0) x = 123459876L;
    int32_t hi = x / 127773L;
    int32_t lo = x % 127773L;
    x = 16807L * lo - 2836L * hi;
    if (x < 0) x += 0x7fffffffL;
    g_random_state = (uint32_t)x;
    return (int32_t)((uint32_t)x % 0x80000000UL);
}

void format_unsigned(std::string &out, unsigned long v, int base) {
    if (base < 2) base = 10;
    char buf[8 * sizeof(unsigned long) + 1];
    int i = 0;
    do {
        int d = (int)(v % (unsigned long)base);
        buf[i++] = (char)(d < 10 ? '0' + d : 'A' + d - 10);
        v /= (unsigned long)base;
    } while (v);
    while (i) out += buf[--i];
}

std::string format_double(double v, int digits) {
    if (isnan(v)) return "nan";
    if (isinf(v)) return "inf";
    if (v > 4294967040.0 || v < -4294967040.0) return "ovf";
    if (digits < 0) digits = 0;
    char buf[64];
    snprintf(buf, sizeof(buf), "%.*f", digits, v);
    return buf;
}

}  // namespace

void pinMode(uint8_t pin, uint8_t mode) {
    if (mode == INPUT_PULLUP) vhil_pin_mode(pin, VHIL_MODE_INPUT_PULLUP);
    else if (mode == OUTPUT) vhil_pin_mode(pin, VHIL_MODE_OUTPUT);
    else vhil_pin_mode(pin, VHIL_MODE_INPUT);
}

void digitalWrite(uint8_t pin, uint8_t val) {
    int mode = vhil_pin_get_mode(pin);
    if (mode != VHIL_MODE_OUTPUT) {
        /* Pins start as inputs; on AVR, writing an input pin toggles its pull-up. */
        vhil_pin_mode(pin, val ? VHIL_MODE_INPUT_PULLUP : VHIL_MODE_INPUT);
    } else {
        vhil_write(pin, val ? 1 : 0);
    }
    vhil_advance_us(kDigitalWriteUs);
}

int digitalRead(uint8_t pin) { return vhil_read(pin) ? HIGH : LOW; }

int analogRead(uint8_t pin) {
    if (pin < 16) pin = (uint8_t)(pin + A0);
    double frac = vhil_analog_frac(pin);
    vhil_advance_us(kAnalogReadUs);
    if (frac < 0) frac = 0;
    if (frac > 1) frac = 1;
    return (int)(frac * 1023.0 + 0.5);
}

void analogWrite(uint8_t pin, int val) {
    vhil_pin_mode(pin, VHIL_MODE_OUTPUT);
    if (val <= 0) vhil_write(pin, 0);
    else if (val >= 255) vhil_write(pin, 1);
    else if (!is_pwm_pin(pin)) vhil_write(pin, val < 128 ? 0 : 1);
    else vhil_pwm(pin, val / 255.0, pwm_period_us(pin));
    vhil_advance_us(kAnalogWriteUs);
}

void analogReference(uint8_t) {}

unsigned long millis(void) { return (unsigned long)(uint32_t)(vhil_poll_time_us() / 1000); }

unsigned long micros(void) { return (unsigned long)(uint32_t)(vhil_poll_time_us() & ~3ULL); }

void delay(unsigned long ms) { vhil_advance_us((uint64_t)(uint32_t)ms * 1000); }

void delayMicroseconds(unsigned int us) { vhil_advance_us((uint16_t)us); }

unsigned long pulseIn(uint8_t pin, uint8_t state, unsigned long timeout) {
    uint64_t start = vhil_now_us();
    while (digitalRead(pin) == state) if (vhil_now_us() - start > timeout) return 0;
    while (digitalRead(pin) != state) if (vhil_now_us() - start > timeout) return 0;
    uint64_t begin = vhil_now_us();
    while (digitalRead(pin) == state) if (vhil_now_us() - start > timeout) return 0;
    return (unsigned long)(vhil_now_us() - begin);
}

void shiftOut(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder, uint8_t val) {
    for (int i = 0; i < 8; i++) {
        int b = bitOrder == LSBFIRST ? (val >> i) & 1 : (val >> (7 - i)) & 1;
        digitalWrite(dataPin, b);
        digitalWrite(clockPin, HIGH);
        digitalWrite(clockPin, LOW);
    }
}

uint8_t shiftIn(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder) {
    uint8_t value = 0;
    for (int i = 0; i < 8; i++) {
        digitalWrite(clockPin, HIGH);
        if (bitOrder == LSBFIRST) value |= (uint8_t)(digitalRead(dataPin) << i);
        else value |= (uint8_t)(digitalRead(dataPin) << (7 - i));
        digitalWrite(clockPin, LOW);
    }
    return value;
}

void tone(uint8_t pin, unsigned int frequency, unsigned long) {
    vhil_pin_mode(pin, VHIL_MODE_OUTPUT);
    if (frequency) vhil_pwm(pin, 0.5, 1e6 / frequency);
}

void noTone(uint8_t pin) { vhil_write(pin, 0); }

void attachInterrupt(uint8_t interruptNum, void (*userFunc)(void), int mode) {
    int pin = interrupt_pin(interruptNum);
    if (pin >= 0) vhil_attach_isr(pin, isr_trampoline, (void *)userFunc, mode);
}

void detachInterrupt(uint8_t interruptNum) {
    int pin = interrupt_pin(interruptNum);
    if (pin >= 0) vhil_detach_isr(pin);
}

long random(long howbig) {
    if (howbig == 0) return 0;
    return avr_random() % (int32_t)howbig;
}

long random(long howsmall, long howbig) {
    if (howsmall >= howbig) return howsmall;
    return random(howbig - howsmall) + howsmall;
}

void randomSeed(unsigned long seed) {
    if (seed != 0) g_random_state = (uint32_t)seed;
}

long map(long x, long in_min, long in_max, long out_min, long out_max) {
    if (in_max == in_min) return out_min;
    /* AVR long is 32-bit; reproduce its truncating arithmetic. */
    return (long)((int32_t)(x - in_min) * (int32_t)(out_max - out_min) / (int32_t)(in_max - in_min) + out_min);
}

void yield(void) {}

void vhil_halt(void) {
    vhil_interrupts(0);
    for (;;) vhil_advance_us(1000000);
}

/* ---------------------------------------------------------------- String */

String::String(unsigned char v, unsigned char base) { format_unsigned(s_, v, base); }
String::String(int v, unsigned char base) : String((long)v, base) {}
String::String(unsigned int v, unsigned char base) { format_unsigned(s_, v, base); }
String::String(long v, unsigned char base) {
    if (base == 10 && v < 0) { s_ = "-"; format_unsigned(s_, (unsigned long)(-(v + 1)) + 1, 10); }
    else format_unsigned(s_, base == 10 ? (unsigned long)v : (unsigned long)(uint32_t)v, base);
}
String::String(unsigned long v, unsigned char base) { format_unsigned(s_, v, base); }
String::String(float v, unsigned char decimals) : s_(format_double(v, decimals)) {}
String::String(double v, unsigned char decimals) : s_(format_double(v, decimals)) {}

bool String::equalsIgnoreCase(const String &o) const {
    if (s_.size() != o.s_.size()) return false;
    for (size_t i = 0; i < s_.size(); i++)
        if (tolower((unsigned char)s_[i]) != tolower((unsigned char)o.s_[i])) return false;
    return true;
}

String String::substring(unsigned int from, unsigned int to) const {
    if (from > to) { unsigned int t = from; from = to; to = t; }
    if (from >= s_.size()) return String();
    if (to > s_.size()) to = (unsigned int)s_.size();
    return String(s_.substr(from, to - from));
}

void String::trim() {
    size_t b = 0, e = s_.size();
    while (b < e && isspace((unsigned char)s_[b])) b++;
    while (e > b && isspace((unsigned char)s_[e - 1])) e--;
    s_ = s_.substr(b, e - b);
}

void String::replace(const String &from, const String &to) {
    if (from.s_.empty()) return;
    size_t pos = 0;
    while ((pos = s_.find(from.s_, pos)) != std::string::npos) {
        s_.replace(pos, from.s_.size(), to.s_);
        pos += to.s_.size();
    }
}

void String::toCharArray(char *buf, unsigned int size, unsigned int index) const {
    if (!buf || size == 0) return;
    unsigned int n = 0;
    while (n + 1 < size && index + n < s_.size()) { buf[n] = s_[index + n]; n++; }
    buf[n] = 0;
}

/* ----------------------------------------------------------------- Print */

size_t Print::print(long v, int base) {
    std::string s;
    if (base == 0) return write((uint8_t)v);
    if (base == 10 && v < 0) { s = "-"; format_unsigned(s, (unsigned long)(-(v + 1)) + 1, 10); }
    else format_unsigned(s, base == 10 ? (unsigned long)v : (unsigned long)(uint32_t)v, base);
    return write(s.c_str());
}

size_t Print::print(unsigned long v, int base) {
    if (base == 0) return write((uint8_t)v);
    std::string s;
    format_unsigned(s, v, base);
    return write(s.c_str());
}

size_t Print::print(double v, int digits) { return write(format_double(v, digits).c_str()); }

/* -------------------------------------------------------- HardwareSerial */

void HardwareSerial::begin(unsigned long baud, uint8_t) {
    begun_ = true;
    if (baud == 0) baud = 9600;
    char_us_ = (10ULL * 1000000ULL + baud - 1) / baud;
}

size_t HardwareSerial::write(uint8_t c) {
    if (!begun_) return 0;
    /* A 64-byte TX buffer drains at the baud rate; writes block when it is full. */
    uint64_t now = vhil_now_us();
    if (tx_done_at_ < now) tx_done_at_ = now;
    uint64_t backlog_limit = 63 * char_us_;
    if (tx_done_at_ - now > backlog_limit) vhil_advance_us(tx_done_at_ - now - backlog_limit);
    tx_done_at_ += char_us_;
    if (this == &Serial) vhil_serial_write((const char *)&c, 1);
    return 1;
}

void HardwareSerial::flush() {
    uint64_t now = vhil_now_us();
    if (tx_done_at_ > now) vhil_advance_us(tx_done_at_ - now);
}

HardwareSerial Serial;
HardwareSerial Serial1;
HardwareSerial Serial2;
HardwareSerial Serial3;

/* ------------------------------------------------------------------ main */

int main(void) {
    vhil_init();
    setup();
    for (;;) {
        loop();
        vhil_advance_us(kLoopOverheadUs);
    }
}
