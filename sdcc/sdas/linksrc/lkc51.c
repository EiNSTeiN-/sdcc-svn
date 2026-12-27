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

struct reservation {
        struct reservation *next;
        char space;
        unsigned start, end;
};
static struct reservation *reserved;

static void
bad_record(void)
{
        fprintf(stderr, "?ASlink-Error-Invalid C51 record in %s\n",
                hp && hp->m_id ? hp->m_id : "unknown module");
        lkexit(ER_FATAL);
}

static char *
field(void)
{
        char *v = strtok(NULL, " \t\r\n");
        if (!v)
                bad_record();
        return v;
}

static unsigned
number(unsigned limit)
{
        char *s = field(), *end;
        unsigned long n = strtoul(s, &end, 10);
        if (*end || *s == '-' || n > limit)
                bad_record();
        return (unsigned)n;
}

/* __at equates occupy no bytes in an ASxxxx area. Mark them before
 * normal allocation, including SSEG. Repeated declarations may alias. */
void
c51_reserve(unsigned long *xram)
{
        struct reservation *r;
        for (r = reserved; r; r = r->next) {
                unsigned i;
                for (i = r->start; i < r->end; i++)
                        if (r->space == 'X')
                                xram[i >> 5] |= 1UL << (i & 31);
                        else
                                idatamap[i] = 'A';
        }
}

void
c51_record(char *line)
{
        char *kind = strtok(line, " \t\r\n");
        if (!kind || !hp || !hp->m_id)
                bad_record();
        if (!strcmp(kind, "v1")) {
                c51_active = 1;
        } else if (!strcmp(kind, "reserve")) {
                struct reservation *r = (struct reservation *) new(sizeof(*r));
                char *space = field();
                unsigned limit = *space == 'X' ? 65536 : 256;
                if (space[1] || (*space != 'X' && *space != 'I'))
                        bad_record();
                r->space = *space;
                r->start = number(limit - 1);
                r->end = r->start + number(limit - r->start);
                r->next = reserved;
                reserved = r;
        } else if (!strcmp(kind, "abi")) {
                struct interface *decl = (struct interface *) new(sizeof(*decl));
                decl->module = hp;
                decl->symbol = lkpsym(field(), 0);
                if (!decl->symbol)
                        bad_record();
                decl->layout = strsto(field());
                decl->next = interfaces;
                interfaces = decl;
        } else {
                bad_record();
        }
        if (strtok(NULL, " \t\r\n"))
                bad_record();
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
        if (!c51_active)
                return;
        /* A stock linker leaves this symbol undefined, so it cannot
         * silently accept an interface it has not checked. */
        marker = lkpsym("__sdcc_c51_v1", 1);
        marker->s_type |= S_DEF;
        marker->s_addr = 1;
        check_interfaces();
}
