#include "types.h"
#include "param.h"
#include "riscv.h"
#include "spinlock.h"
#include "proc.h"
#include "defs.h"
#include "scheduler.h"

extern struct proc proc[NPROC];

// Rotate through slots on every dispatch, including after a timer yield.
struct proc *
sched_pick(void)
{
  static int cursor;
  for (int n = 0; n < NPROC; n++) {
    struct proc *p = &proc[cursor];
    cursor = (cursor + 1) % NPROC;
    acquire(&p->lock);
    if (p->state == RUNNABLE)
      return p;
    release(&p->lock);
  }
  return 0;
}
