#include "kernel/types.h"
#include "kernel/procstats.h"
#include "kernel/sched_config.h"
#include "user/user.h"

#define MAXJOBS 24
#define LOOPS 30000000U

struct result {
  int job;
  uint64 start;
  uint64 finish;
};

static uint64
now(void)
{
  return timestamp();
}

static void
fail(void)
{
  fprintf(2, "BENCH FAIL\n");
  exit(1);
}

static void
work(int units, int bursts)
{
  for (volatile uint j = 0; j < LOOPS * units / bursts; j++)
    ;
}

static void
child(int job, int units, int bursts, int delay, int estimate,
      int ready, int gate, int done, uint64 release)
{
  struct result result;
  if (setburst(estimate) < 0)
    fail();
  if (gate >= 0) {
    if (write(ready, "r", 1) != 1)
      fail();
    if (delay)
      pause(delay);
    if (read(gate, &release, sizeof(release)) != sizeof(release))
      fail();
  }
  result.job = job;
  result.start = now() - release;
  for (int b = 0; b < bursts; b++) {
    work(units, bursts);
    if (b + 1 < bursts)
      pause(2);
  }
  result.finish = now() - release;
  if (write(done, &result, sizeof(result)) != sizeof(result))
    fail();
  exit(0);
}

static void
trial(char *name, int round)
{
  int ready[2], gate[2], done[2], pid[MAXJOBS];
  int units[MAXJOBS], estimate[MAXJOBS], bursts[MAXJOBS], delay[MAXJOBS];
  struct result results[MAXJOBS];
  struct procstats stats;
  int n = 3, initial = 3;
  int stream = strcmp(name, "stream20") == 0 || strcmp(name, "stream4") == 0;

  if (stream) {
    n = strcmp(name, "stream20") == 0 ? 21 : 5;
    initial = 5;
  }
  for (int i = 0; i < n; i++) {
    units[i] = i == 0 ? 6 : 1;
    bursts[i] = 1;
    delay[i] = 0;
    if (strcmp(name, "equal") == 0)
      units[i] = 2;
    if (strcmp(name, "shortfirst") == 0)
      units[i] = i == 2 ? 6 : 1;
    if (strcmp(name, "staggered") == 0 && i > 0)
      delay[i] = i; // Sleep before release, so these jobs arrive during A's burst.
    if (strcmp(name, "mixed") == 0 && i > 0)
      bursts[i] = 4;
    if (stream && i == 0)
      units[i] = 12;
    estimate[i] = units[i];
    if (strcmp(name, "wrong") == 0)
      estimate[i] = i == 0 ? 1 : 6;
    if (strcmp(name, "mixed") == 0 && i > 0)
      estimate[i] = 1;
  }
  if (pipe(ready) < 0 || pipe(gate) < 0 || pipe(done) < 0 ||
      setburst(1) < 0)
    fail();
  for (int i = 0; i < initial; i++) {
    pid[i] = fork();
    if (pid[i] < 0)
      fail();
    if (pid[i] == 0) {
      close(ready[0]); close(gate[1]); close(done[0]);
      child(i, units[i], bursts[i], delay[i], estimate[i],
            ready[1], gate[0], done[1], 0);
    }
  }
  char token;
  for (int i = 0; i < initial; i++)
    if (read(ready[0], &token, 1) != 1)
      fail();
  uint64 release = now();
  for (int i = 0; i < initial; i++)
    if (write(gate[1], &release, sizeof(release)) != sizeof(release))
      fail();

  int launched = initial;
  for (int i = 0; i < n; i++) {
    struct result result;
    if (read(done[0], &result, sizeof(result)) != sizeof(result) ||
        result.job < 0 || result.job >= n)
      fail();
    results[result.job] = result;
    // Maintain a bounded backlog. Each completion releases one new short job.
    if (launched < n) {
      int job = launched++;
      pid[job] = fork();
      if (pid[job] < 0)
        fail();
      if (pid[job] == 0) {
        close(done[0]);
        child(job, units[job], bursts[job], 0, estimate[job],
              -1, -1, done[1], release);
      }
    }
  }
  for (int i = 0; i < n; i++) {
    int childpid = waitstats(&stats);
    int job;
    for (job = 0; job < n && pid[job] != childpid; job++)
      ;
    if (job == n || stats.running == 0 ||
        stats.response > stats.turnaround ||
        stats.running + stats.runnable + stats.sleeping > stats.turnaround ||
        results[job].start > results[job].finish)
      fail();
    // Waiting and kernel times include setup; start and finish use batch release.
    printf("DATA,%s,%s,%d,%d,%d,%d,%lu,%lu,%lu,%lu,%lu,%lu,%lu\n",
           SCHED_NAME, name, round, job, units[job], estimate[job],
           results[job].start, results[job].finish, stats.runnable,
           stats.running, stats.sleeping, stats.turnaround, stats.response);
  }
  close(ready[0]); close(ready[1]); close(gate[0]); close(gate[1]);
  close(done[0]); close(done[1]);
}

int
main(int argc, char **argv)
{
  char *cases[] = {"equal", "convoy", "shortfirst", "staggered",
                   "mixed", "wrong", "stream4", "stream20"};
  int repeats = argc > 1 ? atoi(argv[1]) : 10;
  if (repeats < 1 || repeats > 50 || argc > 3)
    fail();
  work(1, 1); // Warm up emulation before measuring.
  for (int r = 0; r < repeats; r++)
    for (int c = 0; c < 8; c++)
      if (argc < 3 || strcmp(cases[c], argv[2]) == 0)
        trial(cases[c], r);
  printf("BENCH PASS %s\n", SCHED_NAME);
  exit(0);
}
