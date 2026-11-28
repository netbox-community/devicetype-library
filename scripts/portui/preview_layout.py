#!/usr/bin/env python3
"""
Stage 6: Terminal Visual Previewer for Physical Port Layouts.
Renders an ASCII faceplate representation of switch front and rear panels.
"""
import argparse
import math
import sys
import yaml
from pathlib import Path

# Ensure local imports work
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from scripts.portui.models import PanelLayout, LayoutBlock


TYPE_SHORT_CODES = {
    "cu": "C",
    "copper": "C",
    "1000base-t": "C",
    "100base-tx": "C",
    "10gbase-t": "10C",
    "sfp": "S",
    "sfpp": "S+",
    "1000base-x-sfp": "S",
    "10gbase-x-sfpp": "S+",
    "sfp28": "S28",
    "qsfp": "Q",
    "qsfp28": "Q28",
    "ac": "AC",
    "dc": "DC",
    "console": "CON",
    "mgmt-cu": "M",
    "psu-bay": "PSU",
}


def short_port_label(port_type: str, if_name: str) -> str:
    """Extract a short readable label, e.g. '1/1/49' -> '49', 'FastEthernet0/1' -> '01'."""
    code = TYPE_SHORT_CODES.get(port_type.lower(), port_type[:3].upper())
    # Extract trailing digits if present
    import re
    match = re.search(r"(\d+)$", if_name)
    num_str = match.group(1) if match else if_name[-2:]
    return f"[{code}:{int(num_str):02d}]" if num_str.isdigit() else f"[{code}:{num_str}]"


def render_panel_ascii(blocks: list, title: str = "Front Panel") -> str:
    if not blocks:
        return f"=== {title}: [Empty / Not Defined] ==="

    max_height = max(b.height for b in blocks)
    grid = [[] for _ in range(max_height)]

    for block_idx, b in enumerate(blocks):
        names = b.generate_interface_names()
        num_cols = math.ceil(b.count / b.height)

        # Build column matrix for this block
        block_cols = [[] for _ in range(num_cols)]
        for i, name in enumerate(names):
            col_idx = i // b.height
            if col_idx < num_cols:
                block_cols[col_idx].append(short_port_label(b.type, name))

        # Pad columns if needed
        for col in block_cols:
            while len(col) < b.height:
                col.append(" [     ] ")

        # Order top-to-bottom or bottom-to-top (inverse)
        if b.inverse:
            for col in block_cols:
                col.reverse()

        # Add to global grid rows (vertically aligned)
        for r in range(max_height):
            # If block has fewer rows, center or align top
            if r < b.height:
                for c in range(num_cols):
                    grid[r].append(block_cols[c][r])
            else:
                for c in range(num_cols):
                    grid[r].append("        ")
            # Spacer between blocks
            grid[r].append("  ")

    # Render ASCII Box
    lines = []
    width = sum(len(cell) for cell in grid[0]) + 4
    border = "+" + "-" * (width - 2) + "+"

    lines.append(f"=== {title} ===")
    lines.append(border)
    for r in range(max_height):
        row_str = "| " + "".join(grid[r]) + " |"
        lines.append(row_str)
    lines.append(border)
    return "\n".join(lines)


def preview_file(yaml_path: str):
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    model = data.get("model", "Unknown")
    mfr = data.get("manufacturer", "Unknown")
    u_height = data.get("u_height", 1)
    layout_data = data.get("panel-layout")

    if not layout_data:
        print(f"Error: No 'panel-layout' found in {yaml_path}")
        return

    layout = PanelLayout.from_dict(layout_data)
    print(f"\nModel: {mfr} {model} ({u_height}U Chassis)")
    print(render_panel_ascii(layout.front, "Front Panel"))
    if layout.rear:
        print(render_panel_ascii(layout.rear, "Rear Panel"))


def main():
    parser = argparse.ArgumentParser(description="Preview NetBox switch panel layouts in terminal ASCII.")
    parser.add_argument("file", help="Path to device-type YAML file")
    args = parser.parse_args()

    preview_file(args.file)


if __name__ == "__main__":
    main()
