/* Link-time MCS-51 RAM overlays. SPDX-License-Identifier: GPL-3.0-or-later */
#include "aslink.h"

/* A frame is one function's automatic storage in one memory space.
 * The ASxxxx area extension carries all ordinary local relocations.
 * Private names are scoped by the header, even for same-named files. */
struct function;
struct edge {
        struct edge *next;
        char *name;
        struct function *target;
};

struct function {
        struct function *next, *root;
        struct head *module;
        char *name, *flags;
        const char *reason;
        struct edge *calls;
        unsigned char *reach;
        unsigned index;
        int incoming, opaque, frame, callback, interrupt;
};

struct escape {
        struct escape *next;
        struct head *module;
        char *name;
};

struct slot {
        struct slot *next;
        char *name;
        unsigned offset, size;
};

struct frame {
        struct frame *next, *leader, *member;
        struct function *owner;
        struct areax *area;
        struct slot *slots;
        unsigned size, group;
        char space;
};

int c51_overlays;
static struct function *functions;
static struct escape *callbacks;
static struct frame *frames;
static unsigned count;

static void
overlay_error(const char *why, const char *name)
{
        fprintf(stderr, "?ASlink-Error-C51 overlays: %s: %s\n", name, why);
        lkexit(ER_FATAL);
}

/* Calls, slots and address-taken records may precede the definition. */
static struct function *
node(char *name)
{
        struct function *f;
        for (f = functions; f; f = f->next)
                if (f->module == hp && !strcmp(f->name, name))
                        return f;
        f = (struct function *)new(sizeof(*f));
        f->name = strsto(name);
        f->module = hp;
        f->index = count++;
        f->next = functions;
        functions = f;
        return f;
}

static struct frame *
find_frame(struct areax *area)
{
        struct frame *f;
        for (f = frames; f; f = f->next)
                if (f->area == area)
                        return f;
        return NULL;
}

static struct areax *
frame_area(char *name)
{
        int i;
        if (strncmp(name, "C51O", 4) || !name[4] || !strchr("DIX", name[4]) ||
            !name[5] || name[5 + strspn(name+5, "0123456789")])
                c51_bad_record();
        for (i = 0; i < hp->h_narea; i++) {
                struct areax *x = hp->a_list[i];
                if (x && !strcmp(x->a_bap->a_id, name) && x->a_size &&
                    x->a_bap->a_flag == (name[4] == 'X' ? A_XDATA : 0))
                        return x;
        }
        c51_bad_record();
        return NULL;
}

int
c51_overlay_record(char *kind)
{
        if (!strcmp(kind, "overlays")) {
                if (hp->h_overlays)
                        c51_bad_record();
                hp->h_overlays = c51_overlays = 1;
                return 1;
        }
        if (!hp->h_overlays)
                return 0;
        if (!strcmp(kind, "node")) {
                struct function *f = node(c51_field());
                char *flags = c51_field();
                if (f->flags || flags[0] != '-' || flags[1 + strspn(flags+1, "SIAROF")])
                        c51_bad_record();
                f->flags = strsto(flags);
                f->opaque = strchr(flags, 'O') != NULL;
                f->callback = strchr(flags, 'A') != NULL;
        } else if (!strcmp(kind, "call")) {
                struct function *f = node(c51_field());
                struct edge *e = (struct edge *)new(sizeof(*e));
                e->name = strsto(c51_field());
                e->next = f->calls;
                f->calls = e;
        } else if (!strcmp(kind, "callback")) {
                struct escape *e = (struct escape *)new(sizeof(*e));
                e->name = strsto(c51_field());
                e->module = hp;
                e->next = callbacks;
                callbacks = e;
        } else if (!strcmp(kind, "frame")) {
                struct frame *f = (struct frame *)new(sizeof(*f));
                struct frame **p;
                f->owner = node(c51_field());
                f->owner->frame = 1;
                f->area = frame_area(c51_field());
                f->space = f->area->a_bap->a_id[4];
                if (find_frame(f->area))
                        c51_bad_record();
                /* Stable largest-first order. A leader is always large
                 * enough for every subsequent member of its group. */
                for (p = &frames; *p && (*p)->area->a_size >= f->area->a_size; p = &(*p)->next)
                        ;
                f->next = *p;
                *p = f;
        } else if (!strcmp(kind, "slot")) {
                struct frame *f = find_frame(frame_area(c51_field()));
                struct slot *s = (struct slot *)new(sizeof(*s));
                if (!f)
                        c51_bad_record();
                s->name = strsto(c51_field());
                s->size = c51_number(f->area->a_size - f->size);
                if (!s->size)
                        c51_bad_record();
                s->offset = f->size;
                f->size += s->size;
                s->next = f->slots;
                f->slots = s;
        } else {
                return 0;
        }
        return 1;
}

static struct function *
lookup(struct head *module, char *name)
{
        struct function *f, *external = NULL;
        for (f = functions; f; f = f->next) {
                if (strcmp(f->name, name))
                        continue;
                if (f->module == module)
                        return f;
                if (!strchr(f->flags, 'S'))
                        external = f;
        }
        return external;
}

static int
reaches(struct function *from, struct function *to)
{
        return from->reach[to->index >> 3] & (1u << (to->index & 7));
}

/* Each vertex is queued at most once, including the starting vertex
 * if a cycle returns to it. Avoid recursion on the host's stack. */
static void
transitive_calls(struct function *start, struct function **queue)
{
        struct function *v = start;
        unsigned take = 0, put = 0;
        start->reach = (unsigned char *)new((count + 7) / 8);
        for (;;) {
                struct edge *e;
                for (e = v->calls; e; e = e->next) {
                        struct function *t = e->target;
                        if (!t || reaches(start, t))
                                continue;
                        start->reach[t->index >> 3] |= 1u << (t->index & 7);
                        queue[put++] = t;
                }
                if (take == put)
                        return;
                v = queue[take++];
        }
}

/* An uninstrumented module can call an exported entry at an unknown
 * point. Give that entry and its descendants independent storage. */
static void
resolve_calls(void)
{
        struct function *f;
        struct escape *e;
        struct head *h;
        struct function **queue;

        if (!functions)
                return;
        for (f = functions; f; f = f->next)
                if (!f->flags)
                        overlay_error("missing function record", f->name);
        for (f = functions; f; f = f->next) {
                struct edge *call;
                for (call = f->calls; call; call = call->next) {
                        call->target = lookup(f->module, call->name);
                        if (call->target)
                                call->target->incoming = 1;
                        else
                                f->opaque = 1;
                }
        }
        for (e = callbacks; e; e = e->next) {
                f = lookup(e->module, e->name);
                if (f)
                        f->callback = 1;
        }
        for (h = headp; h; h = h->h_hp) {
                int i;
                if (h->h_overlays)
                        continue;
                for (i = 0; i < h->h_nsym; i++) {
                        if (h->s_list[i] && (f = lookup(h, h->s_list[i]->s_id)) != NULL)
                                f->callback = 1;
                }
        }
        queue = (struct function **)new(count * sizeof(*queue));
        for (f = functions; f; f = f->next)
                transitive_calls(f, queue);
}

/* A shared frame needs one known foreground root. Exclude asynchronous
 * subtrees, escaped functions, reentrant subtrees, all callers of opaque
 * code and every pair related by even a transitive call. */
static void
classify(void)
{
        struct function *f, *g;
        int opaque_interrupt = 0;
        for (f = functions; f; f = f->next) {
                int isr = strchr(f->flags, 'I') != NULL;
                int reentrant = strchr(f->flags, 'R') != NULL;
                if (reaches(f, f) && (f->frame || strchr(f->flags, 'F')))
                        overlay_error("recursive frame requires reentrant storage", f->name);
                for (g = functions; g; g = g->next) {
                        if (f != g && !reaches(f, g))
                                continue;
                        if (g->opaque) {
                                f->reason = "opaque-call";
                                if (isr)
                                        opaque_interrupt = 1;
                        }
                        if (isr) {
                                g->interrupt++;
                                g->reason = "interrupt";
                        } else if (f->callback) {
                                g->reason = "callback";
                        } else if (reentrant) {
                                g->reason = "reentrant";
                        }
                        if (!f->incoming && !isr) {
                                if (g->root && g->root != f)
                                        g->reason = "multiple-roots";
                                g->root = f;
                        }
                }
        }
        for (f = functions; f; f = f->next) {
                if ((f->frame || strchr(f->flags, 'F')) &&
                    (f->interrupt > 1 || (f->interrupt && f->root)))
                        overlay_error("interrupt reentry requires reentrant storage", f->name);
                if (opaque_interrupt)
                        f->reason = "opaque-interrupt";
                if (!f->root && !f->reason)
                        f->reason = "no-root";
        }
}

static int
can_share(struct frame *leader, struct frame *f)
{
        struct function *fn = f->owner;
        struct frame *m;
        if (f->space != leader->space || leader->owner->reason || fn->reason ||
            fn->root != leader->owner->root)
                return 0;
        for (m = leader; m; m = m->member)
                if (m->owner == fn || reaches(m->owner, fn) || reaches(fn, m->owner))
                        return 0;
        return 1;
}

static void
group_frames(void)
{
        struct frame *f, *g;
        unsigned groups = 0;

        for (f = frames; f; f = f->next) {
                if (f->size != f->area->a_size)
                        overlay_error("frame size differs from slot sizes", f->owner->name);
                for (g = frames; g != f; g = g->next)
                        if (g == g->leader && can_share(g, f))
                                break;
                f->leader = g;
                if (g == f) {
                        f->group = ++groups;
                } else {
                        f->member = g->member;
                        g->member = f;
                        f->group = g->group;
                }
        }
}

static int
space_index(char space)
{
        return space == 'D' ? 0 : space == 'I' ? 1 : 2;
}

/* Retain every extension in its original object's area table. Move
 * extensions onto the native RAM lists so symbols, the memory summary,
 * startup routines and the stack allocator see each group exactly once.
 * Nonleaders get their leader's address after ordinary area allocation. */
static void
merge_frames(void)
{
        struct area **p = &areap, *a;
        struct area *base[3] = {NULL};
        struct areax *last[3] = {NULL};
        struct frame *f;
        while ((a = *p) != NULL) {
                struct areax *part = a->a_axp;
                if (!strncmp(a->a_id, "C51O", 4)) {
                        for (; part; part = part->a_axp)
                                if (!find_frame(part))
                                        overlay_error("missing frame record", a->a_id);
                        *p = a->a_ap;
                        continue;
                }
                if (!strcmp(a->a_id, "DSEG") || !strcmp(a->a_id, "ISEG") || !strcmp(a->a_id, "XSEG")) {
                        int space = space_index(a->a_id[0]);
                        for (; part->a_axp; part = part->a_axp)
                                ;
                        base[space] = a;
                        last[space] = part;
                }
                p = &a->a_ap;
        }
        for (f = frames; f; f = f->next) {
                int space = space_index(f->space);
                struct areax *part = f->area;
                if (!base[space])
                        overlay_error("missing base area", part->a_bap->a_id);
                part->a_bap = base[space];
                part->a_axp = NULL;
                if (f != f->leader)
                        part->a_size = 0;
                last[space]->a_axp = part;
                last[space] = part;
        }
}

void
c51_overlay_resolve(void)
{
        if (!c51_overlays)
                return;
        resolve_calls();
        classify();
        group_frames();
        merge_frames();
}

void
c51_overlay_finish(void)
{
        struct frame *f;
        for (f = frames; f; f = f->next)
                f->area->a_addr = f->leader->area->a_addr;
}

void
c51_overlay_map(FILE *out)
{
        struct frame *f;
        unsigned allocated[3] = {0}, total[3] = {0};
        int i;
        if (!c51_overlays)
                return;
        fprintf(out, "\nC51 overlays (space, base, bytes, group, module:function, policy)\n");
        for (f = frames; f; f = f->next) {
                struct function *fn = f->owner;
                struct slot *s;
                int space = space_index(f->space);
                total[space] += f->size;
                if (f == f->leader)
                        allocated[space] += f->size;
                fprintf(out, "C51 frame %c %04x %04x %u %s:%s %s\n",
                        f->space, (unsigned)f->area->a_addr, f->size, f->group,
                        fn->module->m_id, fn->name, fn->reason ? fn->reason :
                        f->leader->member ? "shared" : "separate");
                for (s = f->slots; s; s = s->next)
                        fprintf(out, "C51 slot  %c %04x %04x %u %s:%s\n", f->space,
                                (unsigned)f->area->a_addr + s->offset, s->size, f->group,
                                fn->module->m_id, s->name);
        }
        for (i = 0; i < 3; i++)
                fprintf(out, "C51 %s frames %u bytes, allocated %u, saved %u\n",
                        i == 0 ? "DATA" : i == 1 ? "IDATA" : "XDATA",
                        total[i], allocated[i], total[i] - allocated[i]);
}
