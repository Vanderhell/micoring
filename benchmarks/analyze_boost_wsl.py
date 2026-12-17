#!/usr/bin/env python3
"""Validate and summarize matched Boost 1.90 and micoring WSL runs."""
import csv,json,math,statistics
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

base=Path('benchmarks/results/closure/boost-wsl')
out=base/'analysis';out.mkdir(parents=True,exist_ok=True)
rows=[json.loads(s) for s in (base/'matched-records.jsonl').read_text(encoding='utf-8').splitlines() if s]
if any(r.get('status')!='verified' for r in rows): raise SystemExit('unverified matched result present')
if len(rows)!=3720: raise SystemExit(f'expected complete matched campaign (3720), found {len(rows)}')
groups=defaultdict(list)
for r in rows:
 k=(r['config_id'],r['workload'],r['implementation'],r.get('profile'),r.get('variant_percent'))
 groups[k].append(r)
bad={k:len(v) for k,v in groups.items() if len(v)!=15}
if bad: raise SystemExit(f'group repetition mismatch: {list(bad.items())[:5]}')

def med(v): return statistics.median(v) if v else ''
fields=['config_id','workload','implementation','profile','variant_percent','capacity','payload_bytes','batch_size','repetitions',
 'median_items_s','mean_items_s','sd_items_s','min_items_s','max_items_s','median_bytes_s',
 'median_item_median_ns','median_run_p95_ns','median_run_p99_ns','median_run_p999_ns','min_item_ns','max_item_ns',
 'median_occupancy_median','median_occupancy_p95','median_occupancy_max','occupancy_method',
 'median_failed_push','median_failed_pop','median_dropped','median_cpu_seconds',
 'control_bytes','payload_storage_bytes','memory_total_bytes','memory_accounting']
summary=[];memory=[];memory_seen=set()
for k,rs in sorted(groups.items(),key=lambda z:tuple('' if x is None else str(x) for x in z[0])):
 c,w,impl,profile,var=k; cap=int(rs[0]['capacity']);payload=int(rs[0]['payload_bytes']);factor=2 if w=='ping_pong_rtt' else 1
 rates=[float(r['items_per_second']) for r in rs]
 ctl=int(rs[0].get('control_bytes',0));storage=int(rs[0].get('payload_storage_bytes',0));adapter=0;accounting='reported control plus storage; adapter/allocator excluded'
 if impl in ('boost_lockfree_spsc','boost_payload_sized'):
  ctl=int(rs[0]['control_bytes'])
  adapter=8*factor # BoostLabel contains the Queue vptr plus the 88-byte queue object.
  if impl=='boost_lockfree_spsc':
   item=264;slots=cap+1;storage=slots*item*factor;per_item_meta=8*slots*factor;unused=(256-payload)*slots*factor;pad=0
   actual_type='uint64_t id + uint8_t payload[256]'
   accounting='Boost 1.90 runtime_sized_ringbuffer capacity+1, 264-byte Item slots; allocator overhead excluded'
  else:
   item=payload;slots=cap+1;storage=slots*item*factor;per_item_meta=0;unused=0;pad=0
   actual_type=f'payload-only Item[{payload}]'
   accounting='payload-specialized Boost 1.90 runtime_sized_ringbuffer capacity+1; allocator overhead excluded'
  total=ctl+adapter+storage
  mk=(c,w,impl,profile,factor)
  if mk not in memory_seen: memory_seen.add(mk);memory.append({'config_id':c,'workload':w,'implementation':impl,'profile':profile,'payload_bytes':payload,'capacity':cap,
   'queue_count':factor,'boost_queue_control_bytes':ctl,'benchmark_adapter_bytes':adapter,'element_type':actual_type,
   'sizeof_element_bytes':item,'alignof_element_bytes':8 if impl=='boost_lockfree_spsc' else 1,
   'allocated_slots_per_queue':slots,'usable_slots_per_queue':cap,'logical_payload_capacity_bytes':cap*payload*factor,
   'sentinel_slot_logical_bytes':payload*factor,'per_item_metadata_bytes':per_item_meta,
   'unused_payload_slack_bytes':unused,'element_padding_bytes':pad,'allocated_element_storage_bytes':storage,
   'allocator_overhead_bytes':'not measured','total_control_adapter_storage_bytes':total,'storage_contract':accounting})
 else:
  total=ctl+storage
 fields_row=dict(zip(fields[:5],k));fields_row.update({'capacity':cap,'payload_bytes':payload,'batch_size':rs[0]['batch_size'],'repetitions':len(rs),
  'median_items_s':med(rates),'mean_items_s':statistics.mean(rates),'sd_items_s':statistics.stdev(rates),'min_items_s':min(rates),'max_items_s':max(rates),
  'median_bytes_s':med([r.get('bytes_per_second') for r in rs]),'median_item_median_ns':med([r.get('median_ns') for r in rs]),
  'median_run_p95_ns':med([r.get('p95_ns') for r in rs]),'median_run_p99_ns':med([r.get('p99_ns') for r in rs]),
  'median_run_p999_ns':med([r.get('p999_ns') for r in rs]),'min_item_ns':min(r.get('min_ns',0) for r in rs),'max_item_ns':max(r.get('max_ns',0) for r in rs),
  'median_occupancy_median':med([r.get('occupancy_median') for r in rs]),'median_occupancy_p95':med([r.get('occupancy_p95') for r in rs]),
  'median_occupancy_max':med([r.get('occupancy_max') for r in rs]),'occupancy_method':rs[0].get('occupancy_method'),
  'median_failed_push':med([r.get('failed_push') for r in rs]),'median_failed_pop':med([r.get('failed_pop') for r in rs]),
  'median_dropped':med([r.get('dropped') for r in rs]),'median_cpu_seconds':med([r.get('cpu_seconds') for r in rs]),
  'control_bytes':ctl,'payload_storage_bytes':storage,'memory_total_bytes':total,'memory_accounting':accounting})
 summary.append(fields_row)
with (out/'comparison-summary.csv').open('w',newline='',encoding='utf-8') as f:
 wr=csv.DictWriter(f,fieldnames=fields);wr.writeheader();wr.writerows(summary)
with (out/'boost-memory-ledger.csv').open('w',newline='',encoding='utf-8') as f:
 wr=csv.DictWriter(f,fieldnames=list(memory[0]));wr.writeheader();wr.writerows(memory)

def plot_workload(workload,metric,ylabel,filename,variant=False):
 data=[r for r in summary if r['workload']==workload and r.get(metric) not in ('',None)]
 if not data:return
 fig,ax=plt.subplots(figsize=(max(10,len(data)*.23),6))
 labels=[];values=[]
 for r in data:
  labels.append(r['implementation']+(('/'+r['profile']) if r.get('profile') else '')+(f" {r['variant_percent']}%" if variant else ''))
  values.append(float(r[metric]))
 ax.bar(range(len(values)),values,color='#347a9d');ax.set_xticks(range(len(labels)));ax.set_xticklabels(labels,rotation=70,ha='right',fontsize=7)
 ax.set_title(f'{workload}: {metric} — WSL matched host');ax.set_ylabel(ylabel);fig.tight_layout();fig.savefig(out/filename,dpi=150);plt.close(fig)

for w,name in [('ping_pong_rtt','ping-pong'),('bursty','bursty'),('near_empty','near-empty'),('near_full','near-full'),('backpressure','backpressure'),('mixed_single_batch_1_4_8_16_64','mixed'),('zero_copy_e2e_small_large','zero-copy-large')]:
 plot_workload(w,'median_items_s','items/s',f'{name}-throughput.png')
 plot_workload(w,'median_run_p99_ns','per-item p99 ns',f'{name}-p99.png',w.startswith('controlled'))
controlled='controlled_occupancy_10_25_50_75_90_percent'
plot_workload(controlled,'median_items_s','items/s','controlled-throughput.png',True)
plot_workload(controlled,'median_run_p99_ns','per-item p99 ns','controlled-p99.png',True)
plot_workload(controlled,'median_occupancy_median','sampled exact occupancy','controlled-occupancy.png',True)

paced='open_loop_paced_one_way_25_50_75_90_100_110_percent'
for metric,title,file in [('median_item_median_ns','Paced median latency by offered load','paced-median.png'),('median_run_p99_ns','Paced p99 latency by offered load','paced-p99.png')]:
 data=[r for r in summary if r['workload']==paced]
 fig,ax=plt.subplots(figsize=(12,7));series=defaultdict(list)
 for r in data: series[(r['implementation'],r.get('profile'))].append((int(r['variant_percent']),float(r[metric])))
 for (impl,prof),pts in sorted(series.items()):
  pts.sort();ax.plot([x for x,y in pts],[y for x,y in pts],marker='o',label=impl+(('/'+prof) if prof else ''))
 ax.set_xlabel('Offered load (% of WSL conventional reference median)');ax.set_ylabel('ns/item');ax.set_title(title+' (WSL matched host)');ax.legend(fontsize=7,ncol=2)
 fig.tight_layout();fig.savefig(out/file,dpi=150);plt.close(fig)

report={'status':'complete','matched_rows':len(rows),'groups':len(groups),'repetitions_per_group':15,
 'implementations':sorted({r['implementation'] for r in rows}),'analysis_csv':str(out/'comparison-summary.csv'),
 'memory_ledger':str(out/'boost-memory-ledger.csv'),'plots':[p.name for p in sorted(out.glob('*.png'))],
 'latency_note':'Per-run individual-sample statistics summarized as medians across repetitions; no pooled percentile claim.',
 'occupancy_note':'Approximate lagging event counter except controlled_occupancy exact fixed-depth workloads.',
 'cross_host_note':'This WSL campaign is analyzed separately from Windows-native results.'}
(out/'status.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,indent=2))
