# GRL-AL10D 7.0.0.111 donor: adapted recipes

The sheng baseline's recipes in `patches/donor/gem-w00-111-sp12/` were made for the
GEM-W00 207.0.0.111(SP12) MatePad Pro Max donor. This fork's donor is the unit's own
GRL-AL10D (Mate XT) HarmonyOS 7.0.0.111 extraction (`system.img` from the base OTA,
EROFS, unpacked with erofs-utils). The libraries are the same names, but they are a
different build: whole-file SHA-256 differs and the patched instructions sit at other
offsets, so the guarded recipes cannot be used as-is.

This directory re-anchors the GEM-W00 recipes onto the GRL-AL10D libraries.

## Method

`adapt_donor_grl.py` (in the working notes) reads each GEM recipe, finds the recipe's
`before` bytes in the GRL library and restricts the search to the symbol named by the
recipe's own `relocation_evidence` (`.dynsym`/`.symtab` value range mapped to a file
offset). Exactly one hit is accepted. The new recipe keeps the original `path`,
`before`/`after`, but with the GRL offset and GRL `input_sha256`/`output_sha256`.

One manual mapping was added: `libtime_system_ability.z.so` (see its `relocation_evidence`).
Its GRL site at 0x3b454 is the only `mov w0,#0xc; mov w1,#0x800; b +0xc` triple
(the other mov w0,#0xc at 0x29670 is followed by `bl`, not `b`); the GEM branch delta
+0xE8 gives the new target 0x3b544.

## Result: 13 of 17 recipes re-anchored (device_validated = false)

| recipe | changes |
| --- | --- |
| init | etc/init -> etc/shn string, GRL offset 0x8f5d |
| libaudio_policy_service.z.so | 1 |
| libcli_tool_client.z.so | 2 (LoadCliToolMgrService) |
| libcode_sign_utils.z.so | 1 |
| libdistributeddatasvcfwk.z.so | 6 (libhukssdk->libdbkeys, Hks*->Dks*) |
| libkv_store_crypt.z.so | 6 (Hks*->Sks*, libhukssdk->libdbkeys) |
| libnet_tether_manager_if.z.so | 1 |
| librelational_store_crypt.z.so | 8 (Hks*->Sks*) |
| librender_service_base.z.so | 3 (CommitTransaction, CreateVkImage, MakeBackendTexture...) |
| libsensor_client.z.so | 1 (LoadSensorService) |
| libsps_privacy_indicator_service_intf.z.so | 1 (InitializeProxy) |
| libtime_system_ability.z.so | 3 (manual mapping, 0x3b454) |
| libvulkan.so | 1 (/system/etc:/vendor/etc -> /compat/etc) |

## Still unresolved: 4 recipes

| recipe | why |
| --- | --- |
| libaudio_policy_client.z.so | `and w0,w20,#1` is not in GetAudioPolicyManagerProxy in the GRL build; the symbol contains `and w1,w20,#1` at 0x35288 but that is an argument before a call, not the same return path. Needs review. |
| libdevicestatus_service.z.so | the two `bl` instructions patched to NOP in DeviceStatusService::OnStart (GEM offsets 524224/524244) do not exist as those byte patterns in the GRL function. |
| libmemmgrservice.z.so | a 348-byte helper replacement plus a branch; a manual reverse-engineering patch, 0 matching before bytes in GRL. |
| libwifi_sdk.z.so | the ldr (x22+0x20 vs 0x28) and `bl`->`b` patterns are not in the GRL build. |

These four libs are left as GRL originals for now. Before flashing anything, each
`output_sha256` must be checked against the file produced by applying the recipe, and
none of this has been run on the device.
