"""
Запуск "Личного финансового помощника" как настольного приложения.

Открывает Streamlit-сервер в фоне и показывает интерфейс в отдельном
нативном окне (без адресной строки браузера) через pywebview —
выглядит и ощущается как обычная программа.

Запуск: python desktop.py
(или дважды кликните по "Запуск.bat" на Windows / "Запуск.command" на macOS)
"""

import subprocess
import sys
import os
import time
import socket
import webview

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 8765


def _port_is_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_streamlit():
    return subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run", os.path.join(APP_DIR, "app.py"),
            "--server.headless=true",
            f"--server.port={PORT}",
            "--browser.gatherUsageStats=false",
            "--server.address=127.0.0.1",
        ],
        cwd=APP_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    proc = start_streamlit()

    # Ждём, пока сервер поднимется (до ~20 секунд)
    for _ in range(40):
        if _port_is_open(PORT):
            break
        time.sleep(0.5)

    window = webview.create_window(
        "Личный финансовый помощник",
        f"http://127.0.0.1:{PORT}",
        width=1360,
        height=860,
        min_size=(1000, 650),
    )
    webview.start()

    # После закрытия окна — гасим сервер Streamlit
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


if __name__ == "__main__":
    main()
