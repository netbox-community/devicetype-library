# Quick Command Reference for PortUI Enrichment Scripts

These commands are intended to be run from the repository root (`/home/seth/src/devicetype-library`).

---

## 1. Fetch datasheets
```bash
python3 scripts/portui/fetch_datasheets.py \
    --vendor "<vendor>" \
    --series "<series>" \
    [--url "<direct-url>"]
```
- `--vendor` – e.g., `Cisco`, `Aruba`
- `--series` – product series name, e.g., `Catalyst-2960`, `ASR-1000`
- Optional `--url` to bypass search and download a known PDF directly.

The script will:
1. Try direct URL if provided.
2. Use configured search back‑ends (SEARXNG, Google API).
3. Fall back to vendor‑specific pages.
4. Then DuckDuckGo HTML search, Bing RSS/HTML, and finally Internet Archive.

## 2. Export PortUI data to NetBox format
```bash
python3 scripts/portui/export_portui.py \
    --input-dir "data/datasheets" \
    --output-dir "data/portui"
```
- `--input-dir` – folder where fetched PDFs are stored.
- `--output-dir` – destination for generated YAML fragments.

## 3. Preview generated layout
```bash
python3 scripts/portui/preview_layout.py \
    --yaml "device-types/<vendor>/<model>.yaml"
```
- Renders the `panel-layout` section in a temporary HTML page for visual inspection.

## 4. Validate layout definitions
```bash
python3 scripts/portui/validate_layout.py \
    --yaml "device-types/<vendor>/<model>.yaml"
```
- Checks schema compliance and warns about missing fields.

## 5. Scan models for missing layouts
```bash
python3 scripts/portui/scan_models.py \
    --root "device-types"
```
- Reports any device‑type files lacking a `panel‑layout` entry.

## 6. Process PDF (internal helper)
```bash
python3 scripts/portui/process_pdf.py \
    --pdf "path/to/datasheet.pdf" \
    --output "data/portui/<model>.yaml"
```
- Extracts tables/figures and writes a minimal layout snippet.

## 7. Run the local web viewer (UI explorer)
```bash
python3 scripts/portui/web_viewer.py \
    --port 8080 \
    --host 0.0.0.0
```
- Serves a simple web UI at `http://<host>:<port>` to browse the generated YAML layouts.

---

**Tip:** Combine steps 1‑4 in a single pipeline for a given model:
```bash
python3 scripts/portui/fetch_datasheets.py --vendor Cisco --series "Catalyst-2960"
python3 scripts/portui/export_portui.py --input-dir data/datasheets --output-dir data/portui
python3 scripts/portui/validate_layout.py --yaml device-types/cisco/catalyst-2960.yaml
```

Feel free to adjust paths as needed for your environment.
