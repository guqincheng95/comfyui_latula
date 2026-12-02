# 拉图远程连接 · 0.06 P2P 优先验证版

> **Windows 连接助手（2026-12-02）：** [拉图连接助手 0.03 EXE](https://github.com/guqincheng95/comfyui_latula/releases/download/desktop-v0.03/Latula-Connector-Assistant-v0.03.exe) 已发布，内置 0.06 协议及依赖。服务器仍按本指南部署，生成匹配的 connector.json 与 phone-pairing.json，使用助手的「导入配对资料」，选择实际 ComfyUI 本地端口，启动连接即可，无需手动安装 Python 或 custom_nodes。既有插件迁移见 [Windows 助手指南](../desktop/README.md)；不得同时运行两套组件。下文的独立插件安装流程保留为兼容方式。

> **0.06.2 模型卸载与缓存释放：** 安卓 0.06.2 可在工作台确认后请求 ComfyUI `/free`。远程使用请先下载同版本中继包，备份现有部署，再更新中继程序与其内附的 `comfyui_latula_connector` 包，并按现有方式重启中继服务。电脑更新为 Windows 助手 0.02 或更新版，或更新 0.06.2 自定义节点插件。保留 `devices.json`、配对凭据、STUN 与 TLS 配置。释放操作会检查执行队列空闲。

## 架构与网络条件

拉图手机端与 ComfyUI 组件通过自有 HTTPS 信令协商 WebRTC；双方使用指定的 STUN 服务获取网络候选地址。成功时工作流请求、图像及结果经加密数据通道直接传输，**海外节点只协商连接**。P2P 无法建立时自动退回 0.05 的专用 HTTPS 中继。没有通用 TCP/SSH 转发、VPN、远程桌面或任意文件访问功能。当前不使用 TURN，备用为已实现的 HTTPS 数据转发。

需要长期可达的 HTTPS 信令服务及公网 UDP STUN（可部署在同一台服务器）。已配对不等于永久联网；现有 P2P 通道可以在信令退出后继续使用，但重启、切网及重新建立连接需要信令。若设备网络不支持 P2P，则使用中继，流量会经过服务器。

## 服务器部署（管理员一次性配置）

1. 将对应版本 `latula-remote-relay-v0.06.2.zip` 解压到个人服务器专用目录，创建独立 Python 3.10+ 虚拟环境，安装 `requirements.txt`（服务端仅需 aiohttp；无需安装 aiortc/GPU）。已有 0.05 的设备配置可保留，需为其添加与电脑组件相同的 `stun_servers`，服务重启后生效。
2. 配置一个单独的、安卓系统信任的 HTTPS origin。优先复用合法证书及专用虚拟主机，避免与原服务冲突；也可以使用受信任的公网 IP 证书，须自动续期。默认监听 `127.0.0.1:8765`，适合 HTTPS 反代；反代支持 WebSocket、至少 160 秒请求及 32 MiB 以上 HTTP 请求体。直接 TLS 可使用 `--host`、`--port`、`--tls-cert`、`--tls-key`，非环回监听强制 TLS。不要关闭证书验证。
3. 配置公网 STUN，推荐在独立端口运行 Coturn 的 `stun-only` 模式；只允许本项目所需的 UDP 监听，不开放无认证 TURN。依据实际安全组/防火墙开放所选端口，保留其他服务。以实际域名/IP 替换下方示例。
4. 生成配对文件（凭据在执行机器上生成，不提交 Git）：
   ```sh
   python provision.py --relay https://你的有效域名或公网IP:端口 --stun stun:你的公网IP:3478 --directory private-pairing
   ```
   省略 `--stun` 时仍可在有可达 host candidate 的网络直连，但一般无法解决不同 IPv4 NAT；实际异地部署必须核对 STUN 可达。可重复传入 `--stun`（最多 4 个）。
5. 启动中继：`python relay.py --devices private-pairing/devices.json`。建议由专用非 root 用户及 systemd 管理，配置文件仅该服务用户可读。远端 `/healthz` 可返回服务版本及 P2P 信令能力；认证后的 `/latula/v1/devices/<设备ID>/p2p/config` 返回 STUN 列表。应用只能访问经配对授权的 ComfyUI 操作。建议生产使用入口限流及监控。
6. 安装电脑组件：解压 `latula-remote-connector-v0.06.2.zip` 至 `ComfyUI/custom_nodes/`，得到 `comfyui_latula_connector/`。将私密 `connector.json` 放入该目录。使用 ComfyUI 实际 Python 解释器安装该目录 `requirements.txt`（aiortc，Python >=3.11；优先使用兼容解释器，不升级 PyTorch/CUDA）。若依赖不可用，旧 HTTPS 中继可继续用，但无 P2P。按实际端口设置 `comfy_port`，重启 ComfyUI。组件只主动访问所配置的中继并调用本机 ComfyUI。
7. 手机更新 0.06.2；装配台 → 配对远程电脑，或编辑现有 ComfyUI 工作流→切换连接方式。粘贴 `phone-pairing.json` 完整内容，测试连接，保存并进入工坊。工坊标明「P2P 直连」或「HTTPS 中继」。测试时关闭 Wi-Fi 使用移动数据；电脑保持联网且 ComfyUI 已运行。

三类文件分别用于：服务端 `devices.json`（哈希、STUN 配置），电脑 `connector.json`（agent 私密凭据），手机 `phone-pairing.json`（mobile 私密凭据）。不要公开、发到聊天或提交仓库。清除手机配对只删除本机凭据并断开本机通道；服务器撤销需移除设备配置、重启服务并停止旧电脑组件。已建立的 P2P 会话不依赖中继，服务器删除凭据不能强制断开它；电脑端停止组件可立即断开。

## 容量与测试边界

- P2P 采用 16 KiB 二进制块、512 KiB 窗口接收确认，电脑上传暂存超过 1 MiB 后自动使用磁盘，手机下载原文件逐窗口写入缓存并验证最终长度。配置目标：单素材上传 500 MiB，单原文件下载 2 GiB。受 ComfyUI `--max-upload-size`、磁盘空间、手机文件选择器和网络质量约束；尚不可承诺目标上限已真机验收。响应内存预览上限 32 MiB，较大的结果请用原文件下载。
- 中继备用仍限上传 30 MiB / 下载 32 MiB；它会转发业务数据。P2P 连接失败且尚未发送请求时允许退回中继，已发送的请求失败不自动重新提交。当前没有跨连接断点续传或大文件自动重试；断线需手动操作，检查任务状态后重试。
- P2P 采用 WebRTC DTLS 加密数据通道；信令经过所信任中继和 HTTPS。服务器仅保存认证哈希、配置及当前临时信令/请求；不落盘业务数据。P2P 流量不经服务器；中继转发模式处理业务明文（TLS 链路加密）。请只配对可信设备。
- 工作流权限与原 0.05 一致：只允许指定 ComfyUI API、输出仅匹配任务历史、单个排队任务取消。不会自动重提、操作任意端口或访问任意文件。不要导入不可信工作流和节点。电脑睡眠/关机/ComfyUI 停止时不可使用。
- 真实异地可用性需用户实际网络测验，运营商 NAT 可能阻止直连；必须保留备用通道。
