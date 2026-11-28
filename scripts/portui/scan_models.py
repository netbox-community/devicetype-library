#!/usr/bin/env python3
"""
Stage 1: Scan NetBox Device Types and Cluster into Series.
Filters rack-mount switches, identifies missing panel layouts, and groups by series.
"""
import argparse
import glob
import json
import os
import re
import yaml


def extract_series_key(vendor: str, model: str, slug: str) -> str:
    """
    Derive a series cluster key from vendor, model, and slug.
    Examples:
      - 'Aruba 6100-48G-4SFP+' -> 'Aruba-6100'
      - 'Catalyst 2960-24TC-L' -> 'Catalyst-2960'
      - 'EX4300-48T' -> 'EX4300'
    """
    clean_model = model.strip()
    # Check common vendor patterns
    # Cisco: Catalyst 2960-..., Nexus 9300-..., CBS350-...
    cisco_m = re.match(r"^(Catalyst|Nexus|CBS|MDS|SG|SF|ASR)\s*(\d+[A-Z0-9]*)", clean_model, re.IGNORECASE)
    if cisco_m:
        return f"{cisco_m.group(1)}-{cisco_m.group(2)}"

    # Aruba / HPE: Aruba 6100-..., CX 6200-..., 2930F-...
    aruba_m = re.match(r"^(Aruba\s+)?(CX\s*)?(\d{4}[A-Z]?)", clean_model, re.IGNORECASE)
    if aruba_m:
        num = aruba_m.group(3)
        return f"Aruba-{num}"

    # Juniper: EX2300, EX3400, EX4300, QFX5100
    juniper_m = re.match(r"^(EX|QFX|SRX|MX)\s*(\d{4})", clean_model, re.IGNORECASE)
    if juniper_m:
        return f"{juniper_m.group(1)}{juniper_m.group(2)}"

    # Generic: first two words or alphanumeric prefix before hyphen
    prefix_m = re.match(r"^([A-Za-z0-9]+[-_ ]+[A-Za-z0-9]+)", clean_model)
    if prefix_m:
        return re.sub(r"[-_ ]+", "-", prefix_m.group(1)).strip("-")

    return clean_model.split()[0] if clean_model.split() else "General"


def scan_devices(
    device_types_dir: str = "device-types",
    vendor_filter: str = None,
    series_filter: str = None,
    missing_only: bool = True,
) -> dict:
    clusters = {}
    pattern = f"{device_types_dir}/*/*.yaml"

    for filepath in sorted(glob.glob(pattern)):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except Exception as e:
            continue

        if not isinstance(data, dict):
            continue

        vendor = data.get("manufacturer", "")
        model = data.get("model", "")
        slug = data.get("slug", "")
        u_height = data.get("u_height", 0)
        interfaces = data.get("interfaces", []) or []

        # Filter: rack mount switches usually have u_height >= 1 and multiple interfaces
        if u_height < 1 or len(interfaces) < 2:
            continue

        if vendor_filter and vendor_filter.lower() not in vendor.lower():
            continue

        has_layout = "panel-layout" in data
        if missing_only and has_layout:
            continue

        series = extract_series_key(vendor, model, slug)
        if series_filter and series_filter.lower() not in series.lower():
            continue

        cluster_id = f"{vendor}::{series}"
        if cluster_id not in clusters:
            clusters[cluster_id] = {
                "vendor": vendor,
                "series": series,
                "models": [],
            }

        clusters[cluster_id]["models"].append({
            "model": model,
            "slug": slug,
            "part_number": data.get("part_number", ""),
            "u_height": u_height,
            "interfaces_count": len(interfaces),
            "has_layout": has_layout,
            "filepath": filepath,
        })

    return clusters


def main():
    parser = argparse.ArgumentParser(description="Scan NetBox device-types for switches needing layout.")
    parser.add_argument("--vendor", help="Filter by vendor name (e.g. 'HPE', 'Cisco')")
    parser.add_argument("--series", help="Filter by series name (e.g. '6100', '2960')")
    parser.add_argument("--all", action="store_true", help="Include devices that already have layout")
    parser.add_argument("--output", default="data/inventory/target_series.json", help="Path to output JSON")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    clusters = scan_devices(
        vendor_filter=args.vendor,
        series_filter=args.series,
        missing_only=not args.all,
    )

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(clusters, f, indent=2)

    total_models = sum(len(c["models"]) for c in clusters.values())
    print(f"Scanned complete. Found {len(clusters)} series clusters with {total_models} models.")
    for cid, c in list(clusters.items())[:10]:
        print(f"  - [{c['vendor']}] {c['series']}: {len(c['models'])} models")
    if len(clusters) > 10:
        print(f"  ... and {len(clusters) - 10} more.")


if __name__ == "__main__":
    main()
