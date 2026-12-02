# 拉图 · 连接助手 Windows 0.03

独立子应用，复用拉图 0.06 的 ComfyUI 专用远程连接协议。与手机客户端同仓库、独立版本与发布标签，不修改 APK 的版本或签名。

## 普通用户

1. 从 [Windows 子应用发布页](https://github.com/guqincheng95/comfyui_latula/releases/tag/desktop-v0.03) 下载 `Latula-Connector-Assistant-v0.03.exe`，双击运行（Windows x64）。
2. 由部署人员完成 HTTPS 信令及 STUN 配置，并提供对应的 `connector.json` 与 `phone-pairing.json`。无需自己编辑文件；点「导入配对资料」选择 connector.json，自动读取同目录 phone-pairing.json。若只导入了电脑文件，点击任一手机配对操作即可选择同一设备的 phone-pairing.json。也可以通过「导入手机配对文件」单独补充，运行中的电脑连接会继续使用原凭据。
3. 正常启动自己的 ComfyUI，确认本地端口（默认 8188），点击「检测服务」「启动连接」。电脑运行组件独立于 ComfyUI，不必安装 Python、自定义节点或依赖。
4. 将手机配对信息通过自己可控的私密方式传到手机，然后在拉图装配工作流 → 配对远程电脑 → 粘贴「手机配对 JSON」。二维码可用支持复制纯文本的手机系统扫一扫识别，再把完整 JSON 粘贴到该输入框。若扫码工具只能预览或搜索文本，使用连接助手的「复制配对」或「导出」，再通过私密渠道传给手机。0.06.2 APK 没有内置扫描入口。
5. 电脑关窗口可进入系统托盘，点击托盘恢复或主动退出。停止助手仅断开连接，不会关闭 ComfyUI 或取消其已提交任务。

若安装过旧的自定义节点版：选择 ComfyUI 安装目录（支持整合包内 ComfyUI 子目录），点击「迁移旧插件」，经确认后将旧 connector.json 改名备份。请在无任务时正常重启 ComfyUI，再启动助手，避免一台设备同时注册两次。不要同时运行旧插件和独立助手。未选择路径不会自动搜索整个磁盘。

## 连接与隐私

配对信息通过当前 Windows 用户 DPAPI 加密，默认保存在 `%LOCALAPPDATA%\Latula\Connector\pairing.dpapi`，不在日志显示令牌。导出/复制由用户显式操作，保管好原始配对文件；删除本机配对不等于撤销服务器权限。连接助手只访问 127.0.0.1 指定端口及配置中的自有 HTTPS 信令与 STUN，不开放新的本地服务或通用代理，不执行任意命令。直连状态是已建立的 WebRTC 会话数，不是当前传输路径的实时吞吐；是否使用 HTTPS 中继由手机端工作台显示。暂未实现实时速度图、自动更新、开机自启。重启助手后需要点击启动连接。

服务器仍按 [0.06 部署指南](../docs/REMOTE_CONNECTION.md) 配置；本程序并不自动购买/创建公网服务器或自行注册设备。单文件 EXE 由 GitHub Windows runner 打包；目前无 Windows Authenticode 软件签名，首次启动可能出现 SmartScreen 检查，请核对官方发行页 SHA256，勿改变系统安全设置。独立版本更新时下载并替换 EXE 即可，加密配置仍在本机。

## 开发

Windows Python 3.12 x64（开发环境需要，用户不需要）：
```powershell
python -m pip install -r desktop/requirements.txt
$env:PYTHONPATH = "$pwd/desktop;$pwd/remote"
python -m unittest discover -s desktop/tests -v
python desktop/main.py
```

构建与 EXE 自检见 `.github/workflows/windows-connector.yml`。测试使用本机合成 TLS 证书、虚拟配对和模拟 ComfyUI，不运行真实生成、不访问付费 API。现有手机协议仍使用 0.06。
