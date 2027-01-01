/* Only for retirecpu/boot.py's diskless two-vCPU TCG pc. Its one high
   E820 RAM entry is [1 MiB, 256 MiB). Keep the low firmware area and
   all receiver state outside it. Only the restarted AP can enter here. */
#if !defined(AUTONOMOUS) || !defined(REJOIN)
#error "reclamation requires the guest-coordinated AP restart"
#endif
#define FIRST_RAM 0x00100000u
#define END_RAM   0x10000000u
#define NEW_TASK  0x01000000u
#define NEW_ARENA 0x00400000u
_Static_assert(BASE >= END_RAM && NEW_ARENA >= FIRST_RAM &&
               NEW_ARENA + 0xa0000 <= NEW_TASK && NEW_TASK + 20480 <= END_RAM,
               "unexpected guest memory layout");

static void reclaim_ram(void) {
    u32 mode, root;
    __asm__ volatile("mov %%cr0,%0; mov %%cr3,%1":"=r"(mode),"=r"(root));
    if (processor()!=1 || (mode&0x80000001u)!=1 || root) fail("reclaim cpu");
    text("reclaim-start 65280\n");
    volatile u32 *ram=(volatile u32 *)FIRST_RAM;
    const unsigned words=(END_RAM-FIRST_RAM)/sizeof(*ram);
    for (unsigned i=0;i<words;i++) ram[i]=0;
#ifdef DIRTY_PAGE
    ram[words-1]=1;
#endif
    for (unsigned i=0;i<words;i++)
        if (ram[i]) fail("dirty page");
    text("reclaim-clean 65280\n");
}
