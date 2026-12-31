/* Freestanding counterpart of internal/wire. One point-to-point test
 * fixture, one connection, one report outstanding and no network routing.
 * No CPU or UART register state from a previous kernel is needed. */
#include "wire.h"

#define SERVER 0xc0000201u  /* 192.0.2.1 */
#define CLIENT 0xc0000202u  /* 192.0.2.2 */
enum { SERVICE = 9070, MTU = 576, END = 192, ESC = 219, ESC_END, ESC_ESC };
enum { FIN = 1, SYN = 2, RST = 4, PSH = 8, ACK = 16 };
#ifdef BRIDGE
enum { TIMEOUT = 450, RETRY = 10, REPORT_MAX = 75 };
#else
enum { TIMEOUT = 450, RETRY = 10, REPORT_MAX = 73 };
#endif
enum { BAD_STATE = -1, NO_SYN = -2, DISCONNECTED = -3, RECONNECT = -4,
       BAD_REPLY = -5, NO_REPLY = -6 };

static int same(const char *a, const char *b, unsigned n)
{
    for (unsigned i = 0; i < n; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

static int lower_hex(const char *s, unsigned n)
{
    for (unsigned i = 0; i < n; i++)
        if (!(s[i] >= '0' && s[i] <= '9') &&
            !(s[i] >= 'a' && s[i] <= 'f')) return 0;
    return s[n] == 0;
}

static uint16_t get16(const uint8_t *p)
{
    return ((uint16_t)p[0] << 8) | p[1];
}

static uint32_t get32(const uint8_t *p)
{
    return ((uint32_t)get16(p) << 16) | get16(p+2);
}

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = v >> 8;
    p[1] = v;
}

static void put32(uint8_t *p, uint32_t v)
{
    put16(p, v >> 16);
    put16(p+2, v);
}

static uint16_t checksum(const uint8_t *p, unsigned n, uint32_t sum)
{
    while (n >= 2) {
        sum += get16(p);
        p += 2;
        n -= 2;
    }
    if (n) sum += (uint32_t)*p << 8;
    while (sum >> 16) sum = (sum >> 16) + (sum & 65535);
    return (uint16_t)~sum;
}

static uint16_t tcp_sum(const uint8_t *tcp, unsigned n)
{
    return checksum(tcp, n, (SERVER >> 16) + (SERVER & 65535) +
                    (CLIENT >> 16) + (CLIENT & 65535) + 6 + n);
}

static void send(const struct tcp *c, uint32_t seq, uint8_t flags,
                 const char *data, unsigned length)
{
    uint8_t packet[40 + REPORT_MAX];
    uint8_t *tcp = packet + 20;
    for (unsigned i = 0; i < 40; i++) packet[i] = 0;
    packet[0] = 0x45;
    packet[8] = 64;
    packet[9] = 6;
    put16(packet+2, 40 + length);
    put16(packet+6, 0x4000);
    put32(packet+12, SERVER);
    put32(packet+16, CLIENT);
    put16(packet+10, checksum(packet, 20, 0));
    put16(tcp, SERVICE);
    put16(tcp+2, c->port);
    put32(tcp+4, seq);
    put32(tcp+8, c->rcv);
    tcp[12] = 5 << 4;
    tcp[13] = flags;
    put16(tcp+14, 1024);
    for (unsigned i = 0; i < length; i++) tcp[20+i] = data[i];
    put16(tcp+16, tcp_sum(tcp, 20 + length));
    uart_write(END);
    for (unsigned i = 0; i < 40+length; i++) {
        switch (packet[i]) {
        case END: uart_write(ESC); uart_write(ESC_END); break;
        case ESC: uart_write(ESC); uart_write(ESC_ESC); break;
        default: uart_write(packet[i]); break;
        }
    }
    uart_write(END);
}

struct segment {
    uint32_t seq, ack;
    uint16_t port;
    uint8_t flags;
    const uint8_t *bytes;
    unsigned length;
};

static int parse(struct segment *s, const uint8_t *ip, unsigned n)
{
    if (n < 40 || n > MTU || ip[0] != 0x45 || ip[9] != 6 ||
        get16(ip+2) != n || (get16(ip+6) & ~0x4000u) ||
        get32(ip+12) != CLIENT || get32(ip+16) != SERVER ||
        checksum(ip, 20, 0)) return 0;
    const uint8_t *tcp = ip + 20;
    unsigned header = (tcp[12] >> 4) * 4;
    if (header < 20 || header > n-20 || !get16(tcp) ||
        get16(tcp+2) != SERVICE || tcp_sum(tcp, n-20)) return 0;
    s->seq = get32(tcp+4);
    s->ack = get32(tcp+8);
    s->port = get16(tcp);
    s->flags = tcp[13];
    s->bytes = tcp + header;
    s->length = n-20-header;
    return 1;
}

struct decoder {
    unsigned length, escaped, invalid;
    uint8_t packet[MTU];
};

/* Preserve partially received frames across read timeouts. Discard
 * malformed or oversized frames through their terminating END. */
static int feed(struct decoder *d, struct segment *s, uint8_t byte)
{
    if (byte == END) {
        int ok = !d->invalid && !d->escaped && parse(s,d->packet,d->length);
        d->length = d->escaped = d->invalid = 0;
        return ok;
    }
    if (d->invalid || d->length >= MTU) {
        d->invalid = 1;
        return 0;
    }
    if (d->escaped) {
        d->escaped = 0;
        if (byte == ESC_END) byte = END;
        else if (byte == ESC_ESC) byte = ESC;
        else {
            d->invalid = 1;
            return 0;
        }
    } else if (byte == ESC) {
        d->escaped = 1;
        return 0;
    }
    d->packet[d->length++] = byte;
    return 0;
}

/* Each reply is either "hello " or "ack n " plus 32 hex digits and LF.
 * Timeout budget counts idle UART polls. A second bound covers a stuck
 * transmitter producing an unbroken stream of garbage. */
static int exchange(struct tcp *c, unsigned flags, const char *data,
                    unsigned length, const char *prefix)
{
    uint32_t seq = c->snd;
    c->snd += length + !!(flags & SYN);
    struct decoder d;
    d.length = d.escaped = d.invalid = 0;
    struct segment s;
    char line[39];
    unsigned used = 0, confirmed = 0, retry = 0, ticks = 0;
    for (unsigned work = 0; ticks < TIMEOUT && work < 128*MTU; work++) {
        if (!confirmed && ticks >= retry) {
            send(c, seq, flags, data, length);
            retry = ticks + RETRY;
        }
        int b = uart_read();
        if (b < 0) { ticks++; continue; }
        if (!feed(&d,&s,b) || s.port != c->port) continue;
        if (s.flags & (FIN | RST)) return DISCONNECTED;
        if (s.flags & SYN) {
            if (!(flags & SYN) || s.seq+1 != c->rcv) return RECONNECT;
            retry = ticks;
            continue;
        }
        if (!(s.flags & ACK)) continue;
        if (s.ack == c->snd) confirmed = 1;
        if (!s.length) continue;
        /* Unsigned subtraction handles wrapped sequences. Future data
         * is dropped. A duplicate prefix is trimmed before appending. */
        uint32_t skip = c->rcv - s.seq;
        if (s.ack == c->snd && skip < s.length) {
            if (s.length-skip > sizeof(line)-used) return BAD_REPLY;
            for (unsigned i = skip; i < s.length; i++)
                line[used++] = s.bytes[i];
            c->rcv += s.length-skip;
        }
        send(c, c->snd, ACK, 0, 0);
        if (used != sizeof(line)) continue;
        if (!same(line,prefix,6) || line[38] != '\n') return BAD_REPLY;
        line[38] = 0;
        if (!lower_hex(line+6,32) || same(c->challenge,line+6,32))
            return BAD_REPLY;
        for (unsigned i = 0; i <= 32; i++) c->challenge[i] = line[6+i];
        return 0;
    }
    return NO_REPLY;
}

int tcp_accept(struct tcp *c)
{
    struct decoder d;
    d.length = d.escaped = d.invalid = 0;
    struct segment s;
    unsigned ticks = 0;
    for (unsigned work = 0; ticks < TIMEOUT && work < 128*MTU; work++) {
        int b = uart_read();
        if (b < 0) { ticks++; continue; }
        if (!feed(&d,&s,b) || s.length ||
            (s.flags & (SYN | ACK | FIN | RST)) != SYN) continue;
        c->port = s.port;
        c->rcv = s.seq+1;
        /* The isolated serial peer provides the only per-trial entropy.
         * This synthetic sequence is strictly for this in-VM fixture. */
        c->snd = s.seq ^ 0x74637031u;
        c->completed = 0;
        c->challenge[0] = 0;
        return exchange(c, SYN|ACK, 0, 0, "hello ");
    }
    return NO_SYN;
}

int tcp_report(struct tcp *c, unsigned generation, const char *name,
               const char *digest)
{
    if (!c->port || !lower_hex(c->challenge,32) ||
        generation != c->completed+1u || generation > 6 ||
        !lower_hex(digest,64)) return BAD_STATE;
#ifdef BRIDGE
    if (generation != 2 || !same(name,"theseus",8)) return BAD_STATE;
#else
    if (!same(name,"alpha",6) && !same(name,"beta",5)) return BAD_STATE;
#endif
    char report[REPORT_MAX], prefix[] = "ack 0 ";
    unsigned length = 0;
    report[length++] = prefix[4] = '0' + generation;
    report[length++] = ' ';
    while (*name) report[length++] = *name++;
    report[length++] = ' ';
    for (unsigned i = 0; i < 64; i++) report[length++] = digest[i];
    report[length++] = '\n';
    int err = exchange(c, PSH|ACK, report, length, prefix);
    if (!err) c->completed = generation;
    return err;
}
