# fuxi（小米 13，SM8550）适配笔记

本仓库 fork 自 `AnyHarmonyOSNext/anyhmos_xiaomi_sheng`，目标是把 sheng（小米平板 6S Pro 12.4）的
HarmonyOS NEXT 兼容层移植到 fuxi。当前状态：**只有基线调查，还没有任何设备改动**。

## 1. 本机实测（2026-12-19，adb）

| 项 | 值 |
| --- | --- |
| 型号 / board | `2211133C` / `kalama`（SM8550） |
| 系统 | Android 17 / HyperOS 4.0（`CP2A.260605.016`），`ro.mi.os.version.name=OS4.0` |
| 内核 | `5.15.195-MorizukiNeko-260620LTSC`，aarch64（与 sheng 的 5.15.178 GKI 同分支） |
| UFS | `SAMSUNG KLUEG4RHHD-B0G1`（12+256 版） |
| Wi-Fi 芯片 | `ro.hardware.wlan.chip=kiwi_v2`（WCN7850） |
| 面板 | `msm_drm.dsi_display0=qcom,mdss_dsi_m3_38_0c_0a_dsc_cmd`，1080×2400 120 Hz |
| 触摸 | ST FTM5（`fuxi-touch=4` 的探针路径可读到 id `36 40`；Sheng 是 Novatek NT36532E） |
| GPU | Adreno 740 |

分区表（`/dev/block/by-name`，LUN 0 = `sda`，LUN 4 = `sde`）：

```text
super      -> sda31        userdata   -> sda32        unixnu   -> sda33（32 GiB，之前从 userdata 切出来的）
metadata   -> sda17        persist    -> sda18        logfs    -> sda13
boot_a     -> sde14        boot_b     -> sde44
init_boot_a-> sde30        init_boot_b-> sde59
vendor_boot_a -> sde24     vendor_boot_b -> sde54
modem_a    -> sde7         modem_b    -> sde37
bluetooth_a-> sde8         bluetooth_b-> sde38
```

与 sheng 相同：`modem_a = sde7`、`bluetooth_a = sde8`；不同：`userdata` 是 sda32（sheng 是 sda29），
`sda/sde` 的编号整体不一样，脚本里凡是写死 sda29/sde7 之外的分区号的地方都要核对。

## 2. sheng 仓库需要的外部输入（都不在仓库里）

来自 `docs/BUILDING.md`：

- sheng 官方 OS3.0.303.0.WNXCNXM 的匹配内核配置、模块、固件，以及项目使用的 **MatePad Air HarmonyOS donor 链接库**。
- Harmony native SDK `6.0.0.47`、AArch64 Linux GCC/strip、Android Bionic/C++ 链接环境。
- 项目使用的华为 HarmonyOS donor 的 `system`、`vendor`、`sys_prod` 镜像（与自己的 `vendor_dlkm` 一起打成 super）。
  本仓库不含这些专有镜像。
- `external/upstream-sources.json` 记录的上游源码（Mesa/Turnip 等）、libdrm、PAL/OpenSSL 头文件。

对应到 fuxi，要换掉的同样分三块：**fuxi 自己的内核**（5.15.195 的源码/配置/模块与固件）、
**fuxi 的启动三件套**（boot / vendor_boot / init_boot，基于它做最小入口和串口调试）、以及一套
**HarmonyOS donor 镜像**（sheng 用的是 MatePad Air 的；fuxi 也需要一份可用的、和 fuxi 的内核/ABI 能对上的 donor 系统）。

## 3. 硬件替换清单（sheng → fuxi）

| 子系统 | sheng 现状（源码位置） | fuxi 要做的 |
| --- | --- | --- |
| 触控 | `compat/touch/nvt_touch_core.cpp`、`nvt_finger_filter.cpp`（Novatek） | ST FTM5 协议换进来，IHIDL 事件层接口保留；坐标范围 1080×2400 |
| 显示 | `compat/display/composer_vdi.cpp`、`compat/services/sheng_*display*.cpp` | 面板名、分辨率、刷新率（60/120 Hz）、DPU 直出配置 |
| GPU | `external/patches/source--mesa3d.patch`（Turnip） | SM8550 的 Adreno 740 部分通用，主要核对 fuxi 的固件路径/频率 |
| Wi-Fi | `compat/wifi/`、`runtime/compat/graphics/*wifi*` | WCN7850 同款，但固件是本机的（此前已从 `/vendor/firmware_mnt/image/kiwi` 取到 kiwi_v2 的 amss/m3/board 数据），`modem_a` 检查 sde7 在本机成立 |
| 蓝牙 | `compat/bluetooth/`、`runtime/compat/bluetooth-v136/` | QCA 蓝牙，fuxi 固件不同 |
| 音频 | `compat/audio/`、`runtime/audio/` | 双 CS35L41 + WCD9385，ADSP 固件用 fuxi 的 |
| 电池 | `compat/battery/` | PM8550 系列，读法通用但节点名要对 |
| 传感器 | `compat/sensors/` | fuxi 的 SSC/ADSP 通道与校准数据要另采（校准文件不入库） |
| 启动入口 | `compat/bootstrap/hmos_probe_v121.c`、`runtime/` | 按 fuxi 分区号改；userdata=sda32 |

## 4. 现在缺什么才能往下走

1. **HarmonyOS donor 镜像**（华为设备提取的 system/vendor/sys_prod）——手头只有 DevEco 模拟器的 x86
   HarmonyOS 6.0.2 镜像（`D:\Huawei\SDK\system-image`），不能用于真机。
2. **Harmony native SDK 6.0.0.47 + aarch64 Linux GCC + Bionic/C++ 链接环境**——本机没有。
3. **WSL / Linux 构建环境**——本机 WSL 未安装。
4. **fuxi 的 boot/vendor_boot/init_boot 备份**（改机前必须先备好）与 fuxi 的 5.15 内核源码。
5. **fuxi 的 fuxi.dtb / vendor_dlkm** 等本机固件。

没有 1–3 就没法编译任何 compat 库；没有 4 就不能碰设备的三个启动分区。

## 5. 已开始的本机适配（尚未上机验证）

- `compat/display/composer_vdi.cpp`：初始化不再写死 3048×2032，接受 DSI 首选模式并要求宽度为偶数（分屏扫描）；
  fuxi 的 1080×2400@120 可通过模式检查，仍保留 sheng 的 3048×2032 默认。
- `compat/bootstrap/hmos_probe_v121.c`：`ohos.boot.hardware` 改为从 `/proc/bootconfig` 的
  `androidboot.hardware.sku` 推导（sheng 仍为 `sheng`，fuxi 为 `fuxi`），cmdline 与 bootconfig 注入同步。
- `runtime/compat/graphics/mark-boot-success-v135.sh`：内核版本接受 5.15 系列（fuxi 为 5.15.195），
  产品 sku 接受 `sheng` / `fuxi`。
- `.github/workflows/ohos-compat.yml`：修正 OpenHarmony SDK `native/` 解压层级，去掉吞掉构建失败的
  `|| echo`，并缓存 SDK 压缩包；默认目标扩到 19 个无需 donor 库的 compat 目标
  （`bootstrap`、`init-entry`、`display-wake`、`touch-launcher`、`audio-*`、`pd-mapper`、`wifi-*`、
  `storage-*`、服务 launcher、`bluetooth-vendor`），已实际编译通过。

### 第二轮（2026-12-26）

- **donor 库链接集已就绪**：`XRC111/fuxi-donor-libs`（私有仓库）release `grl-link-v1` 里放了
  `donor-link.tar.gz`（约 5 MB，sha256 `35a8395b…`），包含从 GRL-AL10D `system.img`/`vendor.img` 提取的
  8 个链接库（`libhdi`、`libhdi_base`、`libutils`、`libipc_single`、`libipc_common`、OHOS `libc++.so`、
  `libcrypto_openssl.z.so`、`libhukssdk.z.so`）、蓝牙 `libbluetooth_hci_stub_1.0.z.so`，以及来自 Android
  NDK r28c 的 bionic `libc.so`/`libdl.so`/`libc++_shared.so`。其中 OHOS `libc++.so` 的 sha256 与 sheng
  `external/dependency-records/build-report.json` 里 `rom_cpp_sha256` **完全一致**（`e240c077…`），
  说明 donor 的 C++ 运行时与 sheng 构建时是同一份。
- **13 条 GRL 重定位配方全部通过官方工具校验**：补齐 JSON 的 `name` 字段后，用
  `tools/apply_guarded_elf_patch.py` 对 GRL 原库打补丁，`ok=13 fail=0`（每条都同时校验输入全文件 sha256、
  每段 before 字节、输出全文件 sha256）。剩余 4 条（`libaudio_policy_client`、`libdevicestatus_service`、
  `libmemmgrservice`、`libwifi_sdk`）仍未锚定。
- **新增 `ohos-full-compat` workflow**：在 `ubuntu-24.04` 上补齐公开输入（SDK 6.0 native、上游
  9 个仓库、`arpal-lx` PAL 头、`clang-r450784e` libc++ 头、静态 `libdrm.a` 交叉编译）和私有 donor
  链接包（通过 `DONOR_TOKEN` 拉取），逐个独立构建 `build_current.py` 全部目标，上传所有产物和
  `full-build-report.json`。
- **本机内存确认**：本机为 **8+256**（8 GiB RAM + 256 GB UFS，`sda33` 32 GiB `unixnu` 分区）。
- **关于内核与分区（尚未在本机运行）**：sheng 的 `hmos-probe` 直接从 `super` 映射名为
  `system`/`vendor`/`sys_prod` 的逻辑分区并挂载 `/hmos/*`，`init-userdata-ext4.sh` 挂载整个 `userdata`
  分区为 `/hmos-root/data`。在 fuxi 上直接跑会碰安卓的 `super` 和 `userdata`。后续 fuxi 专用引导需要
  改为从 `unixnu` 分区（ext4）上的 EROFS 镜像文件走 **loop 挂载** donor `system`/`vendor`/`sys_prod`，
  并把 HarmonyOS 的 `/data` 指向 `unixnu` 上的目录或该分区本身，做到不动安卓 `super` 和 `userdata`。

仍然待做：ST FTM5 触摸协议接入（sheng 为 Novatek `nvt_touch_core.cpp`）、`libdrm`/其余目标编译收尾、
基于 loop 镜像而非 `super` 的 fuxi 专用 `hmos-probe` 与 `userdata` 挂载脚本改造、`vendor_boot`/`init_boot`
打包（先用 `fastboot boot` 内存启动验证），以及 `sheng_hmos_ipc.ko` 与目标内核的匹配验证（现有模块按
GKI `5.15.178-android13-8` 严格编译并核对了 `vmlinux.symvers` CRC；本机当前跑的是自定义 `5.15.195-MorizukiNeko`）。
