#ifndef THESEUS_FLIGHT_H
#define THESEUS_FLIGHT_H
#include "../host/wire.h"

enum { FLIGHT_ROUNDS = 101, FLIGHT_BYTES = 69 };
/* Carried inside the same handoff seal as the CPU and the sequence cursors.
 * The send queue contains an exact copy of one unacknowledged segment.
 * The receive queue has the next complete challenge, not yet consumed. */
struct flight {
    uint32_t seq, out, in, retries;
    char tx[FLIGHT_BYTES];
    char rx[32];
};
int flight_resume(struct tcp *, struct flight *, unsigned);
int flight_report(struct tcp *, struct flight *, unsigned, const char *, const char *);
#endif
