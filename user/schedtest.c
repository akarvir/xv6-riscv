#include "kernel/types.h"
#include "kernel/sched_config.h"
#include "kernel/procstats.h"
#include "user/user.h"

static void
fail(void)
{
  fprintf(2, "schedtest: FAIL\n");
  exit(1);
}

static void
work(int units)
{
  for (int i = 0; i < units; i++)
    for (volatile uint j = 0; j < 30000000; j++)
      ;
}

// All children announce readiness and sleep before the parent releases them.
// Completion is recorded through a pipe, independently of wait's reaping order.
static void
order_test(int equal)
{
  int ready[2], gate[2], done[2], pid[3];
  int units[3] = {3, 1, 2};
  char names[3] = {'A', 'B', 'C'};
  char result[3], token = 'x';
  struct procstats stats;

  if (pipe(ready) < 0 || pipe(gate) < 0 || pipe(done) < 0)
    fail();
  for (int i = 0; i < 3; i++) {
    if (equal)
      units[i] = 1;
    if (setburst(units[i]) < 0)
      fail();
    pid[i] = fork();
    if (pid[i] < 0)
      fail();
    if (pid[i] == 0) {
      if (setburst(units[i]) != units[i])
        fail();
      close(ready[0]);
      close(gate[1]);
      close(done[0]);
      if (write(ready[1], &token, 1) != 1 ||
          read(gate[0], &token, 1) != 1)
        fail();
      work(units[i]);
      if (write(done[1], &names[i], 1) != 1)
        fail();
      exit(0);
    }
  }
  close(ready[1]);
  close(gate[0]);
  close(done[1]);
  for (int i = 0; i < 3; i++)
    if (read(ready[0], &token, 1) != 1)
      fail();
  if (write(gate[1], "xxx", 3) != 3)
    fail();
  for (int i = 0; i < 3; i++)
    if (read(done[0], &result[i], 1) != 1)
      fail();
  char *expected = equal || !SCHED_SJF ? "ABC" : "BCA";
  printf("%s: completion %c %c %c; expected %c %c %c\n",
         equal ? "Equal jobs" : "A=3 B=1 C=2", result[0], result[1], result[2],
         expected[0], expected[1], expected[2]);
  if (!SCHED_RR && memcmp(result, expected, 3) != 0)
    fail();
  printf("Job  Turnaround  Response  Running  Waiting  Sleeping\n");
  for (int i = 0; i < 3; i++) {
    int child = waitstats(&stats);
    int job;
    for (job = 0; job < 3 && pid[job] != child; job++)
      ;
    if (job == 3 || stats.running == 0 ||
        stats.response > stats.turnaround ||
        stats.running + stats.runnable + stats.sleeping > stats.turnaround)
      fail();
    printf("%c  %lu  %lu  %lu  %lu  %lu\n", names[job],
           stats.turnaround, stats.response, stats.running,
           stats.runnable, stats.sleeping);
  }
  close(ready[0]);
  close(gate[1]);
  close(done[0]);
}

static void
sleep_test(void)
{
  struct procstats stats;
  int pid = fork();
  if (pid < 0)
    fail();
  if (pid == 0) {
    work(1);
    pause(3);
    work(1);
    exit(0);
  }
  if (waitstats(&stats) != pid || stats.sleeping == 0 ||
      stats.running == 0 || waitstats(&stats) != -1)
    fail();
  printf("Sleep/wakeup: running=%lu sleeping=%lu PASS\n",
         stats.running, stats.sleeping);
}

int
main(void)
{
  printf("%s scheduler; one CPU; times are RISC-V counter units\n", SCHED_NAME);
  if (setburst(0) != -1 || setburst(-1) != -1 ||
      setburst(1000001) != -1)
    fail();
  order_test(0);
  order_test(1);
  sleep_test();
  printf("Scheduler check: PASS\n");
  exit(0);
}
