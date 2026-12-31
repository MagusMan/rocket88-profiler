/* Headless Rocket88 cycle profiler. Legacy mode uses two semihost latches.
 * Address mode profiles an inclusive start, exclusive stop physical PC.
 * Attribution is by physical address anywhere in SDRAM, so banked code is
 * counted per bank. I/O and unbacked addresses are retained in OTHER,
 * hardware interrupt entry in IRQ.
 */
#include "machine.h"
#include <errno.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
/* Counters are allocated per 8 KiB physical page, on first execution. */
#define PAGE_SIZE 0x2000u
#define PAGES (SDRAM_SIZE / PAGE_SIZE)
/* The machine's 16-bit MMU page number times 8 KiB, plus page offset. */
#define MAX_PHYS 0x1fffffffu
#define DEFAULT_REGION_FRAMES 300u
#define MAX_FRAMES 1000000u

typedef struct {uint64_t hits, steps, penalty;} stat_t;
typedef struct {stat_t all, timed;} counter_t;
static counter_t *pages[PAGES], irq, other;
static uint64_t total_steps, timed_steps, timed_penalty;
static unsigned marks;
static int region_mode;
static uint32_t start_address, stop_address;
static uint64_t start_steps, end_steps, start_clocks, end_clocks;
static mr_machine M;

void prof_latch(uint64_t steps) {
    if (region_mode) return;
    if (++marks == 1) start_steps = steps;
    else if (marks == 2) end_steps = steps;
}

/* Called by instrumented machine.c immediately before a real instruction,
 * never on an idle HLT or accepted hardware interrupt. IRQ entry during
 * an active interval is still counted by prof_step. Stop before the fetch,
 * so the stop instruction has no side effects and is absent from all totals. */
int prof_boundary(uint32_t addr, uint64_t steps, uint64_t clocks) {
    if (!region_mode) return 0;
    if (marks == 0 && addr == start_address) {
        marks = 1;
        start_steps = steps;
        start_clocks = clocks;
    } else if (marks == 1 && addr == stop_address) {
        marks = 2;
        end_steps = steps;
        end_clocks = clocks;
        return 1;
    }
    return 0;
}

static void add(stat_t *p, int steps, int penalty) {
    p->hits++; p->steps += (uint64_t)steps; p->penalty += (uint64_t)penalty;
}

void prof_step(uint32_t addr, int steps, int penalty) {
    counter_t *c = addr == UINT32_MAX ? &irq : &other;
    if (addr < SDRAM_SIZE) {
        counter_t **page = &pages[addr / PAGE_SIZE];
        if (!*page && !(*page = calloc(PAGE_SIZE, sizeof **page))) {perror("counters");exit(2);}
        c = *page + addr % PAGE_SIZE;
    }
    add(&c->all, steps, penalty);
    total_steps += (uint64_t)steps;
    if (marks == 1) {
        add(&c->timed, steps, penalty);
        timed_steps += (uint64_t)steps;
        timed_penalty += (uint64_t)penalty;
    }
}

static void print_row(FILE *f, const char *label, const counter_t *c) {
    if (!c->all.hits) return;
    fprintf(f,"%s,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
        label,c->all.hits,c->all.steps,c->all.penalty,c->timed.hits,c->timed.steps,c->timed.penalty);
}

/* Addresses and counts accept decimal or hexadecimal with 0x prefix.
 * Reject signs, whitespace, trailing characters, overflow and malformed hex. */
static int parse_uint(const char *s, uint32_t max, uint32_t *out) {
    char *end;
    unsigned long long v;
    if (!s || s[0] < '0' || s[0] > '9') return 0;
    errno = 0;
    v = strtoull(s, &end, (s[0]=='0' && (s[1]=='x' || s[1]=='X')) ? 16 : 10);
    if (errno || *end || end == s || v > max) return 0;
    *out = (uint32_t)v;
    return 1;
}

static void usage(const char *name) {
    fprintf(stderr,
        "usage: %s ROM output.csv\n"
        "       %s ROM output.csv --start PHYS --stop PHYS [--max-frames N]"
        " [--semihost] [--fixed-random BYTE]\n"
        "  PHYS: numeric physical MMU address (0x-prefixed hex or decimal)\n"
        "  Start inclusive, first stop after start exclusive. Default limit: %u frame calls.\n"
        "  Address mode disables semihosting by default; --semihost is opt-in.\n",
        name, name, DEFAULT_REGION_FRAMES);
}

int main(int argc, char **argv) {
    int region_start=0, region_stop=0, limit_set=0, sh_enabled=0, rng_set=0;
    uint32_t frame_limit=5000, rng=1;
    if (argc == 2 && !strcmp(argv[1],"--help")) {usage(argv[0]);return 0;}
    if (argc < 3) {usage(argv[0]);return 2;}
    if (argc > 3) {
        region_mode=1;
        frame_limit=DEFAULT_REGION_FRAMES;
        for (int i=3;i<argc;i++) {
            if (!strcmp(argv[i],"--start") && !region_start && i+1<argc
                    && parse_uint(argv[i+1],MAX_PHYS,&start_address)) {region_start=1;i++;}
            else if (!strcmp(argv[i],"--stop") && !region_stop && i+1<argc
                    && parse_uint(argv[i+1],MAX_PHYS,&stop_address)) {region_stop=1;i++;}
            else if (!strcmp(argv[i],"--max-frames") && !limit_set && i+1<argc
                    && parse_uint(argv[i+1],MAX_FRAMES,&frame_limit) && frame_limit) {limit_set=1;i++;}
            else if (!strcmp(argv[i],"--semihost") && !sh_enabled) sh_enabled=1;
            else if (!strcmp(argv[i],"--fixed-random") && !rng_set && i+1<argc
                    && parse_uint(argv[i+1],255,&rng)) {rng_set=1;i++;}
            else {fprintf(stderr,"Invalid or repeated argument: %s\n",argv[i]);usage(argv[0]);return 2;}
        }
        if (!region_start || !region_stop || start_address==stop_address) {
            fprintf(stderr,"Address mode requires distinct --start and --stop physical addresses.\n");
            return 2;
        }
    }
    mr_init(&M);
    M.semihost = region_mode ? sh_enabled : 1;
    M.fixed_random = region_mode && !rng_set ? -1 : (int)rng;
    if (!M.sdram || mr_load(&M,argv[1],NULL)) {perror("ROM");mr_free(&M);return 2;}
    unsigned frames=0;
    while (M.sh_exit < 0 && frames < frame_limit && (!region_mode || marks < 2)) {
        frames++;
        if (!mr_run_frame(&M) && region_mode) break;
    }
    int rc=M.sh_exit;
    uint64_t tot=total_steps, bench=timed_steps, penalty=timed_penalty;

    if (region_mode) {
        const char *state=marks==0 ? "start_not_reached" : marks==1 ? "stop_not_reached" : "complete";
        fprintf(stderr,"region=%s start=0x%08" PRIx32 " stop=0x%08" PRIx32 " frame_calls=%u\n",
                state,start_address,stop_address,frames);
        if (marks!=2 || tot!=M.steps || bench!=end_steps-start_steps || !bench ||
                end_clocks<start_clocks || end_clocks-start_clocks<bench*8+penalty) {
            fprintf(stderr,"Unverified region: exit=%d marks=%u; no CSV written.\n",rc,marks);
            mr_free(&M);return 3;
        }
        fprintf(stderr,"start_steps=%" PRIu64 " end_steps=%" PRIu64
            " timed_steps=%" PRIu64 " all_steps=%" PRIu64 " emulator_steps=%" PRIu64 "\n",
            start_steps,end_steps,bench,tot,M.steps);
        fprintf(stderr,"timed_read_penalty_master_clocks=%" PRIu64
            " timed_work_master_clocks=%" PRIu64 " elapsed_master_clocks=%" PRIu64 "\n",
            penalty,bench*8+penalty,end_clocks-start_clocks);
    } else {
        /* Preserve the original replay output format and validation. */
        fprintf(stderr,"markers=%u start_steps=%" PRIu64 " end_steps=%" PRIu64
            " timed_steps=%" PRIu64 " all_steps=%" PRIu64 " emulator_steps=%" PRIu64 "\n",
            marks,start_steps,end_steps,bench,tot,M.steps);
        if (rc || marks!=2 || tot!=M.steps || bench!=end_steps-start_steps) {
            fprintf(stderr,"Unverified run: exit=%d\n",rc);mr_free(&M);return 3;
        }
    }

    FILE *f=fopen(argv[2],"w");if (!f) {perror("output");mr_free(&M);return 2;}
    fprintf(f,"address,all_hits,all_steps,all_penalty,timed_hits,timed_steps,timed_penalty\n");
    for (unsigned p=0;p<PAGES;p++) {
        if (!pages[p]) continue;
        for (unsigned i=0;i<PAGE_SIZE;i++) {
            char label[16];
            snprintf(label,sizeof label,"0x%04x",p*PAGE_SIZE+i);
            print_row(f,label,&pages[p][i]);
        }
    }
    print_row(f,"IRQ",&irq);
    print_row(f,"OTHER",&other);
    int bad = ferror(f);if (fclose(f))bad=1;
    mr_free(&M);return bad?2:0;
}
