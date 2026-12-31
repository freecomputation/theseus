#ifndef THESEUS_HOST_WIRE_H
#define THESEUS_HOST_WIRE_H

#include <stdint.h>

/* No pointers into the departing kernel. At a handoff the last report
 * has been acknowledged and the complete next challenge has arrived. */
struct tcp {
    uint32_t snd, rcv;
    uint16_t port;
    uint8_t completed;
    char challenge[33];
};

/* The kernel supplies a private SLIP UART, separate from its console.
 * uart_read returns -1 after approximately 100ms of inactivity. */
int uart_read(void);
void uart_write(unsigned char byte);

int tcp_accept(struct tcp *c);
int tcp_report(struct tcp *c, unsigned generation, const char *name,
               const char *digest);

#endif
