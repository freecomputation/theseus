// Linux PID 1 for Experiment 48. The profile is supplied out of band.
// Only a packed integer crosses the cut. Generation is part of its rank.
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/utsname.h>
#include <termios.h>
#include <unistd.h>

typedef uint32_t u32;
typedef uint64_t u64;
enum { FULL, LOW, FOLD, PARITY, STOP, MATCH, PROFILES };
enum { LAST_CUT = 100, HALT = LAST_CUT + 1 };

static struct {
    unsigned active, profile;
    u32 g, c, stream, sum, history, left;
} state;

static void retire(void) {
    state.active = state.profile = 0;
    state.g = state.c = state.stream = 0;
    state.sum = state.history = state.left = 0;
}

// Even a malformed field consumes its full width. The caller reads all
// fields of a recognized request before testing validity.
static u64 read_hex(unsigned width, int *valid) {
    u64 value = 0;
    while (width--) {
        int ch = getchar();
        if (ch == EOF) exit(0);
        value <<= 4;
        if (ch >= '0' && ch <= '9') value |= (unsigned)(ch - '0');
        else if (ch >= 'a' && ch <= 'f') value |= (unsigned)(ch - 'a' + 10);
        else *valid = 0;
    }
    return value;
}

static void arithmetic(void) {
    for (unsigned i = 0; i < 10; ++i) {
        state.sum += state.left--;
        state.history ^= state.sum;
    }
}

static int needs_cursor(unsigned p) {
    return p == FULL || p == MATCH;
}

static unsigned retained(unsigned p, unsigned g) {
    unsigned period = p == LOW ? 32 : p == FOLD ? 16 : p == PARITY ? 1 : 0;
    return HALT - g < period ? HALT - g : period;
}

static u64 block_size(unsigned p, unsigned g) {
    if (needs_cursor(p)) return (u64)(g < 7 ? g + 1 : 8) << 32;
    return UINT64_C(1) << retained(p, g);
}

static u32 rotate(u32 value) {
    return (value << 5) | (value >> 27);
}

static u32 observe(unsigned p, u32 stream, u32 c) {
    switch (p) {
    case LOW:    return stream & 1;
    case FOLD:   return (stream ^ (stream >> 16)) & 1;
    case PARITY: return (u32)__builtin_parity(stream);
    case MATCH:  return stream == (UINT32_C(1) << c);
    default:     return 0;
    }
}

static u64 encode(void) {
    unsigned p = state.profile;
    u64 base = 0;
    for (unsigned k = 1; k < state.g; ++k) base += block_size(p, k);
    if (needs_cursor(p)) {
        u64 offset = (state.c - state.g) & 7;
        return base + (offset << 32) + state.stream;
    }
    // Only the stream contribution to future outputs is ranked here.
    // The future input contributions are identical for equal requests.
    u32 future = state.stream;
    u64 local = 0;
    for (unsigned j = 0; j < retained(p, state.g); ++j) {
        future = rotate(future);
        local |= (u64)observe(p, future, 0) << j;
    }
    return base + local;
}

static int install(unsigned p, u64 label) {
    unsigned g;
    for (g = 1; g <= LAST_CUT; ++g) {
        u64 size = block_size(p, g);
        if (label < size) break;
        label -= size;
    }
    if (g > LAST_CUT) return 0;
    state.active = 1;
    state.profile = p;
    state.g = g;
    state.c = g & 7;
    state.stream = 0;
    if (needs_cursor(p)) {
        state.c = (g + (u32)(label >> 32)) & 7;
        state.stream = (u32)label;
    } else if (p == PARITY) {
        state.stream = (u32)label;
    } else {
        // For fold, the first 16 rotations hit distinct opposite pairs.
        // Set one bit per represented pair and leave its partner clear.
        for (unsigned j = 0; j < retained(p, g); ++j) {
            unsigned source = (0u - 5u * (j + 1)) & 31;
            state.stream |= (u32)((label >> j) & 1) << source;
        }
    }
    state.sum = state.history = 0;
    state.left = 1000;
    for (unsigned k = 0; k < g; ++k) arithmetic();
    return 1;
}

static void step(u32 x, u32 b) {
    state.stream = rotate(state.stream) ^ (x + state.g);
    state.c = (state.c + 1 + b) & 7;
    ++state.g;
    u32 halt = state.g == HALT;
    if (!halt) arithmetic();
    if (state.profile == FULL) {
        printf("R %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\n",
               state.g, halt ? 4003u : 40u * state.g, halt ? 6u : 4u,
               halt, halt ? 0u : state.left + 1, 1u, state.sum,
               state.history, state.stream, state.c);
    } else if (state.profile == STOP) {
        printf("R %08x\n", halt);
    } else {
        printf("R %08x %08x\n", halt, observe(state.profile, state.stream, state.c));
    }
    if (halt) retire();
}

int main(void) {
    if (isatty(STDIN_FILENO)) {
        struct termios t;
        if (tcgetattr(STDIN_FILENO, &t)) return 1;
        cfmakeraw(&t);
        if (tcsetattr(STDIN_FILENO, TCSANOW, &t)) return 1;
    }
    setbuf(stdout, NULL);
    struct utsname u;
    if (uname(&u)) return 1;
    printf("LINUX %s\n", u.release);
    for (;;) {
        int valid = 1;
        unsigned op = (unsigned)read_hex(1, &valid);
        if (valid && (op == 0 || op == 1)) {
            unsigned p = (unsigned)read_hex(1, &valid);
            u64 label = op == 1 ? read_hex(16, &valid) : 0;
            retire();
            if (valid && p < PROFILES) {
                if (op == 0) {
                    state.active = 1;
                    state.profile = p;
                    state.left = 1000;
                } else if (!install(p, label)) {
                    puts("INVALID");
                    continue;
                }
                puts("OK");
                continue;
            }
        } else if (valid && op == 2) {
            u32 x = (u32)read_hex(8, &valid);
            u32 b = (u32)read_hex(1, &valid);
            if (valid && state.active && b < 2) {
                step(x, b);
                continue;
            }
        } else if (valid && op == 3 && state.active && state.g >= 1 && state.g <= LAST_CUT) {
            u64 label = encode();
            retire();
            printf("K %08" PRIx32 " %08" PRIx32 "\n", (u32)(label >> 32), (u32)label);
            continue;
        }
        retire();
        puts("INVALID");
    }
}
