#ifndef THESEUS_HOST_DIGEST_H
#define THESEUS_HOST_DIGEST_H

#include <stdint.h>

/* One-shot SHA-256 for the lab's small checkpoint and workload buffers. */
void digest(const void *src, uint32_t len, uint8_t out[32]);

#endif
