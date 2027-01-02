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
- **15 条 GRL 重定位配方（后续已补至 15 条，见第三轮结果）通过官方工具校验**：补齐 JSON 的 `name` 字段后，用
  `tools/apply_guarded_elf_patch.py` 对 GRL 原库打补丁，`ok=15 fail=0`（每条都同时校验输入全文件 sha256、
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

### 第三轮验证结果（2026-12-26，CI `ohos-full-compat` #9 通过）

- **`build_current.py` 全部目标 46/46 编译链接通过**（此前为 19/46）。新增通过的包括：
  `composer`（`libdisplay_composer_vdi_impl.z.so`，链接静态 `libdrm.a`）、`allocator`、
  `touch`（`sheng_thp_bridge`）、`account-hmac`、`database`（`libdbkeys.so`）、`battery-publisher`、
  `bluetooth-publisher`、`bluetooth-bridge/identity/initialize`、`pal-server`、`batterysecret-process`、
  `boot-vulkan`、`surface-post`、`display-mode` 及各契约测试程序，以及新增目标 `bootstrap-fuxi`（46 个目标）。
  产物下载：run `51962808433` 的 `ohos-full-build` artifact（含 `work/full-build-report.json`）。
  CI 的 `build_full_matrix.py` 在任一目标失败时返回非零，不会掩盖失败。
- **fuxi 专用 loop-root 引导已加入并编译通过**：`bootstrap-fuxi`（`SHENG_FUXI_LOOP_ROOT`）编译
  `hmos_probe_v121.c` 为 `fuxi-hmos-probe`（打包时放入 ramdisk `sheng-compat-v118/hmos-probe`，沿用
  `init_entry.c` 的固定路径）。与 sheng 原版 `hmos-probe` 的区别：
  - 只挂载 `by-name/unixnu` 到 `/hmos-store`（要求已是 ext4，从不自动格式化）；持久日志写到
    `/hmos-store/logs`（不碰安卓 `metadata` 分区）；
  - 完全不读 `/dev/block/by-name/super`、不创建 dm-linear 映射；改用 loop 只读挂载
    `/hmos-store/images/{system,vendor,sys_prod,preload}.img`（donor 原始 EROFS 镜像，保留原文件 sha256）到 `/hmos/<part>`；
  - 未挂载的可选层（`vendor_dlkm`、`preload`）留普通目录而不报错；`hmos_root` 中 `init-userdata-ext4.sh`
    换成 `init-data-fuxi.sh`（把 `/hmos-store/data` 目录 bind 到 `/hmos-root/data`，绝不挂载安卓 `userdata`）。
  - 非 `SHENG_FUXI_LOOP_ROOT` 编译出的 sheng `bootstrap` 行为保持不变。

**下一步仍要做（按依赖顺序）**
1. 准备 `unixnu` 的 ext4 文件系统（需手机连接确认当前 `sda33` 内容并决定是否格式化），放入 GRL donor 的
   `system.img`、`vendor.img`、`sys_prod.img`（以及可选 `preload.img`）。
2. GRL 运行期脚本集：`runtime/compat/graphics/apply-*.sh` 里硬编码了 GEM-W00 donor 和 v126 Turnip/Zink 的
   **全文件 SHA-256 锁**（如 `apply-compat-paths.sh` 校验 GEM 的 `init` sha 与 GEM 偏移 36827，`libvulkan.so` 偏移
   94581 等），在 GRL 上会直接 `INPUT_MISMATCH` 退出。需要用我们已验证的 GRL 配方（13/17 已通过
   `apply_guarded_elf_patch.py`）生成 GRL 版本的替换脚本，并处理剩余 4 条未锚定配方。
3. GPU 用户态（Turnip/Zink `libvulkan_freedreno.so`、`zink-runtime`、`libEGL_impl`）尚未构建（`external/patches/source--mesa3d.patch`
   基于公开 `openharmony/third_party_mesa3d`）。
   触摸桥接已新增 `touch-fuxi`（`compat/touch/evdev_bridge.c` → `fuxi-evdev-bridge`，静态 musl，47/47 目标 CI #14 通过）：
   直接读取 fuxi ST FTM5 内核驱动的标准 Linux evdev 多点触摸（不依赖 sheng `/dev/xiaomi-touch` 私有 mmap/Novatek 原始帧），
   通过 uinput 创建 `Fuxi Compat Touchscreen` 节点并 `chown 6696` 发布到 `/hmos-root/dev/input` 供 OHOS MMI 使用；
   支持环境变量 `FUXI_TOUCH_OUT_XMAX/OUT_YMAX/FLIP_Y/SWAP_XY` 在设备上直接调坐标缩放与方向。尚未上机实测。
4. 内核 IPC 模块 `sheng_hmos_ipc.ko` 与目标内核匹配：现有模块严格按 GKI `5.15.178-android13-8`
   （`kernel.config` + Google `vmlinux.symvers` CRC 全部核对通过、含 `__cfi_check`）编译；本机当前跑自定义
   `5.15.195-MorizukiNeko`（`MODVERSIONS=y`、`CFI_CLANG=y`、`EROFS_FS=y`）。首次上机先做模块加载测试与串口日志检查，
   CRC/CFI 不兼容时再针对实际内核源码重编 `.ko`。
5. `init_boot`（最小 `init`）+ `vendor_boot`（含 `/sheng-compat-v118/`、`graphics/`、donor 补丁库、`hmos-ipc.ko`）打包，
   先用 `fastboot boot` 内存启动验证，不刷 boot 分区。
### 专用 `hmos` GPT 分区存储（`sda34`，替代原先占用 `unixnu`/`sda33`）

- 原因：32 GiB 的 `sda33`（`unixnu`）已用于 iOS `SHNGROOT` 根盘与持久 Data 存储，不能格式化占用；而 Android `userdata`（`sda32`）底层是 TEE 托管密钥的 dm-crypt（`wrappedkey_v0`），只能在已解密的 TWRP 中离线缩容，不能在普通引导内存盘里直接对块设备缩。
- 在 TWRP（已自动解开 dm-crypt）中卸载 `/sdcard` 与 `/data`，用 `resize.f2fs -s -t <target>` 将 `userdata` f2fs 从 `50,350,784` 个 4K 块安全缩到 **`46,156,480`** 个 4K 块（缩后 `fsck.f2fs -a` 报 `No error was reported`，有效块数不变）。
- GPT 修改（主/备表同步、CRC32 重算并回读逐字节校验）：
  - `userdata`（#32）：起始 `3110976` 不变，`last_lba` 改为 `49267455`（GUID 与属性不变），大小 176.1 GiB；
  - `unixnu`（#33）：完全不变（`53461760..61850367`，32 GiB 留给 iOS）；
  - 新建 **`hmos`（#34）**：`49267456..53461759`（正好 **16.000 GiB**），Linux 类型 GUID，`mkfs.ext4` 格式化。
- Stage-1 代码变更（仅 `SHENG_FUXI_LOOP_ROOT`）：`fuxi_mount_store()` 改挂 `/dev/block/by-name/hmos`；`init-data-fuxi.sh` 的 backing 分区检查与 `userdata` 设备软链接也同步指向 `hmos`。TWRP 里把 `donor` 的 `system.img`/`vendor.img`/`sys_prod.img` 推到该分区 `/images/`（逐个设备端 SHA-256 校验），`graphics/` 来自 `15602a0` 之后新构建的 CI 产物。

### 2027-01-02 独立 `hmos` 分区上机复测：Stage-1 到达 HarmonyOS 原生 init 核心启动

- 环境：手机经官方 `fuxi-ota`（HyperOS 4.0.3.0 / Android 17）保留数据刷机后恢复正常开机（`/data` 数据完好、KernelSU root 可用）；随后在 TWRP 中重新把 `userdata` f2fs 缩到 `46,156,480` 个 4K 块（`fsck.f2fs -a`：`No error was reported`），写回带 `hmos`（#34，49267456..53461759，16 GiB）的 GPT 并逐字节读回校验。`hmos` 分区格式化 ext4，`system/vendor/sys_prod` 三个 donor 镜像（设备端 SHA-256 全匹配）、`graphics/`（`MANIFEST.sha256` 69 项全 OK）、`stock-gpu-firmware/` 三个固件均已就位。
- **Bug 1（已修）：`init-data-fuxi.sh` 使用了 Stage-1 静态 busybox 里不存在的 applet。** 日志显示 `blkid: applet not found` → 脚本 `exit 61` → `HMOS root preparation failed: File exists; HOLD`。Stage-1 的 busybox 1.35.0 applet 表没有 `blkid`，也没有 `mountpoint`。修复：用 `$B hexdump -v -s 1080 -n 2 -e '1/1 "%02x"' "$U"` 读取 ext4 超级块魔数（须为 `53ef`）替代 `blkid`；用 `$B grep -q ' /hmos-store ext4 ' /proc/mounts` 替代 `mountpoint -q`（probe 挂载行确为 `/dev/block/by-name/hmos /hmos-store ext4 rw,nosuid,nodev,noatime 0 0`）。
- **Bug 2（已修）：`stage-compat-binaries.sh` 把 `/compat/bin/init` 覆盖回了 init_entry 桩。** `tools/donor-adapt/build-grl-stage1.py` 把 compat 构建目录里所有 ELF（含 66,816 字节的 `init`，sha256 `4785fb33…`，与 `init_boot/init` 即 `init_entry.c` 完全相同）都放进 `compat-built/`；`apply-grl-recipes.sh` 先把 `donor-patched/init`（824,760 字节，真正的 HarmonyOS init）拷到 `/hmos-root/compat/bin/init`，随后 `stage-compat-binaries.sh` 又用 `compat-built/init` 覆盖它。PID 1 在 chroot 后 exec `/compat/bin/init` 实际跑的是 init_entry，在 `/hmos-root` 里找不到 `/sheng-compat-v118/*` 别名表，打印 `SHENG_VENDOR_ENTRY_V118_FAILED: retain PID1 for recovery` 并停住。修复：生成器在收集 `compat_records` 时跳过 `init`（`/compat/bin/init` 只归 `donor-patched/init`）。
- **验证结果（串口 COM3，`D:\code\_anyhmos\hmos_1ddf831_serial\COM3_run3_harmony_init.log`）**：`HMOS_FUXI_STORE_DATA_READY device=/dev/block/sda34` → `apply-grl-recipes.sh rc=0` → `STAGE_COMPAT_BINARIES_DONE staged=47 skipped=0` → `TURNIP_STAGED` → `FUXI_EXTRA_TOUCH_STARTED` → `FUXI stage-1 runtime staged; /compat/bin/init ready for donor init handoff` → `AUTOSTART bootstrap child=…` → `execve /compat/bin/init` 成功 → HarmonyOS 原生 init 输出 `HMOS_BRIDGE_PRE_INIT` / `HMOS_BRIDGE_INIT` / `HMOS_BRIDGE_POST_INIT` / **`HMOS_CORE_START_DONE`**；`bootfail` 开始为 `hdf_devmgr`、`param_watcher`、`render_service`、`foundation`、`bootanimation`、`accountmgr`、`appspawn`、`huks_service` 等服务计时。SELinux 保持 permissive；`access_token` 的 SPM 注册因内核缺少对应导出返回 `-2`（预期）。
- **当前阻塞**：`HMOS_CORE_START_DONE` 之后 `samgr`（System Ability Manager）启动输出 `SAMGR: set context fail!`、`SAMGR: JoinWorkThread error, samgr main exit!` 并以 status=11 退出（`PTRACED EXIT event pid=575 status=11`）。根因是 stock Jianke `5.15.194-Jianke-d2u8` 内核没有 `sheng_hmos_ipc` 所需导出，`sheng_hmos_ipc.ko` 加载失败（`IPC LOAD result=-1 errno=2`），OHOS binder IPC 不可用；下一阶段需要针对该内核重编 `sheng_hmos_ipc.ko` 或补齐内核导出。
