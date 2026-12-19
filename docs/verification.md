# 验证记录

## 已完成

| 范围 | 结果 |
|---|---|
| 实机来源 | DshanPI AIMaix K230 LPDDR4、GC2093，运行已配对的门铃 0.2.0。USB RNDIS 直连 Windows。原网关继续运行 |
| 实机浏览器 | Edge 无头浏览器通过新网关登录、读取 640×360 JPEG、注销。浏览器未保存实际家庭画面 |
| 两路预览 | 新网关绑定回环地址。120 秒内，两客户端各获得 1,134 和 714 次有效响应，失败均为 0。相邻内容比较共 769 和 652 次不同，首帧计一次。结束时设备报告 10.0 FPS，网关最近窗口为 9.4 FPS。响应次数包含重复帧 |
| 自动化 | Python 3.12，31 项 pytest 通过。覆盖状态机、遮挡、时间窗、预录、录像轮转、去重与 ACK、登录与限速、Range、设备端 TLS 指纹、隐私和音频包。Ruff 检查与格式通过 |
| 媒体 | 用 FFmpeg 生成 1280×720 H.264 样本，网关回封装为包含多个 moof 的分片 MP4。演示数据转码及浏览器 MP4 播放通过 |
| 页面 | Edge，320、360、390、430、680、768、1024、1440 八种 CSS 宽度，三个页面，框选遮挡、暂停、恢复、播放、收藏、筛选与注销通过 |
| 固件构建 | WSL Ubuntu 24.04 复用固定版本已编译的 SDK 与 BSP，重新交叉编译 RISC-V VPU 程序、注入应用并打包。程序、脚本、模型哈希、ext4 五阶段检查、压缩前后比对均通过 |

## 未覆盖

本轮没有重刷正在运行的门铃。新 IPC 镜像的完整启动、双路 ISP/VPU、KPU 与音频并发、真实断网断电和隐私释放需要单独上板。设备端 TLS 用真实服务代码和模拟设备验证，音频仅做模拟 PCM 包传输，未打开实际麦克风或向住户播放声音。测试用同一电脑，不代表手机、长时间运行或弱网性能。模型精度和家庭场景误报率尚未标定。

## 重跑

先按 README 准备环境，运行相应网关。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m tools.accept --seconds 120
```

最后一条连接实机网关，校验证书后并发读取帧，只输出计数。加 `--demo` 可指向本机演示网关。开启隐私或暂停时应拒绝预览。

```powershell
.\tools\start.ps1 -Demo -Background
npm install --no-save --package-lock=false playwright
node tools/browser_test.cjs
```

需要已安装的 Microsoft Edge。自动化脚本只登录回环地址上的演示网关，依赖默认模拟事件，临时写入演示设置并在结束时恢复。演示网关已运行时跳过启动命令。
