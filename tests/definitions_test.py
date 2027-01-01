from tests.test_configuration import COMPONENT_TYPES, IMAGE_FILETYPES, SCHEMAS, SCHEMAS_BASEPATH, KNOWN_SLUGS, ROOT_DIR, USE_LOCAL_KNOWN_SLUGS, NETBOX_DT_LIBRARY_URL, USE_UPSTREAM_DIFF, PRECOMMIT_ALL_SWITCHES
from tests import cache_operations
from tests.yaml_loader import DecimalSafeLoader
from tests.device_types import DeviceType, ModuleType, RackType, ModuleBayType, slugify, verify_filename, validate_components
import decimal
import glob
import json
import os
import re
import tempfile
import psutil
from urllib.request import urlopen
import pytest
import yaml
from referencing import Registry, Resource
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from git import Git, Repo

def _get_definition_files():
    """
    Return a list of all definition files within the specified path.
    """
    file_list = []

    for path, schema in SCHEMAS:
        # Initialize the schema
        with open(f"schema/{schema}") as schema_file:
            schema = json.loads(schema_file.read(), parse_float=decimal.Decimal)

        # Validate that the schema exists
        assert schema, f"Schema definition for {path} is empty!"

        # Map each definition file to its schema as a tuple (file, schema)
        if path == 'module-bay-types':
            # Discover misplaced files at any depth so validation rejects them.
            files = [f for f in glob.glob(f"{path}/**/*", recursive=True) if os.path.isfile(f)]
        else:
            files = glob.glob(f"{path}/*/*", recursive=True)
        for file in sorted(files):
            file_list.append((file, schema, 'skip'))

    return file_list

def _generate_schema_registry():
    """
    Return a list of all definition files within the specified path.
    """
    registry = Registry()

    for schema_f in os.listdir(SCHEMAS_BASEPATH):
        # Initialize the schema
        with open(f"schema/{schema_f}") as schema_file:
            resource = Resource.from_contents(json.loads(schema_file.read(), parse_float=decimal.Decimal))
            registry = resource @ registry

    return registry

def _get_diff_from_upstream():
    file_list = []

    repo = Repo(f"{os.path.dirname(os.path.abspath(__file__))}/../")
    commits_list = list(repo.iter_commits())

    if "upstream" not in repo.remotes:
        repo.create_remote("upstream", NETBOX_DT_LIBRARY_URL)

    upstream = repo.remotes.upstream
    upstream.fetch()
    # Compare upstream to the index, which holds both committed and staged changes
    changes = upstream.refs.master.commit.diff()

    for path, schema in SCHEMAS:
        # Initialize the schema
        with open(f"schema/{schema}") as schema_file:
            schema = json.loads(schema_file.read(), parse_float=decimal.Decimal)

        # Validate that the schema exists
        assert schema, f"Schema definition for {path} is empty!"

        # Ensure files are either added, renamed, modified or type changed (do not get deleted files)
        CHANGE_TYPE_LIST = ['A', 'R', 'M', 'T']

        # Iterate through changed files
        for file in changes:
            # Ensure the files are modified or added, this will disclude deleted files
            if file.change_type in CHANGE_TYPE_LIST:
                # Rename endpoints flip between commit.diff (new path on b_path) and
                # index.diff (new path on a_path), so pick the side that exists on disk.
                if 'R' in file.change_type:
                    existing = file.b_path if os.path.exists(file.b_path) else file.a_path
                    if path in existing:
                        file_list.append((existing, schema, file.change_type))
                elif path in file.a_path:
                    file_list.append((file.a_path, schema, file.change_type))
                elif path in file.b_path:
                    file_list.append((file.b_path, schema, file.change_type))

    return file_list

def _get_image_files():
    """
    Return a list of all image files within the specified path and manufacturer.
    """
    file_list = []

    # Map each image file to its manufacturer
    for file in sorted(glob.glob(f"elevation-images{os.path.sep}*{os.path.sep}*", recursive=True)):
        # Validate that the file extension is valid
        assert file.split(os.path.sep)[2].split('.')[-1] in IMAGE_FILETYPES, f"Invalid file extension: {file}"

        # Map each image file to its manufacturer as a tuple (manufacturer, file)
        file_list.append((file.split(os.path.sep)[1], file))

    return file_list

def _get_all_module_image_files():
    """
    Return a list of all module-image files in the repository.
    """
    return [f for f in glob.glob('module-images/*/*') if os.path.isfile(f)]

def _get_module_image_files():
    """
    Return a list of added, renamed, or modified module-image files from git diff against upstream.
    """
    file_list = []

    repo = Repo(f"{os.path.dirname(os.path.abspath(__file__))}/../")

    if "upstream" not in repo.remotes:
        repo.create_remote("upstream", NETBOX_DT_LIBRARY_URL)

    upstream = repo.remotes.upstream
    upstream.fetch()

    # Compare upstream to the index, which holds both committed and staged changes
    changes = upstream.refs.master.commit.diff()

    CHANGE_TYPE_LIST = ['A', 'R', 'M', 'T']

    for change in changes:
        if change.change_type in CHANGE_TYPE_LIST:
            # Diff direction varies (committed vs staged), so resolve the
            # current on-disk path by checking all candidates.
            for candidate in (change.rename_from, change.rename_to, change.a_path, change.b_path):
                if candidate and candidate.startswith('module-images/') and os.path.isfile(candidate):
                    if candidate not in file_list:
                        file_list.append(candidate)
                    break

    return file_list

def _decimal_file_handler(uri):
    """
    Handler to work with floating decimals that fail normal validation.
    """
    with urlopen(uri) as url:
        result = json.loads(url.read().decode("utf-8"), parse_float=decimal.Decimal)
    return result

def _load_layout_type_sets():
    """Load canonical NetBox component type enums from generated_schema.json."""
    with open(f"{SCHEMAS_BASEPATH}generated_schema.json") as schema_file:
        defs = json.load(schema_file)["definitions"]
    logical_if_types = {"virtual", "bridge", "lag", "channel"}
    return {
        "logical_interfaces": logical_if_types,
        "interfaces": set(defs["interface"]["properties"]["type"]["enum"]) - logical_if_types,
        "console": set(defs["console-port"]["properties"]["type"]["enum"]),
        "power_ports": set(defs["power-port"]["properties"]["type"]["enum"]),
        "power_outlets": set(defs["power-outlet"]["properties"]["type"]["enum"]),
        "patch_ports": set(defs["front-port"]["properties"]["type"]["enum"]),
    }

LAYOUT_TYPE_SETS = _load_layout_type_sets()

def _expand_layout_block_names(start, count):
    """Expand a panel-layout block's start identifier across `count` sequential ports."""
    match = re.search(r"^(.*?)(\d+)$", start)
    if not match:
        return [start] if count == 1 else [f"{start}_{i}" for i in range(count)]

    prefix, start_num_str = match.groups()
    start_num = int(start_num_str)
    width = len(start_num_str) if start_num_str.startswith("0") and len(start_num_str) > 1 else 0
    return [
        f"{prefix}{start_num + i:0{width}d}" if width > 0 else f"{prefix}{start_num + i}"
        for i in range(count)
    ]

def _record_layout_interface(file_path, side, block_id, block_type, name, seen_interfaces, covered_interfaces):
    """Verify an interface is not duplicated across blocks and record coverage."""
    if name in seen_interfaces:
        entries = seen_interfaces[name]
        # Combo ports share the same (side, block) with distinct media types.
        if any(prev_side != side or prev_block != block_id or prev_type == block_type for prev_side, prev_block, prev_type in entries):
            prev_side, prev_block, prev_type = entries[0]
            pytest.fail(
                f"{file_path}: panel-layout.{side} block '{block_id}' duplicates interface '{name}' "
                f"(already mapped in {prev_side} block '{prev_block}' as '{prev_type}').",
                pytrace=False,
            )
        entries.append((side, block_id, block_type))
    else:
        seen_interfaces[name] = [(side, block_id, block_type)]
    covered_interfaces.add(name)

def _validate_panel_layout(file_path, definition):
    """Cross-validate optional `panel-layout` blocks against defined device/module components."""
    panel_layout = definition.get("panel-layout")
    if not panel_layout:
        return

    def _by_name(key):
        return {
            item["name"]: item for item in (definition.get(key) or [])
            if isinstance(item, dict) and "name" in item
        }

    component_maps = {
        "interfaces": _by_name("interfaces"),
        "console": {**_by_name("console-ports"), **_by_name("console-server-ports")},
        "power_ports": _by_name("power-ports"),
        "power_outlets": _by_name("power-outlets"),
        "patch_ports": {**_by_name("front-ports"), **_by_name("rear-ports")},
        "module_bays": _by_name("module-bays"),
        "device_bays": _by_name("device-bays"),
    }

    seen_interfaces = {}
    covered_interfaces = set()

    for side in ("front", "rear"):
        for block in panel_layout.get(side) or []:
            block_id = block["block"]
            block_type = block["type"]
            module_bay = block.get("module_bay")

            if block_type in LAYOUT_TYPE_SETS["logical_interfaces"]:
                pytest.fail(
                    f"{file_path}: panel-layout.{side} block '{block_id}' cannot use logical interface type '{block_type}'.",
                    pytrace=False,
                )

            if module_bay and module_bay not in component_maps["module_bays"]:
                pytest.fail(
                    f"{file_path}: panel-layout.{side} block '{block_id}' references "
                    f"module_bay '{module_bay}', but no such module-bay exists. "
                    f"Defined module-bays: {sorted(component_maps['module_bays'])}",
                    pytrace=False,
                )

            names = _expand_layout_block_names(block["start"], block["count"])

            if block_type == "module-bay":
                for name in names:
                    if name not in component_maps["module_bays"]:
                        pytest.fail(
                            f"{file_path}: panel-layout.{side} module-bay block '{block_id}' references "
                            f"'{name}', which is not defined in module-bays.",
                            pytrace=False,
                        )
                continue

            if block_type == "device-bay":
                for name in names:
                    if name not in component_maps["device_bays"]:
                        pytest.fail(
                            f"{file_path}: panel-layout.{side} device-bay block '{block_id}' references "
                            f"'{name}', which is not defined in device-bays.",
                            pytrace=False,
                        )
                continue

            if module_bay:
                for name in names:
                    if name in component_maps["interfaces"]:
                        _record_layout_interface(file_path, side, block_id, block_type, name, seen_interfaces, covered_interfaces)
                continue

            candidate_categories = [
                cat for cat in ("interfaces", "console", "power_ports", "power_outlets", "patch_ports")
                if block_type in LAYOUT_TYPE_SETS[cat]
            ]

            for name in names:
                matches = [
                    (cat, component_maps[cat][name])
                    for cat in candidate_categories
                    if name in component_maps[cat]
                ]
                if not matches:
                    pytest.fail(
                        f"{file_path}: panel-layout.{side} block '{block_id}' (type '{block_type}') references "
                        f"'{name}', which is not defined in {candidate_categories}.",
                        pytrace=False,
                    )

                exact_match = any(comp.get("type") == block_type for _, comp in matches)
                matched_iface = any(cat == "interfaces" for cat, _ in matches)
                if matched_iface:
                    _record_layout_interface(file_path, side, block_id, block_type, name, seen_interfaces, covered_interfaces)
                if not exact_match and not matched_iface:
                    actual_types = [comp.get("type") for _, comp in matches]
                    pytest.fail(
                        f"{file_path}: panel-layout.{side} block '{block_id}' has type '{block_type}', "
                        f"but '{name}' is defined as {actual_types}.",
                        pytrace=False,
                    )

    # Verify non-combo interface types match, and combo groups include the NetBox interface type.
    for name, entries in seen_interfaces.items():
        if name not in component_maps["interfaces"]:
            continue
        actual_type = component_maps["interfaces"][name].get("type")
        if actual_type and not any(entry_type == actual_type for _, _, entry_type in entries):
            mapped_types = [entry_type for _, _, entry_type in entries]
            pytest.fail(
                f"{file_path}: panel-layout maps interface '{name}' as {mapped_types}, "
                f"which does not match its defined interface type '{actual_type}'.",
                pytrace=False,
            )

    physical_interfaces = {
        name for name, item in component_maps["interfaces"].items()
        if item.get("type") not in LAYOUT_TYPE_SETS["logical_interfaces"]
    }
    missing_interfaces = sorted(physical_interfaces - covered_interfaces)
    if missing_interfaces:
        pytest.fail(
            f"{file_path}: panel-layout omits physical interface(s): {missing_interfaces}",
            pytrace=False,
        )

def test_environment():
    """
    Run basic sanity checks on the environment to ensure tests are running correctly.
    """
    # Validate that definition files exist
    if definition_files:
        pytest.skip("No changes to definition files found.")

EVALUATE_ALL = False
if any(x in PRECOMMIT_ALL_SWITCHES for x in psutil.Process(os.getppid()).cmdline()):
    EVALUATE_ALL = True

if USE_UPSTREAM_DIFF and not EVALUATE_ALL:
    definition_files = _get_diff_from_upstream()
else:
    definition_files = _get_definition_files()
image_files = _get_image_files()

if USE_UPSTREAM_DIFF and not EVALUATE_ALL:
    module_image_files = _get_module_image_files()
else:
    module_image_files = _get_all_module_image_files()

if USE_LOCAL_KNOWN_SLUGS:
    KNOWN_SLUGS = cache_operations.read_known_data(f'{ROOT_DIR}/tests/known-slugs.json')
    KNOWN_RACKS = cache_operations.read_known_data(f'{ROOT_DIR}/tests/known-racks.json')
else:
    clone_kwargs = {
        'depth': 1,
        'no-checkout': True,
    }
    if Git().version_info >= (2, 18):
        # partial clone
        clone_kwargs['filter'] = 'blob:none'
    with tempfile.TemporaryDirectory() as temp_dir, \
         Repo.clone_from(url=NETBOX_DT_LIBRARY_URL, to_path=temp_dir, **clone_kwargs) as repo \
    :
        repo.git.checkout('HEAD', 'tests/*.json')
        KNOWN_SLUGS = cache_operations.read_known_data(f'{repo.working_dir}/tests/known-slugs.json')
        KNOWN_RACKS = cache_operations.read_known_data(f'{repo.working_dir}/tests/known-racks.json')

SCHEMA_REGISTRY = _generate_schema_registry()

KNOWN_MODULE_BAY_TYPES = set()
MODULE_BAY_TYPE_SLUGS = {}
# Generic bay types have no manufacturer: industry-standard slots such as
# SFP+ or DDR5 RDIMM that any manufacturer's devices can use.
for bay_type_file in glob.glob('module-bay-types/**/*.y*ml', recursive=True):
    with open(bay_type_file) as f:
        bay_type = yaml.safe_load(f)
    KNOWN_MODULE_BAY_TYPES.add((bay_type.get('manufacturer'), bay_type['name']))
    # NetBox scopes slugs per manufacturer; no manufacturer is its own scope
    MODULE_BAY_TYPE_SLUGS.setdefault((bay_type.get('manufacturer'), bay_type['slug']), []).append(bay_type_file)

# NetBox requires a module type's model to be unique per manufacturer. A file can be named for either
# its model or its part number, so the same module could be added twice under different file names.
# Built from every file in the tree, so a PR that adds a duplicate fails, not only later edits.
MODULE_TYPE_MODELS = {}
for module_file in glob.glob('module-types/**/*.y*ml', recursive=True):
    with open(module_file) as f:
        try:
            module = yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))
        except yaml.YAMLError:
            continue  # reported by test_definitions
    if isinstance(module, dict) and isinstance(module.get('model'), str):
        MODULE_TYPE_MODELS.setdefault((module.get('manufacturer'), module['model'].casefold()), []).append(module_file)

@pytest.mark.parametrize(('text', 'expected'), [
    ('MX304-PSU', 'mx304-psu'),
    ('R760 Riser 1', 'r760-riser-1'),
    ('BigTwin M.2 carrier', 'bigtwin-m-2-carrier'),
    ('M.2 2280 M-key', 'm-2-2280-m-key'),
    ('SFP+', 'sfp-plus'),
    # MikroTik model names
    ('CCR1009-7G-1C-1S+', 'ccr1009-7g-1c-1s-plus'),
    ('CCR1016-12S-1S+-r2', 'ccr1016-12s-1s-plus-r2'),
    ('CRS326-4C+20G+2Q+RM', 'crs326-4c-plus-20g-plus-2q-plus-rm'),
    ('RBLHGR&R11e-LTE6', 'rblhgr-and-r11e-lte6'),
    ('RB5009/L009 rackmount kit K-79', 'rb5009-l009-rackmount-kit-k-79'),
    ('Card (rev 2)', 'card-rev-2'),
    ('-Model--', 'model'),
])
def test_slugify(text, expected):
    assert slugify(text) == expected

SFP_PLUS = {'name': 'SFP+', 'slug': 'sfp-plus'}
M2_2280_M = {'name': 'M.2 2280 M-key', 'slug': 'm-2-2280-m-key'}
MX304_PSU = {'name': 'MX304-PSU', 'slug': 'juniper-mx304-psu', 'manufacturer': 'Juniper'}
R760_RISER_1 = {'name': 'R760 Riser 1', 'slug': 'dell-r760-riser-1', 'manufacturer': 'Dell'}
BIGTWIN_M2 = {'name': 'BigTwin M.2 carrier', 'slug': 'supermicro-bigtwin-m-2-carrier', 'manufacturer': 'Supermicro'}

@pytest.mark.parametrize(('file_path', 'definition', 'expected'), [
    # Generic bay types: no manufacturer, in the Generic folder, file named for the slugified name
    ('module-bay-types/Generic/sfp-plus.yaml', SFP_PLUS, True),
    ('module-bay-types/Generic/SFP-PLUS.yaml', SFP_PLUS, True),
    ('module-bay-types/Generic/SFP+.yaml', SFP_PLUS, False),
    ('module-bay-types/sfp-plus.yaml', SFP_PLUS, False),
    ('module-bay-types/Generic/sfp-plus.yaml', {**SFP_PLUS, 'manufacturer': 'Generic'}, False),
    ('module-bay-types/Generic/mx304-psu.yaml', MX304_PSU, False),
    ('module-bay-types/Generic/m-2-2280-m-key.yaml', M2_2280_M, True),
    ('module-bay-types/Generic/m2-2280-m-key.yaml', M2_2280_M, False),
    # Manufacturer bay types: in the manufacturer's folder, file named for the slugified name
    ('module-bay-types/Juniper/MX304-PSU.yaml', MX304_PSU, True),
    ('module-bay-types/Juniper/mx304-psu.yaml', MX304_PSU, True),
    ('module-bay-types/Juniper/juniper-mx304-psu.yaml', MX304_PSU, False),
    ('module-bay-types/Juniper/MX304-PSU.yaml', {**MX304_PSU, 'manufacturer': None}, False),
    ('module-bay-types/Juniper/MX304-PSU.yaml', {**MX304_PSU, 'manufacturer': 'Other'}, False),
    ('module-bay-types/juniper/MX304-PSU.yaml', MX304_PSU, False),
    ('module-bay-types/Other/Juniper/MX304-PSU.yaml', MX304_PSU, False),
    ('module-bay-types/Dell/R760-Riser-1.yaml', R760_RISER_1, True),
    ('module-bay-types/Dell/r760-riser-1.yaml', R760_RISER_1, True),
    ('module-bay-types/Dell/R760 Riser 1.yaml', R760_RISER_1, False),
    ('module-bay-types/Dell/R760-Riser1.yaml', R760_RISER_1, False),
    ('module-bay-types/Supermicro/BigTwin-M-2-carrier.yaml', BIGTWIN_M2, True),
    ('module-bay-types/Supermicro/BigTwin-M.2-carrier.yaml', BIGTWIN_M2, False),
])
def test_module_bay_type_filename(file_path, definition, expected):
    bay_type = ModuleBayType(definition, file_path, 'A')
    assert verify_filename(bay_type) == expected

@pytest.mark.parametrize(('definition', 'expected'), [
    (SFP_PLUS, True),
    (M2_2280_M, True),
    ({**M2_2280_M, 'slug': 'm2-2280-m-key'}, False),
    ({**SFP_PLUS, 'slug': 'sfpp'}, False),
    (MX304_PSU, True),
    (R760_RISER_1, True),
    (BIGTWIN_M2, True),
    ({**MX304_PSU, 'slug': 'mx304-psu'}, False),
    ({**MX304_PSU, 'slug': 'juniper-mx304-power'}, False),
    ({**MX304_PSU, 'manufacturer': 'Palo Alto Networks', 'slug': 'palo-alto-networks-mx304-psu'}, True),
    ({**MX304_PSU, 'manufacturer': 'Palo Alto Networks'}, False),
])
def test_module_bay_type_slug(definition, expected):
    bay_type = ModuleBayType(definition, 'module-bay-types/Generic/x.yaml', 'A')
    assert bay_type.verify_slug() == expected

@pytest.mark.parametrize(('file_path', 'schema', 'change_type'), definition_files)
def test_definitions(file_path, schema, change_type):
    """
    Validate each definition file using the provided JSON schema and check for duplicate entries.
    """
    # Check file extension. Only .yml or .yaml files are supported.
    assert file_path.split('.')[-1] in ('yaml', 'yml'), f"Invalid file extension: {file_path}"

    # Read file
    with open(file_path) as definition_file:
        content = definition_file.read()

    # Check for trailing newline. YAML files must end with an emtpy newline.
    assert content.endswith('\n'), "Missing trailing newline"

    # Load YAML data from file
    definition = yaml.load(content, Loader=DecimalSafeLoader)

    # Check for non-ASCII characters
    non_ascii_chars = [char for char in content if ord(char) > 127]
    if non_ascii_chars:
        pytest.fail(
            f"{file_path} contains non-ASCII characters: {', '.join(set(non_ascii_chars))}",
            pytrace=False
        )

    # Validate YAML definition against the supplied schema
    try:
        # Validate definition against schema
        validator = Draft202012Validator(schema, registry=SCHEMA_REGISTRY)
        validator.validate(definition)
    except ValidationError as e:
        # Schema validation failure. Ensure you are following the proper format.
        pytest.fail(f"{file_path} failed validation: {e}", False)

    # Identify if the definition is for a Device or Module
    if "device-types" in file_path:
        # A device
        this_device = DeviceType(definition, file_path, change_type)
    elif "module-types" in file_path:
        # A module type
        this_device = ModuleType(definition, file_path, change_type)
    elif "rack-types" in file_path:
        # A rack type
        this_device = RackType(definition, file_path, change_type)
    elif "module-bay-types" in file_path:
        # A module bay type
        this_device = ModuleBayType(definition, file_path, change_type)
    else:
        # A module
        this_device = ModuleType(definition, file_path, change_type)

    # Validate that front-ports reference existing rear-ports
    if any(x in file_path for x in ("device-types", "module-types")):
        # Every referenced module bay type must exist in module-bay-types/
        bay_type_refs = list(definition.get("module_bay_types", []))
        for bay in definition.get("module-bays", []) or []:
            bay_type_refs += bay.get("module_bay_types", [])
        for ref in bay_type_refs:
            if not {(definition['manufacturer'], ref), (None, ref)} & KNOWN_MODULE_BAY_TYPES:
                pytest.fail(f"{file_path}: module bay type '{ref}' is not defined for {definition['manufacturer']} or with no manufacturer", False)

        rear_ports = definition.get("rear-ports", []) or []
        front_ports = definition.get("front-ports", []) or []

        rear_port_names = {
            rp.get("name") for rp in rear_ports if isinstance(rp, dict)
        }

        rear_port_positions = {}
        for fp in front_ports:
            if not isinstance(fp, dict):
                continue

            rear_port_ref = fp.get("rear_port")

            if rear_port_ref and rear_port_ref not in rear_port_names:
                pytest.fail(
                    f"{file_path}: front-port '{fp.get('name')}' references "
                    f"rear_port '{rear_port_ref}', but no such rear-port exists. "
                    f"Defined rear-ports: {sorted(rear_port_names)}",
                    pytrace=False,
                )

            # Check for duplicate (rear_port, rear_port_position) combinations
            if rear_port_ref:
                rear_port_pos = fp.get("rear_port_position", 1)
                key = (rear_port_ref, rear_port_pos)
                if key in rear_port_positions:
                    pytest.fail(
                        f"{file_path}: front-port '{fp.get('name')}' has duplicate "
                        f"(rear_port, rear_port_position) = ('{rear_port_ref}', {rear_port_pos}). "
                        f"Already used by front-port '{rear_port_positions[key]}'.",
                        pytrace=False,
                    )
                rear_port_positions[key] = fp.get("name")

        # Validate the optional `port-mappings` stanza (NetBox v4.5+ format).
        # The library accepts both formats: the legacy inline `rear_port` /
        # `rear_port_position` on each front-port (checked in the loop above),
        # and the new top-level `port-mappings:` list. A given front-port must
        # use only one of the two formats.
        #
        # Note: we deliberately do NOT require every front-port to be referenced
        # by some mapping (inline or stanza). NetBox v4.5+ permits unmapped
        # front-ports — `FrontPortTemplate.clean()` enforces only the upper
        # bound `positions >= mappings.count()` — so DTL matches that
        # permissiveness rather than being stricter than the target system.
        if any(x in file_path for x in ("device-types", "module-types")):
            port_mappings = definition.get("port-mappings", []) or []
            front_port_names = {
                fp.get("name") for fp in front_ports if isinstance(fp, dict)
            }
            front_ports_with_inline_rear = {
                fp.get("name") for fp in front_ports
                if isinstance(fp, dict) and fp.get("rear_port")
            }
            stanza_front_port_positions = set()

            # Structural validity of each entry (object shape, required keys,
            # non-empty strings) is enforced by the JSON schema validated
            # earlier in this test — don't re-check those invariants here.
            # This block only enforces cross-document rules the schema can't
            # express.
            for pm in port_mappings:
                fp_ref = pm["front_port"]
                rp_ref = pm["rear_port"]

                if fp_ref not in front_port_names:
                    pytest.fail(
                        f"{file_path}: port-mappings entry references "
                        f"front_port '{fp_ref}', but no such front-port exists. "
                        f"Defined front-ports: {sorted(front_port_names)}",
                        pytrace=False,
                    )

                if rp_ref not in rear_port_names:
                    pytest.fail(
                        f"{file_path}: port-mappings entry references "
                        f"rear_port '{rp_ref}', but no such rear-port exists. "
                        f"Defined rear-ports: {sorted(rear_port_names)}",
                        pytrace=False,
                    )

                # Reject mixing inline `rear_port` and a stanza entry for the
                # same front-port — pick one format per port.
                if fp_ref in front_ports_with_inline_rear:
                    pytest.fail(
                        f"{file_path}: front-port '{fp_ref}' has inline "
                        f"'rear_port' AND appears in 'port-mappings' stanza. "
                        f"Use only one format per front-port.",
                        pytrace=False,
                    )

                # (rear_port, rear_port_position) uniqueness — checked across
                # both formats by reusing `rear_port_positions` from above.
                rear_port_pos = pm.get("rear_port_position", 1)
                key = (rp_ref, rear_port_pos)
                if key in rear_port_positions:
                    pytest.fail(
                        f"{file_path}: port-mappings entry for front_port "
                        f"'{fp_ref}' has duplicate (rear_port, "
                        f"rear_port_position) = ('{rp_ref}', {rear_port_pos}). "
                        f"Already used by '{rear_port_positions[key]}'.",
                        pytrace=False,
                    )
                rear_port_positions[key] = f"port-mappings entry for '{fp_ref}'"

                # (front_port, front_port_position) uniqueness within the stanza.
                front_port_pos = pm.get("front_port_position", 1)
                fkey = (fp_ref, front_port_pos)
                if fkey in stanza_front_port_positions:
                    pytest.fail(
                        f"{file_path}: port-mappings entry has duplicate "
                        f"(front_port, front_port_position) = "
                        f"('{fp_ref}', {front_port_pos}).",
                        pytrace=False,
                    )
                stanza_front_port_positions.add(fkey)

        _validate_panel_layout(file_path, definition)

    # Verify the slug is valid, only if the definition type is a Device
    if this_device.isDevice:
        assert this_device.verify_slug(KNOWN_SLUGS), pytest.fail(this_device.failureMessage, False)

    if isinstance(this_device, ModuleBayType):
        assert this_device.verify_slug(), pytest.fail(this_device.failureMessage, False)

    if isinstance(this_device, ModuleBayType) and len(MODULE_BAY_TYPE_SLUGS[(this_device.manufacturer, this_device.slug)]) > 1:
        duplicates = ", ".join(sorted(MODULE_BAY_TYPE_SLUGS[(this_device.manufacturer, this_device.slug)]))
        pytest.fail(f'{file_path} has a duplicate slug "{this_device.slug}": {duplicates}', False)

    if isinstance(this_device, ModuleType):
        duplicates = MODULE_TYPE_MODELS.get((this_device.manufacturer, this_device.model.casefold()), [])
        if len(duplicates) > 1:
            pytest.fail(f'{file_path} has a duplicate model "{this_device.model}": {", ".join(sorted(duplicates))}', False)

    # Verify the filename is valid. Must either be the model or part_number.
    assert verify_filename(this_device), pytest.fail(this_device.failureMessage, False)

    # Check for duplicate components within the definition
    assert validate_components(COMPONENT_TYPES, this_device), pytest.fail(this_device.failureMessage, False)

    # Check for empty quotes and fail if found
    def iterdict(var):
        for dict_value in var.values():
            if isinstance(dict_value, dict):
                iterdict(dict_value)
            if isinstance(dict_value, list):
                iterlist(dict_value)
            else:
                if(isinstance(dict_value, str) and not dict_value):
                    pytest.fail(f'{file_path} has empty quotes', False)

    def iterlist(var):
        for list_value in var:
            if isinstance(list_value, dict):
                iterdict(list_value)
            elif isinstance(list_value, list):
                iterlist(list_value)

    # Check for valid power definitions
    if this_device.isDevice:
        assert this_device.validate_power(), pytest.fail(this_device.failureMessage, False)
        assert this_device.ensure_no_vga(), pytest.fail(this_device.failureMessage, False)
        assert this_device.validate_child_u_height(), pytest.fail(this_device.failureMessage, False)

    # Check for images if front_image or rear_image is True
    if (definition.get('front_image') or definition.get('rear_image')):
        # Find images for given manufacturer, with matching device slug (exact match including case)
        manufacturer_images = [image[1] for image in image_files if image[0] == file_path.split(os.path.sep)[1] and os.path.basename(image[1]).split('.')[0] == this_device.get_slug()]
        if not manufacturer_images:
            pytest.fail(f'{file_path} has Front or Rear Image set to True but no images found for manufacturer/device (slug={this_device.get_slug()})', False)
        elif len(manufacturer_images)>2:
            pytest.fail(f'More than 2 images found for device with slug {this_device.get_slug()}: {manufacturer_images}', False)

        # If front_image is True, verify that a front image exists
        if(definition.get('front_image')):
            front_image = [image_path.split('/')[2] for image_path in manufacturer_images if os.path.basename(image_path).split('.')[1] == 'front']

            if not front_image:
                pytest.fail(f'{file_path} has front_image set to True but no matching image found (looking for \'elevation-images{os.path.sep}{file_path.split(os.path.sep)[1]}{os.path.sep}{this_device.get_slug()}.front.ext\' but only found {manufacturer_images})', False)

        # If rear_image is True, verify that a rear image exists
        if(definition.get('rear_image')):
            rear_image = [image_path.split('/')[2] for image_path in manufacturer_images if os.path.basename(image_path).split('.')[1] == 'rear']

            if not rear_image:
                pytest.fail(f'{file_path} has rear_image set to True but no matching image found (looking for \'elevation-images{os.path.sep}{file_path.split(os.path.sep)[1]}{os.path.sep}{this_device.get_slug()}.rear.ext\' but only found {manufacturer_images})', False)
    iterdict(definition)

@pytest.mark.parametrize('file_path', module_image_files)
def test_module_images(file_path):
    """
    Validate module-image files: structure, naming, module-type existence, and image count.
    """
    import re

    parts = file_path.split(os.path.sep)

    # Must follow module-images/<manufacturer>/<image-file> flat structure
    if len(parts) != 3:
        pytest.fail(
            f"Invalid module-image path: {file_path}. "
            f"Expected: module-images/<manufacturer>/<filename> (flat, no per-model subdir)",
            pytrace=False,
        )

    manufacturer, image_file = parts[1], parts[2]

    # Valid image extension
    ext = image_file.rsplit('.', 1)[-1].lower()
    if ext not in IMAGE_FILETYPES:
        pytest.fail(f"Invalid image file extension in {file_path}", pytrace=False)

    # Filename must follow <module-name>.(front|rear).<ext> pattern
    match = re.match(r'^(.+)\.(front|rear)\.[^.]+$', image_file, re.IGNORECASE)
    if not match:
        pytest.fail(
            f"Module image filename must follow '<module-name>.(front|rear).<ext>': got '{image_file}'",
            pytrace=False,
        )
    module_name = match.group(1)

    # Corresponding module-type YAML must exist
    yaml_path = os.path.join('module-types', manufacturer, f'{module_name}.yaml')
    yml_path = os.path.join('module-types', manufacturer, f'{module_name}.yml')
    if not (os.path.isfile(yaml_path) or os.path.isfile(yml_path)):
        pytest.fail(
            f"No module-type definition found for {file_path}. Expected: {yaml_path}",
            pytrace=False,
        )

    # Maximum 2 images per module (one front, one rear)
    vendor_dir = os.path.join('module-images', manufacturer)
    if os.path.isdir(vendor_dir):
        images = [f for f in os.listdir(vendor_dir) if f.startswith(module_name + '.')]
        if len(images) > 2:
            pytest.fail(
                f"Maximum 2 images per module type. "
                f"Found {len(images)} for '{module_name}' in {vendor_dir}: {images}",
                pytrace=False,
            )
