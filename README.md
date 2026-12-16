# NetBox Device Type Library

## About this Library

This library is intended to be used for populating device types in [NetBox](https://github.com/netbox-community/netbox).
It contains a set of device type definitions expressed in YAML and arranged by manufacturer. Each file represents a
discrete physical device type (e.g. make and model). These definitions can be loaded into NetBox instead of creating
new device type definitions manually.

If you would like to contribute to this library, please read through our [contributing guide](CONTRIBUTING.md) before
submitting content.

If you would like to automate the import of these devicetype template files, there is a NetBox Community python script
that will check for duplicates, allow you to selectively import vendors, etc. available here [netbox-community/Device-Type-Library-Import](https://github.com/netbox-community/Device-Type-Library-Import).

## Device Type Definitions

Each definition **must** include at minimum the following fields:

- `manufacturer`: The name of the manufacturer which produces this device type.
  - Type: String
- `model`: The model number of the device type. This must be unique per manufacturer.
  - Type: String
- `slug`: A URL-friendly representation of the model number. Like the model number, this must be unique per
  manufacturer. All slugs should have the manufacturers name prepended to it with a dash, please see the example below.
  - Type: String
  - Pattern: `"^[-a-z0-9_]+$"`. Must match the following characters: `-`, Lowercase `a` to `z`, Numbers `0` to `9`.
- `u_height`: The height of the device type in rack units. Increments of 0.5U are supported. (**Note: For Child devices u_height must be 0**)
  - Type: number (minimum of `0`, multiple of `0.5`
  - :test_tube: Example: `u_height: 12.5`
- `is_full_depth`: A boolean which indicates whether the device type consumes both the front and rear rack faces. (**Default: true**)
  - Type: Boolean
  - :test_tube: Example: `is_full_depth: false`

:test_tube: Example:

  ```yaml
  manufacturer: Dell
  model: PowerEdge R670
  slug: dell-poweredge-r670
  u_height: 1
  is_full_depth: true
  ```

**Note: We are asking that all new deivces also include the following optional fields where possible: `airflow`, `weight` and `weight_unit`.**

The following fields may **optionally** be declared:

- `part_number`: An alternative representation of the model number (e.g. a SKU). (**Default: None**)
  - Type: String
  - :test_tube: Example: `part_number: D109-C3`
- `airflow`: A declaration of the airflow pattern for the device. (**Default: None**)
  - Type: String
  - Options:
    - `front-to-rear`
    - `rear-to-front`
    - `left-to-right`
    - `right-to-left`
    - `side-to-rear`
    - `rear-to-side`
    - `bottom-to-top`
    - `top-to-bottom`
    - `passive`
    - `mixed`
  - :test_tube: Example: `airflow: side-to-rear`
- `cooling_method`: A declaration of how the device is cooled, as introduced in NetBox 4.7. (**Default: None**)
  - Type: String
  - Options:
    - `air`
    - `liquid`
    - `hybrid`
    - `immersion`
  - :test_tube: Example: `cooling_method: liquid`
- `front_image`: Indicates that this device has a front elevation image within the [elevation-images](elevation-images/) folder. (**Default: None**)
  - NOTE: The elevation images folder requires the same folder name as this device. The file name must also adhere to <VALUE_IN_SLUG>.front.<acceptable_format>
  - Type: Boolean
  - :test_tube: Example: `front_image: true`
- `rear_image`: Indicates that this device has a rear elevation image within the [elevation-images](elevation-images/) folder. (**Default: None**)
  - NOTE: The elevation images folder requires the same folder name as this device. The file name must also adhere to <VALUE_IN_SLUG>.rear.<acceptable_format>
  - Type: Boolean
  - :test_tube: Example: `rear_image: true`
- `subdevice_role`: Indicates that this is a `parent` or `child` device. (**Default: None**)
  - Type: String
  - Options:
    - `parent`
    - `child`
  - :test_tube: Example: `subdevice_role: parent`
- `comments`: A string field which allows for comments to be added to the device. (**Default: None**)
  - Type: String
  - :test_tube: Example: `comments: This is a comment that will appear on all NetBox devices of this type`
- `is_powered`: A boolean which indicates whether the device type does not take power. This is mainly used as a workaround for validation testing on non powered devices (i.e. rackmount kits or patch pannels.) (**Default: True**)
  - Type: Boolean
  - :test_tube: Example: `is_powered: false`
- `weight`: A number representing the numeric weight value. Must be a multiple of 0.01 (2 decimal places). (**Default: None**)
  - Type: Number
  - Value: must be a multiple of 0.01
- `weight_unit`: A string defining the unit of measurement. It must be one of the supported values. (**Default: None**)
  - Type: String
  - Options:
    - `kg`
    - `g`
    - `lb`
    - `oz`
  - :test_tube: Example:

    ```yaml
    weight: 12.21
    weight_unit: lb
    ```

For further detail on these attributes and those listed below, please reference the
[schema definitions](schema/) and the [Component Definitions](#component-definitions) below.

## Module Type Definitions

Each definition **must** include at minimum the following fields:

- `manufacturer`: The name of the manufacturer which produces this device type.
  - Type: String
- `model`: The model number of the device type. This must be unique per manufacturer.
  - Type: String

**Note: We are asking that new modules also include the following optional fields where possible: `airflow`, `weight` and `weight_unit`.**

The following fields may **optionally** be declared:

- `profile`: The name of one of the library's [module type profiles](#module-type-profiles), such as `CPU`, `Power supply` or `Transceiver`. Leave it unset when no profile fits. (**Default: None**)
  - Type: String
- `attribute_data`: The module's attributes for its `profile`. They must match that profile's schema in `module-type-profiles/`. Only record what the datasheet states. (**Default: None**)
  - Type: Object
  - :test_tube: Example:

    ```yaml
    profile: Power supply
    attribute_data:
      power_w: 550
      hot_swappable: true
      input_voltage_range: ["100-240 VAC"]
    ```

- `part_number`: An alternative representation of the model number (e.g. a SKU). (**Default: None**)
  - Type: String
  - :test_tube: Example: `part_number: D109-C3`
- `airflow`: A declaration of the airflow pattern for the device. (**Default: None**)
  - Type: String
  - Options:
    - `front-to-rear`
    - `rear-to-front`
    - `left-to-right`
    - `right-to-left`
    - `side-to-rear`
    - `rear-to-side`
    - `bottom-to-top`
    - `top-to-bottom`
    - `passive`
    - `mixed`
  - :test_tube: Example: `airflow: side-to-rear`
- `cooling_method`: A declaration of how the module is cooled, as introduced in NetBox 4.7. (**Default: None**)
  - Type: String
  - Options:
    - `air`
    - `liquid`
    - `hybrid`
    - `immersion`
  - :test_tube: Example: `cooling_method: liquid`
- `comments`: A string field which allows for comments to be added to the device. (**Default: None**)
  - Type: String
  - :test_tube: Example: `comments: This is a comment that will appear on all NetBox devices of this type`
- `weight`: A number representing the numeric weight value. Must be a multiple of 0.01 (2 decimal places). (**Default: None**)
  - Type: Number
  - Value: must be a multiple of 0.01
- `weight_unit`: A string defining the unit of measurement. It must be one of the supported values. (**Default: None**)
  - Type: String
  - Options:
    - `kg`
    - `g`
    - `lb`
    - `oz`

## Module Type Profiles

A module type profile classifies a module and defines the attributes it can carry. NetBox 4.3 added profiles and ships
eight examples, but those are only examples: NetBox suggests the device type library as the better home for real ones
([netbox#20070](https://github.com/netbox-community/netbox/issues/20070)). The library's profiles live in `module-type-profiles/`, one YAML file per profile.

### Using a profile

Set `profile` on a module type to a profile's `name`, and put the attributes under `attribute_data`:

```yaml
manufacturer: AMD
model: EPYC 4124P
module_bay_types: [AM5]
profile: CPU
attribute_data:
  architecture: x86-64
  core_count: 4
  thread_count: 8
  clock_base_mhz: 3800
  clock_turbo_mhz: 5100
  tdp_w: 65
```

The tests check that the profile exists here and that `attribute_data` matches its schema. Unknown keys fail, so a typo
is caught. Each profile's file lists its attributes, with a title and a description for each.

- Record only what the datasheet states. Leave out anything else rather than guess. Only the attributes a profile marks
  as `required` must be present.
- Record an attribute only when nothing else in the definition already carries it. A CPU's socket and a memory module's
  type come from the bay type, and a transceiver's data rate and PHY come from its interface type.
- Leaving `profile` unset is normal. A profile exists only where modules have attributes worth comparing, so many
  modules have none.

### The profiles

| Profile | File | NetBox's shipped profile |
| --- | --- | --- |
| Accelerator | [accelerator.yaml](module-type-profiles/accelerator.yaml) | GPU (renamed: also covers NPUs and other AI accelerators) |
| CPU | [cpu.yaml](module-type-profiles/cpu.yaml) | CPU |
| Expansion card | [expansion-card.yaml](module-type-profiles/expansion-card.yaml) | Expansion card |
| Fan | [fan.yaml](module-type-profiles/fan.yaml) | Fan |
| Memory | [memory.yaml](module-type-profiles/memory.yaml) | Memory |
| Network adapter | [network-adapter.yaml](module-type-profiles/network-adapter.yaml) | None (NICs, Fibre Channel HBAs, InfiniBand HCAs and DPUs) |
| Power supply | [power-supply.yaml](module-type-profiles/power-supply.yaml) | Power supply |
| Storage drive | [storage-drive.yaml](module-type-profiles/storage-drive.yaml) | Hard disk (renamed: most drives are SSDs) |
| Transceiver | [transceiver.yaml](module-type-profiles/transceiver.yaml) | Transceiver |

### Importing into NetBox

Each file imports as-is through NetBox's module type profile import. Its keys (`name`, `description`, `comments`,
`schema`) are fields of the import form.

Profile names are unique in NetBox, so importing a profile that has the same name as a shipped one fails with "already
exists". To replace a shipped profile in place, add `id:` with the existing profile's NetBox ID before importing; NetBox
then updates that profile instead of creating one. This also renames: importing `Accelerator` with the `id` of `GPU`
turns `GPU` into `Accelerator` and keeps the modules that use it. IDs differ between NetBox instances, so the files here
do not carry one.

NetBox does not check existing modules again when a profile changes. A module whose data uses the old keys fails only
when it is next edited, so update its data when you replace a profile.

### Writing a profile

A profile is a YAML file named after the slugified `name`, with a JSON Schema under `schema`:

- `description` is one line of at most 200 characters, shown next to the name in NetBox lists.
- `comments` is guidance for people using the profile, rendered as Markdown on the profile's page in NetBox.
- Set `additionalProperties: false`, and give every property a `title`.
- A key carries its unit when it has one: `_w`, `_gb`, `_mhz`, `_mts`, `_gbps`, `_m`, `_nm`. Counts such as
  `core_count` and `rank` have none.
- Prefer an `enum` to free text wherever the set of values is small and closed.
- Use scalars, enums, or arrays of enum values. NetBox's form cannot edit an array of objects.
- On a property, use only the keywords NetBox's form understands: `type`, `title`, `description`, `default`, `enum`,
  `minLength`, `maxLength`, `pattern`, `format`, `minimum`, `maximum`, `multipleOf` and `items`. Any other keyword, such as
  `uniqueItems`, makes the module type form fail.
- Never make a boolean required: NetBox shows it as a checkbox that must be ticked, so `false` could not be saved.

### Design decisions

The reasons behind the shape of these profiles, so that later changes can weigh them.

- **One home for each fact.** A property exists only if no other part of the definition carries it. That is why there is
  no CPU socket, memory type, drive form factor or transceiver form factor (the bay type has them), no transceiver PHY or
  data rate (the interface type has them), no fan airflow direction (a module type field), and no accelerator `gpu`
  name (the model has it).
- **Units in keys, no defaults.** NetBox's examples use bare keys such as `speed` and `size` and fill in defaults such as
  `SSD`, `AC` and `120`. Here the key states the unit, and absent data stays absent.
- **Clean break from NetBox's keys.** The feature is new enough that the old keys are not accepted alongside the new
  ones. The library's modules that used them were migrated with these profiles.
- **Split mixed values.** NetBox's `disk_type: HD/SSD/NVME` mixes the medium and the protocol, so Storage drive has
  `type` (hdd, ssd, hybrid) and `protocol` (sata, sas, nvme, ...). The GPU's `interface: PCIe 4.0 x16` becomes
  `pcie_generation` and `pcie_lanes`, which cover any combination.
- **Ranges, not one voltage.** A power supply nameplate gives ranges, often several (100-127 VAC and 200-240 VAC), so
  `input_voltage_range` is a list of enum values. AC or DC follows from it, so `input_current` is gone. The range is
  recorded only where the datasheet states it.
- **Dense compute figures only.** Accelerator `fp16_tflops` and `int8_tops` are dense (no sparsity), so cards compare
  fairly.
- **Hybrid CPU core types are not modeled.** Per-type counts would need an array of objects, which NetBox's form cannot
  edit, and server CPUs almost always have one core type. Counts are totals, and the description can say "8P + 8E".
- **No profile without attributes.** Line card and route processor profiles were drafted and dropped: their figures
  (forwarding tables, buffers) describe the whole system, not the module. Bay types say what fits where.
- **Renamed only where the name misleads.** Six profiles keep NetBox's names so they can replace the shipped ones.
  `Storage drive` and `Accelerator` are renamed because "Hard disk" and "GPU" no longer cover what they classify.
- **Specialized cards get their own profile.** `Network adapter` is new: network cards are common, and their class (NIC,
  Fibre Channel HBA, InfiniBand HCA, DPU) cannot be told from their interfaces. `Expansion card` stays minimal and covers
  the remaining add-in cards. A Fibre Channel HBA is `fc-hba` so it is not confused with a SAS HBA, which is a storage
  controller.

## Rack Type Definitions

Each definition **must** include at minimum the following fields:

- `manufacturer`: The name of the manufacturer which produces this rack type.
  - Type: String
- `model`: The model number of the rack type. This must be unique per manufacturer.
  - Type: String
- `slug`: A URL-friendly representation of the model number. Like the model number, this must be unique per
  manufacturer. All slugs should have the manufacturers name prepended to it with a dash, please see the example below.
  - Type: String
  - Pattern: `"^[-a-z0-9_]+$"`. Must match the following characters: `-`, Lowercase `a` to `z`, Numbers `0` to `9`.
- `form_factor`: The form factor of the rack type. This is used to indicate the physical characteristics of the rack, such as whether it is a 4-post frame or a wall-cabinet etc.
  - Type: String
  - :test_tube: Example: `form_factor: 4-post-frame`
- `width`: The width of the rack type in zoll/inches. This is used to indicate the physical width of the rack, such as whether it is a 19" or 23" rack.
  - Type: Integer
  - :test_tube: Example: `width: 19`
- `u_height`: The height of the rack type in rack units.
  - Type: Number
  - :test_tube: Example: `u_height: 42`
- `starting_unit`: The unit number at which the rack starts. This is used to indicate the starting unit number of the rack, such as whether it starts at 1 or 42. The starting unit is normally defined from bottom to top, with the bottom unit being 1.
  - Type: Number
  - :test_tube: Example: `starting_unit: 1`

:test_tube: Example:

  ```yaml
  manufacturer: Startech
  model: 4 Post 42U
  slug: startech-4postrack42
  form_factor: 4-post-frame
  width: 19
  u_height: 42
  starting_unit: 1
  ```

**Note: We are asking that all new racks also include the following optional fields: `outer_width`, `outer_height`, `outer_depth`, `outer_unit`, `weight`, `max_weight`, `weight_unit`, `mounting_depth`, and `desc_units`.**

For further detail on these attributes and those listed below, please reference the
[racktype schema definition](schema/racktype.json)

## Component Definitions

Valid component types are listed below. Each type of component must declare a list of the individual component templates
to be added.

- [console-ports](#console-ports "Availible in NetBox 2 and later")
- [console-server-ports](#console-server-ports "Availible in NetBox 2.2 and later")
- [power-ports](#power-ports "Availible in NetBox 1.7 and later")
- [power-outlets](#power-outlets "Availible in NetBox 2 and later")
- [interfaces](#interfaces "Availible in all versions of NetBox")
- [front-ports](#front-ports "Availible in NetBox 2.5 and later")
- [rear-ports](#rear-ports "Availible in NetBox 2.5 and later")
- [module-bays](#module-bays "Availible in NetBox 3.2 and later")
- [device-bays](#device-bays "Availible in all versions of NetBox")
- [inventory-items](#inventory-items "Availible in NetBox 3.2 and later (As of 4.3 this has been deprecated)")

The available fields for each type of component are listed below.

### Console Ports

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/consoleport/)**

A console port provides connectivity to the physical console of a device. These are typically used for temporary access by someone who is physically near the device, or for remote out-of-band access provided via a networked console server.

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)
- `_is_power_source`: Indicates that the port provides power to the device, only used internally for power validation (default: false)

### Console Server Ports

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/consoleserverport/)**

A console server is a device which provides remote access to the local consoles of connected devices. They are typically used to provide remote out-of-band access to network devices, and generally connect to console ports.

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)

### Power Ports

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/powerport/)**

A power port is a device component which draws power from some external source (e.g. an upstream power outlet), and generally represents a power supply internal to a device.
**Note: Devices that have removeable Power Supplies, Like FRUs, should be modeled in the device as `module-bays` and then the PSU module should have the required `power-port`**

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)
- `maximum_draw`: The port's maximum power draw, in watts (optional)
- `allocated_draw`: The port's allocated power draw, in watts (optional)

### Power Outlets

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/poweroutlet/)**

Power outlets represent the outlets on a power distribution unit (PDU) or other device that supplies power to dependent devices. Each power port may be assigned a physical type, and may be associated with a specific feed leg (where three-phase power is used) and/or a specific upstream power port. This association can be used to model the distribution of power within a device.

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)
- `power_port`: The name of the power port on the device which powers this outlet (optional)
- `feed_leg`: The phase (leg) of power to which this outlet is mapped; A, B, or C (optional)

### Interfaces

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/interface/)**

Interfaces in NetBox represent network interfaces used to exchange data with connected devices. On modern networks, these are most commonly Ethernet, but other types are supported as well. IP addresses and VLANs can be assigned to interfaces.

- `name`: Name
- `label`: Label
- `type`: Interface type slug (Array)
- `mgmt_only`: A boolean which indicates whether this interface is used for management purposes only (default: false)
- `poe_mode` : For if a device is POE powered (pd) or provides POE (pse)
- `poe_type` : The classification of PoE transmission supported, for PoE-enabled interfaces.

### Front Ports

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/frontport/)**

Front ports are pass-through ports which represent physical cable connections that comprise part of a longer path. For example, the ports on the front face of a UTP patch panel would be modeled in NetBox as front ports. Each port is assigned a physical type, and must be mapped to a specific rear port on the same device. A single rear port may be mapped to multiple front ports, using numeric positions to annotate the specific alignment of each.

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)
- `rear_port`: The name of the rear port on this device to which the front port maps
- `rear_port_position`: The corresponding position on the mapped rear port (default: 1)

### Rear Ports

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/rearport/)**

Like front ports, rear ports are pass-through ports which represent the continuation of a path from one cable to the next. Each rear port is defined with its physical type and a number of positions: Rear ports with more than one position can be mapped to multiple front ports. This can be useful for modeling instances where multiple paths share a common cable (for example, six discrete two-strand fiber connections sharing a 12-strand MPO cable).

- `name`: Name
- `label`: Label
- `type`: Port type slug (Array)
- `positions`: The number of front ports that can map to this rear port (default: 1)
- `_is_power_source`: Indicates that the port provides power to the device, only used internally for power validation (default: false)

### Module Bays

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/modulebay/)**

Module bays represent a space or slot within a device in which a field-replaceable module may be installed. A common example is that of a chassis-based switch such as the Cisco Nexus 9000 or Juniper EX9200. Modules in turn hold additional components that become available to the parent device.
**Note: Field Replacable Power Supply’s should also be modeled as module bays**

- `name`: Name
- `label`: Label
- `position`: The alphanumeric position in which this module bay is situated within the parent device. When creating module components, the string `{module}` in the component name will be replaced with the module bay's `position`. See the [NetBox Documentation](https://docs.netbox.dev/en/stable/models/dcim/moduletype/#automatic-component-renaming) for more details.
- `module_bay_types`: The names of the module bay types this bay accepts (Array)

#### Module Bay Types

A module bay type provides a way of specifying compatibility between module bays and module types.  There are two varieties:

- **Industry-standard slots ("generic")** Transceiver cages, CPU sockets, DIMM slots, drive bays, M.2, and PCIe slots have no `manufacturer`. Put them in the `module-bay-types/Generic` folder, and name the file after the slug, for example `module-bay-types/Generic/sfp-plus.yaml` with slug `sfp-plus`.  Examples:
  - QSFP28
  - M.2 2280 M-key
  - LGA 4677
  - AM5
- **Proprietary slots** that only one manufacturer's modules fit, such as a vendor's power supply or line card slot, set `manufacturer`. Put them in `module-bay-types/<Manufacturer>/` and name the file after the bay type's name.  Examples:
  - `Juniper/mx304-psu.yaml`

A bay type is matched by name, either among the device's or module's own manufacturer's bay types or among those with no manufacturer. Compatibility with more than one bay type should be designated with multiple bay types **on the module bay**: `module_bay_types: [SFP, SFP+]` or `module_bay_types: [PCIe x8, PCIe x4, PCIe x1]`.  Transceivers, SSDs, and PCIe cards should mostly only have one module bay type.

### Device Bays

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/devicebay/)**

Device bays represent a space or slot within a parent device in which a child device may be installed. For example, a 2U parent chassis might house four individual blade servers. The chassis would appear in the rack elevation as a 2U device with four device bays, and each server within it would be defined as a 0U device installed in one of the device bays. Child devices do not appear within rack elevations or count as consuming rack units.

Child devices are first-class Devices in their own right: That is, they are fully independent managed entities which don't share any control plane with the parent. Just like normal devices, child devices have their own platform (OS), role, tags, and components. LAG interfaces may not group interfaces belonging to different child devices.

- `name`: Name
- `label`: Label

### Inventory Items

**[Documentation](https://docs.netbox.dev/en/stable/models/dcim/inventoryitem/)**

**As of Netbox 4.3 the use of Inventory Items has been deprecated therefore they are no longer going to be added to this repo, please use `module-bays` instead**
Inventory items represent hardware components installed within a device, such as a power supply or CPU or line card. They are intended to be used primarily for inventory purposes.

Inventory items are hierarchical in nature, such that any individual item may be designated as the parent for other items. For example, an inventory item might be created to represent a line card which houses several SFP optics, each of which exists as a child item within the device. An inventory item may also be associated with a specific component within the same device. For example, you may wish to associate a transceiver with an interface.

- `name`: Name
- `label`: Label
- `manufacturer`: The name of the manufacturer which produces this item
- `part_id`: The part ID assigned by the manufacturer

## Module Type Images

Module type images are stored flat under `module-images/<manufacturer>/` — images live directly in the manufacturer
directory with **no per-module subdirectories**.
A corresponding module-type definition **must** exist in `module-types/` before adding images.

- **Naming**: `<module-type>.(front|rear).<ext>` (e.g. `RMCARD205.front.png`, `RMCARD205.rear.png`)
  - Filenames **must** include `.front` or `.rear`; bare names like `VIC-1227.png` (without a side qualifier) are not accepted.
- **Content**: Only clean orthogonal front or rear face views. Angled, marketing, or side/top shots are not accepted.
- **Limit**: Maximum **2 images** per module type (one front, one rear)

## Data Validation / Commit Quality Checks

There are two ways this repo focuses on keeping quality device-type definitions:

- **Pre-Commit Checks** - Optional, but **highly recommended**, for helping to identify simple issues before raising a PR. (trailing-whitespace, end-of-file-fixer, check-yaml, yamlfmt, yamllint)
  - Installation
    - Virtual Environment Route
      - It is recommended to create a virtual env for your repo (`python3 -m venv venv`)
      - Install the required pip packages (`pip install -r requirements.txt`)
      - Continue to the "Install `pre-commit` Hooks"
    - `pre-commit` Only Route
      - [Install pre-commit](https://pre-commit.com/#install) (`pip install pre-commit`)
    - Install `pre-commit` Hooks
      - To install the pre-commit script: `pre-commit install`
  - Usage & Useful `pre-commit` Commands
    - After staging your files with `git`, to run the pre-commit script on changed files: `pre-commit run`
    - To run the pre-commit script on all files: `pre-commit run --all-files`
    - To uninstall the pre-commit script: `pre-commit uninstall`
  - Learn more about [pre-commit](https://pre-commit.com/)
- **GitHub Actions** - Automatically run before a PR can be merged. Repeats yamllint & validates against NetBox Device-Type Schema, note that if this fails then the PR cannot be merged.
