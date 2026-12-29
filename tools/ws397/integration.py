"""Partition the full simulator suite across independent BookOrbit databases."""
import os
from pathlib import Path
import sys

harness = Path(__file__).resolve().parents[2] / "test/integration/harness"
sys.path.insert(0, str(harness))
from run_scenarios import collect, main  # noqa: E402


def select(names, index, count):
    if not 0 <= index < count <= len(names):
        raise ValueError("Invalid integration shard")
    group = sorted(names)[index::count]
    # Seed the same shelf state as the complete alphabetically ordered suite.
    if "home_shelf_sources" in group and "catalog_sections_and_shelf" not in group:
        group.append("catalog_sections_and_shelf")
    return sorted(group)


if __name__ == "__main__":
    group = select(collect(), int(os.getenv("SHARD_INDEX", "0")), int(os.getenv("SHARD_COUNT", "1")))
    print("Running", len(group), "scenarios")
    sys.argv[1:] = [arg for name in group for arg in ("--scenario", name)]
    raise SystemExit(main())
