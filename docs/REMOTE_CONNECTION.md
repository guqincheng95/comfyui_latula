# 拉图远程连接 · 0.05 自建验证版

## 为什么需要中继

原生 ComfyUI 的 `192.168.x.x` 地址只在相应局域网中可达。本版使用第一方 ComfyUI 插件、HTTPS 中继及 APK 的远程配对模块。电脑主动连接中继，手机发起认证请求，中继通过现有 WebSocket 将指定 ComfyUI 操作送达本机 `127.0.0.1:8188`。不用额外手机 VPN，不要求电脑有公网 IP；中继本身需要一个公网可达的 HTTPS 地址。没有预置第三方服务或免费的共享中继。

成熟架构参考：[Cloudflare Tunnel fundamentals](https://developers.cloudflare.com/tunnel/concepts/) 与 [frp concepts](https://gofrp.org/en/docs/concepts/)。拉图没有引入这些客户端，也没有做通用 TCP/SSH 转发。

## 部署步骤（管理员一次性配置）

1. 将 `latula-remote-relay-v0.05.zip` 解压到自己的服务器。需要 Python 3.10+、aiohttp 和可访问的有效 HTTPS 域名（如已有反向代理，将该域名转发到本机 8765，允许 WebSocket 和至少 160 秒请求）。
2. 在解压目录安装 `pip install -r requirements.txt`。生成配对文件：
   ```sh
   python provision.py --relay https://你的域名 --directory private-pairing
   ```
3. 启动中继：`python relay.py --devices private-pairing/devices.json`。默认绑定环回，仅用于已有 HTTPS 反向代理。也可使用有效证书直接提供 TLS，指定 `--host 0.0.0.0 --port 443 --tls-cert <证书路径> --tls-key <私钥路径>`。不要发布明文 HTTP 中继或配置文件。默认单进程，多个设备可由管理员合并不同设备 ID 的哈希记录后重启。生产环境需按实际并发、资源、入口限流、服务守护和证书续期配置；本版适用于个人测试。
4. 将 `latula-remote-connector-v0.05.zip` 解压，使 `ComfyUI/custom_nodes/comfyui_latula_connector/__init__.py` 存在。将 `private-pairing/connector.json` 通过私密渠道复制到这个插件目录。按电脑实际端口修改该文件的 `comfy_port`。重启 ComfyUI，终端应显示拉图组件已连接中继。未配置文件时插件不连接任何服务。
5. 手机安装 0.05 后进入装配台，选「配对远程电脑」，粘贴 `private-pairing/phone-pairing.json` 全部内容、导入 API JSON、测试连接并保存。原已导入工作流也可通过编辑→连接方式切换远程。手机切到移动数据后测试。远程模式中电脑 ComfyUI 可以只监听本机，不需要开启公网访问。

三个文件用途：`devices.json` 只放服务器（哈希）；`connector.json` 只给电脑（电脑凭据）；`phone-pairing.json` 只给手机（手机凭据）。不要提交 Git、公开发布或发送给其他人。清除手机配对仅删除本机凭据；若要撤销旧设备，还需在服务端移除对应设备记录或重新 provision 后更新配置、重启中继和重新配对。

## 当前能力和边界

- 使用原生 ComfyUI API 的工作流解析、参数模块和图鉴。远程通道限定系统信息、节点定义、素材上传、工作流提交、任务查询、单个排队任务取消和任务历史登记的媒体结果。没有任意地址访问、文件系统浏览、命令执行或通用网络代理。配对等同授权手机使用该电脑的 ComfyUI；只向自己的可信设备发放。工作流和自定义节点依然由电脑端负责安全与执行，勿运行不可信工作流。
- 手机配对凭据单独在 Android Keystore 加密。任务只记录中继地址、任务编号和结果路径；Relay 存哈希与临时请求，默认不落盘原图和提示词。HTTPS 保护传输，但中继处理明文业务数据（非端到端加密）；因此选择自己信任的中继。
- 上传单素材上限 30 MiB（含 multipart 请求 32 MiB），下载单原文件 32 MiB、同设备最多 4 个并行请求。第一版内存缓冲/Base64，不适合大视频和高并发。没有点对点自动打洞、自动发现、二维码扫码或部署公共服务器。后续可改流式大文件/分块、签名配对码和 P2P 优先。
- 断线会重新连接；提交请求不自动重发。电脑睡眠、关机或 ComfyUI 停止时远程不可用。断线时任务是否已接收须核对，历史记录保留。
- 本地模拟验收与异地真机验收不同，需实际部署 HTTPS 中继后完成不同网络测试。手机端使用标准 HTTPS，不依赖 Tailscale 等额外软件。
