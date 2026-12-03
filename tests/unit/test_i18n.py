"""Song ngữ giao diện: mọi chuỗi đưa qua T() đều có bản tiếng Anh, tham số khớp nhau, và English đổi được chữ lẫn số."""
from __future__ import annotations

import ast
import string
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"


def _const_str(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def literal_keys() -> set[str]:
    """Chuỗi hằng là đối số đầu của T(...) trong app/ (AST, nên chuỗi nối liền nhiều dòng vẫn ra một khóa)."""
    keys: set[str] = set()
    for f in APP.rglob("*.py"):
        if f.name == "i18n_en.py":
            continue
        tree = ast.parse(f.read_text(encoding="utf-8-sig"))   # có tệp lưu kèm BOM
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "T" and n.args:
                s = _const_str(n.args[0])
                if s is not None:
                    keys.add(s)
            # danh sách giá trị hiển thị qua format_func=T / T(p): trang, nguồn dữ liệu, mức lọc cảnh báo
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"PAGES", "modes", "lv"} for t in n.targets):
                for c in ast.walk(n.value):
                    if isinstance(c, ast.IfExp):
                        continue
                    if isinstance(n.value, ast.Dict) and c in n.value.values:
                        continue
                    s = _const_str(c)
                    if s is not None:
                        keys.add(s)
    return keys


def data_keys() -> set[str]:
    """Nhãn trong bảng dữ liệu của core/kpi được dịch khi hiển thị (LDict, T(lab), th_label)."""
    import core as C

    keys = set()
    for d in (C.HEALTH_VI, C.SCEN_VI, C.TAG_VI, C.FIELD_VI):
        keys |= set(dict.values(d))
    keys |= {m[1] for m in C.METRICS}
    keys |= {lab for _k, lab, *_ in C.TH_ALL}
    keys |= {g for g, _items in C.TH_MORE}
    keys |= {v[1] for v in C.SIGNALS.values()} | {v[2] for v in C.SIGNALS.values()}
    keys |= {lab for _k, lab in C.SCORES}
    keys |= set(C.KP.BASELINE_NAMES.values())
    keys |= {"Tệp", "Trường", "Công ty", "Năm", "Gốc", "Mới", "Ghi chú", "tự cân đối"}   # cột của core.run_variant
    return keys


def all_keys() -> set[str]:
    return literal_keys() | data_keys()


def fields(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def test_every_ui_string_has_english():
    from i18n_en import EN

    missing = sorted(k for k in all_keys() if k not in EN)
    assert not missing, f"{len(missing)} chuỗi chưa có bản tiếng Anh:\n" + "\n".join(missing[:40])


def test_placeholders_match():
    from i18n_en import EN

    bad = [(k, v) for k, v in EN.items() if fields(k) != fields(v)]
    assert not bad, f"Tham số khác nhau: {bad[:10]}"


def test_english_has_no_vietnamese_letters():
    from i18n_en import EN

    vi = set("ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ")
    bad = [v for v in EN.values() if vi & set(v.lower())]
    assert not bad, f"Bản tiếng Anh còn chữ tiếng Việt: {bad[:10]}"


@pytest.fixture
def english():
    import i18n

    i18n._OVERRIDE = "en"
    yield
    i18n._OVERRIDE = None


def test_switch_changes_text_and_numbers(english):
    import core as C
    from i18n import T

    assert T("Năm {y}", y=2025) == "Year 2025"
    assert C.SCEN_VI["LIQUIDITY_STRESS"] == "Liquidity stress"
    assert C.vn(12345.6, 1) == "12,345.6"


def test_vietnamese_default_unchanged():
    import core as C
    from i18n import T

    assert T("Năm {y}", y=2025) == "Năm 2025"
    assert C.SCEN_VI["LIQUIDITY_STRESS"] == "Căng thẳng thanh khoản"
    assert C.vn(12345.6, 1) == "12.345,6"
