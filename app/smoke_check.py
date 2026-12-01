"""Tự kiểm tra nhanh môi trường: đủ thư viện, đọc được bộ dữ liệu, engine chạy ra đúng kết quả, hỏi đáp trả lời được.
Chạy: python app/smoke_check.py   (in "KIEM TRA OK" nếu mọi thứ sẵn sàng)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def step(name, fn):
    t0 = time.time()
    try:
        info = fn()
        print(f"  [OK]  {name}{(' - ' + info) if info else ''}  ({time.time() - t0:.1f}s)", flush=True)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  [LOI] {name}: {type(e).__name__}: {e}", flush=True)
        return False


def main() -> int:
    print(f"Kiem tra FinReport Intelligence - Python {sys.version.split()[0]} ({sys.executable})", flush=True)
    ok = True

    def libs():
        import numpy, pandas, plotly, pyarrow, streamlit  # noqa: F401,E401
        return f"streamlit {streamlit.__version__}, pandas {pandas.__version__}, numpy {numpy.__version__}"
    ok &= step("Thu vien", libs)
    if not ok:
        return 1
    import core as C
    state = {}

    def data():
        root = C.default_datapack()
        if root is None:
            raise FileNotFoundError("khong thay thu muc datapack")
        state["root"] = Path(root)
        return str(root)
    ok &= step("Bộ dữ liệu", data)
    if not ok:
        return 1

    def engine():
        r = C.run_all(state["root"])
        state["r"] = r
        n, vf = len(r["out"]), int((r["validation"].status == "PASS").sum())
        if n != 60:
            raise ValueError(f"so dong ket qua {n} (mong doi 60)")
        return f"60 company-year, kiem tra du lieu {vf}/{len(r['validation'])}, engine {r['pipeline_ms']:.0f} ms"
    ok &= step("Engine", engine)

    def qa():
        ak = C.A.Asker(C.QA.QAEngine(state["root"]), state["r"]["out"])
        a = ak.ask("so sanh tinh hinh tai chinh Tan Khai va Dai Thanh")
        if a["intent"] != "COMPARE_OVERVIEW":
            raise ValueError(a["title"])
        return a["title"]
    ok &= step("Hoi dap", qa)

    def log():
        return str(C.log_path())
    ok &= step("Nhat ky quyet dinh ghi duoc", log)
    print("\nKIEM TRA OK - app san sang chay." if ok else "\nCO LOI - xem chi tiet o tren.", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
