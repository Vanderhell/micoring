#!/usr/bin/env python3
"""Summarize valid frozen-manifest repetitions and render comparison plots."""
import csv, json, math, statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path('benchmarks/results/closure')
LEDGER=ROOT/'records.jsonl'
OUT=ROOT/'analysis'
OUT.mkdir(parents=True,exist_ok=True)
# Rebuild generated figures from scratch so stale pre-environment-separation
# plots cannot be mistaken for current summaries.
for stale_plot in OUT.glob('*.png'):
    stale_plot.unlink()
rows=[]
for line in LEDGER.read_text(encoding='utf-8').splitlines():
    if not line.strip(): continue
    r=json.loads(line)
    # The historical Boost paced rows predate timestamp-preserving accounting.
    # They remain in the ledger as invalid evidence and are excluded here.
    if r.get('status')!='verified' or (r.get('workload','').startswith('open_loop') and 'producer_lateness_samples' not in r):
        continue
    rows.append(r)

def q(values,p):
    v=sorted(float(x) for x in values if x is not None and math.isfinite(float(x)))
    if not v:return ''
    x=(len(v)-1)*p; lo=int(x); hi=min(lo+1,len(v)-1)
    return v[lo]+(v[hi]-v[lo])*(x-lo)

groups=defaultdict(list)
def env_of(r):
    # Never pool timings from the native Windows campaign with the independent
    # WSL Boost campaign. Keep host labels in every summary/plot series.
    return r.get('measurement_environment') or r.get('host') or 'environment-unspecified'
for r in rows:
    key=(env_of(r),r.get('config_id'),r.get('workload'),r.get('implementation'),r.get('profile'),r.get('variant_percent',r.get('occupancy_target_percent')))
    groups[key].append(r)
fields=['environment','config_id','workload','implementation','profile','variant_percent','capacity','payload_bytes','batch_size','valid_repetitions',
        'median_offered_rate_items_s',
        'median_items_s','median_bytes_s','median_run_item_latency_ns','median_ns_across_run_medians',
        'p95_ns_across_run_p95','p99_ns_across_run_p99','p999_ns_across_run_p999',
        'mean_run_mean_ns','sd_run_mean_ns','min_run_min_ns','max_run_max_ns',
        'median_occupancy_min','median_occupancy_median','median_occupancy_p95','median_occupancy_max',
        'occupancy_method','median_failed_push','median_failed_pop','median_dropped','median_cpu_seconds',
        'control_bytes','payload_storage_bytes','total_memory_bytes']
out=[]
for k,rs in sorted(groups.items(),key=lambda z:tuple('' if x is None else str(x) for x in z[0])):
    def vals(name): return [r.get(name) for r in rs if r.get(name) is not None]
    x=dict(zip(fields[:6],k)); x['capacity']=rs[0].get('capacity','');x['payload_bytes']=rs[0].get('payload_bytes',rs[0].get('payload',''))
    x['batch_size']=rs[0].get('batch_size',rs[0].get('batch',''));x['valid_repetitions']=len(rs)
    offered=vals('offered_rate_items_s');x['median_offered_rate_items_s']=statistics.median(offered) if offered else ''
    for dst,src in [('median_items_s','items_per_second'),('median_bytes_s','bytes_per_second'),
                    ('median_occupancy_min','occupancy_min'),('median_occupancy_median','occupancy_median'),
                    ('median_occupancy_p95','occupancy_p95'),('median_occupancy_max','occupancy_max'),
                    ('median_failed_push','failed_push'),('median_failed_pop','failed_pop'),('median_dropped','dropped'),
                    ('median_cpu_seconds','cpu_seconds'),('control_bytes','control_bytes'),
                    ('payload_storage_bytes','payload_storage_bytes'),('total_memory_bytes','total_memory_bytes')]:
        x[dst]=statistics.median(vals(src)) if vals(src) else ''
    x['median_run_item_latency_ns']=statistics.median(vals('median_ns')) if vals('median_ns') else ''
    x['median_ns_across_run_medians']=statistics.median(vals('median_ns')) if vals('median_ns') else ''
    x['p95_ns_across_run_p95']=statistics.median(vals('p95_ns')) if vals('p95_ns') else ''
    x['p99_ns_across_run_p99']=statistics.median(vals('p99_ns')) if vals('p99_ns') else ''
    x['p999_ns_across_run_p999']=statistics.median(vals('p999_ns')) if vals('p999_ns') else ''
    x['mean_run_mean_ns']=statistics.mean(vals('mean_ns')) if vals('mean_ns') else ''
    x['sd_run_mean_ns']=statistics.stdev(vals('mean_ns')) if len(vals('mean_ns'))>1 else (0 if vals('mean_ns') else '')
    x['min_run_min_ns']=min(vals('min_ns')) if vals('min_ns') else ''
    x['max_run_max_ns']=max(vals('max_ns')) if vals('max_ns') else ''
    x['occupancy_method']=rs[0].get('occupancy_method','')
    out.append(x)
with (OUT/'summary.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(out)

# Workload plots use medians of independently measured repetitions; latency
# values are individual-item statistics retained by each run, not throughput-derived.
def plot(metric,title,ylabel,name,workloads=None,log=False):
  for environment in sorted({r['environment'] for r in out}):
    selected=[r for r in out if r['environment']==environment and r.get(metric) not in ('',None) and (workloads is None or r['workload'] in workloads)]
    if not selected:continue
    labels=[]; data=[]
    for r in selected:
        label=r['implementation']+(('/'+r['profile']) if r.get('profile') else '')
        if r.get('variant_percent') is not None: label+=f" {r['variant_percent']}%"
        labels.append(label);data.append(float(r[metric]))
    fig,ax=plt.subplots(figsize=(max(11,len(labels)*.22),6))
    ax.bar(range(len(data)),data,color='#28678c');ax.set_xticks(range(len(labels)));ax.set_xticklabels(labels,rotation=70,ha='right',fontsize=7)
    ax.set_title(title+' — '+environment);ax.set_ylabel(ylabel)
    if log:ax.set_yscale('log')
    fig.tight_layout();p=Path(name);fig.savefig(OUT/f'{p.stem}-{environment[:24]}{p.suffix}',dpi=160);plt.close(fig)

plot('median_items_s','Valid repetitions: median delivered throughput','items/s','throughput.png')
plot('median_run_item_latency_ns','Median per-run individual-item median latency','ns','latency-median.png')
plot('p99_ns_across_run_p99','Median per-run individual-item p99 latency','ns','latency-p99.png',log=True)
plot('median_occupancy_median','Median per-run median sampled occupancy','items','occupancy.png')
plot('median_dropped','Median dropped or rejected items per repetition','items','backpressure.png')
plot('total_memory_bytes','Control plus payload storage (allocator overhead excluded)','bytes','memory.png',log=True)

def line_plot(metric,title,ylabel,name,workload):
  for environment in sorted({r['environment'] for r in out}):
    selected=[r for r in out if r['environment']==environment and r['workload']==workload and r.get(metric) not in ('',None)]
    if not selected:continue
    by_impl=defaultdict(list)
    for r in selected:
        label=r['implementation']+(('/'+r['profile']) if r.get('profile') else '')
        by_impl[label].append((float(r.get('variant_percent') or 0),float(r[metric])))
    fig,ax=plt.subplots(figsize=(11,6))
    for label,pts in sorted(by_impl.items()):
        pts.sort();ax.plot([p[0] for p in pts],[p[1] for p in pts],marker='o',label=label)
    ax.set_title(title+' — '+environment);ax.set_xlabel('Offered load (% of same-host reference)');ax.set_ylabel(ylabel);ax.legend(fontsize=7,ncol=2)
    fig.tight_layout();p=Path(name);fig.savefig(OUT/f'{p.stem}-{environment[:24]}{p.suffix}',dpi=160);plt.close(fig)

line_plot('median_run_item_latency_ns','Open-loop scheduled-arrival to consumption median','ns','paced-median-vs-offer.png','open_loop_paced_one_way_25_50_75_90_100_110_percent')
line_plot('p99_ns_across_run_p99','Open-loop scheduled-arrival to consumption p99','ns','paced-p99-vs-offer.png','open_loop_paced_one_way_25_50_75_90_100_110_percent')
plot('median_run_item_latency_ns','Burst workload per-item latency median by implementation','ns','burst-latency.png',['bursty'],log=True)
plot('median_occupancy_max','Burst workload sampled peak occupancy','items','burst-peak-occupancy.png',['bursty'])
plot('median_items_s','Mixed single/batch throughput','items/s','mixed-throughput.png',['mixed_single_batch_1_4_8_16_64'])
plot('median_items_s','Zero-copy workload throughput by payload and implementation','items/s','zero-copy-payload-throughput.png',['zero_copy_e2e_small_large'])

# Existing eight throughput configurations are retained as a separate campaign.
# Batch and payload values covary with capacity there; this plot is descriptive,
# not a causal estimate of an isolated batch/payload effect.
tm=Path('benchmarks/results/throughput-matrix')
tmrows=[]
for path in sorted(tm.glob('*.csv')):
    try:
        parts=path.stem.split('-')
        cfg={'capacity':int(parts[0][1:]),'payload_bytes':int(parts[1][1:]),'batch_size':int(parts[2][1:])}
        with path.open(newline='',encoding='utf-8-sig') as f:
            for row in csv.DictReader(f): row.update(cfg);tmrows.append(row)
    except OSError: pass
if tmrows:
    by=defaultdict(list)
    for r in tmrows:
        if str(r.get('workload','')).startswith('batch'):
            try: by[(r['implementation'],int(r['batch_size']),int(r['payload_bytes']))].append(float(r['operations_per_second']))
            except (KeyError,ValueError,TypeError): pass
    if by:
        fig,ax=plt.subplots(figsize=(12,7))
        for impl in sorted({k[0] for k in by}):
            pts=sorted((batch,statistics.median(v),payload) for (name,batch,payload),v in by.items() if name==impl)
            if pts: ax.plot([p[0] for p in pts],[p[1] for p in pts],marker='o',label=impl)
        ax.set_title('Existing throughput subset: bulk rate by configured batch (capacity/payload also vary)')
        ax.set_xlabel('Configured batch size');ax.set_ylabel('Operations/s');ax.legend(fontsize=7,ncol=2)
        fig.tight_layout();fig.savefig(OUT/'batch-size-throughput-context.png',dpi=160);plt.close(fig)

manifest=json.loads(Path('benchmarks/closure_manifest.json').read_text(encoding='utf-8'))
status={'manifest':'benchmarks/closure_manifest.json','manifest_repetitions':manifest['primary_repetitions'],
        'ledger_rows':sum(1 for _ in LEDGER.open(encoding='utf-8')),'valid_ledger_rows':len(rows),
        'valid_group_count':len(groups),'analysis_csv':str(OUT/'summary.csv'),
        'plots':[str(p) for p in sorted(OUT.glob('*.png'))],
        'latency_note':'Per-run percentile fields summarize per-item latency samples; values across repetitions are reported as medians and are not pooled percentiles.',
        'occupancy_note':'Native occupancy values are approximate lagging event-counter observations except controlled occupancy, which is marked externally controlled exact.'}
(OUT/'status.json').write_text(json.dumps(status,indent=2)+'\n',encoding='utf-8')
print(json.dumps(status,indent=2))
