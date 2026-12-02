"""Windows application entry point."""
import json
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from latula_connector_assistant.gui import App
from latula_connector_assistant.vault import Vault


def self_test(report):
    from latula_connector_assistant.config import validate
    from latula_connector_assistant import VERSION, PROTOCOL
    # Synthetic credentials; no public network or actual model.
    bundle=validate({"relay":"https://relay.example.invalid","device":"fixture-device","agent_token":"a"*43,"comfy_port":8188,"stun_servers":[]},
                    {"address":"https://relay.example.invalid/latula/v1/devices/fixture-device","token":"b"*43})
    report=Path(report)
    try:
        with tempfile.TemporaryDirectory() as directory:
            vault=Vault(Path(directory)/"pair.dpapi")
            root=tk.Tk();app=App(root,vault,enable_tray=False,auto_diagnose=False);root.update()
            from unittest.mock import patch, PropertyMock
            app.set_bundle(validate(bundle["agent"]))
            assert vault.load()["phone"] is None
            assert "尚缺手机配对文件" in app.phone_info.get()
            assert app.start_btn["state"] == "normal" and app.copy_btn["state"] == "normal"
            assert app.port.get() == "8188" and app.server_info.get() == "https://relay.example.invalid"
            phone_path = Path(directory) / "phone-pairing.json"
            phone_path.write_text(json.dumps(bundle["phone"]), encoding="utf-8")
            wrong_path = Path(directory) / "wrong.json"
            wrong_path.write_text(json.dumps({**bundle["phone"], "address": "https://wrong.example.invalid/"}), encoding="utf-8")
            with patch.object(type(app.runtime), "running", new_callable=PropertyMock, return_value=True):
                app._refresh()
                assert app.add_phone_btn["state"] == "normal" and app.stop_btn["state"] == "normal"
                with patch("tkinter.filedialog.askopenfilename", return_value="") as choose:
                    app.copy_btn.invoke()
                    choose.assert_called_once()
                    assert "未导入" in app.footer.get() and vault.load()["phone"] is None
                with patch("tkinter.filedialog.askopenfilename", return_value=str(wrong_path)), patch("tkinter.messagebox.showerror") as error:
                    app.qr_btn.invoke()
                    error.assert_called_once()
                    assert vault.load()["phone"] is None
                with patch("tkinter.filedialog.askopenfilename", return_value=str(phone_path)), patch("tkinter.messagebox.showerror", side_effect=RuntimeError("QR failed")):
                    app.qr_btn.invoke()
                    root.update()
                assert app.runtime.running and app.stop_btn["state"] == "normal"
            assert vault.load() == bundle
            assert b"a"*43 not in vault.path.read_bytes() and b"b"*43 not in vault.path.read_bytes()
            assert any(isinstance(w, tk.Toplevel) and any(getattr(child, "image", None) for child in w.winfo_children()) for w in root.winfo_children())
            for w in root.winfo_children():
                if isinstance(w, tk.Toplevel):
                    w.destroy()
            app.copy_btn.invoke()
            assert json.loads(root.clipboard_get()) == bundle["phone"]
            app._clear_clipboard(app.clipboard_secret)
            export_path = Path(directory) / "exported.json"
            with patch("tkinter.messagebox.askyesno", return_value=True), patch("tkinter.filedialog.asksaveasfilename", return_value=str(export_path)):
                app.export_btn.invoke()
            assert json.loads(export_path.read_text(encoding="utf-8")) == bundle["phone"]
            # Optional screenshot (runner must have interactive desktop).
            screenshot=False
            try:
                from PIL import ImageGrab
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab((x,y,x+root.winfo_width(),y+root.winfo_height())).save(report.with_suffix(".png"))
                screenshot=True
            except Exception:pass
            app.exiting=True;root.destroy()
        report.write_text(json.dumps({"ok":True,"version":VERSION,"protocol":PROTOCOL,"frozen":bool(getattr(sys,"frozen",False)),"dpapi":True,"gui":True,"qr":True,"clipboard":True,"export":True,"agent_only":True,"screenshot":screenshot}),encoding="utf-8")
    except Exception as exc:
        report.write_text(json.dumps({"ok":False,"error":type(exc).__name__}),encoding="utf-8")
        raise SystemExit(1)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--self-test":self_test(sys.argv[2])
    else:
        root=tk.Tk();App(root);root.mainloop()
