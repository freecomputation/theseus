/* Exercise the fixture's UART protocol in memory, including errors.
 * Include the implementation to reuse its private packet helpers. */
#include "wire.c"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t rx[8192];
static unsigned end, cursor, sent;

int uart_read(void) { return cursor == end ? -1 : rx[cursor++]; }
void uart_write(unsigned char b) { (void)b; sent++; }

static void peer(uint32_t seq, uint32_t ack, unsigned flags,
                 const char *text, unsigned n, int corrupt)
{
    uint8_t ip[MTU] = {0}, *t = ip+20;
    assert(n <= MTU-40 && end+2*MTU+2 <= sizeof(rx));
    ip[0] = 0x45;
    ip[8] = 64;
    ip[9] = 6;
    put32(ip+12, CLIENT);
    put32(ip+16, SERVER);
    put16(ip+2, n+40);
    put16(ip+10, checksum(ip,20,0));
    put16(t, 51113);
    put16(t+2, SERVICE);
    put32(t+4, seq);
    put32(t+8, ack);
    t[12] = 5 << 4;
    t[13] = flags;
    memcpy(t+20, text, n);
    put16(t+16, tcp_sum(t,n+20) ^ corrupt);
    rx[end++] = END;
    for (unsigned i = 0; i < n+40; i++) {
        if (ip[i] == END || ip[i] == ESC) {
            rx[end++] = ESC;
            rx[end++] = ip[i] == END ? ESC_END : ESC_ESC;
        } else {
            rx[end++] = ip[i];
        }
    }
    rx[end++] = END;
}

int main(void)
{
    struct tcp c = {0}, copy;
    uint32_t seq = 0xfffffff0u, next = (seq ^ 0x74637031u)+1;
    char hash[65];
    memset(hash, 'd', 64);
    hash[64] = 0;
    peer(seq,0,SYN,"",0,1);
    assert(tcp_accept(&c) == NO_SYN && !sent);
    peer(seq,0,SYN,"",0,0);
    peer(++seq,next,ACK,"",0,0);
    peer(seq,next,ACK|PSH,"hello 12345678901234567890abcdefabcd01\n",39,0);
    assert(tcp_accept(&c) == 0 && sent);
    assert(c.rcv == seq+39 && c.snd == next && !c.completed);
    assert(!strcmp(c.challenge, "12345678901234567890abcdefabcd01"));
    assert(tcp_report(&c,3,"alpha",hash) == BAD_STATE);
    assert(tcp_report(&c,1,"alpha","bad") == BAD_STATE);
    copy = c;
    assert(tcp_report(&copy,1,"alpha",hash) == NO_REPLY);
    for (unsigned g = 1; g <= 6; g++) {
        char line[40];
        seq += 39;
        next += g%2 ? 73 : 72;
        snprintf(line,sizeof(line),"ack %u %032x\n",g,g);
        if (g == 6) {
            /* Failed exchanges are terminal. Start each with saved state. */
            copy = c;
            peer(seq,0,SYN,"",0,0);
            assert(tcp_report(&copy,6,"beta",hash) == RECONNECT);
            copy = c;
            peer(seq,next,RST|ACK,"",0,0);
            assert(tcp_report(&copy,6,"beta",hash) == DISCONNECTED);
            copy = c;
            peer(seq,next,ACK,"ack 6 00000000000000000000000000000005\n",39,0);
            assert(tcp_report(&copy,6,"beta",hash) == BAD_REPLY);
        }
        /* First fragment, exact duplicate and overlapping suffix. */
        peer(seq,next,ACK,line,13,0);
        peer(seq,next,ACK,line,13,0);
        peer(seq+11,next,ACK,line+11,28,0);
        copy = c;
        assert(tcp_report(&copy,g,g%2 ? "alpha" : "beta",hash) == 0);
        assert(copy.rcv == seq+39 && copy.snd == next && copy.completed == g);
        assert(!memcmp(copy.challenge,line+6,32));
        c = copy;
    }
    assert(sizeof(c) == 44 && cursor == end);
    puts("pass: six reports, wrap, duplicates, overlap, checksum, sequence, digest format, timeout, reconnect, reset, replay");
}
