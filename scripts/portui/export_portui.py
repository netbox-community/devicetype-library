#!/usr/bin/env python3
"""
Stage 7: Exporter for LibreNMS Port-UI JSON templates.
Translates NetBox YAML panel-layout into LibreNMS {brand}/{modelname}.json files.
"""
import argparse
import json
import os
import re
import sys
import yaml
from pathlib import Path

# Ensure local imports work
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from scripts.portui.models import PanelLayout


def sanitize_librenms_filename(model_name: str) -> str:
    """
    Format filename according to LibreNMS Port-UI specification:
    'spaces and / are replaced with an underscore, lowercase only'.
    E.g.: 'Aruba 6100-48G-4SFP+' -> 'aruba_6100-48g-4sfp+.json'
    """
    cleaned = model_name.strip().lower()
    cleaned = re.sub(r"[ /]+", "_", cleaned)
    return f"{cleaned}.json"


def export_device_to_librenms(yaml_path: str, output_base_dir: str) -> str:
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        return None

    layout_data = data.get("panel-layout")
    if not layout_data:
        return None

    manufacturer = data.get("manufacturer", "generic").lower().replace(" ", "")
    model = data.get("model", "unknown")

    layout = PanelLayout.from_dict(layout_data)
    librenms_json = layout.to_librenms_dict()

    brand_dir = os.path.join(output_base_dir, manufacturer)
    os.makedirs(brand_dir, exist_ok=True)

    filename = sanitize_librenms_filename(model)
    target_path = os.path.join(brand_dir, filename)

    with open(target_path, "w", encoding="utf-8") as out:
        json.dump(librenms_json, out, indent=2)

    return target_path


def apply_layout_to_yaml(yaml_path: str, layout_dict: dict) -> bool:
    """Inject or update panel-layout in a NetBox device-type YAML file."""
    with open(yaml_path, "r", encoding="utf-8") as f:
        content = f.read()

    data = yaml.safe_load(content)
    data["panel-layout"] = layout_dict

    # Dump YAML cleanly adhering to NetBox style (2 spaces indentation, no tags)
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, sort_keys=False, default_flow_style=False, indent=2)

    return True


def main():
    parser = argparse.ArgumentParser(description="Export NetBox panel-layout to LibreNMS Port-UI JSON.")
    parser.add_argument("file", help="Path to NetBox device-type YAML file")
    parser.add_argument("--output-dir", default="data/librenms_portui", help="Output directory for LibreNMS templates")
    args = parser.parse_args()

    out_file = export_device_to_librenms(args.file, args.output_dir)
    if out_file:
        print(f"Exported LibreNMS template to: {out_file}")
    else:
        print(f"Failed to export: No 'panel-layout' found in {args.file}")
        sys.exit(1)


if __name__ == "__main__":
    main()
