/* Reuse the original IPv4/SLIP codec, checksum, parser and opening
 * handshake. The steady state is a two-request pipeline over one TCP
 * stream. This deliberately bounded fixture has no routing or listeners
 * outside the two emulated UARTs. */
#include "../host/wire.c"
#include "flight.h"

_Static_assert((unsigned)FLIGHT_BYTES <= (unsigned)REPORT_MAX, "report exceeds segment buffer");

/* One sender record at a time, up to one full next input buffered.
 * A successor starts here, after retirement of its predecessor. */
static int pump(struct tcp *c, struct flight *p, unsigned need)
{
    struct decoder d;
    d.length = d.escaped = d.invalid = 0;
    unsigned idle = 0;
    for (unsigned work = 0; work < 128*MTU && idle < TIMEOUT; work++) {
        if (!p->out && p->in == need) return 0;
        int b = uart_read();
        if (b < 0) {
            ++idle;
            if (p->out && idle % 5 == 0) {
                send(c,p->seq,PSH|ACK,p->tx,p->out);
                ++p->retries;
            }
            continue;
        }
        struct segment s;
        if (!feed(&d,&s,b) || s.port != c->port) continue;
        if (s.flags & (FIN|RST|SYN)) return DISCONNECTED;
        if (!(s.flags & ACK)) continue;
        if (s.ack == c->snd) p->out = 0;
        if (!s.length) continue;
        /* Only contiguous new bytes advance rcv.nxt. ACK duplicate
         * prefixes again, and leave future bytes to retransmission. */
        uint32_t skip = c->rcv - s.seq;
        if (s.ack == c->snd && skip < s.length) {
            if (s.length-skip > need-p->in) return BAD_REPLY;
            for (unsigned i = skip; i < s.length; i++)
                p->rx[p->in++] = s.bytes[i];
            c->rcv += s.length-skip;
        }
        send(c,c->snd,ACK,0,0);
    }
    return NO_REPLY;
}

int flight_resume(struct tcp *c, struct flight *p, unsigned g)
{
    if (g >= FLIGHT_ROUNDS || g != c->completed || !c->port) return BAD_STATE;
    if (g) {
        if (p->in != sizeof(p->rx) || p->out != sizeof(p->tx) ||
            p->seq+p->out != c->snd || !lower_hex(p->rx,sizeof(p->rx)) ||
            same(p->rx,c->challenge,sizeof(p->rx))) return BAD_STATE;
        /* Promote the input which crossed the jump, before admitting
         * more data. No instruction in the old image is needed. */
        for (unsigned i = 0; i < sizeof(p->rx); i++) c->challenge[i] = p->rx[i];
        p->in = 0;
    } else if (p->in || p->out || p->retries) {
        return BAD_STATE;
    }
    return pump(c,p,g+1<FLIGHT_ROUNDS ? sizeof(p->rx) : 0);
}

int flight_report(struct tcp *c, struct flight *p, unsigned g, const char *name,
                  const char *digest)
{
    if (g != c->completed+1u || g > FLIGHT_ROUNDS || p->out ||
        p->in != (g < FLIGHT_ROUNDS ? sizeof(p->rx) : 0) ||
        !lower_hex(digest,64) || (name[0] != 'a' && name[0] != 'b'))
        return BAD_STATE;
    p->tx[0] = '0'+g/100;
    p->tx[1] = '0'+g/10%10;
    p->tx[2] = '0'+g%10;
    p->tx[3] = name[0];
    for (unsigned i = 0; i < 64; i++) p->tx[4+i] = digest[i];
    p->tx[68] = '\n';
    p->seq = c->snd;
    p->out = sizeof(p->tx);
    c->snd += p->out;
    c->completed = g;
    send(c,p->seq,PSH|ACK,p->tx,p->out);
    /* Each real jump occurs immediately, without reading the ACK.
       Only the final record is drained in the sending kernel. */
    return g == FLIGHT_ROUNDS ? pump(c,p,0) : 0;
}
