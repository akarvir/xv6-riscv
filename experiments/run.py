#!/usr/bin/env python3
"""Build each policy and collect real one-CPU xv6 trials on Ubuntu."""
import argparse
import csv
import json
import os
from pathlib import Path
import random
import re
import select
import subprocess
import time

FIELDS = ['policy', 'workload', 'repeat', 'job', 'units', 'estimate',
          'start', 'finish', 'waiting', 'cpu', 'sleeping', 'lifetime', 'response']
CASES = ['equal', 'convoy', 'shortfirst', 'staggered', 'mixed', 'wrong',
         'stream4', 'stream20']

def run_guest(policy, log):
    p = subprocess.Popen(['make', '-s', 'qemu', 'CPUS=1', 'SCHED=' + policy],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    output = b''
    sent = False
    deadline = time.monotonic() + 180
    try:
        while time.monotonic() < deadline:
            if not select.select([p.stdout], [], [], 1)[0]:
                continue
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                break
            output += chunk
            if not sent and b'init: starting sh' in output and output.endswith(b'$ '):
                p.stdin.write(b'schedbench 1\n')
                p.stdin.flush()
                sent = True
            if b'BENCH FAIL' in output:
                raise RuntimeError('Guest check failed')
            if b'BENCH PASS ' + policy.encode() in output:
                p.stdin.write(b'\x01x')
                p.stdin.flush()
                output += p.communicate(timeout=10)[0]
                if p.returncode != 0:
                    raise RuntimeError('QEMU exit failed')
                return output.decode(errors='replace').replace('\r', '')
        raise RuntimeError('Guest timed out or exited before BENCH PASS')
    finally:
        log.write_bytes(output)
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=10)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repeats', type=int, default=10)
    ap.add_argument('--out', default='experiments/results')
    args = ap.parse_args()
    if args.repeats < 1:
        ap.error('repeats must be positive')
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    dest = Path(args.out).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    meta = {'xv6_cpus': 1, 'xv6_ram_mb': 128, 'repeats': args.repeats,
            'order_seed': 377, 'workloads': CASES, 'units': 'RISC-V time counter',
            'uname': subprocess.check_output(['uname', '-a'], text=True).strip(),
            'qemu': subprocess.check_output(['qemu-system-riscv64', '--version'], text=True).splitlines()[0],
            'gcc': subprocess.check_output(['riscv64-linux-gnu-gcc', '--version'], text=True).splitlines()[0],
            'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()}
    (dest / 'environment.json').write_text(json.dumps(meta, indent=2) + '\n')
    rng = random.Random(377)
    with (dest / 'trials.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for repeat in range(args.repeats):
            policies = ['rr', 'fifo', 'sjf']
            rng.shuffle(policies)
            for policy in policies:
                print(f'Round {repeat + 1}/{args.repeats}: {policy}', flush=True)
                with (dest / f'build-{repeat}-{policy}.log').open('w') as build:
                    subprocess.run(['make', '-s', '-j2', 'SCHED=' + policy,
                                    'kernel/kernel', 'fs.img'], check=True,
                                   stdout=build, stderr=subprocess.STDOUT)
                text = run_guest(policy, dest / f'run-{repeat}-{policy}.log')
                rows = []
                for line in text.splitlines():
                    if line.startswith('DATA,'):
                        values = line.split(',')[1:]
                        if len(values) != len(FIELDS):
                            raise RuntimeError('Malformed result: ' + line)
                        row = dict(zip(FIELDS, values))
                        row['repeat'] = repeat
                        rows.append(row)
                if len(rows) != 44 or {r['workload'] for r in rows} != set(CASES):
                    raise RuntimeError(f'Incomplete run: {len(rows)} rows')
                writer.writerows(rows)
                f.flush()
    print('Saved', dest / 'trials.csv', flush=True)

if __name__ == '__main__':
    main()
