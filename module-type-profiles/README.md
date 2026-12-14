# Module Type Profiles

A module type profile classifies a module and defines the attributes it can carry. NetBox 4.3 added profiles and ships
eight examples, but those are only examples: NetBox suggests the device type library as the better home for real ones
([netbox#20070](https://github.com/netbox-community/netbox/issues/20070)). This folder holds the library's profiles.

## Using a profile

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

## The profiles

| Profile | File | NetBox's shipped profile |
| --- | --- | --- |
| Accelerator | [accelerator.yaml](accelerator.yaml) | GPU (renamed: also covers NPUs and other AI accelerators) |
| CPU | [cpu.yaml](cpu.yaml) | CPU |
| Expansion card | [expansion-card.yaml](expansion-card.yaml) | Expansion card |
| Fan | [fan.yaml](fan.yaml) | Fan |
| Memory | [memory.yaml](memory.yaml) | Memory |
| Network adapter | [network-adapter.yaml](network-adapter.yaml) | None (NICs, Fibre Channel HBAs, InfiniBand HCAs and DPUs) |
| Power supply | [power-supply.yaml](power-supply.yaml) | Power supply |
| Storage drive | [storage-drive.yaml](storage-drive.yaml) | Hard disk (renamed: most drives are SSDs) |
| Transceiver | [transceiver.yaml](transceiver.yaml) | Transceiver |

## Importing into NetBox

Each file imports as-is through NetBox's module type profile import. Its keys (`name`, `description`, `comments`,
`schema`) are fields of the import form.

Profile names are unique in NetBox, so importing a profile that has the same name as a shipped one fails with "already
exists". To replace a shipped profile in place, add `id:` with the existing profile's NetBox ID before importing; NetBox
then updates that profile instead of creating one. This also renames: importing `Accelerator` with the `id` of `GPU`
turns `GPU` into `Accelerator` and keeps the modules that use it. IDs differ between NetBox instances, so the files here
do not carry one.

NetBox does not check existing modules again when a profile changes. A module whose data uses the old keys fails only
when it is next edited, so update its data when you replace a profile.

## Writing a profile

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

## Design decisions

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
