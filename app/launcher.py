"""Khởi động FinReport Intelligence trên máy bất kỳ (Windows, macOS, Linux).

- Chỉ nghe ở 127.0.0.1: không cần mạng, Windows không hỏi tường lửa.
- Tự chọn cổng trống từ 8501 đến 8520 và tự mở trình duyệt đúng địa chỉ.
- Không hỏi email lần đầu, không gửi thống kê sử dụng, không theo dõi thay đổi tệp.
Chạy: python app/launcher.py
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "streamlit_app.py"


def free_port(start: int = 8501, end: int = 8520) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit(f"Khong tim duoc cong trong tu {start} den {end}. Hay dong bot ung dung khac roi chay lai.")


def open_when_ready(url: str, port: int, timeout: float = 90.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                time.sleep(1.0)
                if os.environ.get("FINREPORT_NO_BROWSER") != "1":
                    webbrowser.open(url)
                print(f"\n  FinReport Intelligence da san sang: {url}\n  (Neu trinh duyet khong tu mo, hay mo Chrome/Edge va go dia chi tren.)\n"
                      "  Dong cua so nay de tat app.\n", flush=True)
                return
        time.sleep(0.5)
    print(f"\n  App khoi dong cham hon binh thuong. Thu mo trinh duyet tai {url}\n", flush=True)


def main() -> None:
    os.chdir(ROOT)                      # để Streamlit đọc .streamlit/config.toml của app
    if len(str(ROOT)) > 100:
        print("  Canh bao: duong dan thu muc qua dai, nen chep thu muc app ra goc o dia (vi du C:\\FinReport hoac E:\\FinReport).",
              flush=True)
    port = int(os.environ.get("FINREPORT_PORT") or free_port())
    url = f"http://127.0.0.1:{port}"
    print(f"  Dang khoi dong FinReport Intelligence (Python {sys.version.split()[0]}) ...", flush=True)
    threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()
    from streamlit.web import cli as stcli
    sys.argv = ["streamlit", "run", str(APP),
                "--server.address", "127.0.0.1", "--server.port", str(port), "--server.headless", "true",
                "--server.fileWatcherType", "none", "--browser.gatherUsageStats", "false",
                "--global.developmentMode", "false"]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
