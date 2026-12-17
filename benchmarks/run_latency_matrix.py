#!/usr/bin/env python3
"""Resumable repeated per-item latency runner for the frozen closure manifest."""
import argparse, gzip, hashlib, json, os, random, subprocess, time
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--repetitions",type=int,default=15)
    p.add_argument("--samples",type=int,default=100000)
    p.add_argument("--seed",type=int,default=1592598566)
    p.add_argument("--resume",action="store_true")
    p.add_argument("implementations",nargs="+",help="name=executable[:backend]")
    a=p.parse_args(); impl=[]
    for spec in a.implementations:
        label,path=spec.split("=",1); path,sep,backend=path.partition(":")
        impl.append((label,str(Path(path).resolve()),backend or "ring"))
    identity={"samples":a.samples,"repetitions":a.repetitions,"seed":a.seed,
              "implementations":[{"label":n,"path":e,"backend":b,"sha256":sha(e)} for n,e,b in impl]}
    status_path=a.output.with_suffix(".status.json"); done=set(); rows=[]
    if a.resume and status_path.exists() and a.output.exists():
        saved=json.loads(status_path.read_text())
        if saved["identity"]!=identity: raise SystemExit("resume identity mismatch")
        done={(x["workload"],x["implementation"],x["rep"]) for x in saved["completed"]}
        rows=[json.loads(line) for line in a.output.read_text().splitlines() if line]
    rng=random.Random(a.seed); root=a.output.parent/"raw"; root.mkdir(parents=True,exist_ok=True)
    configs=[("pingpong",256,32,8,0),("saturated",256,32,8,0)]
    for rep in range(a.repetitions):
        schedule=[(w,c,b,pay,ba,n,e,be) for w,c,pay,ba,n,e,be in []]
        todo=[(w,cap,payload,batch,n,e,backend) for w,cap,payload,batch,off in configs for n,e,backend in impl]
        rng.shuffle(todo)
        for w,cap,payload,batch,n,e,backend in todo:
            key=(w,n,rep)
            if key in done: continue
            sample_file=(root/f"{w}-{n}-r{rep:02d}.csv").resolve()
            env=os.environ.copy(); env["MRING_BENCH_RAW_SAMPLES"]=str(sample_file)
            for k,v in (("MRING_BENCH_PRODUCER_CPU","0"),("MRING_BENCH_CONSUMER_CPU","2")): env.setdefault(k,v)
            command=[e,backend,w,str(cap),str(payload),str(batch),str(a.samples)]
            try: result=subprocess.run(command,capture_output=True,text=True,env=env,timeout=180,check=True)
            except Exception as exc:
                status={"identity":identity,"status":"failed","completed":[{"workload":x[0],"implementation":x[1],"rep":x[2]} for x in sorted(done)],"failure":{"key":[w,n,rep],"error":str(exc)}}
                status_path.write_text(json.dumps(status,indent=2)); raise
            row=json.loads(result.stdout.strip().splitlines()[-1])
            compressed=sample_file.with_suffix(sample_file.suffix+".gz")
            with open(sample_file,"rb") as src, gzip.open(compressed,"wb",compresslevel=6) as dst:
                for block in iter(lambda:src.read(1<<20),b""): dst.write(block)
            sample_file.unlink()
            row.update({"implementation":n,"rep":rep,"config_id":"latency-c256-p32-b8","raw_latency_file":str(compressed),"verification_status":row.get("status")})
            if row["latency_samples"]<a.samples or not compressed.exists(): raise RuntimeError(f"bad sample count/raw file: {key}")
            rows.append(row); done.add(key)
            a.output.parent.mkdir(parents=True,exist_ok=True)
            a.output.write_text("\n".join(json.dumps(x,separators=(",",":")) for x in rows)+"\n")
            status_path.write_text(json.dumps({"identity":identity,"status":"running","completed":[{"workload":x[0],"implementation":x[1],"rep":x[2]} for x in sorted(done)],"remaining":2*len(impl)*a.repetitions-len(done)},indent=2))
    status_path.write_text(json.dumps({"identity":identity,"status":"complete","completed":[{"workload":x[0],"implementation":x[1],"rep":x[2]} for x in sorted(done)],"remaining":0},indent=2))

if __name__=="__main__": main()
