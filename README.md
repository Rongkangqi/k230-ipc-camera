# 栖望 · K230 家庭网络摄像机

[![Verify](https://github.com/Rongkangqi/k230-ipc-camera/actions/workflows/test.yml/badge.svg)](https://github.com/Rongkangqi/k230-ipc-camera/actions/workflows/test.yml)

面向 **东山派 DshanPI AIMaix K230 LPDDR4 + GC2093** 的单摄家庭看护案例。K230 负责采集和本地 AI 检测，Windows 家庭网关负责归档和 HTTPS 访问。电脑和手机共用中文控制台，可在家庭局域网使用，运行时不依赖外部 AI 服务。

[手机界面](docs/mobile.png) · [架构和接口](docs/design.md) · [镜像构建与上板](docs/firmware.md) · [验证记录](docs/verification.md) · [第三方来源](docs/sources.md)

![演示环境界面，使用合成客厅图片和模拟事件](docs/desktop.png)

**当前为局域网工程样机。** 兼容模式已接入运行门铃固件的实机。独立 IPC 镜像已构建和离线校验，尚未刷机验收。720P H.264 为实验功能，默认关闭。截图由演示环境生成。

## 先选接入方式

| 你手上有什么 | 操作 | 可以验证什么 |
|---|---|---|
| 只有电脑 | 运行离线演示 | 页面、框选、隐私、动态检索、MP4 回放 |
| 已配对的 [K230 门铃 0.2.0](https://github.com/Rongkangqi/k230-smart-doorbell) | 兼容模式，无需刷机 | 实时画面、收听对讲、网关告警和录像，原服务继续运行 |
| 独立的 AIMaix 测试板 | [构建镜像、备份、烧录、USB 配对](docs/firmware.md) | 板端隐私、离线事件、双路 ISP 和 VPU 验收 |

## 准备电脑

使用 Python 3.12、Git 和可从 PATH 调用的 FFmpeg（含 libx264）。下列命令在 Windows PowerShell 中执行。

```powershell
git clone https://github.com/Rongkangqi/k230-ipc-camera.git
Set-Location k230-ipc-camera
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ffmpeg -hide_banner -encoders | Select-String libx264
```

### 方式一 · 离线演示

```powershell
.\tools\start.ps1 -Demo -Background
Get-Content .demo\admin.txt
```

打开 [演示控制台](https://127.0.0.1:9444)，输入生成的访问密码。这个实例只监听本机，使用合成静态画面、模拟识别框和四条示例录像，禁用音频。试试点击“宠物”筛选、回放片段、点击星标收藏，再到“设备设置”拖出遮挡框。运行 `.\tools\stop.ps1 -Demo` 停止演示。

### 方式二 · 接入正在运行的 K230 门铃

保持原 USB 网卡连接，准备好原项目配对时生成的 `.state\gateway.json` 的完整路径。无需复制密钥，也无需停止旧网关。

```powershell
$pair = Read-Host "请输入原门铃工程 .state\gateway.json 的完整路径"
.\.venv\Scripts\python.exe -m gateway.pair --bridge $pair
.\tools\start.ps1 -Background
Get-Content .state\admin.txt
```

打开 [实机控制台](https://127.0.0.1:9443)。首次使用自签证书，核对配对命令输出的 SHA-256 指纹。停止后台实例执行 `.\tools\stop.ps1`。日常前台运行只需 `.\tools\start.ps1`，按 Ctrl+C 正常停止。

**兼容模式的“暂停取流”只影响本项目。** 原门铃的摄像头、录像、布防和提醒仍按其自身设置运行。需要关闭原设备相机时，请使用原门铃控制台的隐私模式。两个项目共享板载音频资源，同一时间只打开一处收听。

### 方式三 · 独立 IPC 固件

参考 [固件指南](docs/firmware.md) 编译与烧录，首次用 `python -m gateway.pair --serial 实际序列号` 配对。板端程序在配对后启动。使用同一工程从兼容模式切换前请先备份 `.state` 并停止服务。已有门铃的 eMMC 会被完整刷机覆盖，建议用备用板。

### 让同一 Wi-Fi 的手机访问

默认只绑定 `127.0.0.1`。首次配对时追加 `--lan 电脑在家庭网络的IPv4`，手机打开配对输出的第二个 HTTPS 地址。已配对的兼容模式可先停网关，再用原 `--bridge` 命令追加 `--lan` 和 `--replace` 重新生成网关证书。防火墙仅对可信家庭网络放行 TCP 9443。请勿开放公网端口。麦克风、通知与音频处理取决于终端对 HTTPS 证书的信任和浏览器权限。

## 日常使用

- **在家**默认不生成自动事件，仍可抓拍或保存片段。**离家**开启看护。**定时**按浏览器保存的时区和时间段布防，支持跨午夜。连续录像是独立开关，默认关闭。
- **人形、猫狗、移动、逗留、疑似遮挡**分别触发短片。目标区域按框中心判断，逗留按区域持续有人计算。开启页面通知后需保持页面运行。
- **抓拍、识别框、数码变焦、全屏、收听、按住说话**可从实时看护页操作。标准预览为 640×360，目标 10 FPS。独立镜像支持弱光提亮。音频不写入录像。
- **今日时间轴**点击标记回放。可按日期、类型、收藏检索，下载 MP4 或删除片段。事件最多约 3 秒预录加 5 秒后录，连续录像约每 30 秒一段，全部使用标准画质。
- **本地存储**按 4 GiB 媒体预算轮转，优先保留收藏。独立固件另有 256 MiB 待传区，网关重新上线后自动补传。兼容模式的自动录像和所有连续录像需要电脑在线。

## 运维与开发

`.state` 和 `.demo` 分别存放证书、随机密码、设置与本地录像，默认已被 Git 忽略。不要上传或转发这些目录。主机文件未做应用层静态加密，请使用受保护的系统账户和磁盘。独立设备默认通过 USB 连接，尚未提供公网服务、后台手机推送或量产 OTA。

从 [检测规则](edge/rules.py)、[设备采集](edge/core.py)、[录像缓存](edge/record.py) 和 [网关](gateway/camera.py) 开始阅读。参照 [验证记录](docs/verification.md) 运行单元测试和实机并发预览检查。正式销售前需要完成板级长测、安防与隐私评审、场景标定、认证和 [许可核查](docs/sources.md)。
