# AIMaix 固件与部署

适配东山派 DshanPI AIMaix 的 K230 LPDDR4 板型，GC2093 单摄、I²S INNO 音频、eMMC、USB 数据线、串口控制台和稳定供电。其他内存、传感器、BootROM 和载板组合需要重新移植。已运行门铃的板子建议直接用兼容模式测试，详情见 [README](../README.md)。

## 从固定源码构建

在 WSL Ubuntu 24.04 的 Linux 文件系统中准备独立的构建目录，避免空格和 Windows 挂载盘。需要 Git、Rust 1.88 或更新的 rustup、SDK 工具链与下载缓存。脚本将修改 SDK 工作副本，请使用干净的专用 checkout。

```bash
mkdir -p ~/ipc-build && cd ~/ipc-build
git clone https://github.com/Rongkangqi/k230-ipc-camera.git app
git clone https://github.com/Rongkangqi/k230_linux_rust.git bsp
git -C bsp checkout 31c8713304a4fc22405388d7044a8ca4ad21d154
git clone https://github.com/kendryte/k230_linux_sdk.git sdk
git -C sdk checkout 7db6f7aa91dc922550f43fc3063317b25f10714e
sudo make -C sdk toolchain_and_depend
sudo apt-get install -y e2fsprogs fdisk
rustup target add riscv64gc-unknown-linux-gnu riscv64imac-unknown-none-elf
export PATH="$HOME/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
bash app/firmware/build.sh "$PWD/sdk" "$PWD/bsp" 12
cd app/dist
sha256sum -c SHA256SUMS
gzip -dc k230-ipc-aimaix-emmc.img.gz | cmp - k230-ipc-aimaix-emmc.img
```

若已完成同版本 SDK、板级移植和 USB 补丁的构建，可以在 app 根目录直接运行下列命令。本次交付采用这条路径。

```bash
bash firmware/package.sh ../sdk "$PWD/dist"
```

打包脚本编译 RISC-V 程序 `ipc-main`，使用固定 SDK 的 cam_capture.c 与 libvcodec。它只在镜像副本操作，检查分区起点、rootfs 大小、可执行权限、YOLO 模型哈希、编解码库和应用文件读回结果。通过 e2fsck 后生成 IMG、GZ 和 SHA256SUMS。时间戳和文件系统元数据可能导致不同轮次的整盘哈希不同，请核对同一批的校验清单。

## 首次部署到独立板卡

**刷机将覆盖目标 eMMC 中的系统、配对和已保存资料。** 请先备份，使用备用板实测，核对 LPDDR4 板型和 eMMC 目标。不要将 IMG 写入电脑本地磁盘。此版本镜像尚未在实物上完整启动和验收。

1. 连接 USB 数据线、稳定供电和串口，115200 8N1。若现有板载 Linux 提供升级命令，执行 `sync` 再执行 `reboot_to_upgrade`，也可按板厂方式进入烧录模式。
2. 在 K230 LYNX 烧录工具中核对目标 USB 端口、eMMC 和对应的完整 `.img`，等待写入和校验完成。首次启动预留扩容时间。任何写盘操作前再核对一次目标板。
3. 初次启动提供 USB ADB 配对。板端未配对时不会启动摄像头服务。用 Windows 上的 Android platform-tools 执行 `adb devices -l`，确认序列号。运行 README 的 Python 环境准备命令，然后执行下列命令。

```powershell
$serial = Read-Host "输入 adb devices 列出的目标板序列号"
.\.venv\Scripts\python.exe -m gateway.pair --serial $serial
.\tools\start.ps1
```

首次配对会校验板型，生成随机令牌和独立证书，并重启设备。此后 ADB 消失，USB 切换到 RNDIS 网卡，开发板地址为 `192.168.230.1`，电脑应收到 `192.168.230.2/30`。端口 18786 只给网关使用。标配网络不提供转发与 DNS。配对时指定 `--lan` 允许手机从电脑的指定局域网地址访问网关。板上有其他已配置网络时，可用 `--board-ip` 指定目标板地址，需自行限制网络访问。

## 上板验收顺序

- 核对 `cat /proc/device-tree/model`、`ls /dev/video*`、`ip addr show usb0`、`cat /tmp/ipc.log`。检查 `/etc/init.d/S95ipc` 和模型文件。桌面网关执行 `python -m tools.accept --seconds 120`。
- 先验证 360P，检查曝光、人形与宠物检测框、抓拍、静音录像、隐私开关。请在获得现场人员同意后测试音频和保存录像。可视化拖框使用归一化坐标，遮挡生效前保存的旧片段不变。
- 切到离家模式，断开网关但保持板端供电，在视野内活动。检查 `/data/ipc/events.sqlite` 增长。重连后检查回放和 ACK。若挂载了 `/mnt/ipc`，改查该卷的 events 子目录。
- 最后单独启用 720P 实验编码。主通道 /dev/video1 走 NV12、DMA-BUF、VPU，/dev/video2 输出标准图给 OpenCV 和 KPU。帧率参数为 30、GOP 为 30、目标码率为 2 Mbps。实际帧率、起播延时、画面方向和双路稳定性需要测量。打开遮挡前须关闭高清。遇到编码器无输出、超时或副通道打开失败，设备会尝试退回单路并报告故障。浏览器解码失败仅切回 JPEG 预览。
- 检查夜间误报、多人进出、USB 抖动、断电恢复、磁盘满和多日运行。低照提亮依赖环境光，板上没有通过此软件获得红外补光、云台或电池管理功能。

## 恢复和维护

若需要恢复 ADB，在可信物理串口进入板端 Linux，运行 `touch /etc/ipc/debug && sync && reboot`。此时 USB 网卡将停止，修复完成后删除此标记并重启。重新配对前先备份本机 `.state`。仅在明确需要轮换凭据或切换来源时使用 `--replace`。重复配对时保留现有家庭密码文件。主机证书、设备证书有效期均为一年。请在到期前安排维护，并将证书替换为终端信任的证书。

`tools/stop.ps1` 只匹配本工程虚拟环境中的后台进程。强制停止会丢弃当前内存片段，正常停止优先在前台按 Ctrl+C。退出控制台只注销当前会话，布防和连续录像由网关或设备独立执行。
