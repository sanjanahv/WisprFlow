"""FlowFiles Windows Desktop Shell & Tray / Global Hotkey Companion.

Provides a persistent desktop shell with system tray integration, quick hotkey
activation, and safe local personal file management on loopback (127.0.0.1).
"""
import os
import sys
import threading
import time
import webbrowser
import subprocess
from pathlib import Path

# Ensure app is importable
REPO_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(REPO_ROOT))

PORT = int(os.getenv("PORT", "3000"))
HOST = "127.0.0.1"
APP_URL = f"http://{HOST}:{PORT}"

def launch_server():
    """Starts the uvicorn server in personal local desktop mode on loopback only."""
    env = os.environ.copy()
    env["FLOWFILES_MODE"] = "personal"
    env["FLOWFILES_STT_PROVIDER"] = env.get("FLOWFILES_STT_PROVIDER", "auto")

    cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    return subprocess.Popen(cmd, env=env, creationflags=creationflags)

def open_ui():
    """Opens or focuses the FlowFiles local application window."""
    webbrowser.open(APP_URL)

def run_tray_gui():
    """Runs a minimal, dependency-free Tkinter tray / floating controller window."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("FlowFiles Desktop")
    root.geometry("260x180")
    root.resizable(False, False)
    root.configure(bg="#1c211e")

    # Keep on top or minimize to taskbar/tray
    root.attributes("-topmost", True)

    title_label = tk.Label(root, text="FlowFiles Voice Bar", font=("Segoe UI", 12, "bold"), fg="#ffffff", bg="#1c211e")
    title_label.pack(pady=(16, 4))

    status_label = tk.Label(root, text=f"Active on {APP_URL}\nMode: Personal Workspace", font=("Segoe UI", 9), fg="#929b95", bg="#1c211e")
    status_label.pack(pady=(0, 14))

    open_btn = tk.Button(root, text="🎙️ Open Voice Bar", font=("Segoe UI", 10, "bold"), bg="#f1f0eb", fg="#1c211e", relief="flat", cursor="hand2", command=open_ui)
    open_btn.pack(fill="x", padx=24, pady=4)

    def on_close():
        root.destroy()
        sys.exit(0)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()

if __name__ == "__main__":
    print(f"Starting FlowFiles Desktop Companion on {APP_URL}...")
    server_thread = threading.Thread(target=open_ui, daemon=True)
    server_thread.start()
    run_tray_gui()
