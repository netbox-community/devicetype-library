"""
Data models and utilities for physical port UI panel layouts.
Compatible with NetBox device-type-library and LibreNMS Port-UI templates.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Union, Dict, Any


@dataclass
class LayoutBlock:
    block: Union[int, str]
    height: int
    count: int
    type: str
    start: str
    inverse: bool = False
    numbering_pattern: str = "column_alternating"
    module_bay: Optional[str] = None
    label: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to NetBox YAML panel-layout block."""
        data: Dict[str, Any] = {
            "block": self.block,
            "height": self.height,
            "inverse": self.inverse,
            "count": self.count,
            "type": self.type,
            "start": self.start,
        }
        if self.numbering_pattern != "column_alternating":
            data["numbering_pattern"] = self.numbering_pattern
        if self.module_bay:
            data["module_bay"] = self.module_bay
        if self.label:
            data["label"] = self.label
        return data

    def to_librenms_dict(self) -> Dict[str, str]:
        """Convert to LibreNMS Port-UI JSON format."""
        return {
            "height": str(self.height),
            "inverse": "1" if self.inverse else "0",
            "block": str(self.block),
            "count": str(self.count),
            "type": self.type,
            "start": self.start,
        }

    def generate_interface_names(self) -> List[str]:
        """
        Generate the sequence of interface names starting from `self.start`
        up to `self.count` interfaces.
        Supports standard patterns like:
          - '1/1/1' -> '1/1/2', '1/1/3', ...
          - 'GigabitEthernet1/0/1' -> 'GigabitEthernet1/0/2', ...
          - 'FastEthernet0/1' -> 'FastEthernet0/2', ...
          - 'ge-0/0/0' -> 'ge-0/0/1', ...
        """
        match = re.search(r"^(.*?)(\d+)$", self.start)
        if not match:
            if self.count == 1:
                return [self.start]
            return [f"{self.start}_{i}" for i in range(self.count)]

        prefix, start_num_str = match.groups()
        start_num = int(start_num_str)
        width = len(start_num_str) if start_num_str.startswith("0") and len(start_num_str) > 1 else 0

        names = []
        for i in range(self.count):
            num = start_num + i
            num_str = f"{num:0{width}d}" if width > 0 else str(num)
            names.append(f"{prefix}{num_str}")
        return names


@dataclass
class PanelLayout:
    front: List[LayoutBlock] = field(default_factory=list)
    rear: List[LayoutBlock] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to NetBox YAML panel-layout."""
        data: Dict[str, Any] = {}
        if self.front:
            data["front"] = [b.to_dict() for b in self.front]
        if self.rear:
            data["rear"] = [b.to_dict() for b in self.rear]
        return data

    def to_librenms_dict(self) -> Dict[str, Any]:
        """Convert to LibreNMS Port-UI JSON format."""
        data: Dict[str, Any] = {
            "front": [b.to_librenms_dict() for b in self.front]
        }
        if self.rear:
            data["rear"] = [b.to_librenms_dict() for b in self.rear]
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PanelLayout:
        """Parse from dictionary (NetBox YAML or LibreNMS JSON)."""
        front_blocks = []
        for b in data.get("front", []):
            inv = b.get("inverse", False)
            if isinstance(inv, str):
                inv = inv in ("1", "true", "True")
            elif isinstance(inv, int):
                inv = (inv == 1)
            front_blocks.append(
                LayoutBlock(
                    block=b.get("block", 0),
                    height=int(b.get("height", 1)),
                    count=int(b.get("count", 1)),
                    type=str(b.get("type", "cu")),
                    start=str(b.get("start", "")),
                    inverse=bool(inv),
                    numbering_pattern=b.get("numbering_pattern", "column_alternating"),
                    module_bay=b.get("module_bay"),
                    label=b.get("label"),
                )
            )

        rear_blocks = []
        for b in data.get("rear", []):
            if isinstance(b, list) and not b:
                continue
            inv = b.get("inverse", False)
            if isinstance(inv, str):
                inv = inv in ("1", "true", "True")
            elif isinstance(inv, int):
                inv = (inv == 1)
            rear_blocks.append(
                LayoutBlock(
                    block=b.get("block", 0),
                    height=int(b.get("height", 1)),
                    count=int(b.get("count", 1)),
                    type=str(b.get("type", "ac")),
                    start=str(b.get("start", "")),
                    inverse=bool(inv),
                    numbering_pattern=b.get("numbering_pattern", "column_alternating"),
                    module_bay=b.get("module_bay"),
                    label=b.get("label"),
                )
            )

        return cls(front=front_blocks, rear=rear_blocks)
