# 拉图 0.06 · P2P 优先验证版

- 内置 WebRTC 数据通道，配对后优先直连，建立失败时使用 0.05 HTTPS 中继；局域网直接访问保留。工作运行页显示实际连接方式。
- P2P 传输采用二进制分块和接收确认；目标上传 500 MiB、下载 2 GiB，安卓原文件逐窗写入磁盘，内存预览和备用中继上限不变。真实 ComfyUI 上传限制及手机存储仍适用。断点续传尚未实现。
- 已发送的请求不会自动重试；已建立 P2P 会话可在信令关闭后继续使用，新连接仍需信令。使用自有 HTTPS + STUN-only，不依赖额外手机 VPN，不预置第三方服务器。
- 升级需要更新手机 APK、ComfyUI 电脑组件及中继；旧配对数据可迁移。电脑组件 Python >=3.11，需要 aiortc。包名与长期签名不变，versionCode 310。

部署见 [远程连接指南](https://github.com/guqincheng95/comfyui_latula/blob/main/docs/REMOTE_CONNECTION.md) 与 [本地工作组提示词](https://github.com/guqincheng95/comfyui_latula/blob/main/docs/LOCAL_DEPLOYMENT_PROMPT_0.06.md)。服务器未实际部署、运营商异地 P2P 仍待真机验证；协议测试无付费生成。

## 验证与发布（2026-12-01）

- [发布页](https://github.com/guqincheng95/comfyui_latula/releases/tag/v0.06) 三件套已发布。33 项 JS、3 项远程 Python 协议、真实浏览器 WebRTC 及原有界面回归通过；Android 15 API 35 模拟器实际显示「P2P 直连」并完成上传、提交、结果读取。
- APK 4,971,025 bytes，SHA256 `0f34579fc80d791c9b2aa47c6bf740e64a7711d9f7a2454d937c1e802722cb53`，固定证书指纹一致；三件套校验通过。
- [构建与实装记录](https://github.com/guqincheng95/comfyui_latula/actions/runs/46594937365) · [CI](https://github.com/guqincheng95/comfyui_latula/actions/runs/46594937391)。真实服务器部署及跨运营商真机待验收。
