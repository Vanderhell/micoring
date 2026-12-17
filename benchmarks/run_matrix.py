#!/usr/bin/env python3
"""Run independent one-repetition benchmark samples in a seeded rotated order."""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
import random
import subprocess
import sys
import time
from pathlib import Path
import ctypes
from ctypes import wintypes
try:
    import resource
except ImportError:
    resource = None


def windows_topology():
    if os.name != "nt":
        return None

    class Cache(ctypes.Structure):
        _fields_ = [("level", wintypes.BYTE), ("associativity", wintypes.BYTE),
                    ("line_size", wintypes.WORD), ("size", wintypes.DWORD),
                    ("kind", wintypes.DWORD)]

    class Details(ctypes.Union):
        _fields_ = [("core_flags", wintypes.BYTE), ("numa_node", wintypes.DWORD),
                    ("cache", Cache), ("reserved", ctypes.c_ulonglong * 2)]

    class LogicalInfo(ctypes.Structure):
        _fields_ = [("mask", ctypes.c_size_t), ("relationship", wintypes.DWORD), ("details", Details)]

    api = ctypes.WinDLL("kernel32", use_last_error=True).GetLogicalProcessorInformation
    api.argtypes = [ctypes.POINTER(LogicalInfo), ctypes.POINTER(wintypes.DWORD)]
    api.restype = wintypes.BOOL
    size = wintypes.DWORD(0)
    api(None, ctypes.byref(size))
    count = size.value // ctypes.sizeof(LogicalInfo)
    records = (LogicalInfo * count)()
    if not api(records, ctypes.byref(size)):
        return {"error": ctypes.WinError(ctypes.get_last_error()).__str__()}
    cores, numa, caches = [], [], []
    for record in records:
        if record.relationship == 0:
            cores.append(f"0x{record.mask:x}")
        elif record.relationship == 1:
            numa.append({"node": int(record.details.numa_node), "mask": f"0x{record.mask:x}"})
        elif record.relationship == 2:
            entry = {"level": int(record.details.cache.level), "size_bytes": int(record.details.cache.size),
                     "line_bytes": int(record.details.cache.line_size), "mask": f"0x{record.mask:x}"}
            if entry not in caches:
                caches.append(entry)
    return {"physical_core_masks": cores, "numa_nodes": numa, "caches": caches}


def child_cpu_seconds(process, before):
    if os.name == "nt":
        class FileTime(ctypes.Structure):
            _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]
        creation, exit_time, kernel, user = FileTime(), FileTime(), FileTime(), FileTime()
        get_times = ctypes.WinDLL("kernel32", use_last_error=True).GetProcessTimes
        get_times.argtypes = [ctypes.c_void_p, ctypes.POINTER(FileTime), ctypes.POINTER(FileTime),
                              ctypes.POINTER(FileTime), ctypes.POINTER(FileTime)]
        if get_times(ctypes.c_void_p(process._handle), ctypes.byref(creation), ctypes.byref(exit_time),
                     ctypes.byref(kernel), ctypes.byref(user)):
            convert = lambda x: ((x.high << 32) | x.low) / 10_000_000.0
            return convert(kernel) + convert(user)
        return None
    if resource is not None:
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        return (after.ru_utime + after.ru_stime) - before
    return None


def windows_processor_info():
    if os.name != "nt":
        return None
    command = "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed,CurrentClockSpeed | ConvertTo-Json -Compress"
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command],
                                check=True, capture_output=True, text=True, timeout=15)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def linux_processor_topology():
    if not sys.platform.startswith("linux"):
        return None
    result = {"affinity_available_cpus": sorted(os.sched_getaffinity(0))
              if hasattr(os, "sched_getaffinity") else None}
    try:
        lscpu = subprocess.run(["lscpu", "-J"], check=True, capture_output=True,
                               text=True, timeout=10)
        result["lscpu"] = json.loads(lscpu.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        result["lscpu"] = None
    caches = []
    for path in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cache/index*")):
        try:
            record = {key: (path / key).read_text(encoding="utf-8").strip()
                      for key in ("level", "type", "size", "coherency_line_size", "shared_cpu_list")}
            if record not in caches:
                caches.append(record)
        except OSError:
            continue
    result["cache_topology"] = caches
    frequency = Path("/sys/devices/system/cpu/cpu0/cpufreq")
    settings = {}
    for name in ("scaling_governor", "scaling_min_freq", "scaling_max_freq", "scaling_cur_freq"):
        try:
            settings[name] = (frequency / name).read_text(encoding="utf-8").strip()
        except OSError:
            settings[name] = None
    result["cpu0_frequency_settings"] = settings
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=1_000_000)
    parser.add_argument("--repetitions", type=int, default=15)
    parser.add_argument("--capacity", type=int, default=1024)
    parser.add_argument("--payload-bytes", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0x5EED2026)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="resume completed implementation/repetition pairs")
    parser.add_argument("implementations", nargs="+", help="label=executable pairs")
    args = parser.parse_args()
    entries = []
    for spec in args.implementations:
        label, sep, exe = spec.partition("=")
        if not sep:
            parser.error(f"expected label=executable, got {spec!r}")
        entries.append((label, str(Path(exe).resolve())))
    executable_ids = []
    for label, executable in entries:
        digest = hashlib.sha256()
        with open(executable, "rb") as binary:
            for block in iter(lambda: binary.read(1024 * 1024), b""):
                digest.update(block)
        executable_ids.append({"label": label, "path": executable, "sha256": digest.hexdigest()})
    identity = {"iterations": args.iterations, "capacity": args.capacity,
                "payload_bytes": args.payload_bytes, "batch_size": args.batch_size,
                "repetitions": args.repetitions, "seed": args.seed,
                "implementations": executable_ids}
    status_path = args.output.with_suffix(args.output.suffix + ".status.json")
    completed = set()
    order = []
    rows = []
    if args.resume and args.output.exists() and status_path.exists():
        saved = json.loads(status_path.read_text(encoding="utf-8"))
        if saved.get("identity") != identity:
            parser.error("resume identity differs from the existing checkpoint")
        completed = {(int(x["rep"]), x["implementation"]) for x in saved.get("completed", [])}
        order = saved.get("execution_order", [])
        with args.output.open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
    elif args.resume and (args.output.exists() or status_path.exists()):
        parser.error("--resume needs both the CSV and matching .status.json checkpoint")

    def save_checkpoint(state, failure=None):
        payload = {
            "schema_version": 1, "identity": identity, "status": state,
            "completed": [{"rep": rep, "implementation": label}
                          for rep, label in sorted(completed)],
            "remaining": [{"rep": rep, "implementation": label}
                          for rep in range(args.repetitions) for label, _ in entries
                          if (rep, label) not in completed],
            "execution_order": order, "failure": failure,
        }
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def save_rows():
        if not rows:
            return
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    rng = random.Random(args.seed)
    for repetition in range(args.repetitions):
        schedule = entries[:]
        rng.shuffle(schedule)
        for label, executable in schedule:
            if (repetition, label) in completed:
                continue
            started = time.perf_counter()
            cpu_before = None
            if os.name != "nt" and resource is not None:
                usage = resource.getrusage(resource.RUSAGE_CHILDREN)
                cpu_before = usage.ru_utime + usage.ru_stime
            process = subprocess.Popen([executable, str(args.iterations), "1",
                                        str(args.capacity), str(args.payload_bytes), str(args.batch_size)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            stdout, stderr = process.communicate()
            elapsed = time.perf_counter() - started
            if process.returncode != 0:
                save_rows()
                save_checkpoint("failed", {"rep": repetition, "implementation": label,
                                             "returncode": process.returncode,
                                             "stderr": stderr, "stdout": stdout})
                raise RuntimeError(f"{label}: benchmark exited {process.returncode}: {stderr}")
            cpu_seconds = child_cpu_seconds(process, cpu_before)
            data = list(csv.DictReader(io.StringIO(stdout)))
            if not data:
                raise RuntimeError(f"{label}: benchmark produced no result rows")
            for row in data:
                row["run_label"] = label
                row["rep"] = str(repetition)
                row["process_elapsed_seconds"] = f"{elapsed:.9f}"
                row["process_cpu_seconds"] = "" if cpu_seconds is None else f"{cpu_seconds:.9f}"
                rows.append(row)
            order.append({"rep": repetition, "implementation": label})
            completed.add((repetition, label))
            save_rows()
            save_checkpoint("running")
    linux_topology = linux_processor_topology()
    cpu_model = platform.processor()
    if not cpu_model and linux_topology and linux_topology.get("lscpu"):
        cpu_model = next((entry.get("data", "") for entry in linux_topology["lscpu"].get("lscpu", [])
                          if entry.get("field", "").strip(": ").startswith("Model name")), "")
    metadata = {
        "host": platform.node(), "os": platform.platform(), "cpu_model": cpu_model,
        "windows_processor_info": windows_processor_info(),
        "windows_processor_topology": windows_topology(),
        "linux_processor_topology": linux_topology,
        "python": platform.python_version(), "iterations": args.iterations,
        "capacity": args.capacity, "payload_bytes": args.payload_bytes, "batch_size": args.batch_size,
        "repetitions": args.repetitions, "execution_order_seed": args.seed,
        "execution_order": order,
        "affinity_environment": {k: os.environ.get(k) for k in (
            "MRING_BENCH_CPU", "MRING_BENCH_PRODUCER_CPU", "MRING_BENCH_CONSUMER_CPU")},
        "timer": "std::chrono::steady_clock",
        "limitation": "No hardware counters, cache topology, frequency lock, or CPU-time sampling.",
        "raw_csv": str(args.output),
    }
    args.output.with_suffix(".metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    save_checkpoint("complete")


if __name__ == "__main__":
    main()
