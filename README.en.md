# Xiaomi 13 (fuxi) · HarmonyOS NEXT port (Stage-1)

[简体中文](README.md) · [fuxi port log and device evidence](PORTING-FUXI.md) · [Build notes](docs/BUILDING.md) · [Source map](docs/SOURCE_MAP.md) · [Provenance and licensing](docs/PROVENANCE.md)

This repository is the authoritative Stage-1 HarmonyOS NEXT bring-up and source tree for the **Xiaomi 13 (fuxi, Snapdragon 8 Gen 2 / SM8550, 8+256)**. It does not follow an external "upstream": the repository history started from an `AnyHarmonyOSNext/anyhmos_xiaomi_sheng` source snapshot and the GRL-AL10D donor HarmonyOS system, and the historical sheng/Xiaomi Pad documents kept here are reference material only.

**This is not a daily-driver system yet.** SceneBoard/WindowManager main services can now start automatically and stay alive on fuxi, but the screenshot interface returns an empty reply, the lock-screen/unlock chain is not connected, and a visibly usable desktop or stable app launching has not been verified; audio output, touch, Wi‑Fi, Bluetooth, camera, sensors and most other hardware adaptations remain unfinished. The feature table in the historical `sheng`/Xiaomi Pad documentation kept in this repository describes another device and does not apply to this phone. Device-specific commands, serial/hilog evidence and checksums for fuxi live in [PORTING-FUXI.md](PORTING-FUXI.md).

## What is verified on fuxi today (2027-01-02)

| Subsystem | fuxi status |
| --- | --- |
| Kernel and boot | Slot B test images boot with Xiaomi's official **5.15.197** kernel from the Android 17 / HyperOS 4.0.3.0 ROM (`boot.img` template sha256 `6726d30b…`), a minimal `init_boot` entry stub and the probe/compat layer in `vendor_boot`. |
| IPC / SAMGR | The runtime kallsyms API fallback (`4d0fd91`) and `__nocfi` wrappers (`9ecb317`) work around stock-kernel kCFI calls. `sheng_hmos_ipc` loads with `finit_module`; serial prints `SHENG_IPC binder-end ret=0`, `ACE5_TOKEN: real token device ... registered`; `samgr` stays alive and reports `set samgr ready ret : succeed`. |
| HDF | `hdf_devmgr` loads a two-host HDF blob (allocator_host id 0 / composer_host id 1; 562-byte `hdf_default.hcb`, sha256 `195a639d…`); `allocator_host` and `composer_host` stay alive and register `allocator_service` and `display_composer_service`. The blob must be placed at the donor's `/chip_prod/etc/hdfconfig/hdf_default.hcb` (and `/system/etc/hdfconfig/`). |
| Core and framework services | Param-gated starts bring up `param_watcher`, `concurrent_task_service`, `accesstoken_service`, `foundation` (SA 4607/401/4606…; it also spawns `installs`) and `appspawn`. After importing five `init-*.cfg` files into `/compat/etc`, init also starts `media_service`, `av_session`, `av_codec_service`, `audio_server` and `audio_host`. |
| GPU / Vulkan | The vendor_dlkm modules `gpucc_kalama`, `coresight`, `msm_performance` and `msm_kgsl` load (`msm_kgsl` is Live in `/proc/modules`; `/dev/kgsl-3d0` is 493:0). With `a740_sqe.fw`, `a740_zap.mbn`, `gmu_gen70200.bin` and `firmware_class.path=/compat/firmware`, RenderService initializes Vulkan: `drawing is opened, gpu type is vulkan`, `UpdateGpuContextCacheSize`, with no "Failed to detect any valid GPUs" error. |
| Display / composer | After creating `/dev/ashmem` (10:127) and `/dev/dma_heap/system` (248:1), `DISP_HDI_COMP v1_5` creates its `SharedMemQueue`, logs `InitDevice succeed`, `OnHotPlug(0,1)`, `screen 0 connected`, creates `HdiScreen screenId 0`; `RSRenderComposer` and `AddComposerClient` succeed, and render_service allocates 1080×2400 buffers (`AllocMem success`, stride 4352, 10,448,896 bytes). Some v1.5 callbacks (refresh/HWC events/HDR capability/display property) still return -2/-1, and `hwdisplay_interfaces_service` / `chipset_vsync_service` are missing. |
| Bootanimation / media | With screen 0 connected, BootAnimation logs `CreateNodeAndSurface BootAnimationNode` / `RSScreenRenderNode::CreateSurface`; HiPlayer/AVCodec create a `video/avc 60fps` decode pipeline and read the boot video. About 10 seconds later playback still stops with `AUD_OUTPUT_ERR-unsupport interface, audio render failed`; the full animation never completes. `snapshot_display` currently exits 255 without producing a JPEG. |
| Desktop, applications, UI | **SceneBoard now starts automatically**: with the prerequisite gate order, `foundation-app-core.json` staged and settingsdata/SceneBoard sandbox dirs pre-created, `com.ohos.sceneboard` (uid 20020024) and `EngineServiceAbility:1` stay alive; WMS logs show session/window creation and ArkCompiler cold-start completion, and most foundation services run (settingsdata, accountmgr, storage, theme/wallpaper/ui, media/av_session/codec, audio_server, render_service, …). A visible desktop is not verified yet: `snapshot_display` recognizes display 0 at 2400×1080 but DMS logs `SCB: SendRequest nullptr` / `GetScreenshot: failed`; `native_screenlock_request` is not staged so unlock is unconnected; only settingsdata/SceneBoard per-bundle sandbox dirs are pre-created, while general BMS per-bundle dir generation and the remaining desktop JSON/helper assets are not automated. |
| Touch, Wi‑Fi, Bluetooth, sensors, camera, audio output, keys, charging, OTA | Not implemented or not verified on fuxi. The only working debug channel is the probe's USB serial COM3, which allows `/busybox`, `chroot /busybox`, donor `param` and `hilog` commands. |

## Current blockers / next steps

- **Audio output**: `audio_server` (SA 3001/3009) and `native_audio_hdi_publisher` start, but the real audio output interface/DSP is not adapted, so bootanimation aborts with the audio-render error. Audio HDI/DSP assets and `/compat/etc/audio` configuration are needed.
- **Desktop stack and verification**: SceneBoard is running, but `snapshot_display` still fails at DMS `SCB: SendRequest nullptr`; `native_screenlock_request` and the wake/unlock chain need staging/verification, and a visible desktop must be confirmed. Bring in the remaining `runtime/compat/graphics` JSON/helpers (location/2902, pasteboard/msdp, Wi‑Fi, full desktop profiles) and automate BMS per-bundle sandbox-dir generation (today only `com.ohos.settingsdata` and `com.ohos.sceneboard` are pre-created).
- **Display HDI completeness**: provide `hwdisplay_interfaces_service` / `chipset_vsync_service`, or implement the missing display composer v1.5 callbacks in the compat VDI.
- **Screen capture**: diagnose why `snapshot_display` exits 255 so frames can be captured from the real display.
- **Peripherals**: touch, Wi‑Fi, Bluetooth, audio, sensors, camera, brightness/keys and charging need fuxi-specific adaptation.
- **CI/build fixes**: the real two-host HCB should be part of the fuxi-stage1 CI bundle, and probe `fuxi_stage_runtime()` needs fixes: `copy_ram_asset()` only permits `/hmos-root/...` targets, so its attempt to copy firmware to `/lib/firmware` actually fails; ashmem/dma_heap/kgsl nodes, log-file precreation, firmware path, init cfg/`foundation-app-core.json`, sandbox directories and the prerequisite gate order currently live in persistent device-side `/graphics/fuxi-extra.sh` + `/graphics/start-native-desktop-v116.sh` (local sources `fuxi-extra-hdf.sh`, `start-native-desktop-fuxi.sh`).

## Partition and boot layout on fuxi

- **Slot A** keeps Xiaomi's official Android 17 (HyperOS 4.0.3.0) and is used to source the official 5.15.197 kernel, vendor_dlkm KGSL modules/firmware and TWRP operations. Userdata is not erased.
- **Slot B** holds repacked HMOS test images made by `tools/repack-fuxi-stage1.py` from the official 5.15.197 `boot.img` template, an `init_boot` entry stub and a `vendor_boot` containing the probe/compat layer. Tests boot it with `fastboot --set-active=b`.
- **A separate 16 GiB `hmos` GPT partition** (`sda34`, ext4) stores the donor `system.img`/`vendor.img`/`sys_prod.img` (loop-mapped read-only lower layers), `/graphics` scripts/assets, GPU modules/firmware, init cfg files and a dedicated `/data`, separate from Android userdata.
- **Boot flow**: the probe initializes USB serial and device nodes from `vendor_boot`, runs `/graphics` scripts (donor-patched libraries, compat binaries, HCB, ashmem/dma_heap/kgsl nodes, firmware, init cfg), then chroots into `/compat/bin/init`. A fuxi autostart script waits for `bootevent.hdf_devmgr.ready` and raises `sheng.debug.start.*` gates for coredeps/media/codec/audio/render/screen/appspawn/bootanim.
- **Recovery/switching**: HMOS serial `reboot-bootloader` → `fastboot --set-active=a` returns to Android. TWRP is the current recovery (`adb reboot recovery`; root recovery shell can mount `sda34` at `/hmos-store`). The iOS 27 line uses RAM-only `fastboot boot` images from the separate `unixnu-fuxi-ios27` repository and does not modify slot B.

## Building and testing

- Compat binaries are built as described in `docs/BUILDING.md` (WSL/CI, `tools/build_current.py --list`); `build-ipc-gki.yml` builds `sheng_hmos_ipc.ko` and `ohos-full-compat.yml` builds the Stage-1 GRL bundles.
- Repack fuxi images with `python tools/repack-fuxi-stage1.py --boot <official 5.15.197 boot.img> --init-boot <init_boot.img> --vendor-boot <vendor_boot.img> --ramdisk-tar <ramdisk.tar.gz> --out <outdir>`; the current local artifact set is `D:\code\_anyhmos\fuxi-hmos-images-nocfi`.
- Serial diagnostics: probe COM3 accepts `cmd <id> <base64(script)>`, runs `/busybox sh -c` in PID1's outer namespace (can `chroot` to `/hmos-root` for donor `param`/`hilog` and can read/write `/graphics`). Host helper: `D:\code\_anyhmos\hmos_cmd.py`.
- **Do not** apply the historical `docs/USERDATA.md` formatting steps to this phone's userdata; fuxi currently uses the separate hmos partition and dedicated `/data`.

## Repository layout

- `compat/`: compatibility-layer sources (IPC/private APIs, bootstrap probe, display VDI, services, …).
- `runtime/`: startup scripts and runtime configs (historical sheng-stage configs are kept; fuxi additionally depends on device-side `/graphics` files generated by the scripts described in `PORTING-FUXI.md`).
- `patches/donor/`: donor-library patch recipes (15 GRL recipes with hash checks).
- `external/`, `tools/`, `tests/`, `analysis/`, `evidence/`: dependencies, build/verification tools and test records.
- `PORTING-FUXI.md`: authoritative fuxi porting log (serial/hilog excerpts, sha256 values, causes of failures and next steps).

## Reporting issues and credits

Include the commit, reproduction steps and logs with private data removed. Historical sources and credits include [AnyHarmonyOS](https://github.com/YiKongk/AnyHarmonyOS), the AnyHarmonyOSNext sheng history and community contributors; see [docs/PROVENANCE.md](docs/PROVENANCE.md). This repository is the fuxi port mainline; it is an experimental community port unaffiliated with Xiaomi or Huawei official device support.
