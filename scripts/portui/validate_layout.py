#!/usr/bin/env python3
"""
Stage 5: Cross-Validation & Consistency Checker for Physical Port Layouts.
Validates layout definitions against NetBox YAML interfaces, power-ports, and console-ports.
"""
import argparse
import sys
import yaml
from pathlib import Path
from typing import List, Tuple, Dict, Any

# Ensure local imports work
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from scripts.portui.models import PanelLayout, LayoutBlock


def validate_device_layout(yaml_path: str, verbose: bool = False) -> Tuple[bool, List[str]]:
    errors = []
    warnings = []

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        return False, [f"{yaml_path}: Invalid YAML object"]

    model = data.get("model", "Unknown")
    layout_data = data.get("panel-layout")
    if not layout_data:
        return False, [f"No 'panel-layout' found in {yaml_path}"]

    layout = PanelLayout.from_dict(layout_data)

    # 1. Collect NetBox components
    nb_interfaces = {item["name"]: item for item in data.get("interfaces", []) if "name" in item}
    nb_console = {item["name"]: item for item in data.get("console-ports", []) if "name" in item}
    nb_power = {item["name"]: item for item in data.get("power-ports", []) if "name" in item}

    # 2. Check front layout blocks
    generated_if_names = set()
    unique_physical_slots = 0
    seen_combo_blocks = set()

    for block in layout.front:
        b_names = block.generate_interface_names()

        # Is this a power or console port?
        if block.type in ("ac", "dc", "psu-bay"):
            for name in b_names:
                if name not in nb_power:
                    warnings.append(f"Front power port '{name}' not found in 'power-ports'")
            continue
        elif block.type in ("console", "mgmt-cu"):
            for name in b_names:
                if name not in nb_console and name not in nb_interfaces:
                    warnings.append(f"Front console/mgmt port '{name}' not found in 'console-ports' or 'interfaces'")
            continue

        # Data interface block
        for name in b_names:
            if name not in nb_interfaces:
                errors.append(f"Layout interface '{name}' (start: '{block.start}') not found in NetBox interfaces")
            generated_if_names.add(name)

        # Handle combo blocks (ports sharing the same block ID occupy the same physical slots)
        if block.block not in seen_combo_blocks:
            unique_physical_slots += block.count
            seen_combo_blocks.add(block.block)

    # 3. Check rear layout blocks
    for block in layout.rear:
        b_names = block.generate_interface_names()
        if block.type in ("ac", "dc", "psu-bay"):
            for name in b_names:
                if name not in nb_power:
                    warnings.append(f"Rear power port '{name}' not found in 'power-ports'")
        elif block.type in ("console", "mgmt-cu"):
            for name in b_names:
                if name not in nb_console and name not in nb_interfaces:
                    warnings.append(f"Rear console/mgmt port '{name}' not found in 'console-ports' or 'interfaces'")
        else:
            for name in b_names:
                if name not in nb_interfaces:
                    errors.append(f"Rear layout interface '{name}' not found in NetBox interfaces")

    # 4. Interface Count Cross-Check (exclude logical/virtual interfaces like Vlan1 or LAGs)
    physical_nb_ports = {
        name: item for name, item in nb_interfaces.items()
        if item.get("type") not in ("virtual", "lag")
    }
    total_nb_ports = len(physical_nb_ports)
    matched_ports = len(generated_if_names)

    if matched_ports != total_nb_ports:
        # Check if difference is due to rear interfaces or modules
        missing = set(physical_nb_ports.keys()) - generated_if_names
        extra = generated_if_names - set(nb_interfaces.keys())
        msg = f"Port count mismatch on {model}: NetBox defines {total_nb_ports} physical interfaces, layout mapped {matched_ports}."
        if missing and len(missing) <= 5:
            msg += f" Missing in layout: {sorted(missing)}"
        if extra and len(extra) <= 5:
            msg += f" Extra in layout: {sorted(extra)}"
        errors.append(msg)

    # Summary
    if verbose and not errors and not warnings:
        print(f"✓ {model}: Successfully validated {matched_ports} interfaces against layout.")

    all_messages = errors + [f"WARNING: {w}" for w in warnings]
    return len(errors) == 0, all_messages


def main():
    parser = argparse.ArgumentParser(description="Validate NetBox device-type layout against interfaces.")
    parser.add_argument("file", help="Path to YAML file to validate")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()

    success, messages = validate_device_layout(args.file, verbose=args.verbose)
    if not success:
        print(f"Validation FAILED for {args.file}:")
        for m in messages:
            print(f"  ✗ {m}")
        sys.exit(1)
    else:
        print(f"Validation PASSED for {args.file}!")
        for m in messages:
            print(f"  ! {m}")


if __name__ == "__main__":
    main()
