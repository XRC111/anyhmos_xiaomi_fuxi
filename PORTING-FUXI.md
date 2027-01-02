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


### 2027-01-02 后续：__nocfi 包装修复 kCFI 调用（commit 9ecb317，待上机实测）

- 4d0fd91 的 runtime API 表在真机上已验证：SHENG_IPC using runtime kallsyms API table (module parameters a0..a19)、20 个地址全部通过、private-api-end ret=0、两个 tracepoint hook 注册完成、ccess_token_id 初始化成功，随后日志停在 SHENG_IPC binder-begin，手机每 ~25 秒重启一次（4 次启动都在同一位置，无 kCFI/panic 栈）。判断是 CONFIG_CFI_CLANG 拦截了经 kallsyms 原始地址进行函数指针调用的 inder_alloc_shrinker_init() -> list_lru_init -> __list_lru_init 等入口。
- **修复（commit 9ecb3177a1b72c3c45b14ec227285478e2421de7）**：
  - compat/ipc/private_api.h：17 个函数指针宏改为调用带 __nocfi 属性的 ce5_call_* 包装函数（#define foo ace5_call_foo）；__wake_up_pollfree、list_lru_count_node、list_lru_walk_node 保留原符号（头文件内联会按原名调用）。
  - compat/ipc/private_api.c：实现 17 个 __nocfi 包装函数，内部仍通过 ce5_api_* 调用真实内核函数；上述 3 个同名 wrapper 也标为 __nocfi。
- **CI**：uild-ipc-gki run 53254939451 成功，产物 sheng_hmos_ipc.ko 3,275,640 字节，sha256 60bd11caa4b51a9127f5757bdb2a2a22f8e11ca175b9ab1b36f83835bfbb5b0d；module-symbols.txt 含 17 个 ce5_call_*，modinfo 仍有 0..a19 参数。probe 未变（uxi-stage1-bundles 仍是 ci_4d0fd91 的 b5be6e18…），因此 ohos-full-compat 无需重跑。
- **镜像已就绪**：D:\code\_anyhmos\build_nocfi_ramdisk.py 用 9ecb317 的模块替换 ramdisk 中的 endor_boot/sheng-compat-v118/hmos-ipc.ko（probe 保持 b5be6e18…），再用 	ools/repack-fuxi-stage1.py 以官方 5.15.197 内核模板重打包到 D:\code\_anyhmos\fuxi-hmos-images-nocfi\：
  - oot.img 47,648,768 字节 sha256 6726d30b014fbbf59c2f39e3e71e3bab932500f03bed8bd5c15d0e171071fe54（官方模板，未改）
  - init_boot.img 3,280,896 字节 sha256 554d55493a3e66a038328c9ec2c06c80fad1d14b9da27f409a5f89540b434cad
  - endor_boot.img 43,229,184 字节 sha256 6a9de37128d012ede20036c2cb80285de768fd0214cbf5516189b9921bab59e（含新模块）
- **状态（尚未上机）**：手机当时正在 iOS 27 线上测试（Wi‑Fi 修复与安装器验证）。下一步：经 SXNU1 
eboot-fastboot 进入 fastboot，刷入 slot B 的 oot_b/init_boot_b/endor_boot_b 与 permissive bmeta_ab，set_active b，起 COM3 串口采集后 astboot reboot；重点观察 SHENG_IPC binder-end ret=0、ACE5_TOKEN: real token device ... registered、HMOS_CORE_START_DONE、SAMGR 与 UI。若仍重启，再据串口 kCFI trap / panic 定位下一个函数。测完用 COM3 
eboot-bootloader + astboot --set-active=a 回 Android，或再次 astboot boot 启动 iOS RAM 镜像。


### 2027-01-02 上机实测（官方 5.15.197 + 9ecb317 __nocfi IPC）

- **启动结果（COM3，hmos_nocfi_serial/COM3.log）**：串口出现 `SHENG_IPC binder-end ret=0`，随后 `ACE5_TOKEN: real token device and isolated Harmony Binder driver registered`、`user-loader result=0 errno=0`，PID1 正常进入 donor init；`HMOS_BRIDGE_PRE_INIT/INIT/POST_INIT` → `HMOS_CORE_START_DONE`。`samgr`(596) `set samgr ready ret : succeed`、`insert SA:5100_2` 并稳定在 `binder_thread_read`，不再重启。stock 官方内核上的 kCFI 调用问题确认由 9ecb317 的 `__nocfi` wrapper 解决。
- **探针串口命令通道可用**：probe `cmd <id> <base64(script)>` 在 PID1 外层命名空间 fork `/busybox sh -c`（60 s 超时），可 `chroot /hmos-root` 运行 donor 的 `param`/`hilog`，也可直接写 `/graphics`（hmos ext4 rw）。本机脚本 `D:\code\_anyhmos\hmos_cmd.py`。用它确认 init 并未卡死：`post-init` 完成后进入参数门控；fuxi Stage-1 的自动脚本是 389 字节 `FUXI_STAGE1_STARTER` 桩（`tools/donor-adapt/build-grl-stage1.py` 生成），不会设置 `sheng.debug.start.*`，所以默认只有 samgr/hdf_devmgr。
- **HDF graphics host 配置是必需缺失项**：`hdf_devmgr` 日志 `attribute_manager: failed to get config file path` → `HdfAttributeManagerGetHostList: get hdf manager node is null` → allocator_host/composer_host `Attach device host ... status -1` 退出 255。OpenHarmony `adapter/uhdf2/shared/src/hcb_config_entry.c` 显示默认找 `/vendor/etc/hdfconfig/hdf_default.hcb` 与 `/chip_prod/etc/hdfconfig/hdf_default.hcb`；本 donor 的 `hdf_devmgr` 的 strings 有 `/vendor/etc/hdfconfig`、`/system/etc/hdfconfig`、`/chip_prod/etc/hdfconfig`。实测只放 `/system/etc/hdfconfig/hdf_default.hcb` 仍报 `failed to get config file path`；同时放进 `/chip_prod/etc/hdfconfig/hdf_default.hcb` 后启动日志变为 `CheckHcsBlobLength: the blobLength: 562`、`hdf device host allocator_host 0 start`、`composer_host 1 start`、`Attach device host dispatch finish, status is 0`，两台 host 常驻并注册 `allocator_service`/`display_composer_service`，`bootevent.composer_host.ready` 置位（推断该 donor 构建的 HDF_CONFIG_DIR 为 `/chip_prod/etc/hdfconfig`）。
  - HCB 按 git 历史 `e3bf0ac:tools/configs/sheng-graphics-v116.hcs` 精简为两主机：allocator_host(id 0) → `liballocator_driver_1.0.z.so`/`allocator_service`；composer_host(id 1) → `libdisplay_composer_driver_1.0.z.so`/`display_composer_service`。用本机 MSVC 从 OpenHarmony `drivers_hdf_core` 的 hc-gen 0.7 源码编译出 `hc-gen.exe`，生成 562 字节 `hdf_default.hcb`，sha256 `195a639dc5391310b9605b3af6af05ee5f8b5cd7bc9c300714665472235dc1ac`。Windows 编译要补：`src/option.cpp` 的最小 getopt、`src/file.cpp` 在 `_WIN32` 用 `_fullpath`、`src/lexer.cpp` 用 `read/gcount` 代替对普通 ifstream 返回 0 的 `readsome`、链接 `/STACK:8388608`（Lexer 有 1 MiB 栈上 buffer）。
  - 设备端暂存在 `/graphics/fuxi-hdf-graphics.hcb`，并用 `/graphics/fuxi-extra.sh` 在 init 前复制到 `/hmos-root/system/etc/hdfconfig/hdf_default.hcb` 和 `/hmos-root/chip_prod/etc/hdfconfig/hdf_default.hcb`（本地副本 `D:\code\_anyhmos\fuxi-extra-hdf.sh`、`deploy_hcb.py`）。这属于运行中设备的临时持久化；正式修复需让 CI 的 fuxi-stage1 bundle 带真实 HCB 并由 probe `fuxi_stage_runtime()` 在 chroot 前复制。
- **参数门控逐级实测（`chroot /hmos-root /system/bin/param set`）**：
  - `sheng.debug.start.coredeps=true` → `param_watcher`(1101)、`concurrent_task_service`(1000，发布 SA1912)、`accesstoken_service`(3020) 常驻，`param` 命令可正常读写。
  - `sheng.debug.start.render=true` → 首次 `/compat/bin/native_render_launcher` 退出码 2，因为 `compat/services/native_render_launcher.c` 必须先 `open("/data/local/tmp/sheng-render-stderr.txt", O_WRONLY|O_APPEND)`，Stage-1 没有创建；手动创建 `sheng-render-stderr.txt`/`sheng-mesa.txt`（uid/gid 1003 graphics，0600）后重触发，`render_service`(752) 常驻，stderr 记录 `RENDER_NATIVE_LAUNCH uid=1003 gid=1000` 与 3 条 `SHENG_POST_V2_REGISTER`（`/compat/lib64/libsheng_surface_diagnostic.so` 生效）。
  - `sheng.debug.start.screen=true` → `/system/bin/sa_main /system/profile/foundation.json`(796) 常驻，发布 SA 4607/401/4606 等并拉起 `installs`(811)；`sheng.debug.start.appspawn=true` → `appspawn`(1055) 常驻并置 `bootevent.appspawn.started`（日志有 `App enable -1`、sandbox config 缺失告警，属非致命）。
  - `sheng.debug.start.bootanim=true` → 首次 `/compat/bin/bootanimation-launcher` 退出码 2，因为它 exec `/compat/bin/bootanimation-real`，而 Stage-1 包未带这个文件（旧 sheng 参考流程由 graphics_ram_root 从 /graphics/bootanimation-real 复制）；把 donor `/system/bin/bootanimation` 临时复制到 `/hmos-root/compat/bin/bootanimation-real` 并准备 `/data/local/tmp/sheng-graphics/bootanimation-adapter.log`(uid 1003) 后，进程 2144 常驻（`{bootanimation-r} bootanimation`，adapter 日志 `SHENG_LAUNCH uid=1003 euid=1003 pid=2144`）。该临时复制在重启后丢失。
- **显示/GPU 下一阻塞**：
  - bootanimation hilog：`GetConnectToRenderMap start waiting for 1 screens with 10s timeout` → `TIMEOUT Expected: 1, but got: 0` → `BootCompatibleDisplayStrategy::No screen connected` → `boot animation is end`。
  - allocator_host：`AllocMem width=512 height=512 ... AllocMem heap open errno=2 ... AllocMem failed ec=-1`；chroot 缺 `/dev/dma_heap/system`（probe fuxi_stage_runtime 只建 kgsl/dri 节点）。手动 `mknod /hmos-root/dev/dma_heap/system c 248 1`（外层 `/sys/class/dma_heap/system` 为 248:1）后仍 0 screens。
  - 清 hilog 后重启 render_service，抓到根因：`hdi_servmgr_client: get hdi service hwdisplay_interfaces_service failed, -1`（缺华为 panel 信息的 HDI host，两主机 HCB 不含它）以及 `VulkanLoader: setup_loader_term_phys_devs: Failed to detect any valid GPUs in the current config` → `vkEnumeratePhysicalDevices failed` → `Failed to select physical device`（Turnip Vulkan 找不到 Adreno/KGSL，`RSMainThread: drawing is opened, gpu type is vulkan`）。
  - 内核侧：`/proc/modules` 无 kgsl，`/proc/misc` 无 kgsl，`/sys/class/kgsl` 不存在，`/sys/devices/platform/soc/3d00000.qcom,kgsl-3d0` 状态 `waiting_for_supplier`；initramfs `/lib/modules/modules.dep` 有 `gpucc-kalama.ko`/`msm_drm.ko`，但 `modules.load` 未加载 gpucc-kalama（`/sys/module` 无 gpucc），`/lib/modules` 目录里没有 kgsl 模块（stock Android 的 KGSL 应在 vendor_dlkm，GKI vendor_boot ramdisk 只有第一阶段模块）。`fuxi-turnip-probe` 的日志 `FUXI_TURNIP_PROBE_DLOPEN_FAIL ... Dynamic loading not supported` 是它被以静态程序在 chroot 外直接运行所致，不代表 chroot 内 Vulkan loader 无法 dlopen。
  - 手动把旧 sheng 参考脚本 `apply-rosen-handle.sh`/`apply-render-usage.sh`/`apply-rs-commit-sync-v1.sh` 的三处 dd 补丁打到运行中 `/compat/lib64/librender_service_base.z.so` 并重启 render_service 后仍是 0 screens。注意：fuxi 的 `/system/lib64/librender_service_base.z.so` 已被 donor-patched recipe 预补丁，base sha256 为 `f5a160f6a28e3b073fdec71d53175af8563a439c94e992d38ddc5a769b9a26a7`，与参考脚本期望的输入 `0a699e23…`/`d423413e…` 不同；补后得到 `c855103bef3355331ac4c4af5fadd5b9dd70bd1aeac4d461556f8ae4d37babfb`，不是参考脚本期望 `528f0700…`。因此这些历史补丁能否用于 fuxi 需等 CI 生成匹配资产后再验证，不能把当前结果当作补丁有效。
- **下一步**：从真实 Android 的 vendor_dlkm（或 slot A `/vendor_dlkm/lib/modules`）取得与官方 5.15.197 匹配的 `msm_kgsl.ko` 及依赖，先加载 `gpucc-kalama.ko` 再加载 KGSL，确认 `/dev/kgsl-3d0` 出现并让 Turnip/RenderService 识别 GPU；同时补 `/dev/dma_heap/system`（probe 从 `/sys/class/dma_heap/system` 建节点）。之后若仍缺 `hwdisplay_interfaces_service`，再评估是否需要在 HCB 里加入或本地实现 display panel 信息 HDI。工程侧还应把真实 HCB 纳入 fuxi-stage1 CI 与 probe 的 chroot 前复制流程。


### 2027-01-02 GPU/显示线实测（Android 17 4.0.3 的 5.15.197 内核 + vendor_dlkm KGSL）

- **设备侧持久化自动流程**（`/graphics`，由 probe `fuxi_stage_runtime()` 在 init 前依次执行 `apply-grl-recipes.sh`、`stage-compat-binaries.sh`、`fuxi-extra.sh`）：
  - `/graphics/fuxi-hdf-graphics.hcb`（562 B，sha256 `195a639d…`，两主机 allocator_host/composer_host）由 `fuxi-extra.sh` 复制到 `/hmos-root/system/etc/hdfconfig/hdf_default.hcb` 与 `/hmos-root/chip_prod/etc/hdfconfig/hdf_default.hcb`。
  - `/graphics/kgsl-modules/`：从本机 Android 17（OS4.0.3.0）`super.img.zst` 的 `vendor_dlkm_a`（EROFS，`fsck.erofs --extract`）取出的 `msm_kgsl.ko`(2,894,392 B, sha256 `c717916e7d1f6354a9157ef50d6b77a54bdbc516ebf83f6af49d55a7a07fc76a`，与 TWRP 读到的手机 slot A `dm-4 vendor_dlkm_a` 内模块哈希一致)、`gpucc-kalama.ko`、`msm_performance.ko`、`coresight.ko`、`qcom_va_minidump.ko`，以及 ZAP 镜像 `a740_zap.mbn`（12,088 B，sha256 `4fd56fefa82c82a677b6ce09f24368cba47ed1b110d38860196787fb85cc17b4`，来源 `ianchb/sheng-firmware` 的 `qcom/sm8550/sheng/a740_zap.mbn`，sha256 与 UniXNU `scripts/data/adreno-inputs.json` 一致）。模块 `vermagic` 字符串是 `5.15.78 SMP preempt mod_unload modversions aarch64`，但在当前官方 5.15.197 内核 `finit_module`/busybox insmod 全部 rc=0 并 Live（matching stock GKI KMI；见 `/proc/modules`：`msm_kgsl 1957888 ... Live`、`msm_performance 49152 1 msm_kgsl,[permanent]`、`coresight 102400 1 msm_kgsl`、`gpucc_kalama 28672 7 -`）。加载顺序：gpucc-kalama → coresight → msm_performance → msm_kgsl（qcom_va_minidump 已由 msm_drm 加载）。
  - KGSL 加载后 sysfs `/sys/class/kgsl/kgsl-3d0/dev` = `493:0`，`fuxi-extra.sh` 建 `/hmos-root/dev/kgsl-3d0`(c 493 0, 0666)（此前 probe 的 fuxi_stage_runtime 只尝试 `/sys/class/misc/kgsl-3d0/dev`，不存在，所以节点缺失）。
  - 固件：`/stock-gpu-firmware` 有 `a740_sqe.fw`(76724 B)、`a740_zap.mdt`、`gmu_gen70200.bin`，但 probe 的 `copy_ram_asset()` 只允许写 `/hmos-root/...`，fuxi 分支把它复制到外层 `/lib/firmware` 时返回 EINVAL，所以一直为空；且 Linux 固件查找按 render_service 进程根的 `/compat/firmware` 生效。`fuxi-extra.sh` 现在把三文件 + `a740_zap.mbn` 复制到 `/hmos-root/compat/firmware/` 并把 `/sys/module/firmware_class/parameters/path` 设为 `/compat/firmware`。Android 17 4.0.3 `vendor_a/firmware` 里另有 `a740_zap.mdt/.b00/.b01/.b02/.elf`；驱动实际请求名是 `a740_sqe.fw` 与 `a740_zap.mbn`。
  - `/hmos-root/dev/ashmem`：从 `/sys/class/misc/ashmem/dev` 读到 `10:127`，`fuxi-extra.sh` 建 c 10 127 0666。`/hmos-root/dev/dma_heap/system` 从 sysfs 建（248:1）。
  - `/graphics/fuxi-init-cfg/`：5 个导入 cfg（`init-desktop-services.cfg`、`init-hardware-v116.cfg`、`init-wifi-v116.cfg`、`init-platform-v116.cfg`、`init-bluetooth-v136.cfg`）由 `fuxi-extra.sh` 在 init 前复制到 `/hmos-root/compat/etc/`。这样 init 加载 media_service / av_session / av_codec_service / audio_server / audio_host 等 donor 服务定义。
  - `/graphics/start-native-desktop-v116.sh`：替换了 Stage-1 的 389 B 桩，一个精简 fuxi 自动门控脚本（本地源 `D:\\code\\_anyhmos\\start-native-desktop-fuxi.sh`）：循环等待 `param get bootevent.hdf_devmgr.ready`=true（实测 uptime 12.8 s 开始，i=38 等到 ~51 s），随后依次 `sheng.debug.start.coredeps=true`(sleep3)→`media=true`(3)→`codec=true`(3)→`audio=true`(4)→`render=true`(4)→`screen=true`(4)→`appspawn=true`(2)→`bootanim=true`；输出写入 `/hmos-root/data/local/tmp/v116-autostart.txt`。实测一次启动后 `media_service`(871)、`av_codec_service`(902)、`render_service`(916)、`foundation`(979)、`appspawn`(1087)、`bootanimation`(1102) 全部由 init 自动拉起；`v116-autostart.txt` 末尾 `AUTOSTART_FUXI_GATES_SET uptime=72.02`。
  - `fuxi-extra.sh` 还创建 `native_render_launcher`/`native_audio_service_launcher` 必需的追加日志：`/data/local/tmp/sheng-render-stderr.txt`、`sheng-mesa.txt`(1003:1003 0600)；`sheng-audio-server.txt`(1041:1000 0600)、`sheng-audio-host.txt`(3127:3127 0600)；以及把 donor `/system/bin/bootanimation` 复制为 `/compat/bin/bootanimation-real`、准备 `/data/local/tmp/sheng-graphics/bootanimation-adapter.log`(1003:1003 0600)。缺日志时三个 launcher 均会直接 `return 2`（实测 exit 512/2）。
- **GPU/Vulkan 实测**：KGSL+固件补齐后重新启动 render_service（PID 916/1148），hilog `render_service/skia: InitVulkanContextForUniRender::0`、`VulkanProcTable OpenLibararyHandle: dlopen libvulkan.so`，不再出现 `VulkanLoader: setup_loader_term_phys_devs: Failed to detect any valid GPUs` / `vkEnumeratePhysicalDevices failed`，`RSMainThread: PrintCurrentStatus: drawing is opened, gpu type is vulkan`、`UpdateGpuContextCacheSize, gpu cache size: 524288000 Bytes`。即 Turnip Vulkan 通过 `/dev/kgsl-3d0` 识别到 Adreno 740。
- **显示合成链路实测**（补 `/dev/ashmem` 后，未打旧 sheng `apply-rosen-handle/render-usage/rs-commit-sync` 字节补丁的本轮启动）：
  - `DISP_HDI_COMP: Create: hdi v1_5 start/end` → `create SharedMemQueue, count=32768, size=131100` → `smq init succ` → `DISP_CMD: Init: Init request_[4294967295] done` → `DisplayComposerHdiImpl: CheckEnableParallel 1` → `Composer: InitDevice: Init device succeed`。
  - `DISP_HDI_COMP: OnHotPlug(0, 1)` → `Composer: OnHdiBackendHotPlugEvent: HotPlugEvent, screenId is 0, connected is 1` → `OHOS::RS: OnHotPlugEvent: screen 0is connected, event has been saved` → `Composer: HdiScreen: Create screen, screenId is 0` → `Composer: Init: Init hdiScreen succeed` → `ComposerManager: OnScreenConnected screenId:0` → `RSRenderComposer: CreateAndInitComposer screenId:0` → `RSComposerClientManager: AddComposerClient rsComposerClient[1]`。之前 `Init: Failed to register OnHotPlug Func to composer`、`IDisplayComposerInterface::Get return nullptr`、`DisplayCmdRequester init failed`、`failed to create ashmem` 全部消失。
  - 仍有 HDI 版本差：`display_composer_proxy: RegRefreshCallback_ failed -2` / `RegHwcEventCallback_ failed -1` / `GetHDRCapabilityInfos_ failed -2` / `GetDisplayProperty_`, `GetDisplayConnectionType_`, `GetDisplaySupportedColorGamuts_ failed -2`（compat display VDI 实现的 v1.5 子集不覆盖这些回调）；另外 `hdi_servmgr_client: get hdi service hwdisplay_interfaces_service failed -1`、`chipset_vsync_service failed -1` 仍在，但不阻止 screen 0 连接。
  - bootanimation（PID 1102/1372）：`RSRenderPipelineAgent: CreateNodeAndSurface RegisterRenderNode id:... name:BootAnimationNode`、`RSRenderService` 创建 `RSScreenRenderNode::CreateSurface end`、`RSLogicalDisplayRenderNode ctor config[screenid:0,...]`；`allocator_host/ACE5_DISPLAY: AllocMem width=1080 height=2400 format=12 usage=0x708 ... AllocMem success fd=7 stride=4352 size=10448896`（此前缺 `/dev/dma_heap/system` 时 `heap open errno=2 ... AllocMem failed ec=-1`）。
- **媒体/音频与 bootanimation 实测**：
  - 仅启动 render+foundation 时 bootanimation 在 10 s 超时后 `No screen connected`；现在 screen 0 存在，`GetConnectToRenderMap` 通过，进入 `boot animation play video`，`bootevent.bootanimation.ready/started` 置位。
  - media 门控（`sheng.debug.start.media=true`）启动 `media_service` + `av_session` 后：`HiPlayer` 对 `bootanimation` 建管线，`av_codec_service/CodecServer SetInstanceInfo`，视频 `codec_mime = video/avc, frame_rate=60, height=3184`，`HiPlayer_2_V run enter`（视频解码线程），`audio_server` 同时启动（PID 1310，发布 SA 3001/3009；`native_audio_hdi_publisher` PID 1308）。
  - 但约 10 s 后 `PlayerCallbackError received, errorMsg:AUD_OUTPUT_ERR-unsupport interface, audio render failed, null-` → `StopBootAnimation` → `boot animation is end`。说明视频/RenderService 通路已通，但真实音频输出接口/ADSP 未适配（缺 `/compat/etc/audio_audio` 配置与 HDI; `audio_server` 日志 `failed to load /chip_prod/etc/audio/...`）。另外手动以 root 直接跑 `sa_main /system/profile/media_service.json` 会因 `AddSystemAbility SA invalid error:1` 退出，必须走 init 服务定义。
  - `sheng.debug.start.capture=true` → `snapshot_display`(1266) 退出 255 且未生成 `/data/local/tmp/sheng-capture/display0.jpeg`（日志只有 ffrt/RdbManager 初始化，截屏路径待继续）。
- **结论**：在官方 5.15.197 + 9ecb317 IPC 上，通过 `/graphics` 持久脚本自动补齐两主机 HCB、KGSL 模块/固件、ashmem/dma_heap 节点与导入 init 配置后，fuxi 已能自动跑通 samgr/hdf_devmgr/allocator_host/composer_host → coredeps → media/av_session/av_codec/audio_server → render_service(Vulkan/Turnip on KGSL) → composer HWC screen 0 → foundation/appspawn → bootanimation 视频管线。距真正显示桌面还差：音频输出 HDI/DSP（当前音频 render 失败让 bootanimation 中止）、完整 desktop init 脚本依赖的 json/脚本与 SceneBoard/窗口/锁屏/解锁链、以及屏幕抓帧验证。下一步从本仓库完整 `runtime/compat/graphics`+`init-*.json` 资产与 `start-native-desktop-v116.sh` 对齐，逐项补齐缺失服务。另需注意 probe `copy_ram_asset()` 的 `/hmos-root` 限制导致 fuxi 固件铺设从未执行——后续应在 probe 源里修复或由 scripts 负责。


### 2027-01-02 补充：桌面服务门控实验（SceneBoard 前）

- 导入 5 个 `init-*.cfg` 后继续设门控参数 `sheng.debug.start.{account,storaged,storage,kvdata,theme,wallpaper,ui,framework,uideps,time,diagnostics,deviceproviders}=true`，实测成功常驻：`accountmgr`(1703)、`storage_daemon`(1731)、`storage_manager`(1744)、`theme_manager_service`(1763)、`wallpaper_service`(2243)、`ui_service`(2568)；`foundation` 保持运行。`audio` 门控在预建 `sheng-audio-server.txt`(1041:1000 0600) 与 `sheng-audio-host.txt`(3127:3127 0600) 后可启动 `audio_server`(1310, SA 3001/3009) 与 `native_audio_hdi_publisher`(1308)；但缺 `/compat/etc/audio` 配置（日志 `failed to load /chip_prod/etc/audio/audio_*_config.xml`），bootanimation 仍以 `AUD_OUTPUT_ERR` 停止，说明真实音频输出接口/DSP 仍需完整适配。
- 设 `sheng.debug.start.bootanim=false`、`bootevent.boot.completed=true` 后：Bundle Manager（foundation/BMS）开始大量 `PACKAGE_ADDED`/存储配额/包扫描，SAMGR 出现很多 dynamic proc 启动（custom_config_service、security_component_service、api_policy_service、sandbox_manager_service 等），`foundation/AMS` 尝试拉起 `com.ohos.settingsdata` 的 `DataExtAbility`。但 appspawn 子进程挂载失败：`errno:2 bind mount /data/app/el2/0/log/com.ohos.settingsdata`、`/data/app/el1/0/database/com.ohos.settingsdata`，`check dir /data/app/el2/0/log/ failed`、`SetCommonAppSandboxProperty failed`、`NotifyStartProcessFailed`；`com.ohos.settingsdata` 被反复重启失败。SceneBoard 尚未出现在进程/日志中（`ps` 仅 foundation/appspawn/ui_service 等）。
- 运行 `/busybox chroot /hmos-root /system/bin/sdc filecrypt init_main_user` 成功（`fscrypt cmd: init_main_user success`, `ret: 0`），生成 `/data/app/el1/0` 与 `/data/app/el1/0/database`（0711 root root），但 appspawn 仍缺按 bundle 的 `database/<bundle>`、`el2/0/log/<bundle>` 等沙箱目录，DataExtAbility 继续失败。下一步需补齐仓库现有 `apply-app-sandbox.sh`、`apply-storage-local-v1.sh`、`sdc` 初始化顺序与 BMS/预装应用安装运行资产（目前只导入了 5 个 cfg，`appdata-sandbox.json.gz`/应用目录/helper 脚本与 `/compat/etc` JSON 尚未铺设），以及 SceneBoard/LAUNCHER 启动条件。
- 已验证的 fuxi 自动持久化流程（`/graphics/fuxi-extra.sh` + `/graphics/start-native-desktop-v116.sh`）目前不含桌面门控与 `bootevent.boot.completed`；它们是在本轮运行中通过 probe `chroot param set` 手工追加的临时实验。


### 2027-01-02 补充：per-bundle 沙箱目录与 SceneBoard 尝试

- 手工创建 `/data/app/el1/0/{base,database,preferences}/com.ohos.settingsdata` 与 `/data/app/el2/0/{base,log,preferences}/com.ohos.settingsdata`（`chown 20003:20003`，0711/0771）后，appspawn 子进程 `com.ohos.settingsdata uid:20003` 启动返回 `result:0` 并常驻（PID 5770 等），foundation 的 DataShare 连接 `ConnectDataShareExtAbility ret=0`、进程日志读到 `persist.sceneboard.desktop.simple_mode`。这证实此前 DataExtAbility 反复 `NotifyStartProcessFailed` 的直接原因就是这些 per-bundle 目录不存在；历史 boot4 记录中只跑 `sdc filecrypt init_main_user` 不足以生成它们。
- 此时 foundation 下已运行的服务包括：`distributeddata`、`device_manager`、`installs`、`app_fwk_update_service`、`nwebspawn`、`compatibility_config_center`、`i18n_service`、`service_router`、`download_server`、`pasteboard_service`、`msdp`、`deviceinfoservice`、`accountmgr`、`storage_daemon`/`storage_manager`、`theme_manager_service`、`wallpaper_service`、`ui_service`、`av_session`、`av_codec_service`、`audio_server`、`render_service`、`appspawn`、`foundation` 等；samgr 动态进程（custom_config_service、api_policy_service、sandbox_manager_service、secure_access_fence、aimgr、el5_filekey_manager 等）也在反复按需加载。
- SceneBoard 仍未自动启动。设备上存在 `/system/app/SceneBoard/SceneBoard.hap` 与 `aa`/`bm` CLI；root chroot 执行 `aa start -b com.ohos.sceneboard -a MainAbility` 返回 `Error Code:10108101`（内部错误）；AMS 详细日志为 `C01336/aa/AMS: StartAbility com.ohos.sceneboard/MainAbility ...` → `foundation/AMS: [ABMS1454]caller invalid` → `[ABMS874]StartAbilityError:-1`，即 root shell 没有有效 access token 调用身份，不能手工启动目标 ability；`bm dump -n` 也失败（对已运行的 settingsdata 同样失败，属 CLI 身份/权限问题，不代表包未安装）。
- 把 `bootevent.boot.completed` 置 false 再置 true 重新触发启动完成事件：foundation 批量拉起了一批 appspawn 子进程（PIDs 快速创建并 exit 0，日志仍为 settingsdata DataExtAbility/读取 simple_mode），`ps` 仍只有 `foundation`/`appspawn` 等，没有出现 `sceneboard`、`window` 或 launcher 进程。当前判断是还需补齐真正的 BMS/BundleInstaller 应用安装流程与 per-bundle 沙箱目录生成、合法 AMS 启动来源（foundation 的桌面启动条件/完整 `foundation-app-core.json` staging 与 desktop 脚本）、阻塞的 `persist.sceneboard`/Account/WindowManager 链；下一步应把 `foundation-app-core.json`、`apply-app-sandbox.sh`、应用沙箱配置与启动脚本纳入设备 staging 后重启整体测试，而不是继续从 root shell 手工 `aa start`。
- 本轮 fuxi 持久 staging（`/graphics/fuxi-extra.sh` 与 `start-native-desktop-v116.sh`）尚未包含上述手工门控（account/storage/theme/wallpaper/ui/framework/uideps/time/diagnostics/deviceproviders、`bootevent.boot.completed`）与 per-bundle 沙箱目录创建；它们只是运行中设备的临时实验。


### 2027-01-02 补充：SceneBoard 自动拉起成功（完整前置门控 + app-core + 沙箱目录，重启实测）

- 在设备持久 staging（本地源 `D:\code\_anyhmos\fuxi-extra-hdf.sh`、`start-native-desktop-fuxi.sh`，经串口写到 `/graphics/fuxi-extra.sh`、`/graphics/start-native-desktop-v116.sh`）更新并重启 HMOS slot B 后：
  - `fuxi-extra.sh` 新增：把 `/graphics/fuxi-init-cfg/foundation-app-core.json`（2163 B，sha256 `e6e3704f8b32b0bbfb3df07cd2a63e102bf8bbf88a4c580a963f902d57d4c5b1`）复制为 `/hmos-root/system/profile/foundation.json`（`FUXI_FOUNDATION_APP_CORE_STAGED`）；预建 `com.ohos.settingsdata`（uid 20003, 0771）与 `com.ohos.sceneboard`（0777 测试用）在 `/data/app/el{1,2,3,4}/0/{base,database,log,preferences,System_optimize}` 及 `el1/public/shader_cache/cloud/` 下的 per-bundle 沙箱目录（`FUXI_APP_SANDBOX_DIRS_READY`）。
  - `start-native-desktop-v116.sh` 前置门控改为：等 `bootevent.hdf_devmgr.ready`（`AUTOSTART_HDF_CORE_READY i=38`）→ coredeps → storaged → storage → kvdata → memmgr → useriam → account → appspawn → theme/wallpaper/ui → diagnostics → deviceproviders → time → framework → media → codec → audio → hardware → render → uideps → compconfig → **screen(sleep8)** → ime → bootanim；实测 `AUTOSTART_FUXI_GATES_SET uptime=121.42`（自动脚本在 uptime 12.86 开始等）。
- **SceneBoard 自动拉起并常驻**：screen 门控后，COM3/ps 出现 `2012 20020024 {ohos.sceneboard} com.ohos.sceneboard` 与 `2110 20020024 {erviceAbility:1} com.ohos.sceneboard:EngineServiceAbility:1`；同时 `render_service`(1311, uid1003)、`foundation`(1377)、`appspawn`(1047)、`ui_service`(1096)、`media_service`(1214)、`audio_server`(1268) 等存活。SceneBoard hilog：`com.ohos.sceneboard/WMSAttribute: InitSessionPropertyWhenConnect ... screenId=0`、`WMSEvent SetCallingPid: id:5, 1928`、`WMSLife ... bundleName:com.huawei.hmos.inputmethod, Id:5, state:1`、`WMSScb GetRenderSessionToken: success in get renderSession`、`WMSLayout UpdateSessionRect id:5, rect=[0 0 1177 92]`、`ArkCompiler: [gc] SmartGC: app cold start just finished`。说明 fuxi 已真正进入 SceneBoard/WindowManager 桌面系统服务阶段（本轮没有任何 `aa start` 手工调用）。
- 仍未验证可见桌面/解锁，具体阻塞：
  - `snapshot_display -i 0 -f /data/local/tmp/sheng-capture/display0.jpeg` 能识别 `display 0, jpeg, width:2400, height:1080`，但写文件阶段失败；hilog `DMS: GetDisplaySnapshot: SCB: SendRequest nullptr.` → `GetScreenshot: failed!`。手动 root chroot 运行同样（输出目录 chown 2000:2000 0771 后仍写失败，真实原因是 SCB 返回空而非权限）；`sheng.debug.start.capture=true` 启动的 sheng_snapshot(2382) 退出 255。
  - `sheng.debug.display.wake=true` 启动 native_display_wake PID2664（子进程 2668 退出0，生成 `/data/local/tmp/sheng-capture/powermgr-wake-...txt` 2000:2000），但主进程退出 status 2048（8）；`sheng.debug.screen.unlock=true` 未见 `native_screenlock_request` 进程（Stage-1 bundle 未带该 binary），解锁链未打通。
  - SceneBoard 仍报部分 SA 缺失/重试：`SA:2902`（location/IntentionClient）、`SA:2802` 等 `OnLoadSaFailInner`/`SocketClient: Socket fail`，但不影响主进程存活；后续需补 location 等 desktop profile/helper 或确认可忽略。
  - 当前只预建了 settingsdata 与 SceneBoard 两个 bundle 的沙箱目录；其他应用仍会走 appspawn `check dir /data/app... failed`，需自动化按 bundle 生成或用真正的 BundleInstaller 安装流程。
- README（中英文）已同步更新：本仓库即 fuxi 移植权威主线（不再称外部上游），当前状态为 SceneBoard/WindowManager 已自动启动并常驻、桌面截屏返回空、锁屏解锁/音频输出/应用运行未验证；不再沿用历史平板完成度。


### 2027-01-02 补充：SceneBoard OOBE 与截图阻塞细节

- 再次重启后自动流程仍稳定拉起 SceneBoard（PID 1997 `{ohos.sceneboard} com.ohos.sceneboard`、PID 2077 `EngineServiceAbility:1`）与 foundation/render_service/settingsdata 等。
- 截图：`power-shell wakeup` 输出 `WakeupDevice is called`；设置 `const.security.developermode.state true`（`sheng.debug.start.capture=true` 的 job 也会设）后，手动 chroot `snapshot_display -i 0 -f /data/local/tmp/sheng-capture/display0.jpeg` 不再提示“非开发者模式”，输出 `process: display 0, file type: jpeg, width: 2400, height: 1080`，但仍 `error: snapshot display 0, write to ... as jpeg failed!`；hilog `DMS: GetDisplaySnapshot: SCB: SendRequest nullptr.` → `GetScreenshot: failed!`。输出目录已 `chown 2000:2000 0771`，所以不是目录权限；init 的 sheng_snapshot PID2405 也退出 65280。`hidumper -s 4606 -a "-a"` 未返回可用的窗口 dump（启动 hidumper_service 1212，但过滤不到 SCB/Window 内容）。
- SceneBoard 日志直接说明尚未进入桌面：`SCB: IntelligentSceneManager --> rePublishNtf. dataShareHelper:true isOsAccountUnlocked:false ...`；`SCBOobeManager: settings getValue KEY_DEVICE_PROVISIONED error: undefined, retryTimes: 0..5`（每 60s 重试）；`SYS_UI: SCBStatusBarView ... unlock2DesktopPromise is undefined`；`WMS: SCBScreenSession --> vertical screenproperty error! set height = 1080`（竖屏属性警告）。即 SceneBoard/Engine 主进程和 WMS 在运行，但设备处于未解锁/未完成 OOBE（device_provisioned 未设置）状态，截图请求返回空。
- 在 `/data/service/el1/public`、`/data/misc`、`/data/app/el{1,2}/0` 等 DataShare/settingsdata 目录 grep `device_provisioned` 未找到落点；settingsdata 的 `/data/app/el2/0/{base,database,log}/com.ohos.settingsdata` 目录基本为空，说明该键从未写入。需要在首次开机/OOBE 流程中合法写入 settings（`device_provisioned=true`）、完成账户解锁，或找到 DataShare settings provider 的初始化 seed 后重启；root shell 的 `aa start` 也被 AMS 以 `caller invalid` 拒绝。另观察到 BMS 扫描后会自动创建 `/data/app/el2/100/database/<bundle>` 等用户 100 目录（很多应用已有），而手工预建的 el2/0 settingsdata/SceneBoard 目录是这两个系统进程能启动的关键。
- `native_screenlock_request` 源码在 `compat/services/native_screenlock_request.cpp`，`apply-runtime-v116.sh` 会从 `/graphics/native_screenlock_request` 复制，但当前 `ohos-full-build` CI artifact 只含 `native_display_wake`/`native_thp_launcher` 等，无该二进制，故 screen unlock 门控的 service 无法启动。下一步：补该 build 目标/资产并与 OOBE/settings seed、合法账户解锁一起验证，最终用 `snapshot_display` 产出桌面 JPEG。


### 2027-01-02 补充：settingsdata 数据库种子 device_provisioned=1 后 OOBE 拉起成功

- 根因定位：`/data/app/el1/0/database/com.ohos.settingsdata/entry/rdb/settingsdata.db` 实际已由原厂默认值初始化（`/system/variant/phone/base/etc/settings_data/default_settings.json`，12426 B；`SETTINGSDATA` 165 行、`USER_SETTINGSDATA_100` 103 行、`USER_SETTINGSDATA_SECURE_100` 38 行，有 `SETTINGSDATA_CreatedTime`），但三张表都没有 `device_provisioned`/OOBE/setup/unlock 键。`/sys_prod/etc/settings_data` 与 `/graphics/promax` 在设备上不存在，`default_settings-pcmode.json` 也未铺；这些不是本次阻塞的直接原因（el1 表已加载）。
- 数据库实验（先备份）：settingsdata 无常驻进程时，把 `settingsdata.db`/`-wal`/`-shm`/`-dwr` 复制到 `/data/local/tmp/settingsdata-backup`；通过 chroot `sqlite3 /data/app/el1/0/database/com.ohos.settingsdata/entry/rdb/settingsdata.db` 执行 `INSERT INTO SETTINGSDATA(KEYWORD,VALUE) VALUES("device_provisioned","1"); PRAGMA wal_checkpoint(FULL);`，得到 `0|25|25` 和 `166|device_provisioned|1`，随后把 db/wal/shm/dwr `chown 20003:20003`（权限保持原样）。写入后 pafservice 立即日志 `QueryValue successful, key=device_provisioned, table=global, rows=1, val=1`，但 SceneBoard 的 `SCBOobeManager` 已在 `retryTimes:5` 后停止重试（日志停在 `KEY_DEVICE_PROVISIONED error: undefined`），需要重启。
- 重启 slot B 后（约 uptime 125–135s）：
  - `ps`：`1972 20020024 {ohos.sceneboard} com.ohos.sceneboard`、`2048 ... EngineServiceAbility:1`、新出现 `2074 20020102 {.hwstartupguide} com.huawei.hmos.hwstartupguide`、`2107 20020054 {i.hmos.settings} com.huawei.hmos.settings`。
  - 日志：`HwStartupGuide: GuideHomeAbility:onBackground currentKey:undefined, isOobeFinish:false`；`Settings: QueryValue successful, key=device_provisioned, table=global, rows=1, val=1******`；BMSQuery `com.huawei.hmos.settings.OobeWifiSettingsExtensionAbility`；`com.huawei.hmos.settings_preunlock` 的 appspawn mount 日志。
  - SceneBoard/OOBE 真正进入场景：`WMSAttribute: ... win=[16, SCBDesktop9]`、`RSNode::AddChild ... SCBDesktop9`、`SCBScreenLock14[id:22]`、`AceWindowScene: Visibility of SCBScreenLock14 ... changed: visible`、`SCBSCS ... com.huawei.hmos.hwstartupguide.MainAbility/.../phone_hwstartupguide`、`WMSMain: add failed ... already existed in array`；`HOME: FormModel: in oobe, not clear cards`、`SCBGestureManager: OOBE is SceneBoard caller`。相比写入前的 `isOsAccountUnlocked:false`/`KEY_DEVICE_PROVISIONED undefined`，OOBE 流程已实际启动。
- 截图像素仍不可验证：重启后开发者模式 param 被重置，重设 `const.security.developermode.state true`（`param get` 输出 `true`）并 `power-shell wakeup`（`WakeupDevice is called`）后，`snapshot_display -i 0 -f /data/local/tmp/sheng-capture/oobe.jpeg` 输出 `process: display 0, file type: jpeg, width: 2400, height: 1080` 仍 `error: snapshot display 0, write ... failed!`，目录没有 JPEG；`uitest screenCap -p ...` 返回 `ScreenCap failed: Failed to get display pixelMap`；`uitest dumpLayout -p .../layout.json` 卡在 `SAMGR: Start dynamic proc:accessibility,801` 循环直到 timeout 15 被 Terminated，`layout.json` 为 0 字节。因此只能确认 SceneBoard 已创建并 visible OOBE 窗口，不能确认实际像素或锁屏是否绘制成功。
- **边界**：OOBE 界面点击/完成留给用户回来操作（用户明确说 OOBE 实在不行等其回来再做）。备份目录 `/data/local/tmp/settingsdata-backup` 可用于还原；`/data/app/el1/0/...` 在独立 hmos 分区上，`device_provisioned=1` 行重启后保留。下一步：解决截图像素/pixelMap（DMS/SCB 返回空或 null）与 `uitest dumpLayout` 超时；OOBE 完成后验证桌面/解锁并补 `native_screenlock_request`。
