# Milestone 3: FIFO and SJF

This repository contains two independently runnable schedulers:
- `milestone-3-fifo`: non-preemptive FIFO, ordered by entry into the ready queue.
- `milestone-3-sjf`: non-preemptive SJF, ordered by declared CPU-burst length. Equal estimates use FIFO order.

Both branches preserve the Milestone 2 metrics. Tests use one xv6 CPU.

## Ubuntu setup

```sh
sudo apt update
sudo apt install git build-essential qemu-system-misc gcc-riscv64-linux-gnu binutils-riscv64-linux-gnu
git clone https://github.com/akarvir/xv6-riscv.git
cd xv6-riscv
```

## FIFO

```sh
git switch milestone-3-fifo
make clean
make qemu CPUS=1
```

At the xv6 prompt, run `schedtest`. With A=3, B=1, C=2 work units, completion must be A B C. Equal jobs must also complete A B C. The sleep/wakeup check must pass, followed by `Scheduler check: PASS`.

## SJF

Exit QEMU with Control+A, then X. In Ubuntu:

```sh
git switch milestone-3-sjf
make clean
make qemu CPUS=1
```

Run `schedtest`. Unequal jobs must complete B C A; equal jobs must complete A B C. Sleep/wakeup must pass, followed by `Scheduler check: PASS`. The SJF test also checks invalid estimates and inheritance.

SJF adds `int setburst(int estimate)`, returning the previous estimate or -1 for an invalid value. Valid estimates are relative work units from 1 through 1000000. The default is 1; fork inherits the estimate and exec keeps it. Estimates are supplied by the program, not predicted from past runtime.

## Measurements and limitations

Run `metrics` to repeat the Milestone 2 check. Times are RISC-V counter units. Waiting means RUNNABLE time; response is creation to first dispatch, including setup before the test's barrier.

Both policies run until exit, blocking, or voluntary yield. Timer interrupts still update time and wake sleepers. An infinite CPU loop can monopolize the CPU. FIFO can delay short jobs behind long jobs; SJF can starve long jobs if short jobs keep arriving. Incorrect estimates can reduce SJF's benefit. Only one-CPU behavior is validated.
