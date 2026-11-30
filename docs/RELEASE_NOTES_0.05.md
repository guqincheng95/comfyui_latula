# 拉图 0.05 · 远程电脑自建验证版

新增第一方远程连接模块、ComfyUI 电脑连接插件及可自建的中继服务。手机无需另装 VPN；配对后复用已有工作流、素材、输出与历史界面。未部署公网 HTTPS 中继时无法异地联网。

- 装配台 → 配对远程电脑，或编辑已有工作流切换直接/远程；手机密钥按中继及设备独立加密，历史不包含凭据。
- 电脑组件主动建立连接，自动重连。接口限定在 ComfyUI 工作流操作，结果需匹配任务历史，不自动重提任务。
- 测试版限制单素材上传 30 MiB、单文件下载 32 MiB。大视频流式传输留待后续，暂不预置公共中继、扫码或 P2P。
- 包名及固定签名保持不变，versionCode 309。发布资产含 APK、电脑插件 ZIP、中继 ZIP。

部署见 [REMOTE_CONNECTION.md](https://github.com/guqincheng95/comfyui_latula/blob/main/docs/REMOTE_CONNECTION.md)。真实远程连接需要部署中继和用户电脑、手机配对；模拟测试不会使用真实 GPU 或平台点数。

验收：31 项 JS 核心、2 项 Python 远程协议、本地 HTTPS 证书验证、浏览器及 Android 15 原生完整回归通过。发布运行 [46418227841](https://github.com/guqincheng95/comfyui_latula/actions/runs/46418227841)，APK SHA-256 `15d3fa7ca2f451bbd5da40580a157b314f0ae80ef2be4462414d8d8834973dc6`。真实公网异地测试仍待部署。
