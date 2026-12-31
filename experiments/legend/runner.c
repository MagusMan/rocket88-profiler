/* Headless cycle-profile proof of concept: flat physical addresses < 64 KiB.
 * Other executed code and interrupt entry are retained as separate buckets.
 * Two semihost cycle-counter reads delimit Starfall's timed section.
 */
#include "machine.h"
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
#define FLAT 65536u
#define IRQ FLAT
#define OTHER (FLAT+1)
#define BUCKETS (FLAT+2)
typedef struct {uint64_t hits, steps, penalty;} stat_t;
static stat_t all[BUCKETS], timed[BUCKETS];
static unsigned marks;
static uint64_t start_steps, end_steps;
static mr_machine M;
static FILE *snap;
static uint32_t hud_address;
static unsigned hud_count, snap_count;
static int snap_error;
static void capture(void) { if (fwrite(M.vdp.vram+0x1f000,1,4096,snap)!=4096) snap_error=1; snap_count++; }
void prof_latch(uint64_t steps) {
    if (++marks == 1) start_steps = steps;
    else if (marks == 2) { end_steps = steps; capture(); }
}
static void add(stat_t *p, int steps, int penalty) {
    p->hits++; p->steps += (uint64_t)steps; p->penalty += (uint64_t)penalty;
}
void prof_step(uint32_t addr, int steps, int penalty) {
    unsigned i = addr < FLAT ? addr : addr == UINT32_MAX ? IRQ : OTHER;
    add(&all[i], steps, penalty);
    if (marks == 1) { add(&timed[i], steps, penalty); if (addr==hud_address && ++hud_count>1) capture(); }
}
int main(int argc, char **argv) {
    if (argc != 5) {fprintf(stderr,"usage: %s ROM output.csv text_set_color_addr snapshot.bin\n",argv[0]);return 2;}
    hud_address=(uint32_t)strtoul(argv[3],NULL,16); snap=fopen(argv[4],"wb"); if(!snap)return 2;
    mr_init(&M);
    M.semihost = 1; M.fixed_random = 1;
    if (mr_load(&M,argv[1],NULL)) {perror("ROM");mr_free(&M);return 2;}
    unsigned frames=0;
    while (M.sh_exit < 0 && frames++ < 5000) mr_run_frame(&M);
    int rc=M.sh_exit;
    uint64_t tot=0, bench=0;
    for (unsigned i=0;i<BUCKETS;i++) {tot+=all[i].steps;bench+=timed[i].steps;}
    fprintf(stderr,"markers=%u start_steps=%" PRIu64 " end_steps=%" PRIu64
        " timed_steps=%" PRIu64 " all_steps=%" PRIu64 " emulator_steps=%" PRIu64 "\n",
        marks,start_steps,end_steps,bench,tot,M.steps);
    fprintf(stderr,"hud_entries=%u snapshots=%u\n",hud_count,snap_count);
    if(fclose(snap)) snap_error=1;
    if (snap_error || hud_count!=512 || snap_count!=512 || rc || marks!=2 || tot!=M.steps || bench!=end_steps-start_steps) {
        fprintf(stderr,"Unverified run: exit=%d\n",rc);mr_free(&M);return 3;
    }
    FILE *f=fopen(argv[2],"w");if (!f) {perror("output");mr_free(&M);return 2;}
    fprintf(f,"address,all_hits,all_steps,all_penalty,timed_hits,timed_steps,timed_penalty\n");
    for (unsigned i=0;i<BUCKETS;i++) if (all[i].hits) {
        if (i==IRQ) fprintf(f,"IRQ");
        else if (i==OTHER) fprintf(f,"OTHER");
        else fprintf(f,"0x%04x",i);
        fprintf(f,",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
          all[i].hits,all[i].steps,all[i].penalty,timed[i].hits,timed[i].steps,timed[i].penalty);
    }
    int bad = ferror(f);if (fclose(f))bad=1;
    mr_free(&M);return bad?2:0;
}
