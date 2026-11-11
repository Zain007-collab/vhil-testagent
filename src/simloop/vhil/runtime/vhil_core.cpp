/*
 * vhil_core.cpp -- see vhil_core.h.
 *
 * Lock-step protocol (one command / reply per line):
 *   harness -> firmware:  RUN <t_us> | IN <pin> <0|1|2> | AN <pin> <frac> | SNAP | QUIT
 *   firmware -> harness:  AT <now_us>                      (reached a RUN target)
 *                         SNAP <now_us> ... END            (state snapshot)
 *                         FROZEN <reason> + snapshot       (hang / crash, then exit)
 * IN level 2 means "no external driver" (floating); the MCU then sees its
 * internal pull-up / pull-down, or 0.
 *
 * Environment:
 *   VHIL_SR            shift-register wiring, see parse_sr_config().
 *   VHIL_FLOATING_LEVEL  level (0 or 1, default 0) read from an undriven input
 *                      without pull-up; Wokwi reads such pins HIGH.
 *   VHIL_POLL_COST_US  virtual microseconds charged per input or time poll
 *                      (default 1, 0 disables). Without a cost, a loop such as
 *                      `while (digitalRead(p) == LOW) {}` never advances
 *                      virtual time and only the SIGUSR1 hang watchdog stops it.
 *
 * Exit status: 0 on QUIT, EOF or a SIGUSR1 hang report; 2 for invalid
 * configuration; 3 if stdout fails; 4 after a crash report; 5 on a fault
 * while reporting a fault.
 */
#include "vhil_core.h"

#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <string>

namespace {

struct PinState {
    int mode = VHIL_MODE_UNSET;
    int level = 0;          /* driven output level */
    double duty = -1.0;     /* PWM duty in [0,1], -1 = not PWM */
    double period_us = 0.0; /* PWM period */
    int ext = 2;            /* external drive from harness: 0, 1, 2 = floating */
    double analog = 0.0;    /* external analog level, fraction of full scale */
    bool touched = false;
    vhil_isr_t isr = nullptr;
    void *isr_arg = nullptr;
    int isr_edge = VHIL_EDGE_CHANGE;
};

struct SrSource { char kind = 'x'; int val = 0; };  /* p=pin, s=sr Q7S, c=const, x=floating */

struct ShiftReg {
    SrSource ds, shcp, stcp, mr, oe;
    uint8_t shift = 0, latch = 0;
    int last_shcp = 0, last_stcp = 0;
};

PinState g_pins[VHIL_MAX_PINS];
ShiftReg g_sr[16];
int g_nsr = 0;
uint64_t g_now = 0;
uint64_t g_until = 0;
int g_in_sync = 0;
int g_in_isr = 0;
int g_irq_enabled = 1;
int g_initialized = 0;
uint64_t g_poll_cost_us = 1;
std::string g_serial;
std::string g_out;
uint32_t g_rng = 2463534242u;
vhil_tick_hook_t g_tick_hook = nullptr;
/* Pending interrupt flags, one per pin (like AVR EIFR/PCIFR bits), in raise order. */
int g_pending_isr[VHIL_MAX_PINS];
bool g_isr_pending[VHIL_MAX_PINS];
int g_npending = 0;
volatile sig_atomic_t g_fatal = 0;

bool valid(int pin) { return pin >= 0 && pin < VHIL_MAX_PINS; }

[[noreturn]] void config_error(const char *message) {
    const char prefix[] = "vhil: invalid configuration: ";
    ssize_t w = write(2, prefix, sizeof(prefix) - 1);
    w = write(2, message, strlen(message));
    w = write(2, "\n", 1);
    (void)w;
    _exit(2);
}

void out_flush() {
    size_t off = 0;
    while (off < g_out.size()) {
        ssize_t n = write(1, g_out.data() + off, g_out.size() - off);
        if (n <= 0) _exit(3);
        off += (size_t)n;
    }
    g_out.clear();
}

int g_floating_level = 0;  /* level read from an undriven input without pull-up */

int resolved_input(const PinState &p) {
    if (p.ext == 0 || p.ext == 1) return p.ext;
    if (p.mode == VHIL_MODE_INPUT_PULLUP) return 1;
    if (p.mode == VHIL_MODE_INPUT_PULLDOWN) return 0;
    return g_floating_level;
}

int sr_src_level(const SrSource &s, int dflt) {
    switch (s.kind) {
        case 'p': return valid(s.val) ? g_pins[s.val].level : 0;
        case 's': return (s.val >= 0 && s.val < g_nsr) ? ((g_sr[s.val].shift >> 7) & 1) : 0;
        case 'c': return s.val;
        default: return dflt;
    }
}

void sr_on_write(int pin) {
    /* Evaluate clock edges for all shift registers that use this pin. */
    int ds_vals[16];
    bool shift_now[16];
    for (int i = 0; i < g_nsr; i++) {
        ShiftReg &r = g_sr[i];
        shift_now[i] = false;
        if (r.shcp.kind == 'p' && r.shcp.val == pin) {
            int lvl = g_pins[pin].level;
            if (lvl && !r.last_shcp) { shift_now[i] = true; ds_vals[i] = sr_src_level(r.ds, 0); }
            r.last_shcp = lvl;
        }
    }
    for (int i = 0; i < g_nsr; i++) {
        ShiftReg &r = g_sr[i];
        if (shift_now[i]) r.shift = (uint8_t)((r.shift << 1) | (ds_vals[i] & 1));
        if (sr_src_level(r.mr, 1) == 0) r.shift = 0;
        if (r.stcp.kind == 'p' && r.stcp.val == pin) {
            int lvl = g_pins[pin].level;
            if (lvl && !r.last_stcp) r.latch = r.shift;
            r.last_stcp = lvl;
        }
    }
}

void parse_sr_config() {
    const char *cfg = getenv("VHIL_SR");
    if (!cfg || !*cfg) return;
    std::string s(cfg);
    size_t start = 0;
    while (start < s.size() && g_nsr < 16) {
        size_t end = s.find(';', start);
        if (end == std::string::npos) end = s.size();
        std::string item = s.substr(start, end - start);
        start = end + 1;
        if (item.empty()) continue;
        ShiftReg r;
        SrSource *fields[5] = {&r.ds, &r.shcp, &r.stcp, &r.mr, &r.oe};
        size_t p = 0;
        for (int f = 0; f < 5; f++) {
            size_t q = item.find(',', p);
            std::string tok = item.substr(p, q == std::string::npos ? std::string::npos : q - p);
            if (!tok.empty()) {
                fields[f]->kind = tok[0];
                fields[f]->val = tok.size() > 1 ? atoi(tok.c_str() + 1) : 0;
            }
            if (q == std::string::npos) break;
            p = q + 1;
        }
        g_sr[g_nsr++] = r;
    }
}

void parse_poll_cost() {
    const char *cfg = getenv("VHIL_POLL_COST_US");
    if (!cfg || !*cfg) return;
    char *end = nullptr;
    unsigned long long v = strtoull(cfg, &end, 10);
    if (*cfg == '-' || *end != '\0' || v > 1000000ULL) {
        config_error("VHIL_POLL_COST_US must be an integer from 0 to 1000000");
    }
    g_poll_cost_us = v;
}

void parse_floating_level() {
    const char *cfg = getenv("VHIL_FLOATING_LEVEL");
    if (!cfg || !*cfg) return;
    if (strcmp(cfg, "0") != 0 && strcmp(cfg, "1") != 0) config_error("VHIL_FLOATING_LEVEL must be 0 or 1");
    g_floating_level = cfg[0] - '0';
}

/*
 * Async-signal-safe text builder: no stdio and no allocation, so the same
 * formatter serves normal snapshots and the fatal-signal handler.
 */
struct Out {
    char *buf;
    size_t cap;  /* usable bytes, excluding the reserved END terminator */
    size_t n;
    bool full;

    void ch(char c) {
        if (n < cap) buf[n++] = c;
        else full = true;
    }
    void str(const char *s) { while (*s) ch(*s++); }
    void u64(uint64_t v) {
        char tmp[20];
        int k = 0;
        do { tmp[k++] = (char)('0' + v % 10); v /= 10; } while (v);
        while (k) ch(tmp[--k]);
    }
    void i64(int64_t v) {
        if (v < 0) { ch('-'); u64((uint64_t)(-(v + 1)) + 1); }
        else u64((uint64_t)v);
    }
    void fixed(double v, int decimals) {  /* matches printf("%.<decimals>f") for finite values */
        if (v != v) { str("nan"); return; }
        if (v < 0) { ch('-'); v = -v; }
        if (v > 1e15) { str("inf"); return; }
        uint64_t scale = 1;
        for (int i = 0; i < decimals; i++) scale *= 10;
        uint64_t scaled = (uint64_t)(v * (double)scale + 0.5);
        u64(scaled / scale);
        if (decimals > 0) {
            ch('.');
            uint64_t frac = scaled % scale;
            for (uint64_t d = scale / 10; d > 0; d /= 10) { ch((char)('0' + frac / d)); frac %= d; }
        }
    }
    void hex8(unsigned char b) {
        static const char digits[] = "0123456789abcdef";
        ch(digits[b >> 4]);
        ch(digits[b & 15]);
    }
    /* Drop a line that did not fit completely; returns false once full. */
    bool end_line(size_t line_start) {
        ch('\n');
        if (full) { n = line_start; return false; }
        return true;
    }
};

const char END_MARK[] = "END\n";

size_t format_snapshot(char *buf, size_t size, const char *header) {
    Out o{buf, size - (sizeof(END_MARK) - 1), 0, false};
    o.str(header);
    o.ch(' ');
    o.u64(g_now);
    o.ch('\n');
    for (int i = 0; i < VHIL_MAX_PINS && !o.full; i++) {
        const PinState &p = g_pins[i];
        if (!p.touched) continue;
        size_t start = o.n;
        o.str("P "); o.i64(i);
        o.ch(' '); o.i64(p.mode);
        o.ch(' '); o.i64(p.level);
        o.ch(' '); o.fixed(p.duty, 5);
        o.ch(' '); o.fixed(p.period_us, 1);
        if (!o.end_line(start)) break;
    }
    for (int i = 0; i < g_nsr && !o.full; i++) {
        size_t start = o.n;
        int oe = sr_src_level(g_sr[i].oe, 0);
        o.str("R "); o.i64(i);
        o.ch(' '); o.u64(g_sr[i].latch);
        o.ch(' '); o.u64(oe ? 0 : 1);
        if (!o.end_line(start)) break;
    }
    if (!g_serial.empty() && !o.full && o.cap - o.n > 5) {
        /* Serial output is truncated to whole bytes rather than dropped. */
        size_t room = (o.cap - o.n - 3) / 2;
        size_t count = g_serial.size() < room ? g_serial.size() : room;
        const char *data = g_serial.data();
        o.str("T ");
        for (size_t k = 0; k < count; k++) o.hex8((unsigned char)data[k]);
        o.ch('\n');
    }
    for (const char *e = END_MARK; *e; e++) buf[o.n++] = *e;  /* space reserved above */
    return o.n;
}

char g_snapbuf[65536];
char g_fatalbuf[65536];  /* separate buffer: a signal may arrive mid-snapshot */
alignas(16) char g_altstack[1 << 16];

void emit_snapshot() {
    out_flush();
    size_t n = format_snapshot(g_snapbuf, sizeof(g_snapbuf), "SNAP");
    g_out.assign(g_snapbuf, n);
    g_serial.clear();
    out_flush();
}

void on_fatal(int sig) {
    if (g_fatal) _exit(5);
    g_fatal = 1;
    size_t n = format_snapshot(g_fatalbuf, sizeof(g_fatalbuf), sig == SIGUSR1 ? "FROZEN hang" : "FROZEN crash");
    size_t off = 0;
    while (off < n) {
        ssize_t w = write(1, g_fatalbuf + off, n - off);
        if (w <= 0) break;
        off += (size_t)w;
    }
    _exit(sig == SIGUSR1 ? 0 : 4);
}

void install_fatal_handlers() {
    /* An alternate stack lets the handler report stack overflows too. */
    stack_t ss;
    memset(&ss, 0, sizeof(ss));
    ss.ss_sp = g_altstack;
    ss.ss_size = sizeof(g_altstack);
    sigaltstack(&ss, nullptr);
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_fatal;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_ONSTACK;
    const int signals[] = {SIGUSR1, SIGSEGV, SIGBUS, SIGFPE, SIGABRT, SIGILL};
    for (int s : signals) sigaction(s, &sa, nullptr);
}

bool read_line(std::string &line) {
    line.clear();
    char c;
    for (;;) {
        ssize_t n = read(0, &c, 1);
        if (n <= 0) return !line.empty();
        if (c == '\n') return true;
        line.push_back(c);
    }
}

void queue_isr(int pin, int old_lvl, int new_lvl) {
    PinState &p = g_pins[pin];
    if (!p.isr) return;
    bool fire = false;
    switch (p.isr_edge) {
        case VHIL_EDGE_CHANGE: fire = old_lvl != new_lvl; break;
        case VHIL_EDGE_RISING: fire = !old_lvl && new_lvl; break;
        case VHIL_EDGE_FALLING: fire = old_lvl && !new_lvl; break;
        case VHIL_EDGE_LOW: fire = !new_lvl; break;
        case VHIL_EDGE_HIGH: fire = new_lvl; break;
    }
    /* A flag that is already set stays set: repeated edges before service run the ISR once. */
    if (fire && !g_isr_pending[pin]) {
        g_isr_pending[pin] = true;
        g_pending_isr[g_npending++] = pin;
    }
}

/* Run pending ISRs while interrupts are enabled; ISRs never nest. */
void deliver_pending() {
    while (g_irq_enabled && !g_in_isr && g_npending > 0) {
        int pin = g_pending_isr[0];
        g_npending--;
        memmove(g_pending_isr, g_pending_isr + 1, (size_t)g_npending * sizeof(g_pending_isr[0]));
        g_isr_pending[pin] = false;
        PinState &p = g_pins[pin];
        if (!p.isr) continue;
        g_in_isr = 1;
        g_irq_enabled = 0;  /* interrupts are masked on ISR entry... */
        p.isr(p.isr_arg);
        g_in_isr = 0;
        g_irq_enabled = 1;  /* ...and re-enabled on return */
    }
}

void sync_point() {
    g_in_sync++;
    g_out += "AT " + std::to_string((unsigned long long)g_now) + "\n";
    out_flush();
    std::string line;
    for (;;) {
        if (!read_line(line)) _exit(0);
        if (line.rfind("RUN ", 0) == 0) {
            uint64_t t = strtoull(line.c_str() + 4, nullptr, 10);
            if (t > g_now) { g_until = t; break; }
            g_out += "AT " + std::to_string((unsigned long long)g_now) + "\n";
            out_flush();
        } else if (line.rfind("IN ", 0) == 0) {
            int pin = 0, lvl = 0;
            sscanf(line.c_str() + 3, "%d %d", &pin, &lvl);
            if (valid(pin)) {
                int old_lvl = resolved_input(g_pins[pin]);
                g_pins[pin].ext = lvl;
                queue_isr(pin, old_lvl, resolved_input(g_pins[pin]));
            }
        } else if (line.rfind("AN ", 0) == 0) {
            int pin = 0; double v = 0;
            sscanf(line.c_str() + 3, "%d %lf", &pin, &v);
            if (valid(pin)) g_pins[pin].analog = v;
        } else if (line == "SNAP") {
            emit_snapshot();
        } else if (line == "QUIT") {
            _exit(0);
        }
    }
    g_in_sync--;
    /* Interrupts raised by input changes at this instant; kept pending if masked. */
    deliver_pending();
}

/* Configuration must be read before the first pin operation, not just before time advances. */
void ensure_init() {
    if (!g_initialized) vhil_init();
}

/* Reading an input or the clock costs time on real hardware; charging it keeps polling loops live. */
void charge_poll() {
    ensure_init();
    if (g_poll_cost_us) vhil_advance_us(g_poll_cost_us);
}

}  // namespace

extern "C" {

void vhil_init(void) {
    if (g_initialized) return;
    g_initialized = 1;
    parse_sr_config();
    parse_poll_cost();
    parse_floating_level();
    install_fatal_handlers();
    g_until = 0;
    sync_point(); /* time 0: receive initial inputs and the first RUN target */
}

uint64_t vhil_now_us(void) { return g_now; }

uint64_t vhil_poll_time_us(void) {
    ensure_init();
    uint64_t t = g_now;
    charge_poll();
    return t;
}

void vhil_advance_us(uint64_t us) {
    ensure_init();
    if (g_in_sync) { g_now += us; return; }
    while (us > 0) {
        uint64_t step = us;
        if (g_until > g_now && g_until - g_now < step) step = g_until - g_now;
        g_now += step;
        us -= step;
        if (g_now >= g_until) sync_point();
        if (g_tick_hook) g_tick_hook();
    }
}

void vhil_set_tick_hook(vhil_tick_hook_t hook) { g_tick_hook = hook; }

void vhil_pin_mode(int pin, int mode) {
    ensure_init();
    if (!valid(pin)) return;
    g_pins[pin].mode = mode;
    g_pins[pin].touched = true;
}

int vhil_pin_get_mode(int pin) { return valid(pin) ? g_pins[pin].mode : VHIL_MODE_UNSET; }

void vhil_write(int pin, int level) {
    ensure_init();
    if (!valid(pin)) return;
    PinState &p = g_pins[pin];
    p.touched = true;
    p.duty = -1.0;
    level = level ? 1 : 0;
    if (p.level != level) {
        p.level = level;
        sr_on_write(pin);
    }
}

void vhil_pwm(int pin, double duty, double period_us) {
    ensure_init();
    if (!valid(pin)) return;
    PinState &p = g_pins[pin];
    p.touched = true;
    if (duty < 0) duty = 0;
    if (duty > 1) duty = 1;
    p.duty = duty;
    p.period_us = period_us;
    int level = duty >= 0.5 ? 1 : 0;
    if (p.level != level) {
        p.level = level;
        sr_on_write(pin);
    }
}

int vhil_read(int pin) {
    ensure_init();
    if (!valid(pin)) return 0;
    PinState &p = g_pins[pin];
    int level = p.mode == VHIL_MODE_OUTPUT ? p.level : resolved_input(p);
    charge_poll();
    return level;
}

int vhil_out_level(int pin) { return valid(pin) ? g_pins[pin].level : 0; }

double vhil_analog_frac(int pin) {
    ensure_init();
    if (!valid(pin)) return 0.0;
    double v = g_pins[pin].analog;
    charge_poll();
    return v;
}

void vhil_serial_write(const char *s, size_t n) {
    ensure_init();
    g_serial.append(s, n);
}

void vhil_attach_isr(int pin, vhil_isr_t fn, void *arg, int edge) {
    ensure_init();
    if (!valid(pin)) return;
    g_pins[pin].isr = fn;
    g_pins[pin].isr_arg = arg;
    g_pins[pin].isr_edge = edge;
}

void vhil_detach_isr(int pin) {
    if (valid(pin)) g_pins[pin].isr = nullptr;
}

void vhil_interrupts(int enabled) {
    ensure_init();
    g_irq_enabled = enabled ? 1 : 0;
    if (g_irq_enabled) deliver_pending();
}

uint32_t vhil_random_u32(void) {
    uint32_t x = g_rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    g_rng = x;
    return x;
}

void vhil_random_seed(uint32_t seed) { g_rng = seed ? seed : 2463534242u; }

}  // extern "C"
