#!/usr/bin/env python3
"""Measure same-flags linked C consumers for baseline and current profiles."""
import csv
import io
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build-footprint"
OUT.mkdir(exist_ok=True)
CONSUMER = Path(__file__).resolve().parent / "consumer.c"
PROFILES = [("single-context", 1), ("spsc-atomic", 2),
            ("spsc-padded", 3), ("spsc-shadow", 4),
            ("spsc-padded-shadow", 5)]


def run(args):
    print("+", subprocess.list2cmdline([str(x) for x in args]), flush=True)
    subprocess.run(args, check=True)


def parse_binary(label, profile, zc, exe, map_path):
    runtime = subprocess.check_output([str(exe)], text=True)
    size = subprocess.check_output(["size", str(exe)], text=True).splitlines()[-1].split()
    lines = subprocess.check_output(["nm", str(exe)], text=True).splitlines()
    values = {key: int(value) for key, value in re.findall(r"(mring_control|payload|zc_control|zc_lease|zc_payload)=(\d+)", runtime)}
    if not map_path.is_file():
        raise RuntimeError(f"missing link map {map_path}")
    return {
        "build": label, "profile": profile, "zero_copy_consumer": int(zc),
        "text_bytes": int(size[0]), "data_bytes": int(size[1]),
        "bss_bytes": int(size[2]), "total_bytes": int(size[3]),
        "mring_control_bytes": values.get("mring_control", ""),
        "payload_bytes": values.get("payload", ""),
        "zc_control_bytes": values.get("zc_control", ""),
        "zc_lease_bytes": values.get("zc_lease", ""),
        "zc_payload_bytes": values.get("zc_payload", ""),
        "zc_symbols_linked": int("mring_zc_write_reserve" in "\n".join(lines)),
        "map_path": str(map_path), "executable": str(exe),
    }


def compile_consumer(label, source, include_dir, profile, mode_id, zc=False,
                     configured=False, src_c=None):
    build_dir = OUT / label
    build_dir.mkdir(exist_ok=True)
    exe = build_dir / "footprint_consumer.exe"
    map_path = build_dir / "footprint.map"
    args = ["gcc", "-std=c99", "-Os", "-ffunction-sections", "-fdata-sections",
            "-Wl,--gc-sections", f"-Wl,-Map,{map_path}"]
    if configured:
        args.append(f"-DMRING_CONFIG_ID={mode_id}")
    if zc:
        args.append("-DMRING_FOOTPRINT_ZERO_COPY=1")
    args.extend(["-I", str(include_dir), "-I", str(ROOT / "include")])
    args.extend([str(CONSUMER), str(src_c or (source / "src" / "mring.c"))])
    if configured and zc:
        args.append(str(source / "src" / "mring_zc.c"))
    args.extend(["-o", str(exe)])
    run(args)
    return parse_binary(label, profile, zc, exe, map_path)


def unresolved(source_file, include_dir, label, mode_id=None):
    out = OUT / (label + "-core.obj")
    args = ["gcc", "-std=c99", "-Os", "-c", str(source_file), "-o", str(out),
            "-I", str(include_dir), "-I", str(ROOT / "include")]
    if mode_id is not None:
        args.append(f"-DMRING_CONFIG_ID={mode_id}")
    run(args)
    symbols = subprocess.check_output(["nm", "-u", str(out)], text=True)
    return sorted(line.strip().split()[-1] for line in symbols.splitlines() if line.strip())


def main():
    rows = []
    dependency_rows = []
    with tempfile.TemporaryDirectory(prefix="micoring-footprint-") as temp_name:
        temp = Path(temp_name)
        baseline = temp / "baseline"
        baseline.mkdir()
        archive = subprocess.check_output(["git", "-C", str(ROOT), "archive", "a6f91ee",
                                           "include", "src"])
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tf:
            tf.extractall(baseline, filter="data")
        dependency_rows.append({"build":"historical-a6f91ee",
            "undefined_core_symbols":";".join(unresolved(
                baseline / "src" / "mring.c", baseline / "include",
                "historical-a6f91ee", None))})
        rows.append(compile_consumer("historical-a6f91ee", baseline,
                                     baseline / "include", "single-context", 1))

        for profile, mode in PROFILES:
            generated = temp / (profile + "-generated")
            generated.mkdir()
            config = (ROOT / "include" / "mring_config.h.in").read_text(encoding="utf-8")
            config_id = mode * 1_000_000 + 64 if mode in (3, 5) else mode
            config = config.replace("@MRING_CONFIG_CONCURRENCY_MODE@", str(mode))
            config = config.replace("@MRING_CACHE_LINE_SIZE@", "64")
            config = config.replace("@MRING_CONFIG_ID@", str(config_id))
            (generated / "mring_config.h").write_text(config, encoding="utf-8")
            dependency_rows.append({"build":profile,
                "undefined_core_symbols":";".join(unresolved(
                    ROOT / "src" / "mring.c", generated, profile, config_id))})
            dependency_rows.append({"build":profile + "-zero-copy",
                "undefined_core_symbols":";".join(unresolved(
                    ROOT / "src" / "mring_zc.c", generated,
                    profile + "-zero-copy", config_id))})
            # The direct build uses exactly the project C99/Os settings and
            # the same sources; MRING_CONFIG_ID matches the configured target.
            for zc in (False, True):
                label = profile + ("-zero-copy" if zc else "")
                rows.append(compile_consumer(label, ROOT, generated, profile,
                    config_id, zc=zc, configured=True))

    result = Path(__file__).resolve().parent / "footprint-results.csv"
    with result.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    deps_path = Path(__file__).resolve().parent / "core-undefined-symbols.csv"
    with deps_path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=["build", "undefined_core_symbols"])
        writer.writeheader()
        writer.writerows(dependency_rows)
    print(f"wrote {result}")
    print(f"wrote {deps_path}")


if __name__ == "__main__":
    main()
