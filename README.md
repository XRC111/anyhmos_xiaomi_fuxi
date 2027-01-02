# 小米 13（fuxi）· HarmonyOS NEXT 移植（Stage-1）

[English](README.en.md) · [fuxi 移植与实测记录](PORTING-FUXI.md) · [构建说明](docs/BUILDING.md) · [源码索引](docs/SOURCE_MAP.md) · [来源与许可](docs/PROVENANCE.md)

本仓库是 **小米 13（fuxi，骁龙 8 Gen 2 / SM8550，8+256）** 的 HarmonyOS NEXT 移植（Stage-1 bring-up）。仓库历史从 `AnyHarmonyOSNext/anyhmos_xiaomi_sheng` 的源码快照与 GRL-AL10D donor 系统起步；这些内容和仓库里保留的历史 sheng/小米平板文档只作历史参考。

**当前还不是可日常使用的系统**：SceneBoard/WindowManager 主服务已能在 fuxi 上自动拉起并常驻，但桌面截图接口返回空、锁屏解锁链未打通，尚未验证可见桌面或稳定运行应用；音频输出、触控、Wi‑Fi、蓝牙、相机、传感器等硬件适配尚未完成。下面的状态只描述 fuxi 上实际验证到的结果；仓库中保留的历史 `sheng`/小米平板文档里的完成度表格是另一台设备的记录，不代表本机。fuxi 的每一步命令、串口证据与文件校验值都记录在 [PORTING-FUXI.md](PORTING-FUXI.md)。

## 当前实测状态（2027-01-02）

| 子系统 | fuxi 当前情况 |
| --- | --- |
| 内核与引导 | 使用小米 13 官方 Android 17（HyperOS 4.0.3.0）ROM 里的 **5.15.197** 内核（`boot.img` sha256 `6726d30b…` 模板），配合 `init_boot` 入口桩与 `vendor_boot` 中的 probe/兼容层；slot B 测试镜像可以启动进入 donor init。 |
| IPC / SAMGR | 运行时 kallsyms API 表回退（`4d0fd91`）与 `__nocfi` 包装（`9ecb317`）修复了 stock 内核上的 kCFI 调用问题；`sheng_hmos_ipc` 通过 `finit_module` 加载，串口有 `SHENG_IPC binder-end ret=0`、`ACE5_TOKEN: real token device ... registered`；`samgr` 稳定运行并 `set samgr ready ret : succeed`。 |
| HDF | `hdf_devmgr` 加载两主机 HDF 配置（allocator_host id 0 / composer_host id 1，562 字节 `hdf_default.hcb`，sha256 `195a639d…`）；`allocator_host`、`composer_host` 常驻并注册 `allocator_service`、`display_composer_service`。HCB 需放到 donor init 实际查找的 `/chip_prod/etc/hdfconfig/hdf_default.hcb`（同时放 `/system/etc/hdfconfig`）。 |
| 核心与框架服务 | 通过 `chroot param set` 门控可拉起 `param_watcher`、`concurrent_task_service`、`accesstoken_service`、`foundation`（发布 SA 4607/401/4606…，自动拉起 `installs`）、`appspawn`。传入 5 个导入 `init-*.cfg` 后，`media_service`、`av_session`、`av_codec_service`、`audio_server`、`audio_host` 也能由 init 正常启动。 |
| GPU / Vulkan | 从 vendor_dlkm 加载 `gpucc_kalama`、`coresight`、`msm_performance`、`msm_kgsl` 模块（`/proc/modules` 中 `msm_kgsl` Live；节点 `/dev/kgsl-3d0` 493:0），并提供 `a740_sqe.fw`、`a740_zap.mbn`、`gmu_gen70200.bin` 与 `firmware_class.path=/compat/firmware`。RenderService 成功加载 Vulkan：`drawing is opened, gpu type is vulkan`、`UpdateGpuContextCacheSize`，不再报找不到物理 GPU。 |
| 显示与合成 | 补齐 `/dev/ashmem`(10:127) 与 `/dev/dma_heap/system`(248:1) 后，`DISP_HDI_COMP v1_5` 创建 `SharedMemQueue` 成功，`InitDevice succeed`，`OnHotPlug(0,1)`，`screen 0 connected`，创建 `HdiScreen screenId 0`，`RSRenderComposer` 和 `RSComposerClientManager AddComposerClient` 成功；render_service 可为 1080×2400 缓冲 `AllocMem success`（stride 4352，10,448,896 字节）。部分 v1.5 回调（热刷新/HWC 事件/HDR 能力/显示属性等）返回 -2/-1，`hwdisplay_interfaces_service`、`chipset_vsync_service` 仍缺失。 |
| 启动动画 / 媒体 | screen 0 存在后，BootAnimation 成功 `CreateNodeAndSurface BootAnimationNode`、`RSScreenRenderNode::CreateSurface`，HiPlayer/AVCodec 建立 `video/avc 60fps` 解码线程并读取视频，bootevent 置 started。约 10 秒后仍因 `AUD_OUTPUT_ERR-unsupport interface, audio render failed` 停止，未完成整段动画；`snapshot_display` 当前退出 255 未产出 JPEG。 |
| 桌面 / 应用 / UI | **SceneBoard 已自动启动，OOBE 也已拉起**：按前置顺序拉起全部门控、铺 `foundation-app-core.json` 与 settingsdata/SceneBoard 沙箱目录后，`com.ohos.sceneboard`(uid 20020024) 与 `EngineServiceAbility:1` 常驻，WMS 日志有会话/窗口创建与 ArkCompiler 冷启动完成；foundation 下 settingsdata、accountmgr、storage、theme/wallpaper/ui、media/av_session/codec、audio_server、render_service 等多数服务已运行。之前 SceneBoard 卡在 `SCBOobeManager: settings getValue KEY_DEVICE_PROVISIONED error: undefined`（settingsdata 的 el1 `SETTINGSDATA` 表 165 行已由原厂默认值初始化，但无 provision 键）；在数据库实验里先备份 `/data/app/el1/0/database/com.ohos.settingsdata/entry/rdb/settingsdata.db*` 到 `/data/local/tmp/settingsdata-backup`，用 sqlite3 插入 `device_provisioned=1`(ID166) 并 checkpoint、保持 20003:20003 后重启：pafservice/HwStartupGuide 读到 `rows=1, val=1`，**`com.huawei.hmos.hwstartupguide`(PID 2074, `GuideHomeAbility ... isOobeFinish:false`) 与 `com.huawei.hmos.settings`(PID 2107, preunlock) 自动运行**；SceneBoard 创建并置 visible `SCBDesktop9`(id16)/`SCBScreenLock14`(id22)、启动 `com.huawei.hmos.hwstartupguide.MainAbility` 窗口，日志 `FormModel: in oobe`、`SCBGestureManager: OOBE is SceneBoard caller`。截图仍无法验证画面：开发者模式 + `power-shell wakeup` 下 `snapshot_display` 识别 display 0 2400×1080 但写 JPEG 失败，`uitest screenCap` 报 `Failed to get display pixelMap`，`uitest dumpLayout` 超时并留空文件。**OOBE 界面点击/完成留给用户回来操作**；尚未验证可见像素或完成 OOBE 后的桌面。`native_screenlock_request` 未铺、解锁链未通；仅预建了 settingsdata/SceneBoard 的 per-bundle 沙箱目录，其他应用安装/沙箱目录生成与完整 desktop JSON/helper 资产仍未自动化。 |
| 触摸 / 无线 / 蓝牙 / 传感器 / 相机 / 音频输出 / 按键 / 充电 / OTA | 在 fuxi 上均未完成或未验证。fuxi 目前只用 probe 的 USB 串口（COM3）做诊断和 `chroot /busybox`/param/hilog 操作。 |

## 当前阻塞与下一步

- **音频输出**：`audio_server`(SA 3001/3009) 与 `native_audio_hdi_publisher` 能启动，但真实音频输出接口/DSP 未适配，bootanimation 在 `audio render failed` 后中止；需要音频 HDI/DSP 资产与 `/compat/etc/audio` 配置。
- **桌面组件与验证**：SceneBoard 与 OOBE 启动向导（`com.huawei.hmos.hwstartupguide` + `settings` preunlock）已运行，SceneBoard 已建立并 visible `SCBDesktop9`/`SCBScreenLock14`/启动向导窗口；**OOBE 点击和完成由用户回来操作**（备份可还原，见 PORTING-FUXI）。下一步：解决 `snapshot_display` 写 JPEG 失败、`uitest screenCap` 的 `Failed to get display pixelMap`（截图像素仍不可见）、`uitest dumpLayout` 超时；完成 OOBE 后验证桌面/解锁；补齐 `native_screenlock_request`（当前 CI `ohos-full-build` 未包含该二进制，需从 `compat/services/native_screenlock_request.cpp` 构建并铺到 `/graphics`）与 wake/unlock 链；继续补齐本仓库 `runtime/compat/graphics` 的其余 json/helper（location/2902、pasteboard/msdp、wifi、full desktop profiles），并把 BMS 按 bundle 生成沙箱目录的流程自动化（目前仅预建了 `com.ohos.settingsdata` 与 `com.ohos.sceneboard`）。
- **显示 HDI 完整性**：补 `hwdisplay_interfaces_service`/`chipset_vsync_service` 或让 compat display VDI 补全 v1.5 回调（RegRefreshCallback/RegHwcEventCallback/GetHDRCapabilityInfos/GetDisplayProperty/GetDisplayConnectionType/GetDisplaySupportedColorGamuts）。
- **截屏验证**：`snapshot_display` 退出 255，需查明渲染/权限/参数路径，产出桌面或 bootanimation 的屏幕帧。
- **硬件外设**：触摸、Wi‑Fi、蓝牙、音频、传感器、相机、亮度/按键、充电等需按 fuxi 硬件逐步适配。
- **构建流程**：应把两主机 HCB 真实产物纳入 `fuxi-stage1` CI bundle，并修复 probe `fuxi_stage_runtime()`：`copy_ram_asset()` 只允许写 `/hmos-root/...`，目前对 `/lib/firmware` 的拷贝实际失败；设备节点（ashmem、dma_heap、kgsl）、日志文件预建、firmware 路径、init cfg/`foundation-app-core.json`、沙箱目录与前置顺序门控目前通过设备 `/graphics/fuxi-extra.sh` + `/graphics/start-native-desktop-v116.sh` 持久化（本地源 `fuxi-extra-hdf.sh`、`start-native-desktop-fuxi.sh`）。

## 分区与启动方式（fuxi）

- **slot A**：保留小米 13 的官方 Android 17（HyperOS 4.0.3.0），用于取官方 5.15.197 内核、vendor_dlkm KGSL 模块/固件，以及 TWRP 恢复操作；不擦除 userdata。
- **slot B**：由 `tools/repack-fuxi-stage1.py` 用官方 5.15.197 `boot.img` 模板 + `init_boot` 入口桩 + `vendor_boot` probe/兼容层重打包的 HMOS 测试镜像。当前用 `fastboot --set-active=b` 启动测试；`boot_b` 为官方模板内核，`init_boot_b`/`vendor_boot_b` 含 Stage-1 与 `9ecb317` IPC 模块。
- **独立 16 GiB `hmos` GPT 分区**（`sda34`，ext4）：存放 donor 的 `system.img`/`vendor.img`/`sys_prod.img`（经 loop 映射为只读下层）、`/graphics` 兼容层脚本与资产、GPU 模块/固件、init cfg、`/data`（独立于 Android userdata，避免改写原数据分区）。
- **boot 流程**：probe 在 `vendor_boot` 初始化 USB 串口/设备节点并执行 `/graphics` 脚本（donor-patched 库、compat 二进制、HCB、ashmem/dma_heap/kgsl 节点、固件、init cfg），然后 chroot 交给 `/compat/bin/init`；fuxi 的自动门控脚本等待 `bootevent.hdf_devmgr.ready` 后依次设置 `sheng.debug.start.*` 启动 coredeps/media/codec/audio/render/screen/appspawn/bootanim。
- **恢复**：HMOS 串口 `reboot-bootloader` → `fastboot --set-active=a` 回 Android；TWRP 是当前 recovery（`adb reboot recovery` 进入，root recovery shell 可挂 `sda34` 到 `/hmos-store`）；iOS 27 线的 `fastboot boot` RAM 镜像见独立仓库 `unixnu-fuxi-ios27`，不改 slot B 分区。

## 构建与测试

- 兼容层二进制按 `docs/BUILDING.md` 在 WSL/CI 中构建（`tools/build_current.py --list`）；`build-ipc-gki.yml` 构建 `sheng_hmos_ipc.ko`，`ohos-full-compat.yml` 构建 Stage-1 GRL 包。
- fuxi 的镜像重打包：`python tools/repack-fuxi-stage1.py --boot <官方 5.15.197 boot.img> --init-boot <init_boot.img> --vendor-boot <vendor_boot.img> --ramdisk-tar <ramdisk.tar.gz> --out <outdir>`；本机最终产物在 `D:\\code\\_anyhmos\\fuxi-hmos-images-nocfi`。
- 串口诊断：probe 的 COM3 支持 `cmd <id> <base64(script)>`，在 PID1 外层命名空间以 `/busybox sh -c` 运行（可 `chroot /hmos-root` 运行 donor 的 `param`/`hilog` 并读写 `/graphics`）；本机脚本 `D:\\code\\_anyhmos\\hmos_cmd.py`。
- **不要**把历史 `docs/USERDATA.md` 的 userdata 格式化步骤直接套到本机；fuxi 当前使用独立 hmos 分区与独立 `/data`。

## 源码目录

- `compat/`：兼容层源码（IPC/private API、bootstrap probe、display VDI、services 等）。
- `runtime/`：启动脚本与运行配置（历史 sheng 阶段配置保留，fuxi 当前额外依赖设备 `/graphics` 下由本地脚本生成的配置，见 `PORTING-FUXI.md`）。
- `patches/donor/`：donor 库补丁配方（15 条 GRL 配方，含哈希校验）。
- `external/`、`tools/`、`tests/`、`analysis/`、`evidence/`：依赖、构建/校验工具与测试记录。
- `PORTING-FUXI.md`：fuxi 移植权威记录（含各阶段串口/ hilog 摘录、sha256、失败原因与下一步）。

## 反馈与致谢

反馈请附提交、复现步骤与去除私人信息的日志。仓库历史资料与致谢包括 [AnyHarmonyOS](https://github.com/YiKongk/AnyHarmonyOS)、AnyHarmonyOSNext sheng 历史源码及社区贡献；来源与许可见 [docs/PROVENANCE.md](docs/PROVENANCE.md)。本仓库即 fuxi 移植主线，是社区实验性移植，与小米、华为官方设备支持无关。
