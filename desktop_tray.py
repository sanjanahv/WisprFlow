"""FlowFiles Windows Desktop Shell & Global Hotkey Companion.

Provides a persistent desktop shell with global hotkey activation, independent
port 3001 binding, separate personal data directory, and local authentication token.
"""
import os
import sys
import threading
import time
import secrets
import webbrowser
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(REPO_ROOT))

# Strict personal mode port & data separation from public demo
PORT = int(os.getenv("FLOWFILES_PERSONAL_PORT", "3001"))
HOST = "127.0.0.1"
PERSONAL_DATA_DIR = Path(os.getenv("FLOWFILES_PERSONAL_DATA", REPO_ROOT / "data_personal")).resolve()
PERSONAL_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Generate local session authentication token
LOCAL_AUTH_TOKEN = os.getenv("FLOWFILES_LOCAL_TOKEN", secrets.token_hex(16))
APP_URL = f"http://{HOST}:{PORT}/?token={LOCAL_AUTH_TOKEN}"

_server_process = None

def launch_server():
    """Starts the uvicorn server in personal local desktop mode on port 3001 with loopback isolation."""
    global _server_process
    env = os.environ.copy()
    env["FLOWFILES_MODE"] = "personal"
    env["FLOWFILES_DATA"] = str(PERSONAL_DATA_DIR)
    env["FLOWFILES_LOCAL_TOKEN"] = LOCAL_AUTH_TOKEN
    env["FLOWFILES_STT_PROVIDER"] = env.get("FLOWFILES_STT_PROVIDER", "auto")

    cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    _server_process = subprocess.Popen(cmd, env=env, creationflags=creationflags)
    return _server_process

def open_ui():
    """Opens or focuses the FlowFiles local application window in the user's browser."""
    webbrowser.open(APP_URL)

def setup_global_hotkey():
    """Attempts to register a global Windows hotkey (Ctrl+Shift+Space) even when unfocused."""
    try:
        import keyboard
        keyboard.add_hotkey("ctrl+shift+space", open_ui)
        print("Global hotkey registered: Ctrl+Shift+Space")
    except Exception:
        # Fallback to floating controller window if keyboard hook is unavailable or lacks permission
        pass

def run_tray_gui():
    """Runs a minimal, dependency-free floating controller window."""
    import tkinter as tk

    root = tk.Tk()
    root.title("FlowFiles Desktop")
    root.geometry("280x210")
    root.resizable(False, False)
    root.configure(bg="#1c211e")

    # Keep on top as a floating capsule controller
    root.attributes("-topmost", True)

    title_label = tk.Label(root, text="FlowFiles Voice Bar", font=("Segoe UI", 12, "bold"), fg="#ffffff", bg="#1c211e")
    title_label.pack(pady=(14, 2))

    status_label = tk.Label(
        root,
        text=f"Port: {PORT} (Personal Mode)\nWorkspace: {PERSONAL_DATA_DIR.name}\nShortcut: Ctrl + Shift + Space",
        font=("Segoe UI", 8),
        fg="#929b95",
        bg="#1c211e",
        justify="center"
    )
    status_label.pack(pady=(0, 10))

    open_btn = tk.Button(
        root,
        text="🎙️ Open Voice Bar",
        font=("Segoe UI", 10, "bold"),
        bg="#f1f0eb",
        fg="#1c211e",
        relief="flat",
        cursor="hand2",
        command=open_ui
    )
    open_btn.pack(fill="x", padx=20, pady=4)

    info_label = tk.Label(root, text="Loopback isolated (127.0.0.1)", font=("Segoe UI", 7), fg="#646d67", bg="#1c211e")
    info_label.pack(pady=(4, 0))

    def on_close():
        if _server_process and _server_process.poll() is None:
            _server_process.terminate()
        root.destroy()
        sys.exit(0)

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()

if __name__ == "__main__":
    print(f"Launching FlowFiles Personal Mode on {APP_URL}...")
    launch_server()
    # Wait briefly for server startup
    time.sleep(1.2)
    setup_global_hotkey()
    open_ui()
    run_tray_gui()
