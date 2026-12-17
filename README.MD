# Final scheduling evaluation

RR, FIFO and SJF live in separate kernel files and use the same kernel and Milestone 2 metrics. Select a policy with SCHED=rr, SCHED=fifo or SCHED=sjf. Switching policies automatically rebuilds the affected objects.

## Ubuntu setup

```sh
sudo apt update
sudo apt install git build-essential qemu-system-misc gcc-riscv64-linux-gnu binutils-riscv64-linux-gnu python3 python3-matplotlib
git clone -b milestone-4 https://github.com/akarvir/xv6-riscv.git
cd xv6-riscv
```

## Demonstration

```sh
make qemu CPUS=1 SCHED=fifo
```

In xv6, run `schedbench 1 convoy` or `schedtest`. Exit with Control+A, then X. Repeat with `SCHED=sjf` and `SCHED=rr`. FIFO runs the long job first; SJF makes the long job wait for both short jobs. RR gives the long job early CPU time and later preempts it. Check timing columns as well as completion order.

`schedtest` checks FIFO/SJF order, equal jobs, sleep/wakeup, estimate validation and inheritance. RR does not promise a particular completion order. `metrics` repeats the Milestone 2 check.

## Reproduce all results

```sh
python3 experiments/run.py --repeats 10 --out /tmp/scheduler-results
python3 experiments/analyze.py --input /tmp/scheduler-results/trials.csv --out /tmp/scheduler-results
```

The runner performs 30 fresh one-CPU QEMU boots, shuffles policy order with seed 377, and runs eight workloads per boot. The analyzer validates timing relationships and generates summary CSV, JSON and three comparison figures. Raw DATA lines and build logs remain in the output directory. Timing values vary across hosts; reproduce relationships and distributions, not exact counters.

Workloads: equal jobs, long first, short first, staggered arrivals, mixed CPU/sleep activity, inaccurate estimates, and streams of 4 or 20 short jobs beside a long job. Each workload has ten repetitions per policy. A work unit is 30 million volatile loop increments. Sleeping approximates I/O waits; it does not measure a physical device.

Waiting is total lifetime RUNNABLE time. Turnaround is creation to exit. The additional start column measures work-start latency from a shared release timestamp. In staggered and stream cases it includes the programmed arrival offset; use simultaneous equal jobs when comparing responsiveness. The timestamp syscall reads the same counter as the kernel metrics.

FIFO and SJF are non-preemptive. RR yields on timer interrupts. SJF uses a positive, program-supplied burst estimate, inherited across fork; setburst returns the previous estimate or -1 for values outside 1..1000000. Incorrect estimates can defeat SJF. A finite stream demonstrates delayed long-job service, not proof of infinite starvation. Only one-CPU behavior is evaluated.

The original milestone-2, milestone-3-fifo and milestone-3-sjf branches and their pull requests remain available.
