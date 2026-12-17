#!/usr/bin/env python3
"""Fail closed unless every frozen benchmark variant/repetition has valid evidence."""
import argparse, csv, gzip, json, os, re
from pathlib import Path

def native_path(value):
    p=str(value).replace('\\\\','/')
    m=re.match(r'^/?mnt/([a-zA-Z])/(.*)$',p)
    if m: return Path(f"{m.group(1).upper()}:/"+m.group(2).replace('/',os.sep))
    return Path(p)

def row_key(row):
    return (row.get('config_id'), row.get('workload'), row.get('implementation'), row.get('profile'), row.get('variant_percent',row.get('occupancy_target_percent')), int(row.get('rep',-1)))

def raw_latency_count(path):
    p=native_path(path)
    if not p.is_file(): return None
    opener=gzip.open if p.suffix.lower()=='.gz' else open
    # Count the exact row prefix in binary blocks without allocating a Python
    # CSV dictionary for each of the potentially hundreds of millions of rows.
    count=0; carry=b''; marker=b'\nlatency_ns,'
    with opener(p,'rb') as f:
        while True:
            block=f.read(4*1024*1024)
            if not block: break
            data=carry+block
            count += data.count(marker)
            carry=data[-len(marker):]
    return count

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--manifest',type=Path,default=Path('benchmarks/closure_manifest.json')); ap.add_argument('--records',type=Path,default=Path('benchmarks/results/closure/records.jsonl')); a=ap.parse_args()
    m=json.loads(a.manifest.read_text(encoding='utf-8')); records={}; parse_errors=[]
    if a.records.exists():
        for n,line in enumerate(a.records.read_text(encoding='utf-8').splitlines(),1):
            try:
                r=json.loads(line); k=row_key(r)
                if k in records: parse_errors.append({'line':n,'reason':'duplicate ledger key','key':k})
                records[k]=r
            except (ValueError,KeyError,TypeError) as e: parse_errors.append({'line':n,'reason':str(e)})
    reps=int(m['primary_repetitions']); threshold=int(m['minimum_latency_samples_per_repetition']); inapp=m.get('inapplicable',{}); expected=[]
    profile_names=['spsc_atomic','spsc_padded','spsc_shadow','spsc_padded_shadow']
    for c in m['configurations']:
        for w in c['workloads']:
            variants=m.get('open_loop_offered_load_percent',[]) if w.startswith('open_loop') else (m.get('controlled_occupancy_percent',[]) if w.startswith('controlled_occupancy') else [None])
            for impl in m['required_implementations']:
                if w in inapp.get(impl,[]): continue
                if impl=='boost_lockfree_spsc' and int(c['payload_bytes'])>256: continue
                profiles=profile_names if impl=='zero_copy_profiles' else [None]
                for prof in profiles:
                    for variant in variants:
                        for rep in range(reps): expected.append((c,w,impl,prof,variant,rep))
    missing=[]; invalid=[]; seen_expected=set()
    for c,w,impl,prof,var,rep in expected:
        k=(c['id'],w,impl,prof,var,rep); seen_expected.add(k); r=records.get(k)
        if r is None: missing.append(k); continue
        reasons=[]
        if r.get('status')!='verified': reasons.append('status not verified')
        if int(r.get('capacity',-1))!=int(c['capacity']): reasons.append('capacity mismatch')
        if int(r.get('payload_bytes',r.get('payload',-1)))!=int(c['payload_bytes']): reasons.append('payload mismatch')
        if int(r.get('batch_size',r.get('batch',-1)))!=int(c['batch_size']): reasons.append('batch mismatch')
        if r.get('profile')!=prof: reasons.append('profile mismatch')
        got_var=r.get('variant_percent',r.get('occupancy_target_percent'))
        if got_var!=var: reasons.append('variant mismatch')
        q=[]
        for field in ('min_ns','median_ns','p95_ns','p99_ns','p999_ns','max_ns'):
            try: q.append(float(r[field]))
            except (KeyError,ValueError,TypeError): reasons.append(f'missing/invalid {field}')
        if q and (any(x<0 for x in q) or any(x>y for x,y in zip(q,q[1:]))): reasons.append('latency values/order invalid')
        count=int(r.get('latency_samples',0)); offered=int(r.get('offered_items',0))
        minimum=threshold
        if w.startswith('open_loop'):
            if offered<minimum: reasons.append('offered arrival sample count below minimum')
            for field in ('accepted_items','rejected_items','consumed_items','producer_lateness_samples'):
                if field not in r: reasons.append(f'missing paced accounting: {field}')
            if int(r.get('accepted_items',-1))+int(r.get('rejected_items',-1))!=offered: reasons.append('offered accounting mismatch')
            if int(r.get('consumed_items',-1))!=count or int(r.get('accepted_items',-1))!=count: reasons.append('accepted/consumed/latency mismatch')
            if int(r.get('producer_lateness_samples',-1))!=offered: reasons.append('producer lateness sample count mismatch')
        elif count<minimum: reasons.append('latency sample count below minimum')
        if r.get('occupancy_max') is not None and float(r['occupancy_max'])>int(c['capacity']): reasons.append('occupancy exceeds capacity')
        if r.get('occupancy_min') is not None and float(r['occupancy_min'])<0: reasons.append('negative occupancy')
        if w.startswith('controlled_occupancy'):
            if r.get('occupancy_method')!='externally_controlled_exact': reasons.append('controlled occupancy is not exact')
            target=max(1,int(c['capacity'])*int(var)//100)
            if float(r.get('occupancy_min',-1))!=target or float(r.get('occupancy_max',-1))!=target: reasons.append('controlled occupancy target not attained')
        raw=r.get('raw_latency_file')
        if not raw: reasons.append('missing raw latency file')
        else:
            n=raw_latency_count(raw)
            if n is None: reasons.append('missing raw latency file')
            elif n!=count: reasons.append(f'raw latency count mismatch: {n} != {count}')
        if w.startswith('open_loop') and r.get('occupancy_method') not in ('lagging_event_counter_clamped_approximate','sampled_approximate','externally_controlled_exact'):
            reasons.append('missing occupancy measurement method')
        if r.get('executable_sha256') in (None,'','unknown'): reasons.append('missing executable identity')
        if reasons: invalid.append({'key':k,'reasons':reasons})
    extra=[k for k in records if k not in seen_expected]
    result={'primary_repetitions':reps,'required_entries':len(expected),'completed_records':len(records),'missing_entries':len(missing),'invalid_entries':len(invalid)+len(parse_errors),'unexpected_records':len(extra),'result':'PASS' if not missing and not invalid and not parse_errors and not extra else 'INCOMPLETE','examples_missing':missing[:12],'examples_invalid':invalid[:12],'parse_errors':parse_errors[:5],'unexpected_examples':extra[:5]}
    print(json.dumps(result,indent=2)); return 0 if result['result']=='PASS' else 2
if __name__=='__main__': raise SystemExit(main())
