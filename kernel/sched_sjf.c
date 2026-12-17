#include "types.h"
#include "param.h"
#include "riscv.h"
#include "spinlock.h"
#include "proc.h"
#include "defs.h"
#include "scheduler.h"

extern struct proc proc[NPROC];

// Inspect one process lock at a time; validated with one CPU.
struct proc *
sched_pick(void)
{
  struct proc *best = 0;
  uint64 order = ~0ULL;
  int estimate = 0x7fffffff;
  for (struct proc *p = proc; p < &proc[NPROC]; p++) {
    acquire(&p->lock);
    if (p->state == RUNNABLE && (p->burst_estimate < estimate ||
           (p->burst_estimate == estimate && p->ready_order < order))) {
      best = p;
      order = p->ready_order;
      estimate = p->burst_estimate;
    }
    release(&p->lock);
  }
  if (best) {
    acquire(&best->lock);
    if (best->state == RUNNABLE)
      return best;
    release(&best->lock);
  }
  return 0;
}
