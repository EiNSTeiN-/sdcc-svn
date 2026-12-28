/* MCS-51 C51 object records and placement. SPDX-License-Identifier: GPL-3.0-or-later */
#include "aslink.h"

/* Records are written after the ASxxxx symbol directory. They survive
 * archive extraction and are associated with a header, even when two
 * files have the same module name. */
struct interface {
        struct interface *next;
        struct head *module;
        struct sym *symbol;
        char *layout;
};

static struct interface *interfaces;
static int c51_active;
int c51_functions;

struct c51_function {
        char *label;
        unsigned window;       /* zero for ordinary CODE, bank + 1 for a body */
        a_uint limit;          /* optional exclusive end of a caller-supplied slot */
};

struct reservation {
        struct reservation *next;
        char space;
        unsigned start, end;
};
static struct reservation *reserved;
static unsigned xbase;

void
c51_bad_record(void)
{
        fprintf(stderr, "?ASlink-Error-Invalid C51 record in %s\n",
                hp && hp->m_id ? hp->m_id : "unknown module");
        lkexit(ER_FATAL);
}

char *
c51_field(void)
{
        char *v = strtok(NULL, " \t\r\n");
        if (!v)
                c51_bad_record();
        return v;
}

/* CODE uses ASxxxx's 24-bit linear image addresses. The CPU sees the
 * low word and the latch selects the high byte for the window only. */
struct binding {
        struct binding *next;
        struct sym *symbol;
};
static struct binding *imports;
static struct {
        unsigned selector, mask, window, gates, marker, strobe, shift;
        unsigned char used[256];
        int active, tagged;
} banks;

static void
bank_error(const char *message)
{
        fprintf(stderr, "?ASlink-Error-C51 banks: %s\n", message);
        lkexit(ER_FATAL);
}

static void
function_error(struct area *a, const char *message)
{
        fprintf(stderr, "?ASlink-Error-C51 function %s: %s\n", a->a_id, message);
        lkexit(ER_FATAL);
}

/* The object directory precedes all C51 records. A local function has an
 * area and a label here, but need not be in the global symbol table. */
static void
function_record(void)
{
        char *name = c51_field();
        int i;
        for (i = 0; i < hp->h_narea; ++i) {
                struct areax *part = hp->a_list[i];
                struct area *a;
                if (!part || strcmp(part->a_bap->a_id, name))
                        continue;
                a = part->a_bap;
                if (a->a_function || a->a_axp != part)
                        function_error(a, "duplicate area, use distinct module and function names");
                if (a->a_flag != A_CODE || (strncmp(name, "C51F_", 5) && strncmp(name, "C51L_", 5)))
                        c51_bad_record();
                a->a_function = (struct c51_function *) new(sizeof(*a->a_function));
                a->a_function->label = strsto(c51_field());
                a->a_function->window = c51_number(256);
                c51_functions = 1;
                return;
        }
        c51_bad_record();
}

/* -b AREA=base[:end] uses an exclusive limit. Only an explicit function
 * record enables this extension to the ASlink base expression. */
void
c51_function_base(struct area *a, a_uint base)
{
        int c = getnb();
        if (a->a_bset)
                function_error(a, "duplicate base");
        if (c == ':') {
                char *end;
                unsigned long value = strtoul(ip, &end, 0);
                if (ip == end || value <= base || value > 0x1000000)
                        function_error(a, "invalid exclusive end");
                a->a_function->limit = value;
                ip = end;
                c = getnb();
        }
        if (c && c != ';')
                function_error(a, "invalid base or exclusive end");
        a->a_addr = base;
        a->a_bset = 1;
}

void
c51_config(char *line)
{
        unsigned v[6] = {0};
        unsigned count = 0, mask;
        if (banks.window)
                bank_error("duplicate --keil-banks");
        for (;;) {
                char *end;
                unsigned long value = strtoul(line, &end, 0);
                if (line == end || *line == '-' || value > 65535 || count >= 6)
                        bank_error("expected SFR,mask,window,gates[,marker,strobe]");
                v[count++] = value;
                if (!*end)
                        break;
                if (*end != ',')
                        bank_error("unexpected character in --keil-banks");
                line = end + 1;
        }
        if ((count != 4 && count != 6) || v[0] < 0x80 || v[0] > 255 ||
            v[0] == 0x81 || v[0] == 0x82 || v[0] == 0x83 || v[0] == 0xd0 || v[0] == 0xe0 ||
            v[0] == 0xf0 || !v[1] || v[1] > 255 || !v[2] || v[3] >= v[2] ||
            (count == 6 && (v[4] < 32 || v[4] > 127 || v[5] > 255 || (v[5] & v[1]))))
                bank_error("invalid SFR, selector mask, CODE ranges, marker or write strobe");
        banks.selector = v[0];
        banks.mask = v[1];
        banks.window = v[2];
        banks.gates = v[3];
        banks.marker = v[4];
        banks.strobe = v[5];
        for (mask = banks.mask; !(mask & 1); mask >>= 1)
                banks.shift++;
        if (mask & (mask + 1))
                bank_error("selector mask must have contiguous bits");
}

static void
define_absolute(char *name, unsigned address)
{
        struct sym *s = lkpsym(name, 1);
        if ((s->s_type & S_DEF) && (s->s_axp || s->s_addr != address)) {
                fprintf(stderr, "?ASlink-Error-Conflicting C51 binding for %s\n", name);
                lkerr++;
                return;
        }
        s->s_type |= S_DEF;
        s->s_addr = address;
}

static void
bind_entry(char *name, unsigned address)
{
        struct binding *b;
        struct sym *s = lkpsym(name, 0);
        if (!s)
                c51_bad_record();
        define_absolute(name, address);
        for (b = imports; b; b = b->next)
                if (b->symbol == s)
                        return;
        b = (struct binding *) new(sizeof(*b));
        b->next = imports;
        imports = b;
        b->symbol = s;
}

static void
resolve_banks(void)
{
        unsigned i;
        if (!banks.active)
                return;
        if (!banks.window)
                bank_error("supply --keil-banks when linking banked definitions");
        if (banks.tagged && !banks.marker)
                bank_error("a tagged gate requires a logical bank marker");
        define_absolute("__c51_selector", banks.selector);
        define_absolute("__c51_keep", 255 ^ banks.mask);
        define_absolute("__c51_strobe", banks.strobe);
        if (banks.tagged)
                define_absolute("__c51_marker", banks.marker);
        for (i = 0; i < 256; i++) {
                char name[32];
                if (!banks.used[i])
                        continue;
                if (i > (banks.mask >> banks.shift))
                        bank_error("bank number does not fit selector mask");
                sprintf(name, "__c51_select_%u", i);
                define_absolute(name, i << banks.shift);
        }
}

/* Single functions use normal ASxxxx area relocations. An explicit base
 * is an exact placement, even if the ordinary allocator would move it. */
static int
place_function(struct area *a)
{
        struct c51_function *fn = a->a_function;
        struct areax *part = a->a_axp;
        a_uint first = 0, end = banks.active ? banks.window : 0x10000;
        a_uint start;
        int pinned = a->a_bset;

        if (part->a_axp)
                function_error(a, "another object contributes to the same area");
        if (fn->window) {
                unsigned n = fn->window - 1;
                if (!banks.active || !banks.used[n])
                        function_error(a, "missing bank declaration");
                first = (n << 16) | banks.window;
                end = (n + 1) << 16;
        } else if (!pinned) {
                return 0;       /* follows the ordinary CODE location counter */
        }
        start = pinned ? a->a_addr : first;
        if (start < first || start >= end || fn->limit > end)
                function_error(a, "outside its CODE window");
        if (fn->limit)
                end = fn->limit;
        if (part->a_size > end - start)
                function_error(a, "does not fit the assigned CODE interval");
        a->a_addr = start;
        a->a_bset = 1;
        lnksect2(a, 1);
        if (pinned && a->a_addr != start)
                function_error(a, "placement overlaps another CODE area");
        if (a->a_addr > end - part->a_size)
                function_error(a, "CODE window overflow");
        return 1;
}

/* These areas have their own location counters. Advancing the ordinary
 * CODE counter here would move following common routines into a bank. */
int
c51_place(struct area *area)
{
        unsigned start, limit, end;
        struct areax *x;
        if (area->a_function)
                return place_function(area);
        if (!banks.active || !(area->a_flag & A_CODE))
                return 0;
        if (!strcmp(area->a_id, "C51GATES")) {
                start = banks.gates;
                limit = banks.window;
        } else if (!strncmp(area->a_id, "C51B", 4)) {
                char *tail;
                unsigned long n = strtoul(area->a_id + 4, &tail, 10);
                if (*tail || tail == area->a_id + 4 || n > 255 || !banks.used[n])
                        bank_error("unrecognized bank area");
                start = (n << 16) | banks.window;
                limit = (n + 1) << 16;
        } else {
                return 0;
        }
        if (area->a_bset && area->a_addr != start)
                bank_error("conflicting area base");
        area->a_bset = 1;
        area->a_addr = start;
        for (x = area->a_axp, end = start; x; x = x->a_axp) {
                if (x->a_size > limit - end)
                        bank_error("common gates or bank body overflow");
                end += x->a_size;
        }
        lnksect2(area, 1);
        if (area->a_addr != start || area->a_size != end - start)
                bank_error("bank placement overlaps another CODE section");
        for (x = area->a_axp; x; x = x->a_axp) {
                if (x->a_size && x->a_addr != start)
                        bank_error("non-contiguous bank placement");
                start += x->a_size;
        }
        return 1;
}

a_uint
c51_code_limit(void)
{
        return banks.active ? ((banks.mask >> banks.shift) + 1u) << 16 : 65536;
}

/* AJMP and ACALL read the high five bits of the PC after the instruction.
 * The 16-bit PC wraps independently of the selector. Absolute CPU operands
 * use the current mapping, and common CODE is visible in every bank. */
int
c51_same_page(a_uint site, a_uint target, int absolute)
{
        if (((site + 2) ^ target) & 0xf800)
                return 0;
        return absolute || (banks.active && target < banks.window) ||
               (site >> 16) == (target >> 16);
}

void
c51_check_range(a_uint addr, a_uint size)
{
        struct binding *b;
        for (b = imports; b; b = b->next)
                if (b->symbol->s_addr >= addr && b->symbol->s_addr - addr < size)
                        bank_error("linked CODE overlaps a fixed entry");
}

void
c51_check_code(void)
{
        struct area *a;
        struct binding *b;
        if (banks.window)
                for (b = imports; b; b = b->next)
                        if (b->symbol->s_addr >= banks.window)
                                bank_error("fixed entry must be in common CODE");
        for (a = areap; a; a = a->a_ap) {
                struct areax *x;
                if (!(a->a_flag & A_CODE) || (a->a_flag & A3_ABS))
                        continue;
                for (x = a->a_axp; x; x = x->a_axp) {
                        if (!x->a_size)
                                continue;
                        if (a->a_function && !a->a_function->window &&
                            (x->a_addr >= 0x10000 || x->a_size > 0x10000 - x->a_addr))
                                function_error(a, "CODE window overflow");
                        if (banks.active && strncmp(a->a_id, "C51B", 4) &&
                            !(a->a_function && a->a_function->window) &&
                            x->a_addr + x->a_size > banks.window)
                                bank_error("common CODE extends into the bank window");
                        c51_check_range(x->a_addr, x->a_size);
                }
        }
}

void
c51_map(FILE *out)
{
        struct binding *b;
        struct area *a;
        c51_overlay_map(out);
        if (c51_functions)
                fputc('\n', out);
        for (a = areap; a; a = a->a_ap)
                if (a->a_function)
                        fprintf(out, "C51 function %06x %06x %s %s %s\n",
                                (unsigned)a->a_addr, (unsigned)a->a_size, a->a_id,
                                a->a_axp->a_bhp->m_id, a->a_function->label);
        if (banks.active)
                fprintf(out, "\nC51 common gates %04x, bank window %04x-ffff, selector %02x mask %02x\n",
                        banks.gates, banks.window, banks.selector, banks.mask);
        for (b = imports; b; b = b->next)
                fprintf(out, "C51 fixed CODE %04x %s\n", (unsigned)b->symbol->s_addr, b->symbol->s_id);
}

unsigned
c51_number(unsigned limit)
{
        char *s = c51_field(), *end;
        unsigned long n = strtoul(s, &end, 10);
        if (*end || *s == '-' || n > limit)
                c51_bad_record();
        return (unsigned)n;
}

/* __at equates occupy no bytes in an ASxxxx area. Mark them before
 * normal allocation, including SSEG. Repeated declarations may alias. */
void
c51_reserve(unsigned long *xram)
{
        struct reservation *r;
        struct area *a;
        /* Rn follows PSW even without explicit __using(n) declarations. */
        if (c51_overlays)
                memset(idatamap, 'A', 32);
        if (c51_overlays || reserved)
                for (a = areap; a; a = a->a_ap)
                        if (!strcmp(a->a_id, "XSEG"))
                                xbase = a->a_addr;
        if (banks.tagged)
                idatamap[banks.marker] = 'A';
        for (r = reserved; r; r = r->next) {
                unsigned i;
                for (i = r->start; i < r->end; i++)
                        if (r->space == 'X')
                                xram[i >> 5] |= 1UL << (i & 31);
                        else
                                idatamap[i] = 'A';
        }
}

/* Startup clears XSEG and copies XISEG using a single base and length
 * each. An equate or parameter block must never split either range.
 * Search the 16-bit memory bytewise, including unaligned exact fits. */
int
c51_xdata_fit(struct area *a, a_uint *addr, const unsigned long *map)
{
        struct areax *part;
        unsigned first = *addr, at, size = 0, limit = 65536u;
        if ((!c51_overlays && !reserved) ||
            (strcmp(a->a_id, "XSEG") && strcmp(a->a_id, "XISEG") && strcmp(a->a_id, "PSEG")))
                return 0;
        if (xram_size >= 0 && xbase < limit && (unsigned long)xram_size < limit - xbase &&
            strcmp(a->a_id, "PSEG"))
                limit = xbase + (unsigned)xram_size;
        for (part = a->a_axp; part; part = part->a_axp) {
                if (part->a_size > limit - size)
                        goto full;
                size += part->a_size;
        }
        if (!size)
                return 1;
        for (at = first; at < limit; at++) {
                if (map[at >> 5] & (1UL << (at & 31)))
                        first = at + 1;
                else if (at + 1 - first == size) {
                        *addr = first;
                        return 1;
                }
        }
full:
        fprintf(stderr, "?ASlink-Error-C51 XDATA placement outside configured region for %s\n", a->a_id);
        lkexit(ER_FATAL);
        return 1;
}

void
c51_record(char *line)
{
        char *kind = strtok(line, " \t\r\n");
        if (!kind || !hp || !hp->m_id)
                c51_bad_record();
        /* Each object must identify its own format. A version record
         * from an earlier member of an archive cannot cover this one. */
        if (!strcmp(kind, "v1")) {
                if (hp->h_c51)
                        c51_bad_record();
                hp->h_c51 = c51_active = 1;
        } else if (!hp->h_c51) {
                c51_bad_record();
        } else if (!strcmp(kind, "function")) {
                function_record();
        } else if (!strcmp(kind, "bank")) {
                banks.active = 1;
                banks.used[c51_number(255)] = 1;
                banks.tagged |= c51_number(1);
        } else if (!strcmp(kind, "import")) {
                char *name = c51_field();
                bind_entry(name, c51_number(65535));
        } else if (!strcmp(kind, "reserve")) {
                struct reservation *r = (struct reservation *) new(sizeof(*r));
                char *space = c51_field();
                unsigned limit = *space == 'X' ? 65536 : 256;
                if (space[1] || (*space != 'X' && *space != 'I'))
                        c51_bad_record();
                r->space = *space;
                r->start = c51_number(limit - 1);
                r->end = r->start + c51_number(limit - r->start);
                r->next = reserved;
                reserved = r;
        } else if (!strcmp(kind, "abi")) {
                struct interface *decl = (struct interface *) new(sizeof(*decl));
                decl->module = hp;
                decl->symbol = lkpsym(c51_field(), 0);
                if (!decl->symbol)
                        c51_bad_record();
                decl->layout = strsto(c51_field());
                decl->next = interfaces;
                interfaces = decl;
        } else if (!c51_overlay_record(kind)) {
                c51_bad_record();
        }
        if (strtok(NULL, " \t\r\n"))
                c51_bad_record();
}

static void
check_interfaces(void)
{
        struct interface *a, *b;
        struct head *h;
        int i;
        for (a = interfaces; a; a = a->next) {
                for (b = interfaces; b != a; b = b->next)
                        if (b->symbol == a->symbol)
                                break;
                if (b != a) {
                        if (strcmp(a->layout, b->layout)) {
                                fprintf(stderr, "?ASlink-Error-Conflicting C51 interface for %s in %s and %s (%s vs %s)\n",
                                        a->symbol->s_id, a->module->m_id, b->module->m_id, a->layout, b->layout);
                                lkerr++;
                        }
                        continue;
                }
                /* A C caller with an ordinary prototype also disagrees.
                 * Assembly imports have no SDCC option record. */
                for (h = headp; h; h = h->h_hp) {
                        if (!h->h_sdcc)
                                continue;
                        for (i = 0; i < h->h_nsym; i++)
                                if (h->s_list[i] == a->symbol)
                                        break;
                        if (i == h->h_nsym)
                                continue;
                        for (b = interfaces; b; b = b->next)
                                if (b->module == h && b->symbol == a->symbol)
                                        break;
                        if (!b) {
                                fprintf(stderr, "?ASlink-Error-Missing C51 interface for %s in %s\n",
                                        a->symbol->s_id, h->m_id);
                                lkerr++;
                        }
                }
        }
}

void
c51_resolve(void)
{
        struct sym *marker;
        struct head *h;
        if (!c51_active)
                return;
        /* A stock linker leaves this symbol undefined, so it cannot
         * silently accept an interface it has not checked. */
        marker = lkpsym("__sdcc_c51_v1", 1);
        for (h = headp; h; h = h->h_hp) {
                int i;
                for (i = 0; i < h->h_nsym; i++)
                        if (h->s_list[i] == marker)
                                break;
                if (!!h->h_c51 != (i < h->h_nsym)) {
                        fprintf(stderr, "?ASlink-Error-Missing C51 marker or records in %s\n", h->m_id);
                        lkexit(ER_FATAL);
                }
        }
        marker->s_type |= S_DEF;
        marker->s_addr = 1;
        check_interfaces();
        resolve_banks();
        c51_overlay_resolve();
}
