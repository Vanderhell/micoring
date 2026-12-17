import json
from pathlib import Path
p=Path('benchmarks/results/closure/records.jsonl'); rows=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x]
changed=0
for r in rows:
 factor=2 if r.get('workload')=='ping_pong_rtt' else 1
 if r.get('implementation')=='boost_lockfree_spsc':
  capacity=int(r['capacity']); per_ctl=int(r.get('control_bytes',88))//factor
  # Boost 1.90 runtime_sized_ringbuffer uses capacity+1 Item objects; Item is
  # uint64 id plus 256-byte payload (264 bytes on the measured x64 ABI).
  per_storage=(capacity+1)*264
  r['per_queue_control_bytes']=per_ctl;r['per_queue_payload_storage_bytes']=per_storage
  r['control_bytes']=per_ctl*factor;r['payload_storage_bytes']=per_storage*factor
  r['memory_accounting_method']='derived_from_boost_1_90_runtime_sized_ringbuffer_capacity_plus_one; allocator_overhead_excluded'
 else:
  r['per_queue_control_bytes']=int(r.get('control_bytes',0))//factor
  r['per_queue_payload_storage_bytes']=int(r.get('payload_storage_bytes',0))//factor
  r['memory_accounting_method']='reported_control_object_plus_caller_payload_storage'
 r['queue_count']=factor;r['total_memory_bytes']=int(r['control_bytes'])+int(r['payload_storage_bytes']);changed+=1
p.write_text('\n'.join(json.dumps(r,separators=(',',':')) for r in rows)+'\n',encoding='utf-8')
print(json.dumps({'corrected_records':changed,'boost_records':sum(r.get('implementation')=='boost_lockfree_spsc' for r in rows),'memory_field':'total_memory_bytes','allocator_overhead':'excluded'},indent=2))
