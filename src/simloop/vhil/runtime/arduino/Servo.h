/* Servo.h -- Arduino Servo library API on the vHIL core (50 Hz pulse train). */
#ifndef VHIL_SERVO_H
#define VHIL_SERVO_H

#include "Arduino.h"

#define MIN_PULSE_WIDTH 544
#define MAX_PULSE_WIDTH 2400
#define DEFAULT_PULSE_WIDTH 1500
#define REFRESH_INTERVAL 20000
#define MAX_SERVOS 48
#define INVALID_SERVO 255

class Servo {
  public:
    uint8_t attach(int pin) { return attach(pin, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH); }
    uint8_t attach(int pin, int min_us, int max_us) {
        pin_ = pin;
        min_ = min_us;
        max_ = max_us;
        pinMode((uint8_t)pin, OUTPUT);
        apply();
        return 0;
    }
    void detach() {
        if (pin_ >= 0) vhil_write(pin_, 0);
        pin_ = -1;
    }
    bool attached() { return pin_ >= 0; }
    void write(int value) {
        if (value < MIN_PULSE_WIDTH) {
            if (value < 0) value = 0;
            if (value > 180) value = 180;
            value = (int)map(value, 0, 180, min_, max_);
        }
        writeMicroseconds(value);
    }
    void writeMicroseconds(int value) {
        if (value < min_) value = min_;
        if (value > max_) value = max_;
        us_ = value;
        apply();
    }
    int read() { return (int)map(us_ + 1, min_, max_, 0, 180); }
    int readMicroseconds() { return us_; }

  private:
    void apply() {
        if (pin_ >= 0) vhil_pwm(pin_, us_ / (double)REFRESH_INTERVAL, REFRESH_INTERVAL);
    }
    int pin_ = -1;
    int min_ = MIN_PULSE_WIDTH;
    int max_ = MAX_PULSE_WIDTH;
    int us_ = DEFAULT_PULSE_WIDTH;
};

#endif
