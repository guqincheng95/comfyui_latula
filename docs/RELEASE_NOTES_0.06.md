# 拉图 0.06 · P2P 优先验证版

- 内置 WebRTC 数据通道，配对后优先直连，建立失败时使用 0.05 HTTPS 中继；局域网直接访问保留。工作运行页显示实际连接方式。
- P2P 传输采用二进制分块和接收确认；目标上传 500 MiB、下载 2 GiB，安卓原文件逐窗写入磁盘，内存预览和备用中继上限不变。真实 ComfyUI 上传限制及手机存储仍适用。断点续传尚未实现。
- 已发送的请求不会自动重试；已建立 P2P 会话可在信令关闭后继续使用，新连接仍需信令。使用自有 HTTPS + STUN-only，不依赖额外手机 VPN，不预置第三方服务器。
- 升级需要更新手机 APK、ComfyUI 电脑组件及中继；旧配对数据可迁移。电脑组件 Python >=3.11，需要 aiortc。包名与长期签名不变，versionCode 310。

部署见 [远程连接指南](https://github.com/guqincheng95/comfyui_latula/blob/main/docs/REMOTE_CONNECTION.md) 与 [本地工作组提示词](https://github.com/guqincheng95/comfyui_latula/blob/main/docs/LOCAL_DEPLOYMENT_PROMPT_0.06.md)。服务器未实际部署、运营商异地 P2P 仍待真机验证；协议测试无付费生成。
