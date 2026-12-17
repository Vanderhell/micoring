#!/usr/bin/env python3
"""Add a timestamped Linux topology snapshot to an existing benchmark metadata file."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from run_matrix import linux_processor_topology


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("metadata", type=Path)
    args = parser.parse_args()
    data = json.loads(args.metadata.read_text(encoding="utf-8"))
    topology = linux_processor_topology()
    data["linux_processor_topology"] = topology
    data["topology_snapshot_after_run_utc"] = datetime.now(timezone.utc).isoformat()
    data["topology_snapshot_note"] = (
        "Captured from the same WSL environment after the benchmark. It is not a measurement-time frequency trace."
    )
    if topology and topology.get("lscpu"):
        fields = topology["lscpu"].get("lscpu", [])
        model = next((entry.get("data", "") for entry in fields
                      if entry.get("field", "").strip(": ").startswith("Model name")), "")
        if model:
            data["cpu_model"] = model
    args.metadata.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
