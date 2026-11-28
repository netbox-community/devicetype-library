#!/usr/bin/env python3
"""
Standalone local web viewer for browsing NetBox device-type directories
and inspecting graphical Port-UI front/rear panel layouts.
Uses only Python stdlib + PyYAML + scripts/portui/models.py.
"""
import argparse
import fcntl
import html
import json
import math
import mimetypes
import os
import re
import socket
import struct
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from scripts.portui.models import PanelLayout


REPO_ROOT = Path(__file__).parent.parent.parent.resolve()


def _has_panel_layout_fast(filepath: Path) -> bool:
    """Fast line scan to check if a YAML file defines panel-layout without full YAML parse."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("panel-layout:"):
                    return True
    except OSError:
        pass
    return False


def _short_port_num(name: str) -> str:
    match = re.search(r"(\d+)$", name)
    return match.group(1) if match else name[-4:]


def _port_css_class(port_type: str) -> str:
    t = port_type.lower()
    if t in ("cu", "copper", "1000base-t", "100base-tx", "10gbase-t", "mgmt-cu"):
        return "port-cu"
    if t in ("sfp", "sfpp", "sfp28", "1000base-x-sfp", "10gbase-x-sfpp", "25gbase-x-sfp28", "mmsr"):
        return "port-sfp"
    if t in ("qsfp", "qsfp28", "qsfp-dd", "40gbase-x-qsfpp", "100gbase-x-qsfp28", "400gbase-x-qsfpdd"):
        return "port-qsfp"
    if t in ("ac", "dc", "psu-bay"):
        return "port-psu"
    if t in ("console",):
        return "port-console"
    return "port-other"


def _find_elevation_images(device_data: Dict[str, Any]) -> Dict[str, str]:
    """Find front/rear elevation images in elevation-images/<Vendor>/<slug>.(front|rear).*"""
    found: Dict[str, str] = {}
    mfr = device_data.get("manufacturer", "")
    slug = device_data.get("slug", "")
    if not mfr or not slug:
        return found
    vendor_dir = REPO_ROOT / "elevation-images" / mfr
    if not vendor_dir.is_dir():
        return found
    for side in ("front", "rear"):
        for ext in ("png", "jpg", "jpeg", "svg", "webp"):
            candidate = vendor_dir / f"{slug}.{side}.{ext}"
            if candidate.is_file():
                found[side] = f"/elevation/{urllib.parse.quote(mfr)}/{urllib.parse.quote(candidate.name)}"
                break
    return found


def render_panel_html(blocks: list, title: str, nb_interfaces: Dict[str, dict]) -> str:
    if not blocks:
        return f'<div class="panel-box empty"><h3>{html.escape(title)}</h3><p class="muted">Not defined</p></div>'

    # Group consecutive or matching block IDs; track combo block IDs (same block ID appearing > 1)
    block_counts: Dict[str, int] = {}
    for b in blocks:
        key = str(b.block)
        block_counts[key] = block_counts.get(key, 0) + 1

    blocks_html: List[str] = []
    for b in blocks:
        names = b.generate_interface_names()
        num_cols = math.ceil(b.count / b.height)
        cols: List[List[Tuple[str, str]]] = [[] for _ in range(num_cols)]
        for idx, name in enumerate(names):
            col_idx = idx // b.height
            if col_idx < num_cols:
                cols[col_idx].append((name, _short_port_num(name)))

        if b.inverse:
            for col in cols:
                col.reverse()

        is_combo = block_counts.get(str(b.block), 0) > 1
        combo_cls = " combo-block" if is_combo else ""
        combo_badge = f'<span class="combo-tag">COMBO b{html.escape(str(b.block))}</span>' if is_combo else ""
        css_cls = _port_css_class(b.type)

        cols_html = []
        for col in cols:
            cells = []
            for full_name, short_num in col:
                nb_info = nb_interfaces.get(full_name, {})
                nb_type = nb_info.get("type", b.type)
                tooltip = f"{full_name} ({nb_type})"
                cells.append(
                    f'<div class="port {css_cls}" title="{html.escape(tooltip)}">'
                    f'<span class="port-num">{html.escape(short_num)}</span>'
                    f'<span class="port-type">{html.escape(b.type)}</span>'
                    f"</div>"
                )
            cols_html.append(f'<div class="port-col">{"".join(cells)}</div>')

        blocks_html.append(
            f'<div class="port-block{combo_cls}">'
            f'<div class="block-meta">{combo_badge}</div>'
            f'<div class="block-cols">{"".join(cols_html)}</div>'
            f"</div>"
        )

    return (
        f'<div class="panel-box">'
        f'<h3>{html.escape(title)}</h3>'
        f'<div class="chassis">{"".join(blocks_html)}</div>'
        f"</div>"
    )


CSS_STYLES = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #0f172a; color: #e2e8f0; display: flex; height: 100vh; }
a { color: #38bdf8; text-decoration: none; }
a:hover { text-decoration: underline; }
.sidebar { width: 320px; min-width: 260px; background: #1e293b; border-right: 1px solid #334155; display: flex; flex-direction: column; overflow: hidden; }
.sidebar-header { padding: 14px 16px; border-bottom: 1px solid #334155; }
.sidebar-header h1 { font-size: 16px; margin: 0 0 8px 0; color: #f8fafc; }
.filter-box { width: 100%; box-sizing: border-box; padding: 6px 10px; border-radius: 6px; border: 1px solid #475569; background: #0f172a; color: #e2e8f0; font-size: 13px; }
.toggle-row { margin-top: 8px; font-size: 12px; color: #94a3b8; display: flex; align-items: center; gap: 6px; }
.file-list { overflow-y: auto; flex: 1; padding: 8px; }
.nav-item { display: flex; justify-content: space-between; align-items: center; padding: 6px 10px; border-radius: 6px; font-size: 13px; color: #cbd5e1; margin-bottom: 2px; }
.nav-item:hover { background: #334155; text-decoration: none; }
.nav-item.active { background: #0284c7; color: #fff; }
.badge { font-size: 11px; padding: 1px 6px; border-radius: 999px; background: #334155; color: #94a3b8; }
.badge-ok { background: #166534; color: #bbf7d0; }
.main { flex: 1; overflow-y: auto; padding: 24px 32px; }
.breadcrumb { font-size: 13px; color: #94a3b8; margin-bottom: 16px; }
.card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 18px 22px; margin-bottom: 20px; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; font-size: 13px; }
.meta-label { color: #94a3b8; font-size: 11px; text-transform: uppercase; }
.panel-box { margin-bottom: 18px; }
.panel-box h3 { font-size: 14px; margin: 0 0 8px 0; color: #cbd5e1; }
.chassis { background: linear-gradient(180deg, #334155 0%, #1e293b 100%); border: 3px solid #64748b; border-radius: 8px; padding: 14px 16px; display: flex; flex-wrap: nowrap; gap: 14px; overflow-x: auto; align-items: flex-end; box-shadow: inset 0 2px 8px rgba(0,0,0,0.6); }
.port-block { display: flex; flex-direction: column; gap: 4px; }
.combo-block { border: 1px dashed #f59e0b; border-radius: 6px; padding: 4px; background: rgba(245, 158, 11, 0.07); }
.combo-tag { font-size: 10px; color: #fbbf24; font-weight: 600; }
.block-cols { display: flex; gap: 4px; }
.port-col { display: flex; flex-direction: column; gap: 4px; }
.port { width: 38px; height: 34px; border-radius: 4px; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 10px; border: 1px solid #0f172a; cursor: help; user-select: none; box-shadow: inset 0 1px 2px rgba(0,0,0,0.5); }
.port-num { font-weight: 700; font-size: 11px; line-height: 1.1; }
.port-type { font-size: 9px; opacity: 0.85; }
.port-cu { background: #1d4ed8; color: #eff6ff; border-color: #60a5fa; }
.port-sfp { background: #0f766e; color: #f0fdfa; border-color: #2dd4bf; }
.port-qsfp { width: 52px; background: #6d28d9; color: #f5f3ff; border-color: #a78bfa; }
.port-psu { width: 46px; background: #991b1b; color: #fef2f2; border-color: #f87171; }
.port-console { background: #0369a1; color: #e0f2fe; border-color: #38bdf8; }
.port-other { background: #475569; color: #f1f5f9; border-color: #94a3b8; }
.elev-img { max-width: 100%; height: auto; border-radius: 6px; border: 1px solid #334155; margin-top: 8px; background: #fff; }
pre { background: #0f172a; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 12px; border: 1px solid #334155; }
.muted { color: #94a3b8; }
.two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 900px) { .two-col { grid-template-columns: 1fr; } }
"""


class PortUIHandler(BaseHTTPRequestHandler):
    root_dir: Path = REPO_ROOT / "device-types"

    def log_message(self, format: str, *args: Any) -> None:
        pass  # Keep console clean unless errors occur

    def _send_html(self, body: str, status: int = 200) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _serve_elevation(self, rel_path: str) -> None:
        target = (REPO_ROOT / "elevation-images" / urllib.parse.unquote(rel_path)).resolve()
        elev_root = (REPO_ROOT / "elevation-images").resolve()
        if not str(target).startswith(str(elev_root)) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/elevation/"):
            self._serve_elevation(parsed.path[len("/elevation/"):])
            return

        qs = urllib.parse.parse_qs(parsed.query)
        rel_path = qs.get("path", [""])[0].strip("/")
        only_layouts = qs.get("layouts_only", ["0"])[0] == "1"

        target = (self.root_dir / rel_path).resolve()
        if not str(target).startswith(str(self.root_dir.resolve())):
            self._send_html("<h1>403 Forbidden</h1>", status=403)
            return

        if target.is_file():
            sidebar_dir = target.parent
            selected_file = target
        elif target.is_dir():
            sidebar_dir = target
            selected_file = None
        else:
            self._send_html("<h1>404 Not Found</h1>", status=404)
            return

        sidebar_html = self._build_sidebar(sidebar_dir, selected_file, only_layouts)
        main_html = self._build_main(sidebar_dir, selected_file, only_layouts)
        page = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<title>NetBox Port-UI Layout Viewer</title>"
            f"<style>{CSS_STYLES}</style></head><body>"
            f"{sidebar_html}<div class='main'>{main_html}</div>"
            "<script>"
            "const f=document.getElementById('filterInput');"
            "if(f){f.addEventListener('input',()=>{"
            "const q=f.value.toLowerCase();"
            "document.querySelectorAll('.file-list .nav-item').forEach(el=>{"
            "el.style.display=el.textContent.toLowerCase().includes(q)?'flex':'none';});});}"
            "</script></body></html>"
        )
        self._send_html(page)

    def _build_sidebar(self, current_dir: Path, selected_file: Optional[Path], only_layouts: bool) -> str:
        rel_dir = current_dir.relative_to(self.root_dir)
        rel_dir_str = "" if str(rel_dir) == "." else str(rel_dir)
        items: List[str] = []

        if current_dir != self.root_dir:
            parent_rel = current_dir.parent.relative_to(self.root_dir)
            parent_q = "" if str(parent_rel) == "." else urllib.parse.quote(str(parent_rel))
            lo_q = "&layouts_only=1" if only_layouts else ""
            items.append(f'<a class="nav-item" href="/?path={parent_q}{lo_q}">⬅ .. (Parent)</a>')

        entries = sorted(current_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        lo_param = "&layouts_only=1" if only_layouts else ""
        for entry in entries:
            if entry.name.startswith("."):
                continue
            rel = str(entry.relative_to(self.root_dir))
            q_rel = urllib.parse.quote(rel)
            if entry.is_dir():
                yaml_files = list(entry.glob("*.y*ml"))
                layout_cnt = sum(1 for yf in yaml_files if _has_panel_layout_fast(yf))
                if only_layouts and layout_cnt == 0:
                    continue
                badge_cls = "badge badge-ok" if layout_cnt > 0 else "badge"
                badge_txt = f"{layout_cnt}/{len(yaml_files)}" if yaml_files else "dir"
                items.append(
                    f'<a class="nav-item" href="/?path={q_rel}{lo_param}">'
                    f'<span>📁 {html.escape(entry.name)}</span>'
                    f'<span class="{badge_cls}">{badge_txt}</span></a>'
                )
            elif entry.suffix.lower() in (".yaml", ".yml"):
                has_layout = _has_panel_layout_fast(entry)
                if only_layouts and not has_layout:
                    continue
                active_cls = " active" if selected_file and entry == selected_file else ""
                badge = '<span class="badge badge-ok">layout</span>' if has_layout else '<span class="badge">—</span>'
                items.append(
                    f'<a class="nav-item{active_cls}" href="/?path={q_rel}{lo_param}">'
                    f'<span>📄 {html.escape(entry.name)}</span>{badge}</a>'
                )

        checked = "checked" if only_layouts else ""
        toggle_target_lo = "0" if only_layouts else "1"
        toggle_url = f"/?path={urllib.parse.quote(rel_dir_str)}&layouts_only={toggle_target_lo}"
        return (
            '<div class="sidebar">'
            '<div class="sidebar-header">'
            '<h1>NetBox Port-UI Viewer</h1>'
            '<input id="filterInput" class="filter-box" type="text" placeholder="Filter models or vendors...">'
            f'<label class="toggle-row"><input type="checkbox" {checked} onchange="window.location=\'{toggle_url}\'"> Only show models with panel-layout</label>'
            '</div>'
            f'<div class="file-list">{"".join(items)}</div>'
            '</div>'
        )

    def _build_main(self, current_dir: Path, selected_file: Optional[Path], only_layouts: bool) -> str:
        rel_target = (selected_file or current_dir).relative_to(self.root_dir)
        parts = [] if str(rel_target) == "." else list(rel_target.parts)
        lo_param = "&layouts_only=1" if only_layouts else ""
        crumbs = [f'<a href="/?{lo_param.lstrip("&")}">{html.escape(self.root_dir.name)}</a>']
        acc = []
        for p in parts:
            acc.append(p)
            crumbs.append(f'<a href="/?path={urllib.parse.quote("/".join(acc))}{lo_param}">{html.escape(p)}</a>')
        breadcrumb_html = f'<div class="breadcrumb">{" / ".join(crumbs)}</div>'

        if not selected_file:
            yaml_files = sorted(current_dir.glob("*.y*ml"))
            with_layout = [f for f in yaml_files if _has_panel_layout_fast(f)]
            return (
                f"{breadcrumb_html}"
                '<div class="card">'
                f'<h2>{html.escape(current_dir.name)}</h2>'
                f'<p class="muted">Select a YAML file from the left sidebar to inspect its port layout. '
                f'({len(with_layout)} of {len(yaml_files)} files in this directory currently define <code>panel-layout</code>.)</p>'
                '</div>'
            )

        with open(selected_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        nb_interfaces = {i["name"]: i for i in (data.get("interfaces") or []) if isinstance(i, dict) and "name" in i}
        meta_html = (
            '<div class="card">'
            f'<h2>{html.escape(str(data.get("manufacturer", "")))} {html.escape(str(data.get("model", selected_file.stem)))}</h2>'
            '<div class="meta-grid">'
            f'<div><div class="meta-label">Part Number</div>{html.escape(str(data.get("part_number", "—")))}</div>'
            f'<div><div class="meta-label">Slug</div>{html.escape(str(data.get("slug", "—")))}</div>'
            f'<div><div class="meta-label">Height</div>{html.escape(str(data.get("u_height", "—")))}U</div>'
            f'<div><div class="meta-label">Interfaces</div>{len(nb_interfaces)}</div>'
            f'<div><div class="meta-label">Airflow</div>{html.escape(str(data.get("airflow", "—")))}</div>'
            '</div></div>'
        )

        layout_data = data.get("panel-layout")
        if layout_data:
            layout = PanelLayout.from_dict(layout_data)
            panels_html = (
                '<div class="card">'
                + render_panel_html(layout.front, "Front Panel Layout", nb_interfaces)
                + render_panel_html(layout.rear, "Rear Panel Layout", nb_interfaces)
                + "</div>"
            )
            yaml_str = yaml.dump({"panel-layout": layout_data}, sort_keys=False, default_flow_style=False, indent=2)
            json_str = json.dumps(layout.to_librenms_dict(), indent=2)
            raw_html = (
                '<div class="two-col">'
                f'<div class="card"><h3>NetBox YAML (<code>panel-layout</code>)</h3><pre>{html.escape(yaml_str)}</pre></div>'
                f'<div class="card"><h3>LibreNMS Port-UI JSON</h3><pre>{html.escape(json_str)}</pre></div>'
                '</div>'
            )
        else:
            panels_html = (
                '<div class="card"><p class="muted">No <code>panel-layout</code> defined in this YAML file yet.</p></div>'
            )
            raw_html = ""

        elev_imgs = _find_elevation_images(data)
        elev_html = ""
        if elev_imgs:
            imgs = "".join(
                f'<div><div class="meta-label">{side} elevation image</div>'
                f'<img class="elev-img" src="{src}" alt="{side}"></div>'
                for side, src in elev_imgs.items()
            )
            elev_html = f'<div class="card"><h3>Reference Elevation Images</h3>{imgs}</div>'

        return f"{breadcrumb_html}{meta_html}{panels_html}{elev_html}{raw_html}"


def _resolve_bind_host(host: str) -> str:
    """Resolve a Linux interface name (e.g. 'ens18') to its IPv4 address if needed."""
    try:
        socket.inet_aton(host)
        return host
    except OSError:
        pass

    # Try resolving as a Linux network interface name via SIOCGIFADDR
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            packed = struct.pack("256s", host[:15].encode("utf-8"))
            ip_bytes = fcntl.ioctl(sock.fileno(), 0x8915, packed)[20:24]
            resolved = socket.inet_ntoa(ip_bytes)
            print(f"Resolved interface '{host}' -> {resolved}")
            return resolved
        finally:
            sock.close()
    except OSError:
        return host


def main():
    parser = argparse.ArgumentParser(description="Start standalone local web viewer for NetBox Port-UI layouts.")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    parser.add_argument("--host", default="127.0.0.1", help="Host IP, hostname, 0.0.0.0, or interface name like ens18 (default: 127.0.0.1)")
    parser.add_argument("--root", default="device-types", help="Root directory to browse (default: device-types)")
    args = parser.parse_args()

    root_path = Path(args.root).resolve()
    if not root_path.is_dir():
        print(f"Error: Root directory does not exist: {root_path}", file=sys.stderr)
        sys.exit(1)

    bind_host = _resolve_bind_host(args.host)
    PortUIHandler.root_dir = root_path
    ThreadingHTTPServer.allow_reuse_address = True
    try:
        server = ThreadingHTTPServer((bind_host, args.port), PortUIHandler)
    except OSError as e:
        print(f"Error binding to {bind_host}:{args.port} — {e}", file=sys.stderr)
        sys.exit(1)

    print(f"NetBox Port-UI Viewer running at http://{bind_host}:{args.port}/ (browsing {root_path})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
