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

## Result: 15 of 17 recipes re-anchored and verified (device_validated = false)

All 15 recipes below have been run through the repository's own `tools/apply_guarded_elf_patch.py`
against the original GRL-AL10D `system.img` files (`ok=15 fail=0`, every input SHA-256, before-bytes
and output SHA-256 checked; the `name` field was added to each JSON because that tool reads `spec['name']`).
Reproduce on any machine with the extracted `system.img` tree using:

```sh
python3 tools/donor-adapt/verify_grl_recipes.py <grl-system-root> patches/donor/grl-al10d-111 /tmp/verify-grl
```

| recipe | changes |
| --- | --- |
| init | etc/init -> etc/shn string, GRL offset 0x8f5d |
| libaudio_policy_client.z.so | 1 (nonblocking GetSystemAbility for SA3009; manual mapping, GRL 0x35288) |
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
| libwifi_sdk.z.so | 2 (nonblocking SA lookup vtable slot #0x20->#0x28 + skip blocking retry block; manual mapping) |

### How the two manual mappings were verified (disassembly evidence)

- `libaudio_policy_client.z.so` (platformsdk): GEM patched `and w0,w20,#1 -> mov w0,#0` inside
  `GetAudioPolicyManagerProxy(bool)`. In GRL `GetAudioPolicyManagerProxy` (file 0x3519c) computes the
  flag at **file 0x35288** as `and w1,w20,#1` and passes it in `w1` to local helper **0x3543c**. That helper
  saves `w20=w1`, calls `SystemAbilityManagerClient::GetSystemAbilityManager`, then `tbz w20,#0`:
  bit0=1 selects vtable `#0x20` (`LoadSystemAbility`, blocking); bit0=0 selects vtable `#0x28`
  (`GetSystemAbility`, nonblocking) with `w1=#0xbc1` (decimal **3009**). Changing 0x35288 to `mov w1,#0`
  (`01008052`) forces the nonblocking `GetSystemAbility(SA3009)` branch.
- `libwifi_sdk.z.so` (platformsdk): GEM patched a SystemAbilityManager vtable `ldr` (`#0x20`->`#0x28`) and
  skipped the active-load retry with `b +0x6c` (`1b000014`). In GRL:
  1. **file 0x48abc** is `ldr x9,[x23,#0x20]` immediately before `add x8,sp,#0x18; mov x0,x20; mov w1,w22; blr x9`
     — the same `SystemAbilityManager` sret-in-`x8` call shape as the reference patches; after is
     `ldr x9,[x23,#0x28]` (bit10 set).
  2. **file 0x48cc8** is `bl WifiSaLoadManager::GetInstance` at the start of the retry block after the
     failure HiLog. Replacing it with GEM's exact `b +0x6c` (`1b000014`) branches to `va_target` (file
     **0x48d34**), verified with capstone to be an instruction boundary (`adrp x8` starting the final
     `HiLogPrint` + `mov w21,wzr` return-false block), and the skipped span is exactly **27 instructions**
     (`WifiSaLoadManager::LoadWifiSa` + second blocking `LoadSystemAbility` + `cbnz` retry-back).

## Still unresolved: 2 recipes (intentionally not guessed)

| recipe | why |
| --- | --- |
| libdevicestatus_service.z.so | GEM NOPs two `bl` 20 bytes apart in `OnStart` ("optional distributed startup disabled"). GRL's `OnStart` has different callees and spacing; there is no pair whose exact target equivalence is proven, and blindly NOPing startup calls risks breaking DeviceStatusManager. Not on the touch path (our touch bridge uses input nodes). |
| libmemmgrservice.z.so | GEM replaces an existing small function's body (GEM 0x132cb8) with a 348-byte raw-syscall `/proc/meminfo` `MemAvailable:` reader and changes another `bl` into `b +0xc`. The matching GRL IPC helper body/call-site pair has not been positively identified (the `MemAvailable:` strings found so far were static `std::string` constructors). Left unpatched until mapped. |

These two libs are left as GRL originals for now. None of this has been run on the device yet.
