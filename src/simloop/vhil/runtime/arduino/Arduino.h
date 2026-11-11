/*
 * Arduino.h -- Arduino Mega (ATmega2560) API subset on the vHIL runtime core.
 *
 * Sketches are compiled natively and run in virtual time. Each API call
 * charges approximately the time it takes on a 16 MHz AVR, so polling loops
 * advance; see vhil_core.h. Known fidelity limits: `int` is 32-bit here
 * (16-bit on AVR), `double` is 64-bit (32-bit on AVR), and direct register
 * access (PORTB, DDRB, ...) is not supported.
 */
#ifndef VHIL_ARDUINO_H
#define VHIL_ARDUINO_H

#include <ctype.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string>

#include "vhil_core.h"
#include "binary.h"

typedef uint8_t byte;
typedef bool boolean;
typedef unsigned int word;

#define HIGH 0x1
#define LOW 0x0
#define INPUT 0x0
#define OUTPUT 0x1
#define INPUT_PULLUP 0x2

#define LSBFIRST 0
#define MSBFIRST 1

#define CHANGE 1
#define FALLING 2
#define RISING 3

#define DEC 10
#define HEX 16
#define OCT 8
#define BIN 2

#define PI 3.1415926535897932384626433832795
#define HALF_PI 1.5707963267948966192313216916398
#define TWO_PI 6.283185307179586476925286766559
#define DEG_TO_RAD 0.017453292519943295769236907684886
#define RAD_TO_DEG 57.295779513082320876798154814105
#define EULER 2.718281828459045235360287471352

#define LED_BUILTIN 13
#define NUM_DIGITAL_PINS 70
#define NUM_ANALOG_INPUTS 16
#define NOT_AN_INTERRUPT -1

static const uint8_t A0 = 54, A1 = 55, A2 = 56, A3 = 57, A4 = 58, A5 = 59, A6 = 60, A7 = 61;
static const uint8_t A8 = 62, A9 = 63, A10 = 64, A11 = 65, A12 = 66, A13 = 67, A14 = 68, A15 = 69;

/* Arduino defines these as macros; they must follow the standard headers above. */
#ifdef abs
#undef abs
#endif
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define abs(x) ((x) > 0 ? (x) : -(x))
#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))
#define round(x) ((x) >= 0 ? (long)((x) + 0.5) : (long)((x) - 0.5))
#define radians(deg) ((deg) * DEG_TO_RAD)
#define degrees(rad) ((rad) * RAD_TO_DEG)
#define sq(x) ((x) * (x))

#define lowByte(w) ((uint8_t)((w) & 0xff))
#define highByte(w) ((uint8_t)((w) >> 8))
#define bitRead(value, bit) (((value) >> (bit)) & 0x01)
#define bitSet(value, bit) ((value) |= (1UL << (bit)))
#define bitClear(value, bit) ((value) &= ~(1UL << (bit)))
#define bitToggle(value, bit) ((value) ^= (1UL << (bit)))
#define bitWrite(value, bit, bitvalue) ((bitvalue) ? bitSet(value, bit) : bitClear(value, bit))
#define bit(b) (1UL << (b))
#define _BV(b) (1UL << (b))

#define PROGMEM
#define PSTR(s) (s)
#define F(s) (s)
#define pgm_read_byte(addr) (*(const uint8_t *)(addr))
#define pgm_read_word(addr) (*(const uint16_t *)(addr))
#define pgm_read_dword(addr) (*(const uint32_t *)(addr))
#define pgm_read_float(addr) (*(const float *)(addr))
#define pgm_read_ptr(addr) (*(void *const *)(addr))
#define pgm_read_byte_near(addr) pgm_read_byte(addr)
#define pgm_read_word_near(addr) pgm_read_word(addr)
#define strcpy_P strcpy
#define strlen_P strlen
#define strcmp_P strcmp
#define memcpy_P memcpy
#define sprintf_P sprintf
#define snprintf_P snprintf

#define digitalPinToInterrupt(p) \
    ((p) == 2 ? 0 : (p) == 3 ? 1 : (p) == 21 ? 2 : (p) == 20 ? 3 : (p) == 19 ? 4 : (p) == 18 ? 5 : NOT_AN_INTERRUPT)

/* avr-libc exit()/abort() halt the MCU: outputs hold while time keeps passing. */
#define exit(code) vhil_halt()
#define abort() vhil_halt()

#define interrupts() vhil_interrupts(1)
#define noInterrupts() vhil_interrupts(0)
#define sei() vhil_interrupts(1)
#define cli() vhil_interrupts(0)

void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t val);
int digitalRead(uint8_t pin);
int analogRead(uint8_t pin);
void analogWrite(uint8_t pin, int val);
void analogReference(uint8_t mode);

unsigned long millis(void);
unsigned long micros(void);
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
unsigned long pulseIn(uint8_t pin, uint8_t state, unsigned long timeout = 1000000L);

void shiftOut(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder, uint8_t val);
uint8_t shiftIn(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder);

void tone(uint8_t pin, unsigned int frequency, unsigned long duration = 0);
void noTone(uint8_t pin);

void attachInterrupt(uint8_t interruptNum, void (*userFunc)(void), int mode);
void detachInterrupt(uint8_t interruptNum);

long random(long howbig);
long random(long howsmall, long howbig);
void randomSeed(unsigned long seed);
long map(long x, long in_min, long in_max, long out_min, long out_max);
void yield(void);
[[noreturn]] void vhil_halt(void);

class String {
  public:
    String() {}
    String(const char *s) : s_(s ? s : "") {}
    String(const std::string &s) : s_(s) {}
    String(char c) : s_(1, c) {}
    String(unsigned char v, unsigned char base = 10);
    String(int v, unsigned char base = 10);
    String(unsigned int v, unsigned char base = 10);
    String(long v, unsigned char base = 10);
    String(unsigned long v, unsigned char base = 10);
    String(float v, unsigned char decimals = 2);
    String(double v, unsigned char decimals = 2);

    unsigned int length() const { return (unsigned int)s_.size(); }
    bool isEmpty() const { return s_.empty(); }
    const char *c_str() const { return s_.c_str(); }
    void reserve(unsigned int n) { s_.reserve(n); }

    bool concat(const String &o) { s_ += o.s_; return true; }
    bool concat(const char *o) { s_ += o ? o : ""; return true; }
    bool concat(char c) { s_ += c; return true; }
    bool concat(unsigned char v) { return concat(String(v)); }
    bool concat(int v) { return concat(String(v)); }
    bool concat(unsigned int v) { return concat(String(v)); }
    bool concat(long v) { return concat(String(v)); }
    bool concat(unsigned long v) { return concat(String(v)); }
    bool concat(float v) { return concat(String(v)); }
    bool concat(double v) { return concat(String(v)); }
    template <typename T> String &operator+=(const T &v) { concat(v); return *this; }

    char charAt(unsigned int i) const { return i < s_.size() ? s_[i] : 0; }
    void setCharAt(unsigned int i, char c) { if (i < s_.size()) s_[i] = c; }
    char operator[](unsigned int i) const { return charAt(i); }
    char &operator[](unsigned int i) { static char dummy; return i < s_.size() ? s_[i] : (dummy = 0); }

    bool equals(const String &o) const { return s_ == o.s_; }
    bool equalsIgnoreCase(const String &o) const;
    int compareTo(const String &o) const { return s_.compare(o.s_); }
    bool startsWith(const String &p) const { return s_.compare(0, p.s_.size(), p.s_) == 0; }
    bool endsWith(const String &p) const {
        return s_.size() >= p.s_.size() && s_.compare(s_.size() - p.s_.size(), p.s_.size(), p.s_) == 0;
    }
    int indexOf(char c, unsigned int from = 0) const { return find_(s_.find(c, from)); }
    int indexOf(const String &t, unsigned int from = 0) const { return find_(s_.find(t.s_, from)); }
    int lastIndexOf(char c) const { return find_(s_.rfind(c)); }
    int lastIndexOf(const String &t) const { return find_(s_.rfind(t.s_)); }
    String substring(unsigned int from) const { return from < s_.size() ? String(s_.substr(from)) : String(); }
    String substring(unsigned int from, unsigned int to) const;

    long toInt() const { return atol(s_.c_str()); }
    float toFloat() const { return (float)atof(s_.c_str()); }
    double toDouble() const { return atof(s_.c_str()); }
    void toUpperCase() { for (auto &c : s_) c = (char)toupper((unsigned char)c); }
    void toLowerCase() { for (auto &c : s_) c = (char)tolower((unsigned char)c); }
    void trim();
    void replace(const String &from, const String &to);
    void replace(char from, char to) { for (auto &c : s_) if (c == from) c = to; }
    void remove(unsigned int index) { if (index < s_.size()) s_.erase(index); }
    void remove(unsigned int index, unsigned int count) { if (index < s_.size()) s_.erase(index, count); }
    void toCharArray(char *buf, unsigned int size, unsigned int index = 0) const;
    void getBytes(unsigned char *buf, unsigned int size, unsigned int index = 0) const {
        toCharArray((char *)buf, size, index);
    }

    bool operator==(const String &o) const { return s_ == o.s_; }
    bool operator==(const char *o) const { return s_ == (o ? o : ""); }
    bool operator!=(const String &o) const { return s_ != o.s_; }
    bool operator!=(const char *o) const { return !(*this == o); }
    bool operator<(const String &o) const { return s_ < o.s_; }
    bool operator>(const String &o) const { return s_ > o.s_; }
    bool operator<=(const String &o) const { return s_ <= o.s_; }
    bool operator>=(const String &o) const { return s_ >= o.s_; }

    friend String operator+(const String &a, const String &b) { return String(a.s_ + b.s_); }
    friend String operator+(const String &a, const char *b) { return String(a.s_ + (b ? b : "")); }
    friend String operator+(const char *a, const String &b) { return String(std::string(a ? a : "") + b.s_); }
    template <typename T> friend String operator+(const String &a, T b) { String r(a); r.concat(b); return r; }

  private:
    static int find_(size_t pos) { return pos == std::string::npos ? -1 : (int)pos; }
    std::string s_;
};

class Print {
  public:
    virtual ~Print() {}
    virtual size_t write(uint8_t c) = 0;
    size_t write(const char *s) { return s ? write((const uint8_t *)s, strlen(s)) : 0; }
    size_t write(const char *buf, size_t n) { return write((const uint8_t *)buf, n); }
    virtual size_t write(const uint8_t *buf, size_t n) {
        size_t k = 0;
        while (n--) k += write(*buf++);
        return k;
    }

    size_t print(const char *s) { return write(s); }
    size_t print(const String &s) { return write(s.c_str()); }
    size_t print(char c) { return write((uint8_t)c); }
    size_t print(unsigned char v, int base = DEC) { return print((unsigned long)v, base); }
    size_t print(int v, int base = DEC) { return print((long)v, base); }
    size_t print(unsigned int v, int base = DEC) { return print((unsigned long)v, base); }
    size_t print(long v, int base = DEC);
    size_t print(unsigned long v, int base = DEC);
    size_t print(long long v, int base = DEC) { return print((long)v, base); }
    size_t print(unsigned long long v, int base = DEC) { return print((unsigned long)v, base); }
    size_t print(double v, int digits = 2);
    size_t print(bool v) { return print((int)v); }

    size_t println() { return write("\r\n"); }
    template <typename T> size_t println(const T &v) { size_t n = print(v); return n + println(); }
    template <typename T> size_t println(const T &v, int fmt) { size_t n = print(v, fmt); return n + println(); }
};

class HardwareSerial : public Print {
  public:
    void begin(unsigned long baud, uint8_t config = 0);
    void end() { begun_ = false; }
    int available() { return 0; }
    int peek() { return -1; }
    int read() { return -1; }
    int availableForWrite() { return 63; }
    void flush();
    void setTimeout(unsigned long) {}
    String readString() { return String(); }
    String readStringUntil(char) { return String(); }
    long parseInt() { return 0; }
    float parseFloat() { return 0; }
    size_t readBytes(char *, size_t) { return 0; }
    size_t readBytesUntil(char, char *, size_t) { return 0; }
    using Print::write;
    size_t write(uint8_t c) override;
    operator bool() { return true; }

  private:
    bool begun_ = false;
    uint64_t char_us_ = 1042;  /* 10 bits at 9600 baud */
    uint64_t tx_done_at_ = 0;  /* virtual time at which queued bytes finish */
};

extern HardwareSerial Serial;
extern HardwareSerial Serial1;
extern HardwareSerial Serial2;
extern HardwareSerial Serial3;

void setup(void);
void loop(void);

#endif
