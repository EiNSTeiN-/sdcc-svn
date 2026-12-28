/* MCS-51 C51 function interfaces. SPDX-License-Identifier: GPL-2.0-or-later */
#include "common.h"
#include "ralloc.h"
#include "gen.h"
#include "dbuf_string.h"

static set *privateInterfaces, *indirectBlocks;

/* A callback loaded from memory need not have a named declaration or
   definition in this link. Its function type still owns the whole
   parameter block, including any scratch space used by the callee. */
void
c51IndirectCall (sym_link *type)
{
  if (IS_FUNC (type) && FUNC_KEIL_SPACE (type))
    addSetIfnotP (&indirectBlocks, type);
}

static unsigned
c51BlockSize (const sym_link *type)
{
  value *arg;
  unsigned size = FUNC_KEIL_SPAN (type);
  if (!size)
    for (arg = FUNC_ARGS (type); arg; arg = arg->next)
      size += getSize (arg->type);
  return size;
}

/* A single block can be reached by name and through different pointers.
   Keep the named ABI records, but reserve each physical range once. */
static void
c51ReserveBlock (FILE *of, sym_link *type, set **reserved)
{
  sym_link *other;
  unsigned size = c51BlockSize (type);
  for (other = setFirstItem (*reserved); other; other = setNextItem (*reserved))
    if ((FUNC_KEIL_SPACE (type) == S_XDATA) == (FUNC_KEIL_SPACE (other) == S_XDATA) &&
        FUNC_KEIL_BASE (type) == FUNC_KEIL_BASE (other) && size == c51BlockSize (other))
      return;
  addSet (reserved, type);
  fprintf (of, ";!C51 reserve %c %u %u\n",
           FUNC_KEIL_SPACE (type) == S_XDATA ? 'X' : 'I', FUNC_KEIL_BASE (type), size);
}

static void
c51Layout (FILE *of, sym_link *type)
{
  unsigned i;
  for (i = 0; i < 4 && FUNC_KEIL_LAYOUT (type)[i]; i++)
    fprintf (of, ".%s", keilRegisters[FUNC_KEIL_LAYOUT (type)[i]].name);
  for (i = 0; i < 8; i++)
    if (type->funcAttrs.preserved_regs[i])
      fprintf (of, ".P%u", i);
}

/* Keep the extended interface in the object itself. In particular, two
   pointers of equal width need not name the same address space. */
static void
c51Type (FILE *of, sym_link *type)
{
  if (IS_FUNCPTR (type))
    {
      fprintf (of, "f%u.%u", getSize (type), FUNC_ISKEIL (type->next));
      c51Layout (of, type->next);
    }
  else if (IS_PTR (type))
    fprintf (of, "p%u.%u", getSize (type), DCL_TYPE (type));
  else if (IS_VOID (type))
    fputc ('v', of);
  else if (IS_BIT (type))
    fputc ('b', of);
  else
    fprintf (of, "%c%u", IS_FLOAT (type) ? 'f' : SPEC_USIGN (type) ? 'u' : 'i', getSize (type));
}

void
c51Interfaces (FILE *of)
{
  symbol *sym;
  sym_link *block;
  bool marked = options.keil_overlays || options.function_sections || indirectBlocks;
  set *reserved = NULL;
  set *functions = privateInterfaces ? unionSets (privateInterfaces, publics, THROW_DEST) : publics;

  if (marked)
    fprintf (of, "\t.globl __sdcc_c51_v1\n;!C51 v1\n");
  if (options.keil_overlays)
    fprintf (of, ";!C51 overlays\n");
  for (sym = setFirstItem (functions); sym; sym = setNextItem (functions))
    {
      sym_link *t = sym->type;
      value *arg;
      if (!IS_FUNC (t) || (!FUNC_KEIL_SPACE (t) && !FUNC_KEIL_IMPORT (t) &&
                            !FUNC_KEIL_GATE (t) && !FUNC_KEIL_RESULT (t)) ||
          (!sym->used && !FUNC_HASBODY (t)))
        continue;
      if (!marked)
        {
          fprintf (of, "\t.globl __sdcc_c51_v1\n;!C51 v1\n");
          marked = TRUE;
        }
      if (FUNC_KEIL_SPACE (t))
        c51ReserveBlock (of, t, &reserved);
      if (FUNC_KEIL_GATE (t) && FUNC_HASBODY (t))
        fprintf (of, ";!C51 bank %u %u\n", FUNC_KEIL_BANK (t), FUNC_KEIL_TAGGED (t));
      if (IS_STATIC (sym->etype))
        continue;
      if (FUNC_KEIL_IMPORT (t))
        fprintf (of, ";!C51 import %s %u\n", sym->rname, FUNC_KEIL_ENTRY (t));
      fprintf (of, ";!C51 abi %s %u/%u/%u/%u/", sym->rname, FUNC_KEIL_SPACE (t),
               FUNC_KEIL_BASE (t), FUNC_KEIL_REGS (t), FUNC_CARRY_ZERO (t));
      if (FUNC_KEIL_SPAN (t))
        fprintf (of, "span%u/", FUNC_KEIL_SPAN (t));
      if (FUNC_KEIL_NOHOME (t))
        fprintf (of, "nohome/");
      if (FUNC_KEIL_REVERSE (t))
        fprintf (of, "reverse/");
      if (FUNC_KEIL_GATE (t))
        fprintf (of, "gate%u.%u.%u/", FUNC_KEIL_BANK (t), FUNC_KEIL_TAGGED (t), FUNC_KEIL_TAG (t));
      if (FUNC_KEIL_IMPORT (t))
        fprintf (of, "entry%u/", FUNC_KEIL_ENTRY (t));
      if (FUNC_KEIL_RESULT (t))
        {
          c51Layout (of, t);
          fputc ('/', of);
        }
      c51Type (of, t->next);
      for (arg = FUNC_ARGS (t); arg; arg = arg->next)
        {
          fputc ('/', of);
          c51Type (of, arg->type);
        }
      fputc ('\n', of);
    }
  for (block = setFirstItem (indirectBlocks); block; block = setNextItem (indirectBlocks))
    c51ReserveBlock (of, block, &reserved);
  deleteSet (&reserved);
}

/* Store the register prefix before any prologue can repurpose the
   incoming registers. The fixed-block prefix always leaves R0 free. */
void
c51HomeParameters (symbol *sym)
{
  sym_link *type = sym->type;
  unsigned next = 0, addresses[3], n = 0, k;
  value *args[3], *arg;
  int space = FUNC_KEIL_SPACE (type);

  for (arg = FUNC_ARGS (type); arg && n < FUNC_KEIL_REGS (type) && n < 3; arg = arg->next)
    {
      args[n] = arg;
      addresses[n++] = FUNC_KEIL_BASE (type) + next;
      next += getSize (arg->type);
    }
  next = ~0u;
  for (k = 0; k < n; k++)
    {
      unsigned index = FUNC_KEIL_REVERSE (type) ? n - 1 - k : k;
      unsigned address = addresses[index];
      int i, lsb;
      arg = args[index];
      lsb = SPEC_ARGREG (arg->etype) - C51_ARG_BASE;
      for (i = getSize (arg->type) - 1; i >= 0; i--, address++)
        {
          if (space == S_DATA)
            emitcode ("mov", "0x%02x,r%d", address, C51_REG (lsb, i));
          else
            {
              if (address != next)
                {
                  if (space == S_XDATA)
                    emitcode ("mov", "dptr,#0x%04x", address);
                  else
                    emitcode ("mov", "r0,#0x%02x", address);
                }
              else
                emitcode ("inc", space == S_XDATA ? "dptr" : "r0");
              next = address + 1;
              emitcode ("mov", "a,r%d", C51_REG (lsb, i));
              if (space == S_XDATA)
                emitcode ("movx", "@dptr,a");
              else
                emitcode ("mov", "@r0,a");
            }
        }
    }
}

/* Copy SFR inputs to unused active registers before a stack adjustment
   or pointer load can destroy them. The allocation is per function and
   must include unused parameters in the declared interface. */
static unsigned inputReg[C51_NREGS];

static void
c51PlanInputs (sym_link *t)
{
  unsigned i, j, used = 0;
  for (i = 0; i < C51_NREGS; i++)
    inputReg[i] = i;
  for (i = 1; i <= 3 && FUNC_KEIL_LAYOUT (t)[i]; i++)
    {
      const struct keil_registers *g = &keilRegisters[FUNC_KEIL_LAYOUT (t)[i]];
      for (j = 0; j < g->width; j++)
        used |= 1u << g->reg[j];
    }
  for (i = C51_ACC; i < C51_NREGS; i++)
    if (used & (1u << i))
      {
        /* A gate saves ACC before the function prologue has a chance
           to preserve Rn. Other SFR inputs move inside the prologue. */
        for (j = 0; j < 8 && ((used & (1u << j)) ||
             (FUNC_KEIL_GATE (t) && i == C51_ACC && t->funcAttrs.preserved_regs[j])); j++)
          ;
        if (j == 8)
          {
            werror (E_C51_INTERFACE, FUNC_KEIL_GATE (t) && i == C51_ACC ?
                    "no free active register to save ACC across the bank gate" :
                    "too many __keil_regs input bytes");
            return;
          }
        inputReg[i] = j;
        used |= 1u << j;
      }
}

const char *const c51RegName[C51_NREGS] = {
  "r0", "r1", "r2", "r3", "r4", "r5", "r6", "r7", "a", "b", "dpl", "dph"
};

void
c51SaveInputs (void)
{
  unsigned i;
  for (i = C51_ACC; i < C51_NREGS; i++)
    if (inputReg[i] < 8)
      emitcode ("mov", "r%u,%s", inputReg[i], c51RegName[i]);
}

int
c51InputReg (int group, int offset)
{
  return inputReg[keilRegisters[group].reg[offset]];
}

/* Record the actual post-optimization call graph, including calls that
   are later shortened into tail jumps. File-local names are scoped by
   the object header at link time. */
void
c51CallGraph (iCode *entry, struct dbuf_s *out)
{
  symbol *fn = OP_SYMBOL (IC_LEFT (entry));
  sym_link *type = fn->type;
  bool opaque = IFFUNC_ISNAKED (type);
  iCode *ic;

  for (ic = entry->next; ic && ic->op != ENDFUNCTION; ic = ic->next)
    {
      if (ic->op == PCALL || ic->op == INLINEASM ||
          (ic->op == CALL && !IS_SYMOP (IC_LEFT (ic))))
        opaque = TRUE;
      else if (ic->op == CALL)
        {
          symbol *callee = OP_SYMBOL (IC_LEFT (ic));
          dbuf_printf (out, ";!C51 call %s %s\n", fn->rname, callee->rname[0] ? callee->rname : callee->name);
        }
      else if (!SKIP_IC3 (ic) && ic->op != IFX && ic->op != RECEIVE && ic->op != ARRAYINIT)
        {
          /* Decay to a pointer may be a bare assignment, SEND or
             RETURN without an explicit address-of operator. */
          operand *args[] = {IC_LEFT (ic), IC_RIGHT (ic)};
          int j;
          for (j = 0; j < 2; j++)
            if (IS_TRUE_SYMOP (args[j]) && IS_FUNC (operandType (args[j])))
              dbuf_printf (out, ";!C51 callback %s\n", OP_SYMBOL (args[j])->rname);
        }
    }
  dbuf_printf (out, ";!C51 node %s -%s%s%s%s%s%s\n", fn->rname,
               IS_STATIC (fn->etype) ? "S" : "", IFFUNC_ISISR (type) ? "I" : "",
               options.stackAuto || IFFUNC_ISREENT (type) ? "R" : "",
               fn->addrtaken ? "A" : "", opaque ? "O" : "", FUNC_KEIL_SPACE (type) ? "F" : "");
}

/* Keep the C binding of a static symbol. ASxxxx can relocate references
   to it through the area index even when no global symbol is exported. */
static void
c51FunctionArea (symbol *sym, struct dbuf_s *out)
{
  sym_link *t = sym->type;
  char name[256];  /* SDAS NCPS, including space for the linker's s_ and l_. */
  int n;

  if (IS_STATIC (sym->etype))
    n = snprintf (name, sizeof (name), "C51L_%s.%s", moduleName, sym->name);
  else
    n = snprintf (name, sizeof (name), "C51F_%s", sym->name);
  if (n < 0 || (size_t)n + 2 >= sizeof (name))
    {
      werror (E_C51_INTERFACE, "function area name is too long for SDAS");
      return;
    }

  dbuf_printf (out, "\t.area %s (CODE)\n;!C51 function %s %s%s %u\n",
               name, name, FUNC_KEIL_GATE (t) ? "__c51_body" : "", sym->rname,
               FUNC_KEIL_GATE (t) ? FUNC_KEIL_BANK (t) + 1u : 0u);
}

/* Keep all references, including those in the defining module, on
   the common entry. Only the gate itself can see the window label.
   The linker supplies the device-specific operands and bank bases. */
void
c51FunctionEntry (symbol *sym, struct dbuf_s *out)
{
  sym_link *t = sym->type;
  if (FUNC_KEIL_RESULT (t))
    c51PlanInputs (t);
  if (FUNC_KEIL_IMPORT (t))
    werror (E_C51_INTERFACE, "__keil_entry binds an external declaration and cannot have a body");
  if (IS_STATIC (sym->etype) && (FUNC_KEIL_SPACE (t) || FUNC_KEIL_GATE (t)))
    addSet (&privateInterfaces, sym);
  if (!FUNC_KEIL_GATE (t))
    {
      if (options.function_sections)
        c51FunctionArea (sym, out);
      emitcode ("", "%s:", sym->rname);
      return;
    }

  dbuf_printf (out, "\t.area C51GATES (CODE)\n%s:\n", sym->rname);
  if (FUNC_KEIL_RESULT (t) && inputReg[C51_ACC] < 8)
    dbuf_printf (out, "\tmov\tr%u,a\n", inputReg[C51_ACC]);
  if (FUNC_KEIL_TAGGED (t))
    dbuf_append_str (out, "\tpush\t__c51_marker\n");
  dbuf_printf (out,
               "\tmov\ta,__c51_selector\n"
               "\torl\ta,#__c51_strobe\n"
               "\tpush\tacc\n"
               "\tanl\ta,#__c51_keep\n"
               "\torl\ta,#__c51_select_%u\n"
               "\tmov\t__c51_selector,a\n", FUNC_KEIL_BANK (t));
  if (FUNC_KEIL_TAGGED (t))
    dbuf_printf (out, "\tmov\t__c51_marker,#0x%02x\n", FUNC_KEIL_TAG (t));
  if (FUNC_KEIL_RESULT (t) && inputReg[C51_ACC] < 8)
    dbuf_printf (out, "\tmov\ta,r%u\n", inputReg[C51_ACC]);
  dbuf_printf (out, "\tlcall\t__c51_body%s\n\tpop\t__c51_selector\n", sym->rname);
  if (FUNC_KEIL_TAGGED (t))
    dbuf_append_str (out, "\tpop\t__c51_marker\n");
  dbuf_append_str (out, "\tret\n");
  if (options.function_sections)
    c51FunctionArea (sym, out);
  else
    dbuf_printf (out, "\t.area C51B%u (CODE)\n", FUNC_KEIL_BANK (t));
  if (!IS_STATIC (sym->etype))
    dbuf_printf (out, "\t.globl __c51_body%s\n", sym->rname);
  emitcode ("", "__c51_body%s:", sym->rname);
}
