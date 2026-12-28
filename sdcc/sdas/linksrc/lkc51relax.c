/* Opt-in MCS-51 function relaxation. SPDX-License-Identifier: GPL-3.0-or-later */
#include "aslink.h"

/* Pass zero collects logical instruction bytes, including T records whose
 * opcode and operand lie in different records. Pass one still performs all
 * normal relocations. A checked suffix shares the owner's bytes. */
struct reference {
        struct sym *symbol;
        struct area *area;
        a_uint addend;
        int mode, local_branch;
        struct reference *next;
};

struct octet {
        struct reference *ref;
        a_uint offset;          /* new offset of this original byte */
        a_uint target;          /* resolved destination of a direct transfer */
        unsigned char value, length, relocated, drop, replace, output;
        unsigned char local, fixed, keep;
};

struct c51_plan {
        struct c51_plan *next;
        struct c51_plan *owner; /* NULL for relaxation, self for a fixed-width owner */
        char *name;
        struct area *area;
        struct octet *code;
        a_uint size, used;
};

int c51_relaxing;
static int measure;
static struct c51_plan *plans;
static struct reference *interior;
static struct head *text_header;

static void
fail(const char *area, const char *reason)
{
        fprintf(stderr, "?ASlink-Error-C51 relaxation %s: %s\n", area, reason);
        lkexit(ER_FATAL);
}

static struct c51_plan *
select_function(const char *text, size_t len, int owner)
{
        struct c51_plan *p;
        char *name;
        if (len <= 5 || len >= NCPS || (strncmp(text, "C51F_", 5) && strncmp(text, "C51L_", 5)))
                fail(text, "expected a C51F_ or C51L_ area name");
        for (p = plans; p; p = p->next)
                if (strlen(p->name) == len && !strncmp(p->name, text, len)) {
                        /* Several entries can end in the same owner. Each
                         * is checked independently against the full body. */
                        if (owner && p->owner == p)
                                return p;
                        fail(p->name, "duplicate selection");
                }
        name = (char *)new(len + 1);
        memcpy(name, text, len);
        p = (struct c51_plan *)new(sizeof(*p));
        if (owner)
                p->owner = p;
        p->name = name;
        p->next = plans;
        plans = p;
        c51_relaxing = 1;
        return p;
}

int
c51_relax_option(char *line)
{
        const char *name, *end, *rest, *sep;
        int suffix = !strncmp(line, "-c51-suffix=", 12);
        if (!strncmp(line, "-c51-measure", 12) && !line[12 + strspn(line+12, " \t\r\n")]) {
                c51_relaxing = measure = 1;
                return 1;
        }
        if (!suffix && strncmp(line, "-c51-relax=", 11))
                return 0;
        name = line + (suffix ? 12 : 11);
        end = name + strcspn(name, " \t\r\n;");
        rest = end + strspn(end, " \t\r\n");
        if (*rest && *rest != ';')
                fail(line, "extra text after function name");
        sep = memchr(name, ':', end - name);
        if (suffix) {
                struct c51_plan *child, *parent;
                if (!sep || memchr(sep + 1, ':', end - sep - 1))
                        fail(name, "expected -c51-suffix=ENTRY:OWNER");
                parent = select_function(sep + 1, end - sep - 1, 1);
                child = select_function(name, sep - name, 0);
                child->owner = parent;
        } else
                select_function(name, end - name, 0);
        return 1;
}

void
c51_relax_init(void)
{
        if (!plans)
                fail("-c51-measure", "select at least one function with -c51-relax=AREA");
        if (measure && (oflag || mflag || uflag || sflag))
                fail("-c51-measure", "cannot combine measurements with output files");
#if SDCDB
        if (yflag)
                fail("-y", "debug line addresses cannot be relaxed");
#endif
#if NOICE
        if (jflag)
                fail("-j", "debug line addresses cannot be relaxed");
#endif
        /* SDCC requests -u by default. A contracted listing would no
         * longer describe the instruction addresses or byte columns. */
        uflag = 0;
}

static struct c51_plan *
select_area(struct area *a)
{
        struct c51_plan *p;
        if (a->a_relax)
                return a->a_relax;
        for (p = plans; p; p = p->next) {
                if (strcmp(a->a_id, p->name))
                        continue;
                p->area = a;
                p->size = a->a_axp->a_size;
                if (!p->size || p->size > 0x10000)
                        fail(p->name, "invalid function size");
                p->code = (struct octet *)calloc(p->size + 1, sizeof(*p->code));
                if (!p->code)
                        fail(p->name, "out of memory");
                a->a_relax = p;
                return p;
        }
        return NULL;
}

static struct area *
destination(struct reference *ref)
{
        if (!ref->symbol)
                return ref->area;
        return ref->symbol->s_axp ? ref->symbol->s_axp->a_bap : NULL;
}

/* Record only full word relocations as transfer candidates. For byte
 * selections the assembler may have inserted one or two extra bytes.
 * Remember nonzero addends even in unselected areas: their symbols can
 * resolve later, including in a library module. */
void
c51_relax_record(int kind)
{
        struct area *a;
        struct c51_plan *p;
        struct reference *refs[NTXT] = { NULL };
        int widths[NTXT] = { 0 };
        int i, index, previous;

        if (kind == 'T') {
                if (text_header)
                        fail("T", "missing relocation record");
                text_header = hp;
                rtcnt = 0;
                while (more()) {
                        if (rtcnt == NTXT || (rtval[rtcnt] = eval()) > 255)
                                fail("T", "invalid text record");
                        ++rtcnt;
                }
                return;
        }
        if (kind == 'P') {
                text_header = NULL;
                return;
        }
        if (!hp || hp != text_header || rtcnt < a_bytes || eval() || eval())
                fail("R", "invalid text/relocation pair");
        text_header = NULL;
        index = (int)evword();
        if (index < 0 || index >= hp->h_narea || !hp->a_list[index])
                fail("R", "bad area index");
        a = hp->a_list[index]->a_bap;
        p = select_area(a);
        if (radix != 16 || !hilo || a_bytes != 3 || ASxxxx_VERSION != 3)
                fail(a->a_id, "requires XH3 input objects");
        if (p && ((rtval[0] << 16) | (rtval[1] << 8) | rtval[2]) != p->used)
                fail(p->name, "sparse or overlapping function text");
        previous = 3;
        while (more()) {
                struct reference *ref;
                int pos, width, mode = (int)eval();
                a_uint addend = 0;
                int word;
                if ((mode & R_ESCAPE_MASK) == R_ESCAPE_MASK)
                        mode = ((mode & ~R_ESCAPE_MASK) << 8) | eval();
                pos = (int)eval();
                index = (int)evword();
                word = !(mode & ~R3_SYM);
                if (mode & R3_BYTE)
                        width = mode & R_BYT3 ? 3 : mode & R3_BYTX ? 2 : 1;
                else
                        width = IS_C24(mode) || IS_R_J19(mode) ? 3 : 2;
                if (pos < previous || pos > rtcnt - width)
                        fail(a->a_id, "invalid relocation offset");
                previous = pos + width;
                if (p && !word && (!(mode & R3_BYTE) || (mode & R3_PCR)))
                        fail(p->name, "requires long direct transfers and local relative branches");
                for (i = pos; i < previous; ++i)
                        addend = (addend << 8) | rtval[i];
                if (!p && !addend)
                        continue;
                if (!(mode & R3_SYM) && (IS_R_J11(mode) || IS_R_J19(mode)) && index == 0xffff)
                        continue;
                ref = (struct reference *)new(sizeof(*ref));
                if (mode & R3_SYM) {
                        if (index < 0 || index >= hp->h_nsym || !hp->s_list[index])
                                fail(a->a_id, "bad symbol index");
                        ref->symbol = hp->s_list[index];
                } else {
                        if (index < 0 || index >= hp->h_narea || !hp->a_list[index])
                                fail(a->a_id, "bad area reference");
                        ref->area = hp->a_list[index]->a_bap;
                }
                ref->addend = addend;
                ref->mode = mode;
                if (addend) {
                        ref->next = interior;
                        interior = ref;
                }
                refs[pos] = ref;
                widths[pos] = word ? 0 : width;
        }
        if (!p)
                return;
        for (i = 3; i < rtcnt; ++i) {
                struct octet *b;
                if (p->used == p->size)
                        fail(p->name, "text exceeds declared area size");
                b = &p->code[p->used++];
                b->value = rtval[i];
                if (!refs[i])
                        continue;
                b->relocated = 1;
                b->ref = refs[i];
                if (widths[i])
                        i += widths[i] - 1;
                else {
                        if (p->used == p->size)
                                fail(p->name, "truncated word relocation");
                        b[1].relocated = 1;
                        b[1].value = rtval[++i];
                        ++p->used;
                }
        }
}

/* MCS-51 instruction lengths. Reject reserved A5 and PC-dependent
 * tables rather than interpreting their contents as instructions. */
static const unsigned char lengths[256] = {
        1,2,3,1,1,2,1,1,1,1,1,1,1,1,1,1,
        3,2,3,1,1,2,1,1,1,1,1,1,1,1,1,1,
        3,2,1,1,2,2,1,1,1,1,1,1,1,1,1,1,
        3,2,1,1,2,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,3,2,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,3,2,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,3,2,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,1,2,3,2,2,2,2,2,2,2,2,2,2,
        2,2,2,1,1,3,2,2,2,2,2,2,2,2,2,2,
        3,2,2,1,2,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,1,1,0,2,2,2,2,2,2,2,2,2,2,
        2,2,2,1,3,3,3,3,3,3,3,3,3,3,3,3,
        2,2,2,1,1,2,1,1,1,1,1,1,1,1,1,1,
        2,2,2,1,1,3,1,1,2,2,2,2,2,2,2,2,
        1,2,1,1,1,2,1,1,1,1,1,1,1,1,1,1,
        1,2,1,1,1,2,1,1,1,1,1,1,1,1,1,1
};

static int
relative(unsigned op)
{
        return op == 0x10 || op == 0x20 || op == 0x30 ||
               op == 0x40 || op == 0x50 || op == 0x60 ||
               op == 0x70 || op == 0x80 || op == 0xd5 ||
               (op >= 0xb4 && op <= 0xbf) || (op >= 0xd8 && op <= 0xdf);
}

static int
transfer(unsigned op)
{
        return op == 0x02 || op == 0x12;
}

/* Only a numeric external or an explicitly placed function is stable
 * before area allocation. Other direct transfers retain their full width. */
static void
decode(struct c51_plan *p)
{
        a_uint i;
        for (i = 0; i < p->size; i += p->code[i].length) {
                struct octet *b = &p->code[i];
                struct reference *ref;
                struct area *a;
                unsigned op = b->value;
                b->length = lengths[op];
                if (!b->length || b->relocated || i + b->length > p->size)
                        fail(p->name, "invalid or truncated instruction");
                if (op == 0x73 || op == 0x83 || (op & 15) == 1)
                        fail(p->name, "computed jump, PC-relative table or existing short transfer");
                if (!transfer(op))
                        continue;
                ref = b[1].ref;
                if (!ref || (ref->mode & R3_BYTE)) {
                        if (b[1].relocated || b[2].relocated)
                                fail(p->name, "split transfer relocation");
                        b->target = (b[1].value << 8) | b[2].value;
                        continue;
                }
                if (p->owner)
                        continue;       /* preserve both original instruction streams */
                a = destination(ref);
                if (ref->symbol && !(ref->symbol->s_type & S_DEF))
                        continue;
                if (a && (!a->a_function || !a->a_bset || a->a_axp->a_axp))
                        continue;
                if (a == p->area && ref->addend) {
                        b->local = ref->local_branch = 1;
                        continue;
                }
                b->fixed = 1;
                b->target = (a ? a->a_addr : 0) + ref->addend +
                            (ref->symbol ? ref->symbol->s_addr : 0);
        }
}

static void
replace(struct octet *b, unsigned value)
{
        b->replace = 1;
        b->output = value & 255;
}

/* Fixed targets are decided in final PC order. An internal forward
 * branch may itself move the destination across a page. Start short,
 * then permanently widen invalid local transfers and recalculate until
 * none crosses a page. Every retry fixes at least one more width. */
static void
project(struct c51_plan *p)
{
        a_uint i, offset, base = p->area->a_addr;
        int retry;
        do {
                offset = 0;
                retry = 0;
                for (i = 0; i < p->size; ++i) {
                        struct octet *b = &p->code[i];
                        b->offset = offset;
                        if (b->fixed)
                                b[2].drop = c51_same_page(base + offset, b->target, 0);
                        if (b->local)
                                b[2].drop = !b->keep;
                        offset += !b->drop;
                }
                p->code[p->size].offset = offset;
                for (i = 0; i < p->size; i += p->code[i].length) {
                        struct octet *b = &p->code[i];
                        a_uint dest;
                        if (!b->local)
                                continue;
                        dest = b[1].ref->addend;
                        if (dest >= p->size || !p->code[dest].length)
                                fail(p->name, "local transfer does not target an instruction");
                        b->target = base + p->code[dest].offset;
                        if (!b->keep && !c51_same_page(base + b->offset, b->target, 0))
                                b->keep = retry = 1;
                }
        } while (retry);

        for (i = 0; i < p->size; i += p->code[i].length) {
                struct octet *b = &p->code[i];
                if (relative(b->value)) {
                        struct octet *last = b + b->length - 1;
                        int delta = last->value;
                        long dest = (long)i + b->length + (delta < 128 ? delta : delta - 256);
                        if (last->relocated || dest < 0 || dest >= p->size || !p->code[dest].length)
                                fail(p->name, "relative branch does not target a local instruction");
                        delta = (int)p->code[dest].offset - (int)b[b->length].offset;
                        if (delta < -128 || delta > 127)
                                fail(p->name, "relative branch out of range");
                        replace(last, delta);
                } else if (transfer(b->value)) {
                        if (b[2].drop) {
                                replace(b, (b->value - 1) | ((b->target >> 3) & 0xe0));
                                replace(b + 1, b->target);
                        } else if (b->local) {
                                replace(b + 1, b->target >> 8);
                                replace(b + 2, b->target);
                        }
                }
        }
}

/* The shorter definition has its own entry symbol and calling convention.
 * Resolve its address before making decisions about calls to it. */
static void
place_suffix(struct c51_plan *p)
{
        struct c51_plan *owner = p->owner;
        struct area *a = p->area;
        a_uint start;

        if (owner->size <= p->size ||
            owner->area->a_function->window != a->a_function->window)
                fail(p->name, "expected a shorter function in the same CODE window");
        start = owner->area->a_addr + (owner->size - p->size);
        if (a->a_bset && a->a_addr != start)
                fail(p->name, "base disagrees with shared suffix");
        if (a->a_function->limit && start + p->size > a->a_function->limit)
                fail(p->name, "shared suffix exceeds its assigned CODE interval");
        a->a_addr = start;
        a->a_bset = 1;
}

/* Compare instruction boundaries and relocation expressions, including
 * byte selection and addends. Unrelocated bytes alone are ambiguous. */
static void
check_suffix(struct c51_plan *p)
{
        struct c51_plan *owner = p->owner;
        struct octet *body = owner->code + (owner->size - p->size);
        a_uint i;

        if (!body->length)
                fail(p->name, "suffix starts inside an instruction");
        for (i = 0; i < p->size; ++i) {
                struct octet *a = &p->code[i], *b = &body[i];
                struct reference *x = a->ref, *y = b->ref;
                if (a->value != b->value || a->length != b->length ||
                    a->relocated != b->relocated || (x == NULL) != (y == NULL))
                        fail(p->name, "suffix instructions differ");
                if (x && (x->symbol != y->symbol || x->area != y->area ||
                          x->addend != y->addend || x->mode != y->mode))
                        fail(p->name, "suffix relocations differ");
        }
}

void
c51_relax_plan(void)
{
        struct c51_plan *p;
        struct reference *ref;
        int i;
        if (text_header)
                fail("T", "missing relocation record");
        for (p = plans; p; p = p->next) {
                struct area *a = p->area;
                if (!a || !a->a_function || a->a_axp->a_axp ||
                    (!a->a_bset && (!p->owner || p->owner == p)))
                        fail(p->name, "requires one explicitly placed function area");
                if (p->used != p->size)
                        fail(p->name, "incomplete function text");
        }
        for (p = plans; p; p = p->next)
                if (p->owner && p->owner != p)
                        place_suffix(p);
        for (p = plans; p; p = p->next)
                decode(p);
        for (i = 0; i < NHASH; ++i) {
                struct sym *s;
                for (s = symhash[i]; s; s = s->s_sp)
                        if (s->s_axp && s->s_axp->a_bap->a_relax && s->s_addr)
                                fail(s->s_id, "exported symbol inside a relaxed area");
        }
        for (ref = interior; ref; ref = ref->next) {
                struct area *a = destination(ref);
                if (a && a->a_relax && !ref->local_branch)
                        fail(a->a_id, "reference to an interior address");
        }
        for (p = plans; p; p = p->next) {
                int shared = p->owner && p->owner != p;
                if (shared)
                        check_suffix(p);
                project(p);
                if (!measure)
                        p->area->a_axp->a_size = shared ? 0 : p->code[p->size].offset;
        }
        if (measure) {
                fputs("C51 estimates only. No area allocation or image output.\n", stdout);
                c51_relax_map(stdout);
                lkexit(lkerr ? ER_ERROR : 0);
        }
}

void
c51_relax_map(FILE *out)
{
        struct c51_plan *p;
        if (plans)
                fputc('\n', out);
        for (p = plans; p; p = p->next) {
                a_uint i, base = p->area->a_addr, limit = p->area->a_function->limit;
                a_uint size = p->code[p->size].offset;
                if (p->owner) {
                        if (p->owner != p)
                                fprintf(out, "C51 suffix %06x %06x %s %s\n", (unsigned)base,
                                        (unsigned)p->size, p->name, p->owner->name);
                        continue;
                }
                fprintf(out, "C51 size %s %06x %u %u %06x %s\n", p->name, (unsigned)base,
                        (unsigned)p->size, (unsigned)size, (unsigned)limit,
                        !limit ? "unbounded" : base + size > limit ? "over" : "fits");
                for (i = 0; i < p->size; i += p->code[i].length) {
                        struct octet *b = &p->code[i];
                        struct reference *r;
                        const char *reason, *op, *name;
                        if (!transfer(b->value))
                                continue;
                        r = b[1].ref;
                        name = !r ? "-" : r->symbol ? r->symbol->s_id : r->area->a_id;
                        op = b->value == 0x12 ? (b[2].drop ? "ACALL" : "LCALL") :
                                               (b[2].drop ? "AJMP" : "LJMP");
                        reason = b[2].drop ? "same-page" : !r ? "literal" :
                                 b->keep ? "local-long" : b->fixed ? "page-or-bank" : "unplaced";
                        fprintf(out, "C51 transfer %s %06x %06x %s ", p->name,
                                (unsigned)(base + i), (unsigned)(base + b->offset), op);
                        if (r && !b->fixed && !b->local)
                                fputs("------", out);
                        else
                                fprintf(out, "%06x", (unsigned)b->target);
                        fprintf(out, " %s %s\n", name, reason);
                }
        }
}

/* ASlink has already reduced byte selections and relocated operands.
 * Advance one original offset per surviving logical byte, even for the
 * third byte of a transfer that this pass is about to remove. */
int
c51_relax_emit(struct area *a, a_uint base)
{
        struct c51_plan *p = a->a_relax;
        int i;
        if (p->owner)
                return p->owner == p;   /* emit only the owner at its full width */
        if (base > p->size)
                fail(p->name, "text address changed between passes");
        pc = a->a_addr + p->code[base].offset;
        rtval[0] = (pc >> 16) & 255;
        rtval[1] = (pc >> 8) & 255;
        rtval[2] = pc & 255;
        for (i = 3; i < rtcnt; ++i) {
                struct octet *b;
                if (!rtflg[i])
                        continue;
                if (base >= p->size)
                        fail(p->name, "text size changed between passes");
                b = &p->code[base++];
                if (b->drop)
                        rtflg[i] = 0;
                else if (b->replace)
                        rtval[i] = b->output;
        }
        return 1;
}
