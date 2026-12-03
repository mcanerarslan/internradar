from __future__ import annotations

import os
import socket
import threading
import time
import webbrowser

import uvicorn


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    lan_ip = _get_lan_ip()
    local_url = f"http://127.0.0.1:{port}"
    print("=" * 48)
    print(" Staj Başvuru Sistemi başlatılıyor...")
    print(f" Bilgisayar       : {local_url}")
    print(f" Telefon (Wi-Fi)  : http://{lan_ip}:{port}")
    print(" Kapatmak için Ctrl+C")
    print("=" * 48)

    threading.Thread(
        target=lambda: (time.sleep(1.2), webbrowser.open(local_url)),
        daemon=True,
    ).start()
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
