#!/usr/bin/env python3
"""Validate repeated results and create the report's comparison figures."""
import argparse
import csv
import json
from pathlib import Path
import statistics as st
import math

POLICIES = ['rr', 'fifo', 'sjf']
CASES = ['equal', 'convoy', 'shortfirst', 'staggered', 'mixed', 'wrong',
         'stream4', 'stream20']
LABELS = ['Equal', 'Long first', 'Short first', 'Staggered', 'Mixed', 'Wrong estimate']
COLORS = ['#565D69', '#0072B2', '#D55E00']

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', default='experiments/results/trials.csv')
    ap.add_argument('--out', default='experiments/results')
    args = ap.parse_args()
    dest = Path(args.out)
    dest.mkdir(parents=True, exist_ok=True)
    with open(args.input) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in r:
            if k not in ('policy', 'workload'):
                r[k] = int(r[k])
    groups = {}
    for r in rows:
        key = r['policy'], r['workload'], r['repeat']
        groups.setdefault(key, []).append(r)
        assert r['waiting'] + r['cpu'] + r['sleeping'] <= r['lifetime']
        assert r['response'] <= r['lifetime'] and r['start'] <= r['finish']
    repeats = sorted({r['repeat'] for r in rows})
    assert len(repeats) >= 10, 'At least ten independent repetitions are required'
    checks = []
    for p in POLICIES:
        for case in CASES:
            for rep in repeats:
                jobs = groups[p, case, rep]
                n = 21 if case == 'stream20' else 5 if case == 'stream4' else 3
                assert sorted(r['job'] for r in jobs) == list(range(n))
                assert all(r['cpu'] > 0 for r in jobs)
                byjob = {r['job']: r for r in jobs}
                if case == 'convoy' and p == 'sjf':
                    assert byjob[0]['start'] >= max(byjob[i]['finish'] for i in [1,2])
                    assert st.mean(byjob[i]['waiting'] for i in [1,2]) < byjob[0]['waiting']
                if case in ('convoy', 'staggered') and p == 'fifo':
                    assert min(byjob[i]['start'] for i in [1,2]) >= byjob[0]['finish']
                if case == 'staggered' and p == 'sjf':
                    assert min(byjob[i]['start'] for i in [1,2]) >= byjob[0]['finish']
                if case == 'convoy' and p == 'rr':
                    assert byjob[0]['start'] < min(byjob[i]['finish'] for i in [1,2])
                if case == 'staggered' and p == 'rr':
                    assert min(byjob[i]['start'] for i in [1,2]) < byjob[0]['finish']
                if case == 'wrong' and p == 'sjf':
                    assert byjob[0]['finish'] <= min(byjob[i]['start'] for i in [1,2])
                if case == 'equal' and p in ('fifo','sjf'):
                    assert byjob[0]['finish'] <= byjob[1]['start'] <= byjob[2]['start']
                if case == 'mixed':
                    assert all(byjob[i]['sleeping'] > 0 for i in [1,2])
                if case.startswith('stream') and p == 'sjf':
                    assert byjob[0]['start'] >= max(byjob[i]['finish'] for i in range(1,n))
        checks.append(p + ': timing, ordering, arrivals, blocking, and row-count checks PASS')
    def stats(p, case, metric, select=lambda r: True):
        sample = [st.mean(r[metric] for r in groups[p,case,rep] if select(r))/1e6 for rep in repeats]
        sd = st.stdev(sample)
        return {'mean':st.mean(sample),'sd':sd,'ci95':2.262*sd/math.sqrt(len(sample)),
                'n':len(sample)}
    summary = {}
    for p in POLICIES:
        summary[p] = {}
        for c in CASES:
            summary[p][c] = {m:stats(p,c,m) for m in ['waiting','lifetime','start','finish']}
    assert summary['sjf']['stream20']['start']['mean'] > summary['sjf']['stream4']['start']['mean']
    for rep in repeats:
        assert groups['sjf','stream20',rep][0]['start'] >= 0
    payload = {'timing_unit':'million RISC-V time-counter units', 'repetitions':len(repeats),
               'rows':len(rows), 'checks':checks, 'summary':summary,
               'long_stream':{p:{c:{m:stats(p,c,m,lambda r:r['job']==0)
                   for m in ['waiting','start','lifetime']} for c in ['stream4','stream20']}
                   for p in POLICIES},
               'equal_job_start':{p:[stats(p,'equal','start',lambda r,j=j:r['job']==j)
                                     for j in range(3)] for p in POLICIES},
               'convoy_job_wait':{p:[stats(p,'convoy','waiting',lambda r,j=j:r['job']==j)
                                     for j in range(3)] for p in POLICIES}}
    (dest/'summary.json').write_text(json.dumps(payload,indent=2)+'\n')
    with (dest/'summary.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['policy','workload','metric','mean_million_units','ci95'])
        for p in POLICIES:
            for c in CASES:
                for m,v in summary[p][c].items():
                    w.writerow([p,c,m,v['mean'],v['ci95']])
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,
                         'axes.spines.top':False,'axes.spines.right':False})
    def bars(ax, cases, metric):
        x=np.arange(len(cases)); width=.24
        for i,p in enumerate(POLICIES):
            vals=[summary[p][c][metric] for c in cases]
            ax.bar(x+(i-1)*width,[v['mean'] for v in vals],width,
                   yerr=[v['ci95'] for v in vals],capsize=2,color=COLORS[i],label=p.upper())
        ax.set_xticks(x,LABELS[:len(cases)],rotation=15,ha='right')
        ax.set_ylabel('Million counter units')
        ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    fig,axes=plt.subplots(1,2,figsize=(10,3.1))
    bars(axes[0],CASES[:6],'waiting');bars(axes[1],CASES[:6],'lifetime')
    axes[0].set_title('Mean ready-queue waiting time')
    axes[1].set_title('Mean lifetime turnaround')
    axes[0].legend(frameon=False,ncol=3,fontsize=8)
    fig.tight_layout();fig.savefig(dest/'averages.png',dpi=190);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,3.1))
    x=np.arange(3);width=.24
    for i,p in enumerate(POLICIES):
        for ax,key in [(axes[0],'convoy_job_wait'),(axes[1],'equal_job_start')]:
            vals=payload[key][p]
            ax.bar(x+(i-1)*width,[v['mean'] for v in vals],width,
                   yerr=[v['ci95'] for v in vals],capsize=2,color=COLORS[i],label=p.upper())
    axes[0].set_xticks(x,['A: 6 units','B: 1 unit','C: 1 unit'])
    axes[1].set_xticks(x,['A: 2 units','B: 2 units','C: 2 units'])
    axes[0].set_title('Waiting by job length: long-first batch')
    axes[1].set_title('First work dispatch: equal jobs')
    for ax in axes:
        ax.set_ylabel('Million counter units');ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    axes[0].legend(frameon=False,ncol=3,fontsize=8)
    fig.tight_layout();fig.savefig(dest/'jobs-response.png',dpi=190);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,3.1))
    for i,p in enumerate(POLICIES):
        for ax,metric in [(axes[0],'waiting'),(axes[1],'start')]:
            vals=[payload['long_stream'][p][c][metric] for c in ['stream4','stream20']]
            ax.errorbar([4,20],[v['mean'] for v in vals],yerr=[v['ci95'] for v in vals],
                        color=COLORS[i],marker='o',capsize=3,label=p.upper())
    axes[0].set_title('Long job: total ready-queue waiting')
    axes[1].set_title('Long job: delay before first work')
    for ax in axes:
        ax.set_xticks([4,20]);ax.set_xlabel('Total short jobs supplied')
        ax.set_ylabel('Million counter units');ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    axes[0].legend(frameon=False,ncol=3,fontsize=8)
    fig.tight_layout();fig.savefig(dest/'starvation.png',dpi=190);plt.close(fig)
    print('\n'.join(checks))
    print('Validated',len(rows),'job records across',len(repeats)*24,'batches')
    print('Saved figures and summaries to',dest)

if __name__ == '__main__':
    main()
