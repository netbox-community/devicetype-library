# Port-UI Layout Enrichment Commands

Quick reference for running the decoupled enrichment pipeline in `scripts/portui/`. Run all commands from the repository root (`/home/seth/src/devicetype-library`).

## 1. Scan & Group Target Switch Models (`scan_models.py`)

Finds rack-mount switch definitions (`u_height >= 1`, `>= 2` interfaces) without `panel-layout` and clusters them by series.

```bash
# Scan a specific vendor and series
python3 scripts/portui/scan_models.py --vendor "Cisco" --series "2960"

# Scan all vendors/series missing layouts (writes to data/inventory/target_series.json)
python3 scripts/portui/scan_models.py

# Include models that already have panel-layout, with custom output path
python3 scripts/portui/scan_models.py --vendor "HPE" --all --output data/inventory/hpe_all.json
```

**Arguments:**

- `--vendor`: Case-insensitive substring filter on `manufacturer`
- `--series`: Case-insensitive substring filter on derived series key
- `--all`: Include devices that already define `panel-layout`
- `--output`: Output JSON path (default: `data/inventory/target_series.json`)

## 2. Fetch & Cache Series Datasheet PDF (`fetch_datasheets.py`)

Resolves and caches a series datasheet PDF under `data/datasheets/<vendor>/<series>.pdf` using a multi-stage fallback chain:

1. Direct URL (`--url`)
2. Configured search APIs (`SEARXNG_URL`, `GOOGLE_API_KEY` + `GOOGLE_CSE_ID`)
3. Vendor-direct collateral resolvers (e.g. Cisco product/datasheet pages)
4. DuckDuckGo HTML search (with explicit HTTP 202 CAPTCHA detection)
5. Bing RSS + HTML search fallback (with `/ck/a` redirect decoding)
6. Internet Archive (`archive.org`) PDF search fallback

```bash
# Auto-discover and cache a series datasheet
python3 scripts/portui/fetch_datasheets.py --vendor "Cisco" --series "Catalyst-2960"

# Force re-download with a custom query or interactive URL prompt fallback
python3 scripts/portui/fetch_datasheets.py --vendor "Cisco" --series "Catalyst-2960" --force --interactive

# Download directly from a known PDF or HTML datasheet URL
python3 scripts/portui/fetch_datasheets.py --vendor "Cisco" --series "Catalyst-2960" --url "https://example.com/datasheet.pdf"
```

**Arguments:**

- `--vendor` *(required)*: Vendor name (e.g. `HPE`, `Cisco`)
- `--series` *(required)*: Series name (e.g. `Aruba-6100`, `Catalyst-2960`)
- `--url`: Direct PDF or HTML datasheet URL to download instead of searching
- `--query`: Override the default search query
- `--force`: Re-download even if already cached
- `--interactive`: Prompt for a URL on stdin if all automated fallbacks fail

## 3. Preprocess PDF (`process_pdf.py`)

Extracts per-page text with `pdftotext`, scores pages for layout/callout/spec keywords, and renders the top 5 candidate pages to 150 DPI PNGs with `pdftoppm`.

```bash
# Process a cached PDF (outputs to data/extracted/<pdf_name>/)
python3 scripts/portui/process_pdf.py data/datasheets/Cisco/catalyst-2960.pdf

# Specify a custom output base directory
python3 scripts/portui/process_pdf.py data/datasheets/Cisco/catalyst-2960.pdf --output data/extracted
```

**Arguments:**

- `pdf` *(positional, required)*: Path to the datasheet PDF
- `--output`: Base output directory (default: `data/extracted`)

## 4. Parse & Author `panel-layout` (Antigravity Session)

Inspect the rendered candidate PNGs and extracted text in `data/extracted/<pdf_name>/` (or `elevation-images/`), then add the `panel-layout` block to each matching `device-types/<Vendor>/<Model>.yaml` file using full NetBox interface names for `start`.

## 5. Validate Layout Against NetBox Components (`validate_layout.py`)

Verifies that generated interface names and port counts match `interfaces:`, and checks `power-ports:` / `console-ports:` references.

```bash
# Validate a single device YAML
python3 scripts/portui/validate_layout.py device-types/HPE/Aruba-6100-48G-4SFPP.yaml -v

# Validate a batch of models
for f in device-types/HPE/Aruba-6100*.yaml; do
    python3 scripts/portui/validate_layout.py "$f" -v
done
```

**Arguments:**

- `file` *(positional, required)*: Path to the device-type YAML file
- `-v`, `--verbose`: Print summary count on success

## 6. Preview ASCII Faceplate (`preview_layout.py`)

Renders a terminal ASCII representation of front and rear panel blocks for quick visual QA.

```bash
python3 scripts/portui/preview_layout.py device-types/HPE/Aruba-6100-48G-4SFPP.yaml
```

**Arguments:**

- `file` *(positional, required)*: Path to the device-type YAML file

### 6b. Standalone Local Web Viewer (`web_viewer.py`)

Browse `device-types/` directories in a browser and inspect graphical Front/Rear Port-UI layouts, reference elevation images, NetBox YAML, and LibreNMS JSON side by side.

```bash
python3 scripts/portui/web_viewer.py --port 8080
```

**Arguments:**

- `--port`: Port to listen on (default: `8080`)
- `--host`: Host IP, `0.0.0.0`, hostname, or network interface name such as `ens18` (default: `127.0.0.1`)
- `--root`: Root directory to browse (default: `device-types`)

## 7. Validate Schema & Export to LibreNMS (`export_portui.py`)

Validate modified YAML files against the updated Draft 2020-12 NetBox schema, then export LibreNMS Port-UI JSON files (`<brand>/<model>.json`).

```bash
# Validate modified YAML(s) against schema/devicetype.json
python3 -c "
import glob, json, decimal, os, yaml
from referencing import Registry, Resource
from jsonschema import Draft202012Validator

registry = Registry()
for schema_f in os.listdir('schema'):
    with open(f'schema/{schema_f}') as f:
        registry = Resource.from_contents(json.loads(f.read(), parse_float=decimal.Decimal)) @ registry

with open('schema/devicetype.json') as f:
    validator = Draft202012Validator(json.loads(f.read(), parse_float=decimal.Decimal), registry=registry)

for fpath in glob.glob('device-types/HPE/Aruba-6100*.yaml'):
    with open(fpath) as f:
        validator.validate(yaml.safe_load(f))
    print(f'PASS: {fpath}')
"

# Export a single device to LibreNMS JSON (default output: data/librenms_portui)
python3 scripts/portui/export_portui.py device-types/HPE/Aruba-6100-48G-4SFPP.yaml

# Export to a LibreNMS checkout directly
python3 scripts/portui/export_portui.py device-types/HPE/Aruba-6100-48G-4SFPP.yaml --output-dir /path/to/librenms/resources/views/device/portui
```

**Arguments (`export_portui.py`):**

- `file` *(positional, required)*: Path to the NetBox device-type YAML file
- `--output-dir`: Output base directory for `<brand>/<model>.json` (default: `data/librenms_portui`)
