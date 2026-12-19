# 来源与复用范围

- [嘉楠 K230 Linux SDK](https://github.com/kendryte/k230_linux_sdk/tree/7db6f7aa91dc922550f43fc3063317b25f10714e) 提供 Buildroot、nncase、摄像头接口、libvcodec 和板端示例模型。打包使用 [smart_ipc](https://github.com/kendryte/k230_linux_sdk/tree/7db6f7aa91dc922550f43fc3063317b25f10714e/buildroot-overlay/package/smart_ipc/src) 的 cam_capture.c 和头文件。编码器参考其缓冲区生命周期。本仓库保存 [SDK 许可](../firmware/KENDRYTE-LICENSE) 与 [Apache 2.0](../firmware/APACHE-2.0)。
- [AIMaix 板级适配](https://github.com/Rongkangqi/k230_linux_rust/tree/31c8713304a4fc22405388d7044a8ca4ad21d154) 提供构建脚本、内核及驱动移植。
- [同一板卡的门铃工程](https://github.com/Rongkangqi/k230-smart-doorbell/tree/3bef1837d26411d69730e63fb42f8af0378aa90e) 提供 USB、音频、KPU 检测、配对、TLS、网关登录与镜像打包的基础代码。本工程调整了服务名、目录、端口和设备协议，独立实现家庭看护规则、连续录像、归档及控制台。
- [FFmpeg 格式文档](https://ffmpeg.org/ffmpeg-formats.html) 用于 MP4 与分片 MP4 选项。网关通过外部命令调用 FFmpeg，要求支持 libx264。仓库未内置 FFmpeg 可执行文件。
- web/room.jpg 是专为示例生成的合成静态客厅图。页面截图来自本机演示模式，示例录像由这张图的不同取景生成，不能用于衡量 AI 识别能力。

本仓库只提交应用源码、构建脚本、文档和演示素材。未重新许可第三方组件。若用于销售或再分发系统镜像，请先核实上游代码、模型及其训练来源、固件、音视频编解码、源码提供义务和相关授权。请勿将配对文件、密钥、真实家庭录像或生产数据放进公开仓库。
