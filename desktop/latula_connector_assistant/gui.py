"""The user-facing connector: explicit pairing, local-only engine and a tray."""
import json
from pathlib import Path
from queue import Empty, SimpleQueue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from urllib.parse import urlsplit
from . import VERSION, PROTOCOL
from .config import import_pairing, read_json, validate, find_legacy
from .runtime import Runtime, diagnose
from .vault import Vault

BG="#101a25";PANEL="#182637";DEEP="#101d2c";GOLD="#ddae68";LIGHT="#f4e9d7";MUTED="#a4b4c4";GREEN="#91d5b1";RED="#f2a3a3";BORDER="#304357"
FONT=("Microsoft YaHei UI",10);SMALL=("Microsoft YaHei UI",9);TITLE=("Microsoft YaHei UI",24,"bold")


class App:
    def __init__(self,root,vault=None,*,enable_tray=True,auto_diagnose=True):
        self.root=root;self.vault=vault or Vault();self.events=SimpleQueue();self.runtime=Runtime(self.events)
        self.bundle=None;self.comfy_root=None;self.diagnosing=False;self.exiting=False;self.tray=None;self.tray_ready=False
        self.auto_diagnose=auto_diagnose;self.last_check=0;self.clipboard_secret=None;self.clipboard_timer=None
        root.title("拉图 · 连接助手  "+VERSION);root.geometry("1000x660");root.minsize(860,610);root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW",self.hide)
        self.pair_info=tk.StringVar(value="尚未配对｜导入服务端提供的电脑配对文件")
        self.phone_info=tk.StringVar()
        self.server_info=tk.StringVar(value="—");self.device_info=tk.StringVar(value="—")
        self.local_info=tk.StringVar(value="未检测");self.relay_info=tk.StringVar(value="未连接")
        self.p2p_info=tk.StringVar(value="未连接");self.run_info=tk.StringVar(value="已停止")
        self.health_info=tk.StringVar(value="尚未验证");self.port=tk.StringVar(value="8188")
        self.path_info=tk.StringVar(value="可选：本地 ComfyUI 路径（仅用于旧插件迁移）")
        self.footer=tk.StringVar(value="拉图只连接本机 ComfyUI，不接管模型或启动器。")
        self._layout()
        try:self.bundle=self.vault.load()
        except Exception:self.footer.set("本机配对资料无法解密，请重新导入；原文件未被覆盖。")
        self._refresh()
        if enable_tray:self._start_tray()
        if auto_diagnose:self.check()
        root.after(140,self.tick)

    def label(self,parent,text="",*,var=None,color=LIGHT,size=10,bold=False,bg=PANEL,**kwargs):
        return tk.Label(parent,text=text,textvariable=var,fg=color,bg=bg,font=("Microsoft YaHei UI",size,"bold" if bold else "normal"),anchor="w",justify="left",**kwargs)
    def button(self,parent,text,command,accent=False):
        return tk.Button(parent,text=text,command=command,fg=BG if accent else LIGHT,bg=GOLD if accent else BORDER,
                         activebackground="#f0c88b" if accent else "#455973",activeforeground=BG if accent else LIGHT,
                         disabledforeground=MUTED,relief="flat",bd=0,padx=14,pady=9,font=FONT,cursor="hand2")
    def card(self,parent):
        return tk.Frame(parent,bg=PANEL,highlightthickness=1,highlightbackground=BORDER)
    def _layout(self):
        header=tk.Frame(self.root,bg=BG);header.pack(fill="x",padx=26,pady=(22,16))
        tk.Label(header,text="✦",font=("Segoe UI Symbol",29),bg=BG,fg=GOLD).pack(side="left",padx=(0,15))
        heading=tk.Frame(header,bg=BG);heading.pack(side="left")
        tk.Label(heading,text="拉图 · 连接助手",font=TITLE,bg=BG,fg=LIGHT).pack(anchor="w")
        self.label(heading,"LATULA  /  DESKTOP CONNECTOR",color=GOLD,size=9,bg=BG).pack(anchor="w")
        self.label(header,"V"+VERSION+"  /  协议 "+PROTOCOL,color=MUTED,bg=BG).pack(side="right",anchor="n",pady=4)
        body=tk.Frame(self.root,bg=BG);body.pack(fill="both",expand=True,padx=26)
        body.columnconfigure(0,weight=6,minsize=425);body.columnconfigure(1,weight=5,minsize=320);body.rowconfigure(0,weight=1)
        left=self.card(body);left.grid(row=0,column=0,sticky="nsew",padx=(0,10))
        right=self.card(body);right.grid(row=0,column=1,sticky="nsew",padx=(10,0))
        lf=tk.Frame(left,bg=PANEL);lf.pack(fill="both",expand=True,padx=20,pady=18)
        self.label(lf,"01  配对与本机服务",color=GOLD,size=13,bold=True).pack(fill="x",pady=(0,10))
        self.label(lf,var=self.pair_info,color=MUTED,size=9,wraplength=400).pack(fill="x")
        row=tk.Frame(lf,bg=PANEL);row.pack(fill="x",pady=(10,14))
        self.import_btn=self.button(row,"导入配对资料",self.choose_pair,True);self.import_btn.pack(side="left",fill="x",expand=True,padx=(0,5))
        self.add_phone_btn=self.button(row,"导入手机配对文件",self.choose_phone);self.add_phone_btn.pack(side="left",fill="x",expand=True,padx=(5,0))
        for title,var in [("信令服务器",self.server_info),("设备编号",self.device_info)]:
            self.label(lf,title,color=MUTED,size=9).pack(fill="x")
            self.label(lf,var=var,size=10,wraplength=390).pack(fill="x",pady=(2,8))
        tk.Frame(lf,bg=BORDER,height=1).pack(fill="x",pady=8)
        self.label(lf,"02  ComfyUI 本地端口",color=GOLD,size=13,bold=True).pack(fill="x")
        portrow=tk.Frame(lf,bg=PANEL);portrow.pack(fill="x",pady=(10,8))
        self.label(portrow,"127.0.0.1 :",color=MUTED).pack(side="left")
        self.port_entry=tk.Entry(portrow,textvariable=self.port,bg=DEEP,fg=LIGHT,insertbackground=LIGHT,relief="flat",font=("Consolas",14),width=8)
        self.port_entry.pack(side="left",ipady=5,padx=8)
        self.check_btn=self.button(portrow,"检测服务",self.check);self.check_btn.pack(side="right")
        self.label(lf,var=self.path_info,size=9,color=MUTED,wraplength=390).pack(fill="x",pady=(8,2))
        migrate=tk.Frame(lf,bg=PANEL);migrate.pack(fill="x",pady=(5,8))
        self.path_btn=self.button(migrate,"选择 ComfyUI 路径",self.choose_root);self.path_btn.pack(side="left",fill="x",expand=True,padx=(0,5))
        self.migrate_btn=self.button(migrate,"迁移旧插件",self.migrate);self.migrate_btn.pack(side="left",fill="x",expand=True,padx=(5,0))
        self.label(lf,"独立运行 · 无需 Python 或安装自定义节点",color=MUTED,size=9).pack(fill="x",pady=(7,0))

        rf=tk.Frame(right,bg=PANEL);rf.pack(fill="both",expand=True,padx=20,pady=18)
        self.label(rf,"03  连接状态",color=GOLD,size=13,bold=True).pack(fill="x")
        for title,var in [("电脑任务服务",self.local_info),("HTTPS 信令",self.relay_info),("P2P 会话",self.p2p_info),("服务器诊断",self.health_info)]:
            tile=tk.Frame(rf,bg=DEEP);tile.pack(fill="x",pady=(9,0))
            self.label(tile,title,color=MUTED,size=9,bg=DEEP).pack(fill="x",padx=12,pady=(7,0))
            value=self.label(tile,var=var,color=MUTED,size=11,bold=True,bg=DEEP);value.pack(fill="x",padx=12,pady=(1,8))
            var.trace_add("write",lambda *_,v=var,w=value:w.configure(fg=GREEN if any(k in v.get() for k in ("已在线","已连接","直连会话","正常")) else RED if any(k in v.get() for k in ("未响应","失败","不可达","中断","不匹配")) else MUTED))
        controls=tk.Frame(rf,bg=PANEL);controls.pack(fill="x",pady=(14,8))
        self.start_btn=self.button(controls,"▶ 启动连接",self.start,True);self.start_btn.pack(side="left",fill="x",expand=True,padx=(0,5))
        self.stop_btn=self.button(controls,"停止连接",self.stop);self.stop_btn.pack(side="left",fill="x",expand=True,padx=(5,0))
        self.label(rf,"04  手机配对",color=GOLD,size=12,bold=True).pack(fill="x",pady=(9,3))
        phone=tk.Frame(rf,bg=PANEL);phone.pack(fill="x",pady=(4,8))
        self.copy_btn=self.button(phone,"复制配对",self.copy_pairing);self.copy_btn.pack(side="left",fill="x",expand=True,padx=(0,4))
        self.qr_btn=self.button(phone,"显示二维码",self.show_qr);self.qr_btn.pack(side="left",fill="x",expand=True,padx=4)
        self.export_btn=self.button(phone,"导出",self.export_phone);self.export_btn.pack(side="left",fill="x",expand=True,padx=(4,0))
        self.label(rf,var=self.phone_info,color=MUTED,size=9,wraplength=320).pack(fill="x")
        footer=tk.Frame(self.root,bg=BG);footer.pack(fill="x",padx=26,pady=13)
        self.label(footer,var=self.footer,color=MUTED,size=9,bg=BG,wraplength=600).pack(side="left",fill="x",expand=True)
        self.clear_btn=self.button(footer,"清除本机配对",self.clear);self.clear_btn.pack(side="right",padx=(6,0))
        self.button(footer,"退出",self.quit).pack(side="right",padx=(8,0))

    def _refresh(self, *, update_port=True):
        active=self.runtime.running
        if self.bundle:
            agent=self.bundle["agent"];self.pair_info.set("电脑配对已导入 · 当前 Windows 用户加密保存")
            self.server_info.set(agent["relay"]);device=agent["device"];self.device_info.set(device[:8]+"…"+device[-4:])
            if update_port and not active:self.port.set(str(agent["comfy_port"]))
        else:
            self.pair_info.set("尚未配对｜导入服务端提供的电脑配对文件");self.server_info.set("—");self.device_info.set("—")
        have_phone=bool(self.bundle and self.bundle.get("phone"))
        if have_phone:
            self.phone_info.set("手机配对已就绪。用系统扫一扫复制二维码中的 JSON，再到拉图「配对远程电脑」粘贴。")
        elif self.bundle:
            self.phone_info.set("尚缺手机配对文件。点击上方操作或「导入手机配对文件」，选择同一设备的 phone-pairing.json。")
        else:
            self.phone_info.set("请先导入电脑配对文件 connector.json。")
        for btn,enabled in [(self.import_btn,not active),(self.add_phone_btn,bool(self.bundle)),
                         (self.start_btn,bool(self.bundle) and not active),(self.stop_btn,active),
                         (self.copy_btn,bool(self.bundle)),(self.qr_btn,bool(self.bundle)),(self.export_btn,bool(self.bundle)),
                         (self.clear_btn,bool(self.bundle) and not active),(self.migrate_btn,bool(self.comfy_root) and not active),
                         (self.path_btn,not active),(self.port_entry,not active)]:
            btn.configure(state="normal" if enabled else "disabled")

    def set_bundle(self,bundle):
        if self.runtime.running:raise ValueError("请先停止连接")
        self.vault.save(bundle);self.bundle=bundle;self._refresh()
        self.footer.set("配对资料已加密保存。确认本地 ComfyUI 启动后，点击启动连接。")
    def choose_pair(self):
        path=filedialog.askopenfilename(title="选择服务器提供的 connector.json",filetypes=[("配对文件","*.json")])
        if not path:return
        try:self.set_bundle(import_pairing(path))
        except Exception:messagebox.showerror("无法导入","请选择服务端生成的合法电脑配对资料，以及同目录匹配的手机配对资料。");return
        self.check()
    def choose_phone(self):
        if not self.bundle:
            return False
        path = filedialog.askopenfilename(
            parent=self.root, title="选择同一设备的手机配对文件 phone-pairing.json",
            filetypes=[("配对文件", "*.json")],
        )
        if not path:
            self.footer.set("未导入手机配对文件。可再次点击导入、显示二维码、复制配对或导出。")
            return False
        try:
            phone = read_json(path)
            if not isinstance(phone, dict):
                raise ValueError("手机配对文件应为 JSON 对象")
            bundle = validate(self.bundle["agent"], phone)
        except (OSError, ValueError):
            messagebox.showerror("无法导入", "请选择服务端为当前设备生成的 phone-pairing.json。", parent=self.root)
            return False
        try:
            self.vault.save(bundle)
        except Exception:
            messagebox.showerror("保存失败", "无法加密保存手机配对资料，请检查本机文件权限。", parent=self.root)
            return False
        # The running connection uses the unchanged agent credentials.
        self.bundle = bundle
        self._refresh(update_port=False)
        self.footer.set("手机配对已导入，可以显示二维码、复制或导出。")
        return True
    def choose_root(self):
        path=filedialog.askdirectory(title="选择 ComfyUI 根目录（或启动器整合包目录）")
        if path:
            self.comfy_root=Path(path);self.path_info.set(str(self.comfy_root));self._refresh()
    def migrate(self):
        legacy=find_legacy(self.comfy_root)
        if not legacy:messagebox.showinfo("旧插件迁移","所选目录未检测到已配置的旧拉图插件。");return
        if not messagebox.askyesno("备份并停用旧插件","将旧插件配对配置改名备份，不删除文件。随后请在没有任务时正常重启 ComfyUI，避免同时运行两个连接组件。继续？"):return
        backup=legacy.with_name(legacy.name+".backup-"+time.strftime("%Y%m%d-%H%M%S"))
        try:
            if not self.bundle:self.set_bundle(import_pairing(legacy))
            if backup.exists():raise FileExistsError()
            legacy.rename(backup)
            self.footer.set("旧配置已备份；请正常重启 ComfyUI，再启动连接助手。")
            messagebox.showinfo("迁移完成","已备份旧配置。请先正常重启 ComfyUI，再点击启动连接。")
        except Exception:messagebox.showerror("迁移失败","未能备份旧插件配置，请检查目录权限。")
    def get_port(self):
        try:port=int(self.port.get())
        except ValueError:port=0
        if not 1<=port<=65535:raise ValueError("请输入 1–65535 之间的端口")
        return port
    def check(self):
        if self.diagnosing:return
        try:port=self.get_port()
        except ValueError as e:self.footer.set(str(e));return
        self.diagnosing=True;self.last_check=time.monotonic()
        self.local_info.set("正在检测");self.health_info.set("正在检测");self.check_btn.configure(state="disabled")
        diagnose(self.events,port,self.bundle["agent"]["relay"] if self.bundle else None)
    def start(self):
        if not self.bundle or self.runtime.running:return
        if find_legacy(self.comfy_root):
            messagebox.showwarning("旧插件可能运行中","请先迁移旧插件配置并正常重启 ComfyUI，以免同一设备重复连接。");return
        try:
            agent={**self.bundle["agent"],"comfy_port":self.get_port()}
            self.bundle=validate(agent,self.bundle.get("phone"));self.vault.save(self.bundle)
            self.runtime.start(agent)
        except Exception:messagebox.showerror("启动失败","请检查本地端口及配对资料。");return
        self.run_info.set("运行中")
        if self.bundle.get("phone"):
            self.footer.set("连接助手已启动；保持 ComfyUI 运行，手机即可尝试配对。")
        else:
            self.footer.set("连接助手已启动。手机配对可在运行中补充。")
        self._refresh();self.check()
    def stop(self):
        self.runtime.stop();self.footer.set("正在关闭远程通道；不会停止 ComfyUI 或取消已提交任务。")
        self.stop_btn.configure(state="disabled")
    def _phone_text(self):
        if not self.bundle or not self.bundle.get("phone"):raise ValueError("没有手机配对")
        return json.dumps(self.bundle["phone"],ensure_ascii=False,separators=(",",":"))
    def _phone_for_action(self):
        if not self.bundle:
            return None
        if not self.bundle.get("phone") and not self.choose_phone():
            return None
        return self._phone_text()

    def copy_pairing(self):
        text = self._phone_for_action()
        if text is None:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update_idletasks()
            self.clipboard_secret = text
            if self.clipboard_timer is not None:
                self.root.after_cancel(self.clipboard_timer)
            self.clipboard_timer = self.root.after(60000, lambda: self._clear_clipboard(text))
            self.footer.set("已复制手机配对内容。请私密传到手机粘贴；60 秒后尝试清空剪贴板。")
        except tk.TclError:
            messagebox.showerror("复制失败", "暂时无法写入剪贴板，请重试或使用导出。", parent=self.root)

    def _clear_clipboard(self,text):
        self.clipboard_timer = None
        try:
            if self.root.clipboard_get()==text:self.root.clipboard_clear()
        except tk.TclError:pass
        if self.clipboard_secret==text:self.clipboard_secret=None
    def show_qr(self):
        text = self._phone_for_action()
        if text is None:
            return
        window = None
        try:
            import qrcode
            from PIL import ImageTk
            qr = qrcode.QRCode(border=4)
            qr.add_data(text)
            qr.make(fit=True)
            qr.box_size = max(2, 360 // (qr.modules_count + 2 * qr.border))
            image = qr.make_image().convert("RGB")
            window = tk.Toplevel(self.root)
            window.title("拉图 · 私密手机配对")
            window.configure(bg=BG)
            window.transient(self.root)
            pic = ImageTk.PhotoImage(image, master=window)
            label = tk.Label(window, image=pic, bg=BG)
            label.image = pic
            label.pack(padx=20, pady=20)
            self.label(window, "用手机系统扫一扫，复制识别结果，再到拉图「配对远程电脑」粘贴。\n二维码包含手机访问凭据，请妥善保管。", color=LIGHT, bg=BG, wraplength=360).pack(padx=20, pady=(0, 10))
            self.button(window, "关闭", window.destroy).pack(pady=(0, 15))
            window.lift()
            self.footer.set("已打开手机配对二维码。")
        except Exception:
            if window is not None:
                window.destroy()
            messagebox.showerror("二维码无法打开", "可使用复制或导出手机配对。", parent=self.root)

    def export_phone(self):
        text = self._phone_for_action()
        if text is None:
            return
        if not messagebox.askyesno("私密导出", "配对文件包含访问凭据，仅供自己的手机使用。继续？", parent=self.root):
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title="私密保存手机配对", initialfile="phone-pairing.json",
            defaultextension=".json", filetypes=[("JSON 文件", "*.json")],
        )
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
            self.footer.set("手机配对文件已导出，请妥善保管。")
        except OSError:
            messagebox.showerror("导出失败", "无法保存到选定位置。", parent=self.root)

    def clear(self):
        if self.runtime.running:return
        if not messagebox.askyesno("清除本机配对","仅删除此 Windows 用户的已保存配对资料，不撤销服务器配对。继续？"):return
        try:self.vault.clear();self.bundle=None;self._refresh();self.health_info.set("尚未验证");self.footer.set("本机配对已清除。")
        except Exception:messagebox.showerror("清除失败","请检查本机文件权限。")
    def tick(self):
        if self.exiting:return
        for _ in range(100):
            try:key,value=self.events.get_nowait()
            except Empty:break
            if key=="relay":self.relay_info.set(value)
            elif key=="p2p":self.p2p_info.set(value)
            elif key=="run":
                self.run_info.set(value)
                if value=="已停止":self.root.after(180,self._refresh)
            elif key=="local":self.local_info.set(value)
            elif key=="health":self.health_info.set(value)
            elif key=="checked":self.diagnosing=False;self.check_btn.configure(state="normal")
            elif key=="diagnostic":self.footer.set(value)
            elif key=="tray":self.tray_ready=True
            elif key=="show":self.root.deiconify();self.root.lift()
            elif key=="quit":self.quit()
        if self.auto_diagnose and not self.diagnosing and self.runtime.running and time.monotonic()-self.last_check>30:self.check()
        self.root.after(140,self.tick)
    def _start_tray(self):
        def target():
            try:
                import pystray
                from PIL import Image,ImageDraw
                image=Image.new("RGBA",(64,64),BG);d=ImageDraw.Draw(image)
                d.rounded_rectangle((3,3,60,60),radius=13,fill=BG,outline=GOLD,width=3)
                d.line([(15,41),(32,15),(49,41)],fill=GOLD,width=5);d.line([(23,34),(41,34)],fill=GOLD,width=4)
                self.tray=pystray.Icon("Latula",image,"拉图连接助手",menu=pystray.Menu(
                    pystray.MenuItem("打开连接助手",lambda:self.events.put(("show",True)),default=True),
                    pystray.MenuItem("退出",lambda:self.events.put(("quit",True)))))
                def setup(icon):icon.visible=True;self.events.put(("tray",True))
                self.tray.run(setup)
            except Exception:pass
        threading.Thread(target=target,daemon=True,name="LatulaTray").start()
    def hide(self):
        if self.tray_ready:self.root.withdraw()
        else:self.quit()
    def quit(self):
        if self.exiting:return
        if self.runtime.running and not messagebox.askyesno("退出连接助手","退出将断开远程连接，但不会停止 ComfyUI。确定退出？"):return
        self.exiting=True;self.runtime.stop()
        if self.clipboard_secret:self._clear_clipboard(self.clipboard_secret)
        if self.tray:
            threading.Thread(target=self.tray.stop,daemon=True).start()
        deadline=time.monotonic()+5
        def finish():
            if self.runtime.running and time.monotonic()<deadline:self.root.after(100,finish)
            else:self.root.destroy()
        finish()
