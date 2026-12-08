#!/usr/bin/env python3
"""Bioenergy Station desktop launcher (PyInstaller entry point).

Starts the local FastAPI service on 127.0.0.1, opens the station page in the
default browser and keeps a small control window. Everything runs locally;
the only optional network use is the DeepSeek chat configured inside the page.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_TITLE = "生物能源试验站 · 站长版"
APP_DIR = Path(os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or Path.home()) / "BioenergyStation"
LOG_DIR = APP_DIR / "logs"


def bundle_base() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[1]


BASE = bundle_base()


def prepare_environment() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
    logging.basicConfig(
        filename=str(LOG_DIR / "station.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )


def free_port(start: int = 8848, stop: int = 8860) -> int:
    for port in range(start, stop):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("没有可用的本机端口（8848–8859）。")


def is_healthy(port: int, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as resp:
            return resp.status == 200 and json.loads(resp.read()).get("ok") is True
    except Exception:  # noqa: BLE001
        return False


def wait_healthy(port: int, seconds: float = 90.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if is_healthy(port):
            return True
        time.sleep(0.3)
    return False


def find_running() -> int | None:
    for port in range(8848, 8860):
        if is_healthy(port):
            return port
    return None


def deepseek_status(port: int) -> str:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stationmaster/settings", timeout=2) as resp:
            data = json.loads(resp.read())
        if data.get("configured"):
            return f"DeepSeek 已连接 · {data.get('model', '')}"
        if data.get("local_model"):
            return "本机模型已启用"
        return "DeepSeek 未连接 · 规则问答可用"
    except Exception:  # noqa: BLE001
        return "DeepSeek 状态未知"


def error_box(message: str) -> None:
    logging.error(message)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_TITLE, message)
        root.destroy()
    except Exception:  # noqa: BLE001
        pass


def open_url(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        logging.exception("cannot open browser")


def show_window(port: int, url: str, server) -> None:
    import tkinter as tk
    from tkinter import messagebox

    bg = "#101817"
    surface = "#182321"
    line = "#33413F"
    text = "#EDF3ED"
    muted = "#B0C0B8"
    mint = "#9BE3CC"
    gold = "#E3C47E"

    root = tk.Tk()
    root.title(APP_TITLE)
    root.configure(bg=bg)
    root.geometry("480x330")
    root.resizable(False, False)
    icon = BASE / "icon.ico"
    if icon.exists():
        try:
            root.iconbitmap(default=str(icon))
        except Exception:  # noqa: BLE001
            pass

    def on_close() -> None:
        if messagebox.askokcancel(APP_TITLE, "停止本机试验站服务并退出？"):
            server.should_exit = True
            root.destroy()

    header = tk.Frame(root, bg=bg)
    header.pack(fill="x", padx=22, pady=(20, 6))
    tk.Label(header, text="生物能源试验站", bg=bg, fg=text, font=("Microsoft YaHei UI", 17, "bold")).pack(anchor="w")
    tk.Label(header, text="站长版 · 离线运行", bg=bg, fg=muted, font=("Microsoft YaHei UI", 10)).pack(anchor="w")

    dot = tk.Label(root, text="●  本机服务运行中", bg=bg, fg=mint, font=("Microsoft YaHei UI", 11, "bold"))
    dot.pack(anchor="w", padx=22, pady=(8, 0))
    tk.Label(root, text=url, bg=bg, fg=muted, font=("Consolas", 10)).pack(anchor="w", padx=22, pady=(2, 0))

    status = tk.Label(root, text="DeepSeek 状态检查中…", bg=bg, fg=gold, font=("Microsoft YaHei UI", 10))
    status.pack(anchor="w", padx=22, pady=(10, 0))

    def refresh_status() -> None:
        try:
            status.configure(text=deepseek_status(port))
        except Exception:  # noqa: BLE001
            pass

    threading.Timer(1.0, refresh_status).start()
    status.bind("<Button-1>", lambda _e: threading.Thread(target=refresh_status, daemon=True).start())

    buttons = tk.Frame(root, bg=bg)
    buttons.pack(fill="x", padx=22, pady=(16, 0))

    def open_station() -> None:
        open_url(url)

    def copy_url() -> None:
        root.clipboard_clear()
        root.clipboard_append(url)
        status.configure(text="地址已复制到剪贴板")

    def open_data_dir() -> None:
        try:
            os.startfile(str(APP_DIR))  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass

    def mk_button(parent, label, command, primary=False):
        return tk.Button(
            parent, text=label, command=command,
            bg=mint if primary else surface, fg="#0F1A17" if primary else text,
            activebackground=mint if primary else line,
            activeforeground="#0F1A17" if primary else text,
            relief="flat", bd=0, padx=14, pady=8,
            font=("Microsoft YaHei UI", 10, "bold" if primary else "normal"),
            cursor="hand2",
        )

    mk_button(buttons, "打开试验站", open_station, primary=True).pack(side="left")
    mk_button(buttons, "复制地址", copy_url).pack(side="left", padx=(8, 0))
    mk_button(buttons, "数据目录", open_data_dir).pack(side="left", padx=(8, 0))

    footer = tk.Frame(root, bg=bg)
    footer.pack(fill="x", padx=22, pady=(14, 0))
    tk.Label(footer, text="离线可用：仿真与规则问答不需要网络。", bg=bg, fg=muted,
             font=("Microsoft YaHei UI", 9)).pack(anchor="w")
    tk.Label(footer, text="DeepSeek 问答需要联网，可在页面站长浮窗里一次性设置。", bg=bg, fg=muted,
             font=("Microsoft YaHei UI", 9)).pack(anchor="w")
    tk.Label(footer, text="关闭此窗口即停止本机服务。", bg=bg, fg=line,
             font=("Microsoft YaHei UI", 9)).pack(anchor="w", pady=(4, 0))

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


def run() -> int:
    prepare_environment()
    logging.info("launcher start, frozen=%s base=%s", getattr(sys, "frozen", False), BASE)
    existing = find_running()
    if existing is not None:
        url = f"http://127.0.0.1:{existing}/static/station/index.html"
        logging.info("already running: %s", url)
        open_url(url)
        try:
            import tkinter as tk
            from tkinter import messagebox

            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(APP_TITLE, "试验站已经在运行，已为你打开页面。")
            root.destroy()
        except Exception:  # noqa: BLE001
            pass
        return 0

    port = free_port()
    url = f"http://127.0.0.1:{port}/static/station/index.html"
    sys.path.insert(0, str(BASE / "webdemo"))
    sys.path.insert(0, str(BASE))
    try:
        import uvicorn
        import app as webapp
    except Exception as exc:  # noqa: BLE001
        error_box(f"无法加载试验站程序：{type(exc).__name__}: {exc}\n\n日志：{LOG_DIR / 'station.log'}")
        return 1

    config = uvicorn.Config(webapp.app, host="127.0.0.1", port=port, log_level="warning",
                            log_config=None, access_log=False)
    server = uvicorn.Server(config)
    # The control window owns the main thread; run the ASGI server in a worker.
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    thread = threading.Thread(target=server.run, name="station-server", daemon=True)
    thread.start()
    if not wait_healthy(port):
        error_box(f"本机服务启动超时。\n\n端口：{port}\n日志：{LOG_DIR / 'station.log'}")
        server.should_exit = True
        return 1
    logging.info("server ready at %s", url)
    open_url(url)
    show_window(port, url, server)
    server.should_exit = True
    thread.join(timeout=8)
    logging.info("launcher exit")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
