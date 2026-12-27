/* MCS-51 C51 function interfaces. SPDX-License-Identifier: GPL-2.0-or-later */
#include "common.h"
#include "ralloc.h"
#include "gen.h"

static set *privateInterfaces;

/* Keep the extended interface in the object itself. In particular, two
   pointers of equal width need not name the same address space. */
static void
c51Type (FILE *of, sym_link *type)
{
  if (IS_FUNCPTR (type))
    fprintf (of, "f%u.%u", getSize (type), FUNC_ISKEIL (type->next));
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
  bool marked = FALSE;
  set *functions = privateInterfaces ? unionSets (privateInterfaces, publics, THROW_DEST) : publics;

  for (sym = setFirstItem (functions); sym; sym = setNextItem (functions))
    {
      sym_link *t = sym->type;
      value *arg;
      if (!IS_FUNC (t) || !FUNC_KEIL_SPACE (t) || (!sym->used && !FUNC_HASBODY (t)))
        continue;
      if (!marked)
        {
          fprintf (of, "\t.globl __sdcc_c51_v1\n;!C51 v1\n");
          marked = TRUE;
        }
      if (FUNC_KEIL_SPACE (t))
        {
          unsigned size = 0;
          for (arg = FUNC_ARGS (t); arg; arg = arg->next)
            size += getSize (arg->type);
          fprintf (of, ";!C51 reserve %c %u %u\n",
                   FUNC_KEIL_SPACE (t) == S_XDATA ? 'X' : 'I', FUNC_KEIL_BASE (t), size);
        }
      if (IS_STATIC (sym->etype))
        continue;
      fprintf (of, ";!C51 abi %s %u/%u/%u/%u/", sym->rname, FUNC_KEIL_SPACE (t),
               FUNC_KEIL_BASE (t), FUNC_KEIL_REGS (t), FUNC_CARRY_ZERO (t));
      c51Type (of, t->next);
      for (arg = FUNC_ARGS (t); arg; arg = arg->next)
        {
          fputc ('/', of);
          c51Type (of, arg->type);
        }
      fputc ('\n', of);
    }
}

/* Store the register prefix before any prologue can repurpose the
   incoming registers. R0 is never part of a C51 argument. */
void
c51HomeParameters (symbol *sym)
{
  sym_link *type = sym->type;
  unsigned address = FUNC_KEIL_BASE (type);
  value *arg;
  int space = FUNC_KEIL_SPACE (type);
  if (IS_STATIC (sym->etype))
    addSet (&privateInterfaces, sym);
  if (!FUNC_KEIL_REGS (type))
    return;
  if (space == S_XDATA)
    emitcode ("mov", "dptr,#0x%04x", address);
  else if (space == S_IDATA)
    emitcode ("mov", "r0,#0x%02x", address);
  for (arg = FUNC_ARGS (type); arg && IS_REGPARM (arg->etype); arg = arg->next)
    {
      int i, lsb = SPEC_ARGREG (arg->etype) - C51_ARG_BASE;
      for (i = getSize (arg->type) - 1; i >= 0; i--, address++)
        {
          if (space == S_DATA)
            emitcode ("mov", "0x%02x,r%d", address, C51_REG (lsb, i));
          else
            {
              if (address != FUNC_KEIL_BASE (type))
                emitcode ("inc", space == S_XDATA ? "dptr" : "r0");
              emitcode ("mov", "a,r%d", C51_REG (lsb, i));
              if (space == S_XDATA)
                emitcode ("movx", "@dptr,a");
              else
                emitcode ("mov", "@r0,a");
            }
        }
    }
}
