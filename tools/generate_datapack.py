"""Sinh bộ dữ liệu tổng hợp (synthetic) cho FinReport Intelligence – có thể tái lập hoàn toàn (seed cố định).

Chạy: python tools/generate_datapack.py [thư_mục_đích]      (mặc định: datapack/)

Mô hình
-------
12 doanh nghiệp hư cấu ngành sản xuất vật liệu xây dựng, 2021–2025, đơn vị triệu VND. Mỗi doanh nghiệp được mô tả bằng
các *biến điều khiển* theo năm (tăng trưởng doanh thu, biên gộp, số ngày thu tiền/tồn kho/trả tiền, nợ vay, capex, ...).
Ba báo cáo được dựng từ các biến đó sao cho luôn khép kín:

- Kết quả kinh doanh: doanh thu → giá vốn → lợi nhuận gộp → lợi nhuận hoạt động → LNTT → thuế 20% → LNST.
- Lưu chuyển tiền tệ (phương pháp gián tiếp): CFO = LNST + khấu hao − Δ(vốn lưu động); CFI, CFF từ capex, nợ vay, cổ tức.
- Bảng cân đối: tiền cuối kỳ = tiền đầu kỳ + lưu chuyển thuần; mọi khoản mục khác cập nhật từ dòng tiền tương ứng,
  nên Tổng tài sản = Nợ phải trả + Vốn chủ sở hữu đúng tới từng triệu đồng (số nguyên, không có số dư điều chỉnh).

Mỗi doanh nghiệp được cài một kịch bản tài chính (ổn định, tăng trưởng nóng nhưng tiền yếu, phình phải thu, phình tồn kho,
mở rộng nợ, suy giảm biên, căng thẳng thanh khoản, lợi nhuận lệch dòng tiền, kiệt quệ rồi phục hồi, hoạt động vượt trội,
cải thiện vận hành, rủi ro đa yếu tố). Tệp nhãn mẫu ghi lại kịch bản đã cài cho 18 doanh nghiệp-năm; vì dữ liệu và luật
cùng do dự án thiết kế, điểm số trên bộ này đo khả năng engine nhận ra các mẫu đã cài, không phải độ chính xác ngoài thực tế.

Các bảng tham chiếu (chỉ tiêu mẫu, đáp án câu hỏi) được tính bằng mã độc lập trong tệp này, không gọi engine.
"""
from __future__ import annotations

import csv
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEST = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "datapack"
YEARS = [2021, 2022, 2023, 2024, 2025]
SEED = 20261201
SNAPSHOT = "2026-12-01"
TAX = 0.20


# =====================================================================================================================
# 1. Hồ sơ doanh nghiệp và kịch bản
# =====================================================================================================================
@dataclass
class Co:
    cid: str
    name: str
    ticker: str
    hq: str
    founded: int
    size: str
    rev0: float                     # doanh thu năm 2020 (mở đầu)
    g: list                         # tăng trưởng doanh thu theo năm
    gm: list                        # biên gộp (tỷ lệ)
    dso: list                       # số ngày phải thu cuối kỳ (trên doanh thu)
    dio: list                       # số ngày tồn kho cuối kỳ (trên giá vốn)
    dpo: list                       # số ngày phải trả cuối kỳ (trên giá vốn)
    st_debt: list                   # nợ vay ngắn hạn (% doanh thu)
    lt_debt: list                   # nợ vay dài hạn (% doanh thu)
    sell: list = field(default_factory=lambda: [0.070] * 5)
    admin: list = field(default_factory=lambda: [0.050] * 5)
    capex: list = field(default_factory=lambda: [0.060] * 5)
    rate: list = field(default_factory=lambda: [0.075] * 5)
    debt_mat: list = field(default_factory=lambda: [35.0] * 5)
    payout: float = 0.30
    ppe0: float = 0.45              # TSCĐ mở đầu (% doanh thu 2020)
    cash0: float = 0.10
    da_rate: float = 0.085          # khấu hao (% TSCĐ đầu kỳ)
    other_inc: list = field(default_factory=lambda: [0.0] * 5)
    concentration: int = 18
    export: int = 20
    auditor: list = field(default_factory=lambda: ["UNMODIFIED"] * 5)
    note: list = field(default_factory=lambda: ["Hoạt động ổn định theo kế hoạch."] * 5)


def flat(v, n=5):
    return [v] * n


COMPANIES = [
    # Ổn định: tăng trưởng đều, biên và vòng quay vốn lưu động không đổi, đòn bẩy vừa phải.
    Co("C001", "Tân Khải Building Materials JSC", "TKB", "Hà Nội", 1996, "LARGE", 2_250_000,
       g=[.072, .078, .070, .074, .069], gm=[.291, .292, .290, .291, .292], dso=flat(52), dio=flat(78), dpo=flat(50),
       st_debt=flat(.070), lt_debt=flat(.120), concentration=14, export=24),
    # Tăng trưởng nóng nhưng tiền không về: doanh thu tăng mạnh nhờ nới tín dụng, phải thu phình, CFO/LNST giảm dần.
    Co("C002", "Quang Vinh Ceramics JSC", "QVC", "Bắc Ninh", 2003, "LARGE", 1_350_000,
       g=[.095, .150, .240, .210, .220], gm=[.270, .271, .269, .270, .268], dso=[56, 60, 68, 79, 96], dio=flat(80),
       dpo=flat(52), st_debt=[.07, .07, .08, .09, .10], lt_debt=flat(.11), concentration=22, export=12,
       note=["Hoạt động ổn định theo kế hoạch.", "Mở rộng kênh đại lý cấp 2.", "Nới thời hạn thanh toán cho đại lý mới.",
             "Tiếp tục chính sách bán chịu để giữ thị phần.", "Thời hạn tín dụng bình quân kéo dài thêm 30 ngày."]),
    # Phình phải thu: doanh thu chậm lại, khách hàng lớn kéo dài thanh toán năm 2024.
    Co("C003", "Ngọc Lâm Tiles JSC", "NLT", "Hải Phòng", 2005, "MEDIUM", 1_050_000,
       g=[.062, .058, .051, .042, .030], gm=flat(.280), dso=[54, 55, 59, 90, 94], dio=flat(79), dpo=flat(51),
       st_debt=flat(.075), lt_debt=flat(.100), concentration=31, export=8,
       note=["Hoạt động ổn định theo kế hoạch."] * 3 + ["Hai nhà thầu lớn chậm thanh toán.", "Đang đàm phán lịch trả nợ với khách hàng."]),
    # Phình tồn kho: sản xuất vượt nhu cầu năm 2024, hàng tồn kho tăng nhanh hơn nhiều so với doanh thu.
    Co("C004", "Đông Hải Paints JSC", "DHN", "Đà Nẵng", 2001, "MEDIUM", 1_150_000,
       g=[.052, .049, .040, .031, .038], gm=flat(.300), dso=flat(50), dio=[80, 82, 87, 127, 130], dpo=flat(52),
       st_debt=flat(.070), lt_debt=flat(.100), concentration=17, export=15,
       note=["Hoạt động ổn định theo kế hoạch."] * 3 + ["Tăng sản lượng trước mùa xây dựng nhưng tiêu thụ chậm.", "Tồn kho thành phẩm còn cao."]),
    # Mở rộng nợ: vay mạnh để xây nhà máy mới, đòn bẩy tăng, khả năng trả lãi giảm dần.
    Co("C005", "Vạn Xuân Steel JSC", "VXS", "Hưng Yên", 1999, "LARGE", 1_900_000,
       g=[.060, .062, .055, .050, .045], gm=[.240, .240, .236, .232, .228], dso=flat(48), dio=flat(76), dpo=flat(50),
       st_debt=[.080, .090, .150, .190, .260], lt_debt=[.150, .160, .240, .290, .330], rate=[.078, .080, .092, .098, .104],
       capex=[.06, .07, .16, .14, .12], payout=0.10,
       note=["Hoạt động ổn định theo kế hoạch.", "Chuẩn bị dự án nhà máy thép hình thứ hai.", "Giải ngân khoản vay dự án.",
             "Nhà máy mới chạy thử, chưa đạt công suất.", "Tái cấp vốn ngắn hạn với lãi suất cao hơn."]),
    # Suy giảm biên: giá nguyên liệu tăng không chuyển được sang giá bán, biên gộp và biên hoạt động giảm mạnh.
    Co("C006", "Phong Châu Glass JSC", "PCG", "Phú Thọ", 2007, "MEDIUM", 1_200_000,
       g=[.050, .045, .030, .020, .015], gm=[.300, .298, .278, .243, .238], dso=flat(52), dio=flat(80), dpo=flat(50),
       st_debt=flat(.070), lt_debt=flat(.110),
       note=["Hoạt động ổn định theo kế hoạch.", "Hoạt động ổn định theo kế hoạch.", "Giá cát và soda tăng mạnh.",
             "Không tăng được giá bán do cạnh tranh hàng nhập khẩu.", "Biên lợi nhuận chưa phục hồi."]),
    # Căng thẳng thanh khoản: tiền yếu, vốn lưu động phình, nợ đáo hạn ngắn tăng, khả năng trả lãi thấp.
    Co("C007", "Hoàng Sơn Cement JSC", "HSC", "Thanh Hóa", 2000, "LARGE", 1_600_000,
       g=[.050, .045, .035, .025, .020], gm=[.255, .253, .252, .250, .248], dso=[55, 57, 70, 72, 90], dio=[82, 85, 103, 104, 128],
       dpo=[50, 50, 55, 58, 60], st_debt=[.13, .14, .16, .17, .18], lt_debt=[.14, .14, .13, .13, .12],
       rate=[.085, .090, .098, .102, .108], debt_mat=[35.0, 42.0, 48.0, 48.0, 48.0], sell=flat(.080), payout=0.20,
       note=["Hoạt động ổn định theo kế hoạch.", "Nhu cầu xi măng nội địa chững lại.", "Gia hạn công nợ cho nhà phân phối.",
             "Phụ thuộc vốn vay ngắn hạn để tài trợ vốn lưu động.", "Dòng tiền kinh doanh âm, đang xin giãn nợ."]),
    # Lợi nhuận lệch dòng tiền: biên thuộc nhóm cao nhất ngành nhưng tiền thu về thấp do vốn lưu động phình.
    Co("C008", "Gia Khang Insulation JSC", "GKI", "Bình Dương", 2010, "MEDIUM", 950_000,
       g=[.080, .085, .075, .060, .070], gm=[.345, .346, .344, .345, .343], dso=[48, 49, 51, 71, 72], dio=[76, 78, 80, 104, 106],
       dpo=flat(50), st_debt=flat(.060), lt_debt=flat(.090), sell=flat(.065), admin=flat(.045), concentration=26, export=35,
       note=["Hoạt động ổn định theo kế hoạch."] * 3 + ["Ghi nhận doanh thu lớn từ dự án nhưng chưa thu tiền.", "Đang thu hồi công nợ dự án."]),
    # Kiệt quệ rồi phục hồi: lỗ và đòn bẩy cao 2021–2022, tái cấu trúc từ 2023 (biên tăng, giảm nợ, thu tiền nhanh hơn).
    Co("C009", "Phúc Hưng Bricks JSC", "PHB", "Vĩnh Phúc", 1998, "MEDIUM", 1_000_000,
       g=[-.040, -.060, .050, .070, .080], gm=[.150, .128, .165, .205, .232], dso=[78, 86, 74, 62, 56], dio=[110, 122, 102, 88, 80],
       dpo=[64, 70, 62, 55, 52], st_debt=[.30, .34, .30, .25, .21], lt_debt=[.26, .27, .23, .19, .16],
       rate=[.095, .105, .095, .085, .080], debt_mat=[48.0, 48.0, 42.0, 35.0, 35.0], payout=0.0, other_inc=[0, -.004, .0, .0, .0],
       sell=[.075, .080, .068, .062, .060], admin=[.060, .065, .055, .050, .048],
       auditor=["UNMODIFIED", "EMPHASIS_OF_MATTER", "UNMODIFIED", "UNMODIFIED", "UNMODIFIED"],
       note=["Thua lỗ do công suất thấp.", "Lỗ ròng; kiểm toán nhấn mạnh khả năng hoạt động liên tục.",
             "Tái cấu trúc: đóng lò cũ, bán tài sản không cốt lõi.", "Biên lợi nhuận phục hồi, trả bớt nợ vay.",
             "Tiếp tục giảm nợ và cải thiện vòng quay vốn."]),
    # Hoạt động vượt trội: tăng trưởng nhanh, biên cao, tiền mạnh, gần như không vay nợ.
    Co("C010", "Thiên Ân Sanitaryware JSC", "TAS", "TP. Hồ Chí Minh", 2008, "LARGE", 1_500_000,
       g=[.120, .130, .125, .140, .150], gm=flat(.340), dso=flat(40), dio=flat(70), dpo=flat(55),
       st_debt=flat(.020), lt_debt=flat(.030), sell=flat(.060), admin=flat(.040), cash0=.18, payout=0.25, export=42),
    # Cải thiện vận hành: tự động hóa giúp biên tăng, thu tiền và quay vòng tồn kho nhanh hơn, giảm nợ vay.
    Co("C011", "Minh Châu Plaster JSC", "MCP", "Quảng Ninh", 2004, "MEDIUM", 900_000,
       g=[.050, .055, .060, .065, .060], gm=[.255, .258, .272, .287, .290], dso=[56, 55, 52, 48, 47], dio=[86, 85, 80, 74, 72],
       dpo=flat(50), st_debt=[.10, .10, .085, .070, .065], lt_debt=[.14, .14, .125, .110, .100],
       note=["Hoạt động ổn định theo kế hoạch.", "Triển khai dây chuyền tự động hóa.", "Giảm hao hụt nguyên liệu.",
             "Rút ngắn chu kỳ thu tiền, trả trước hạn một phần nợ.", "Duy trì hiệu quả vận hành."]),
    # Rủi ro đa yếu tố: biên giảm, phải thu và tồn kho cùng phình, vay nợ tăng; lỗ năm 2025.
    Co("C012", "Đại Thành Construction Materials JSC", "DTM", "Nghệ An", 2002, "LARGE", 1_750_000,
       g=[.060, .050, .030, .025, .015], gm=[.280, .270, .238, .220, .186], dso=[55, 62, 74, 86, 108], dio=[82, 92, 108, 122, 146],
       dpo=[50, 54, 60, 64, 68], st_debt=[.10, .13, .18, .21, .25], lt_debt=[.14, .16, .20, .22, .24],
       rate=[.080, .084, .090, .096, .102], debt_mat=[35.0, 42.0, 48.0, 48.0, 48.0], payout=0.15,
       auditor=["UNMODIFIED"] * 4 + ["QUALIFIED"],
       note=["Hoạt động ổn định theo kế hoạch.", "Mở rộng sang thị trường miền Trung.", "Giá nguyên liệu tăng, bán chịu nhiều hơn.",
             "Tồn kho và công nợ tiếp tục tăng, vay thêm vốn lưu động.", "Lỗ ròng; kiểm toán ngoại trừ khoản dự phòng phải thu."]),
]

LABELS = [  # (cid, năm, kịch bản đã cài, tag, mức, sức khỏe)
    ("C001", 2023, "NORMAL_STABLE", "", "LOW", "HEALTHY"),
    ("C001", 2025, "NORMAL_STABLE", "", "LOW", "HEALTHY"),
    ("C002", 2023, "REVENUE_GROWTH_WEAK_CASH", "CFO_WEAKNESS", "MEDIUM", "WATCH"),
    ("C002", 2025, "REVENUE_GROWTH_WEAK_CASH", "CFO_WEAKNESS;RECEIVABLES_RISK", "HIGH", "WATCH"),
    ("C003", 2024, "RECEIVABLES_RISK", "RECEIVABLES_RISK;CFO_PRESSURE", "HIGH", "WATCH"),
    ("C004", 2024, "INVENTORY_BUILDUP", "INVENTORY_RISK;CFO_PRESSURE", "HIGH", "WATCH"),
    ("C005", 2023, "DEBT_EXPANSION", "LEVERAGE_RISK;INTEREST_BURDEN", "HIGH", "WATCH"),
    ("C005", 2025, "DEBT_EXPANSION", "LEVERAGE_RISK;INTEREST_BURDEN", "CRITICAL", "HIGH_RISK"),
    ("C006", 2024, "MARGIN_DETERIORATION", "GROSS_MARGIN_DECLINE;PROFITABILITY_PRESSURE", "HIGH", "HIGH_RISK"),
    ("C007", 2023, "LIQUIDITY_STRESS", "LIQUIDITY_STRESS;WORKING_CAPITAL_PRESSURE", "HIGH", "HIGH_RISK"),
    ("C007", 2025, "LIQUIDITY_STRESS", "LIQUIDITY_STRESS;WORKING_CAPITAL_PRESSURE;RECEIVABLES_RISK;INVENTORY_RISK", "CRITICAL", "HIGH_RISK"),
    ("C008", 2024, "PROFIT_CASH_DIVERGENCE", "PROFIT_CASH_DIVERGENCE;WORKING_CAPITAL_PRESSURE", "HIGH", "WATCH"),
    ("C009", 2022, "DISTRESS_BASELINE", "LOW_MARGIN;HIGH_LEVERAGE;LIQUIDITY_PRESSURE", "CRITICAL", "HIGH_RISK"),
    ("C009", 2024, "FINANCIAL_RECOVERY", "MARGIN_RECOVERY;DELEVERAGING;WORKING_CAPITAL_IMPROVEMENT", "LOW", "RECOVERING"),
    ("C010", 2025, "STRONG_PERFORMANCE", "STRONG_GROWTH;STRONG_LIQUIDITY;LOW_LEVERAGE", "LOW", "HEALTHY"),
    ("C011", 2024, "OPERATIONAL_IMPROVEMENT", "MARGIN_IMPROVEMENT;WORKING_CAPITAL_IMPROVEMENT;DELEVERAGING", "LOW", "HEALTHY"),
    ("C012", 2023, "MULTI_FACTOR_STRESS", "MARGIN_DETERIORATION;RECEIVABLES_RISK;INVENTORY_RISK;LEVERAGE_RISK", "HIGH", "HIGH_RISK"),
    ("C012", 2025, "MULTI_FACTOR_STRESS", "MARGIN_DETERIORATION;RECEIVABLES_RISK;INVENTORY_RISK;LEVERAGE_RISK", "CRITICAL", "HIGH_RISK"),
]


# =====================================================================================================================
# 2. Mô phỏng ba báo cáo
# =====================================================================================================================
def simulate(co: Co, rng: np.random.Generator) -> list[dict]:
    r = round
    jit = lambda s: 1 + rng.normal(0, s)                     # nhiễu nhỏ để số liệu không quá "tròn"
    rev_p = co.rev0
    cogs_p = rev_p * (1 - co.gm[0])
    # ---- bảng cân đối mở đầu (cuối 2020)
    s = dict(ar=r(rev_p * co.dso[0] / 365), inv=r(cogs_p * co.dio[0] / 365), oca=r(rev_p * .04), ppe=r(rev_p * co.ppe0),
             intang=r(rev_p * .02), lti=r(rev_p * .03), onca=r(rev_p * .015), st=r(rev_p * co.st_debt[0]),
             lt=r(rev_p * co.lt_debt[0]), ap=r(cogs_p * co.dpo[0] / 365), ocl=r(rev_p * .06), oncl=r(rev_p * .025),
             cash=r(rev_p * co.cash0), sc=r(rev_p * .30, -3), oe=r(rev_p * .03, -2))
    assets = s["cash"] + s["ar"] + s["inv"] + s["oca"] + s["ppe"] + s["intang"] + s["lti"] + s["onca"]
    s["re"] = assets - (s["st"] + s["ap"] + s["ocl"] + s["lt"] + s["oncl"]) - s["sc"] - s["oe"]
    rows = []
    for i, y in enumerate(YEARS):
        rev = r(rev_p * (1 + co.g[i]) * jit(.004))
        gm = co.gm[i] + rng.normal(0, .0008)
        cogs = r(rev * (1 - gm))
        gp = rev - cogs
        da = r(s["ppe"] * co.da_rate)
        sell, admin = r(rev * co.sell[i] * jit(.01)), r(rev * co.admin[i] * jit(.01))
        op = gp - sell - admin - da
        # ---- vốn lưu động và nợ vay cuối kỳ
        ar, inv = r(rev * co.dso[i] / 365 * jit(.004)), r(cogs * co.dio[i] / 365 * jit(.004))
        ap = r(cogs * co.dpo[i] / 365 * jit(.004))
        oca, ocl, oncl = r(rev * .04 * jit(.03)), r(rev * .06 * jit(.03)), r(rev * .025 * jit(.03))
        st, lt = r(rev * co.st_debt[i] * jit(.01)), r(rev * co.lt_debt[i] * jit(.01))
        interest = r(co.rate[i] * (s["st"] + s["lt"] + st + lt) / 2)
        fin_inc = r(s["cash"] * .025)
        other = r(rev * co.other_inc[i] + rev * rng.normal(0, .0006))
        pbt = op + fin_inc - interest + other
        tax = r(max(pbt, 0) * TAX)
        ni = pbt - tax
        capex = r(rev * co.capex[i] * jit(.03))
        d_int, d_lti, d_onca = r(rev * .001 * jit(.3)), r(rev * .001 * rng.normal(0, 1)), r(rev * .0008 * rng.normal(0, 1))
        div = r(max(ni, 0) * co.payout) if i == 0 else r(max(rows[-1]["ni"], 0) * co.payout)   # cổ tức trả từ LNST năm trước
        # ---- lưu chuyển tiền tệ
        e_ar, e_inv, e_oca = s["ar"] - ar, s["inv"] - inv, s["oca"] - oca
        e_ap, e_ocl, e_oncl = ap - s["ap"], ocl - s["ocl"], oncl - s["oncl"]
        cfo = ni + da + e_ar + e_inv + e_oca + e_ap + e_ocl + e_oncl
        cfi = -capex - d_int - d_lti - d_onca
        debt_net = (st + lt) - (s["st"] + s["lt"])
        cff = debt_net - div
        dcash = cfo + cfi + cff
        cash = s["cash"] + dcash
        ppe = s["ppe"] + capex - da
        intang, lti, onca = s["intang"] + d_int, s["lti"] + d_lti, s["onca"] + d_onca
        re_ = s["re"] + ni - div
        n = dict(company_id=co.cid, fiscal_year=y, rev=rev, cogs=cogs, gp=gp, sell=sell, admin=admin, da=da, op=op,
                 fin_inc=fin_inc, interest=interest, other=other, pbt=pbt, tax=tax, ni=ni,
                 cash=cash, ar=ar, inv=inv, oca=oca, ppe=ppe, intang=intang, lti=lti, onca=onca, st=st, ap=ap, ocl=ocl,
                 lt=lt, oncl=oncl, sc=s["sc"], re=re_, oe=s["oe"],
                 e_ar=e_ar, e_inv=e_inv, e_oca=e_oca, e_ap=e_ap, e_ocl=e_ocl, e_oncl=e_oncl, cfo=cfo, capex=-capex,
                 c_int=-d_int, c_lti=-d_lti, c_onca=-d_onca, cfi=cfi, debt_net=debt_net, eq_iss=0, div=-div, cff=cff,
                 dcash=dcash, cash_beg=s["cash"], cash_end=cash,
                 credit_terms=int(round(co.dso[i] * .78 + rng.normal(0, 1.5))),
                 inv_target=int(round(min(co.dio) * .9 + rng.normal(0, 1.5))),
                 rate_pct=round(co.rate[i] * 100 + rng.normal(0, .05), 2), debt_mat=co.debt_mat[i],
                 concentration=int(co.concentration + rng.integers(-2, 3)), export=int(co.export + rng.integers(-3, 4)),
                 capex_int=round(capex / rev * 100, 1), auditor=co.auditor[i], note=co.note[i])
        tca = cash + ar + inv + oca
        n["tca"] = tca
        n["ta"] = tca + ppe + intang + lti + onca
        n["tcl"] = st + ap + ocl
        n["tl"] = n["tcl"] + lt + oncl
        n["te"] = s["sc"] + re_ + s["oe"]
        assert n["ta"] == n["tl"] + n["te"], (co.cid, y)
        rows.append(n)
        s.update(ar=ar, inv=inv, oca=oca, ppe=ppe, intang=intang, lti=lti, onca=onca, st=st, lt=lt, ap=ap, ocl=ocl,
                 oncl=oncl, cash=cash, re=re_)
        rev_p = rev
    return rows


# =====================================================================================================================
# 3. Ghi tệp
# =====================================================================================================================
IS_COLS = [("revenue_vnd_mn", "rev"), ("cost_of_goods_sold_vnd_mn", "cogs"), ("gross_profit_vnd_mn", "gp"),
           ("selling_expense_vnd_mn", "sell"), ("administrative_expense_vnd_mn", "admin"),
           ("depreciation_amortization_vnd_mn", "da"), ("operating_profit_vnd_mn", "op"), ("finance_income_vnd_mn", "fin_inc"),
           ("interest_expense_vnd_mn", "interest"), ("other_income_vnd_mn", "other"), ("profit_before_tax_vnd_mn", "pbt"),
           ("income_tax_expense_vnd_mn", "tax"), ("net_income_vnd_mn", "ni")]
BS_COLS = [("cash_and_cash_equivalents_vnd_mn", "cash"), ("accounts_receivable_vnd_mn", "ar"), ("inventory_vnd_mn", "inv"),
           ("other_current_assets_vnd_mn", "oca"), ("total_current_assets_vnd_mn", "tca"),
           ("property_plant_equipment_net_vnd_mn", "ppe"), ("intangible_assets_vnd_mn", "intang"),
           ("long_term_investments_vnd_mn", "lti"), ("other_noncurrent_assets_vnd_mn", "onca"), ("total_assets_vnd_mn", "ta"),
           ("short_term_debt_vnd_mn", "st"), ("accounts_payable_vnd_mn", "ap"), ("other_current_liabilities_vnd_mn", "ocl"),
           ("total_current_liabilities_vnd_mn", "tcl"), ("long_term_debt_vnd_mn", "lt"),
           ("other_noncurrent_liabilities_vnd_mn", "oncl"), ("total_liabilities_vnd_mn", "tl"), ("share_capital_vnd_mn", "sc"),
           ("retained_earnings_vnd_mn", "re"), ("other_equity_vnd_mn", "oe"), ("total_equity_vnd_mn", "te"),
           ("total_liabilities_and_equity_vnd_mn", "ta")]
CF_COLS = [("net_income_vnd_mn", "ni"), ("depreciation_amortization_vnd_mn", "da"),
           ("cash_effect_change_accounts_receivable_vnd_mn", "e_ar"), ("cash_effect_change_inventory_vnd_mn", "e_inv"),
           ("cash_effect_change_other_current_assets_vnd_mn", "e_oca"), ("cash_effect_change_accounts_payable_vnd_mn", "e_ap"),
           ("cash_effect_change_other_current_liabilities_vnd_mn", "e_ocl"),
           ("cash_effect_change_other_noncurrent_liabilities_vnd_mn", "e_oncl"),
           ("net_cash_from_operating_activities_vnd_mn", "cfo"), ("capital_expenditure_vnd_mn", "capex"),
           ("change_intangible_assets_vnd_mn", "c_int"), ("change_long_term_investments_vnd_mn", "c_lti"),
           ("change_other_noncurrent_assets_vnd_mn", "c_onca"), ("net_cash_from_investing_activities_vnd_mn", "cfi"),
           ("net_debt_issuance_repayment_vnd_mn", "debt_net"), ("equity_issuance_vnd_mn", "eq_iss"),
           ("dividends_paid_vnd_mn", "div"), ("net_cash_from_financing_activities_vnd_mn", "cff"),
           ("net_change_in_cash_vnd_mn", "dcash"), ("beginning_cash_vnd_mn", "cash_beg"), ("ending_cash_vnd_mn", "cash_end")]
NOTE_COLS = [("average_customer_credit_terms_days", "credit_terms"), ("inventory_policy_days_target", "inv_target"),
             ("average_borrowing_rate_pct", "rate_pct"), ("debt_maturing_within_12m_pct", "debt_mat"),
             ("major_customer_concentration_pct", "concentration"), ("export_revenue_pct", "export"),
             ("capex_intensity_pct", "capex_int"), ("auditor_opinion_simulated", "auditor"), ("note_text", "note")]


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def fmt(v):
    if isinstance(v, float):
        return f"{v:.2f}" if abs(v - round(v)) > 1e-9 else f"{v:.1f}"
    return v


# =====================================================================================================================
# 4. Bảng tham chiếu, tính độc lập với engine
# =====================================================================================================================
def ref_metrics(data: dict) -> dict:
    """Chỉ tiêu tham chiếu theo định nghĩa trong từ điển dữ liệu (bình quân hai năm cho ROA/ROE/DSO/DIO/DPO)."""
    out = {}
    for (cid, y), d in data.items():
        p = data.get((cid, y - 1))
        avg = (lambda k: (d[k] + p[k]) / 2) if p else (lambda k: float("nan"))
        grow = (lambda a, b: (a - b) / abs(b) * 100) if p else (lambda a, b: float("nan"))
        debt, debt_p = d["st"] + d["lt"], (p["st"] + p["lt"]) if p else None
        out[(cid, y)] = {
            "revenue_growth_pct": grow(d["rev"], p["rev"]) if p else float("nan"),
            "gross_margin_pct": d["gp"] / d["rev"] * 100, "operating_margin_pct": d["op"] / d["rev"] * 100,
            "net_margin_pct": d["ni"] / d["rev"] * 100, "current_ratio_x": d["tca"] / d["tcl"],
            "quick_ratio_x": (d["cash"] + d["ar"]) / d["tcl"], "total_debt_vnd_mn": debt,
            "debt_to_assets_pct": debt / d["ta"] * 100, "debt_to_equity_x": debt / d["te"],
            "roa_pct": d["ni"] / avg("ta") * 100, "roe_pct": d["ni"] / avg("te") * 100, "cfo_vnd_mn": d["cfo"],
            "cfo_margin_pct": d["cfo"] / d["rev"] * 100,
            "cfo_to_net_income_x": d["cfo"] / d["ni"] if d["ni"] else float("nan"),
            "free_cash_flow_vnd_mn": d["cfo"] + d["capex"], "dso_days": avg("ar") / d["rev"] * 365,
            "inventory_days": avg("inv") / d["cogs"] * 365, "dpo_days": avg("ap") / d["cogs"] * 365,
            "interest_coverage_x": d["op"] / d["interest"] if d["interest"] else float("nan"),
            "accounts_receivable_growth_pct": grow(d["ar"], p["ar"]) if p else float("nan"),
            "inventory_growth_pct": grow(d["inv"], p["inv"]) if p else float("nan"),
            "total_debt_growth_pct": grow(debt, debt_p) if p else float("nan"),
            "working_capital_vnd_mn": d["tca"] - d["tcl"]}
    return out


def rnd(col, v):
    dec = 2 if col.endswith("_pct") else 3 if col.endswith("_x") else 1 if col.endswith("_days") else 0
    return "" if v != v else (str(int(round(v))) if dec == 0 else f"{v:.{dec}f}")


def build_questions(data, met, names):
    """30 câu hỏi số liệu tiếng Việt và đáp án, tính bằng mã độc lập (không gọi engine)."""
    Q, A = [], []
    unit_of = {"numeric_vnd_mn": "VND_million", "numeric_percentage": "percent", "numeric_ratio": "x", "numeric_days": "days",
               "numeric_percentage_point": "percentage_point"}

    def add(qtype, diff, text, ans_type, cid, yr, files, fields, tol, ref, norm, rationale, evidence):
        qid = f"Q{len(Q) + 1:03d}"
        Q.append([qid, qtype, diff, text, ans_type, cid, yr, files, fields, tol, "Chấm theo giá trị chuẩn hóa và sai số cho phép."])
        A.append([qid, qtype, diff, ref, norm, unit_of.get(ans_type, ans_type), tol, rationale, evidence,
                  "Đơn vị và dấu theo bộ dữ liệu."])

    def num(qtype, diff, text, ans_type, cid, yr, files, fields, tol, value, dec, rationale):
        ref = str(int(round(value))) if dec == 0 else f"{value:.{dec}f}"
        add(qtype, diff, text, ans_type, cid, yr, files, fields, tol, ref, f"{value:.6f}" if dec else ref, rationale,
            f"{files}:{cid}:{yr}")

    d = lambda c, y: data[(c, y)]
    m = lambda c, y, k: met[(c, y)][k]
    ids = sorted({c for c, _ in data})
    lbl = lambda c: f"{c} - {names[c]}"

    num("DIRECT_VALUE", "EASY", "C004 đạt doanh thu bao nhiêu triệu VND trong năm 2025?", "numeric_vnd_mn", "C004", 2025,
        "income_statement.csv", "revenue_vnd_mn", 0, d("C004", 2025)["rev"], 0, "Doanh thu C004 năm 2025, tra trực tiếp.")
    num("DIRECT_VALUE", "EASY", "Lưu chuyển tiền thuần từ hoạt động kinh doanh (CFO) của C012 năm 2025 là bao nhiêu triệu VND?",
        "numeric_vnd_mn", "C012", 2025, "cashflow.csv", "net_cash_from_operating_activities_vnd_mn", 0, d("C012", 2025)["cfo"], 0,
        "CFO giữ nguyên dấu.")
    num("DIRECT_VALUE", "EASY", "Tổng nợ phải trả của C005 cuối năm 2025 là bao nhiêu triệu VND?", "numeric_vnd_mn", "C005", 2025,
        "balance_sheet.csv", "total_liabilities_vnd_mn", 0, d("C005", 2025)["tl"], 0, "Tổng nợ phải trả, tra trực tiếp.")
    num("RATIO_CALCULATION", "EASY", "Biên lợi nhuận gộp của C006 năm 2024 là bao nhiêu phần trăm?", "numeric_percentage", "C006",
        2024, "income_statement.csv", "gross_profit_vnd_mn;revenue_vnd_mn", 0.05, m("C006", 2024, "gross_margin_pct"), 2,
        "Lợi nhuận gộp / Doanh thu × 100.")
    num("RATIO_CALCULATION", "MEDIUM", "Hệ số thanh toán hiện hành (current ratio) của C007 năm 2024 là bao nhiêu lần?",
        "numeric_ratio", "C007", 2024, "balance_sheet.csv", "total_current_assets_vnd_mn;total_current_liabilities_vnd_mn", 0.01,
        m("C007", 2024, "current_ratio_x"), 3, "Tài sản ngắn hạn / Nợ ngắn hạn.")
    num("RATIO_CALCULATION", "MEDIUM", "Tính hệ số thanh toán nhanh (quick ratio) của C002 năm 2025, với tài sản nhanh gồm tiền và "
        "phải thu khách hàng.", "numeric_ratio", "C002", 2025, "balance_sheet.csv",
        "cash_and_cash_equivalents_vnd_mn;accounts_receivable_vnd_mn;total_current_liabilities_vnd_mn", 0.01,
        m("C002", 2025, "quick_ratio_x"), 3, "(Tiền + Phải thu) / Nợ ngắn hạn.")
    num("RATIO_CALCULATION", "MEDIUM", "Tỷ lệ nợ vay / tổng tài sản của C012 năm 2025 là bao nhiêu phần trăm?",
        "numeric_percentage", "C012", 2025, "balance_sheet.csv", "short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn",
        0.05, m("C012", 2025, "debt_to_assets_pct"), 2, "(Vay ngắn hạn + Vay dài hạn) / Tổng tài sản × 100.")
    num("RATIO_CALCULATION", "MEDIUM", "Tỷ lệ nợ vay / vốn chủ sở hữu của C005 năm 2024 là bao nhiêu lần?", "numeric_ratio", "C005",
        2024, "balance_sheet.csv", "short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_equity_vnd_mn", 0.01,
        m("C005", 2024, "debt_to_equity_x"), 3, "Tổng nợ vay / Vốn chủ sở hữu.")
    num("RATIO_CALCULATION", "MEDIUM", "Tỷ số CFO / LNST của C002 năm 2025 là bao nhiêu lần?", "numeric_ratio", "C002", 2025,
        "cashflow.csv;income_statement.csv", "net_cash_from_operating_activities_vnd_mn;net_income_vnd_mn", 0.01,
        m("C002", 2025, "cfo_to_net_income_x"), 3, "CFO / Lợi nhuận sau thuế.")
    num("RATIO_CALCULATION", "MEDIUM", "Khả năng trả lãi (interest coverage, tính bằng lợi nhuận hoạt động / chi phí lãi vay) của "
        "C005 năm 2025 là bao nhiêu lần?", "numeric_ratio", "C005", 2025, "income_statement.csv",
        "operating_profit_vnd_mn;interest_expense_vnd_mn", 0.02, m("C005", 2025, "interest_coverage_x"), 3,
        "Lợi nhuận hoạt động / Chi phí lãi vay.")
    num("GROWTH_CALCULATION", "MEDIUM", "Doanh thu của C010 năm 2025 tăng bao nhiêu phần trăm so với năm 2024?",
        "numeric_percentage", "C010", 2025, "income_statement.csv", "revenue_vnd_mn", 0.05, m("C010", 2025, "revenue_growth_pct"), 2,
        "(Doanh thu 2025 − Doanh thu 2024) / Doanh thu 2024 × 100.")
    num("GROWTH_CALCULATION", "MEDIUM", "Tổng nợ vay của C005 năm 2023 tăng bao nhiêu phần trăm so với năm 2022?",
        "numeric_percentage", "C005", 2023, "balance_sheet.csv", "short_term_debt_vnd_mn;long_term_debt_vnd_mn", 0.05,
        m("C005", 2023, "total_debt_growth_pct"), 2, "Tăng trưởng (vay ngắn hạn + vay dài hạn).")
    gm_drop = m("C012", 2021, "gross_margin_pct") - m("C012", 2025, "gross_margin_pct")
    num("CHANGE_CALCULATION", "MEDIUM", "Biên lợi nhuận gộp của C012 giảm bao nhiêu điểm phần trăm từ năm 2021 đến năm 2025?",
        "numeric_percentage_point", "C012", "2021;2025", "income_statement.csv", "gross_profit_vnd_mn;revenue_vnd_mn", 0.05,
        gm_drop, 2, "Biên gộp 2021 − biên gộp 2025.")
    num("CASHFLOW_CALCULATION", "MEDIUM", "Dòng tiền tự do (FCF) của C007 năm 2025 là bao nhiêu triệu VND, với FCF = CFO + chi "
        "đầu tư TSCĐ (capex mang dấu âm)?", "numeric_vnd_mn", "C007", 2025, "cashflow.csv",
        "net_cash_from_operating_activities_vnd_mn;capital_expenditure_vnd_mn", 0, m("C007", 2025, "free_cash_flow_vnd_mn"), 0,
        "CFO + Capex.")
    num("WORKING_CAPITAL_METRIC", "HARD", "Số ngày thu tiền bình quân (DSO) của C003 năm 2024 là bao nhiêu ngày, dùng phải thu "
        "bình quân đầu kỳ và cuối kỳ?", "numeric_days", "C003", 2024, "balance_sheet.csv;income_statement.csv",
        "accounts_receivable_vnd_mn;revenue_vnd_mn", 0.2, m("C003", 2024, "dso_days"), 1, "Phải thu bình quân / Doanh thu × 365.")
    num("WORKING_CAPITAL_METRIC", "HARD", "Số ngày tồn kho bình quân (inventory days) của C004 năm 2024 là bao nhiêu ngày?",
        "numeric_days", "C004", 2024, "balance_sheet.csv;income_statement.csv", "inventory_vnd_mn;cost_of_goods_sold_vnd_mn", 0.2,
        m("C004", 2024, "inventory_days"), 1, "Tồn kho bình quân / Giá vốn × 365.")
    num("WORKING_CAPITAL_METRIC", "HARD", "Số ngày trả tiền nhà cung cấp bình quân (DPO) của C012 năm 2025 là bao nhiêu ngày?",
        "numeric_days", "C012", 2025, "balance_sheet.csv;income_statement.csv", "accounts_payable_vnd_mn;cost_of_goods_sold_vnd_mn",
        0.2, m("C012", 2025, "dpo_days"), 1, "Phải trả bình quân / Giá vốn × 365.")
    num("LIQUIDITY_CALCULATION", "EASY", "Vốn lưu động (working capital) của C009 năm 2025 là bao nhiêu triệu VND?",
        "numeric_vnd_mn", "C009", 2025, "balance_sheet.csv", "total_current_assets_vnd_mn;total_current_liabilities_vnd_mn", 0,
        m("C009", 2025, "working_capital_vnd_mn"), 0, "Tài sản ngắn hạn − Nợ ngắn hạn.")

    def rank(col, year, asc=False, n=1):
        vals = sorted(((met[(c, year)][col], c) for c in ids), reverse=not asc)
        return [c for _, c in vals[:n]]

    def add_rank(text, cols_files, fields, col, year, ans_type, asc=False, n=1, diff="MEDIUM"):
        top = rank(col, year, asc, n)
        add("RANKING", diff, text, ans_type, "", year, cols_files, fields, "", ";".join(lbl(c) for c in top), ";".join(top),
            f"Xếp hạng {col} năm {year}.", f"{cols_files}:ALL:{year}")

    add_rank("Doanh nghiệp nào có biên lợi nhuận gộp cao nhất năm 2025?", "income_statement.csv",
             "gross_profit_vnd_mn;revenue_vnd_mn", "gross_margin_pct", 2025, "company_id")
    add_rank("Doanh nghiệp nào có tỷ lệ nợ vay / tổng tài sản cao nhất năm 2024?", "balance_sheet.csv",
             "short_term_debt_vnd_mn;long_term_debt_vnd_mn;total_assets_vnd_mn", "debt_to_assets_pct", 2024, "company_id")
    add_rank("Liệt kê 3 doanh nghiệp có hệ số thanh toán hiện hành cao nhất năm 2025, theo thứ tự giảm dần.", "balance_sheet.csv",
             "total_current_assets_vnd_mn;total_current_liabilities_vnd_mn", "current_ratio_x", 2025, "ordered_company_id_list",
             n=3, diff="HARD")
    add_rank("Doanh nghiệp nào có số ngày thu tiền (DSO) dài nhất năm 2025, dùng phải thu bình quân 2024-2025?",
             "balance_sheet.csv;income_statement.csv", "accounts_receivable_vnd_mn;revenue_vnd_mn", "dso_days", 2025, "company_id",
             diff="HARD")

    def growth(c, k, y0, y1):
        return (d(c, y1)[k] - d(c, y0)[k]) / abs(d(c, y0)[k]) * 100

    b1 = growth("C002", "ar", 2023, 2025) > growth("C002", "rev", 2023, 2025)
    add("BOOLEAN_ANALYSIS", "MEDIUM", "Giai đoạn 2023-2025, phải thu khách hàng của C002 có tăng nhanh hơn doanh thu không?",
        "boolean", "C002", "2023-2025", "balance_sheet.csv;income_statement.csv", "accounts_receivable_vnd_mn;revenue_vnd_mn", "",
        "Có" if b1 else "Không", "TRUE" if b1 else "FALSE", "So tăng trưởng phải thu với tăng trưởng doanh thu 2023→2025.",
        "balance_sheet.csv;income_statement.csv:C002:2023-2025")
    b2 = growth("C004", "inv", 2023, 2024) > growth("C004", "rev", 2023, 2024)
    add("BOOLEAN_ANALYSIS", "MEDIUM", "Năm 2024, tồn kho của C004 có tăng nhanh hơn doanh thu so với năm 2023 không?", "boolean",
        "C004", 2024, "balance_sheet.csv;income_statement.csv", "inventory_vnd_mn;revenue_vnd_mn", "", "Có" if b2 else "Không",
        "TRUE" if b2 else "FALSE", "So tăng trưởng tồn kho với tăng trưởng doanh thu 2023→2024.",
        "balance_sheet.csv;income_statement.csv:C004:2024")
    add("TREND_ANALYSIS", "HARD", "Nhận xét xu hướng doanh thu, CFO và phải thu của C002 giai đoạn 2023-2025.", "short_text", "C002",
        "2023-2025", "income_statement.csv;cashflow.csv;balance_sheet.csv",
        "revenue_vnd_mn;net_cash_from_operating_activities_vnd_mn;accounts_receivable_vnd_mn", "",
        "Doanh thu tăng liên tục nhưng tỷ lệ chuyển lợi nhuận thành tiền giảm; phải thu tăng nhanh hơn doanh thu, cho thấy áp "
        "lực vốn lưu động.", "REVENUE_UP;CFO_CONVERSION_WEAKENING;RECEIVABLES_UP;WORKING_CAPITAL_PRESSURE",
        "Cần nêu đủ các khái niệm chính.", "income_statement.csv;cashflow.csv;balance_sheet.csv:C002:2023-2025")
    drop = {c: m(c, 2025, "gross_margin_pct") - m(c, 2021, "gross_margin_pct") for c in ids}
    worst = min(drop, key=drop.get)
    add("TREND_ANALYSIS", "HARD", "Trong giai đoạn 2021-2025, doanh nghiệp nào có biên lợi nhuận gộp suy giảm mạnh nhất?",
        "company_id", "", "2021-2025", "income_statement.csv", "gross_profit_vnd_mn;revenue_vnd_mn", "", lbl(worst), worst,
        "Thay đổi biên gộp 2021→2025 nhỏ nhất.", "income_statement.csv:ALL:2021-2025")
    neg = sorted(c for c in ids if d(c, 2025)["cfo"] < 0)
    add("LIST_FILTER", "MEDIUM", "Những doanh nghiệp nào có CFO âm trong năm 2025?", "company_id_list", "", 2025, "cashflow.csv",
        "net_cash_from_operating_activities_vnd_mn", "", ";".join(lbl(c) for c in neg) or "Không có", ";".join(neg),
        "Lọc CFO < 0.", "cashflow.csv:ALL:2025")
    ok = d("C011", 2024)["cash_end"] == d("C011", 2024)["cash"]
    add("RECONCILIATION", "MEDIUM", "Năm 2024, tiền cuối kỳ trên báo cáo lưu chuyển tiền tệ của C011 có khớp với tiền và tương "
        "đương tiền trên bảng cân đối kế toán không?", "boolean", "C011", 2024, "cashflow.csv;balance_sheet.csv",
        "ending_cash_vnd_mn;cash_and_cash_equivalents_vnd_mn", "", "Có" if ok else "Không", "TRUE" if ok else "FALSE",
        "So khớp tiền cuối kỳ giữa hai báo cáo.", "cashflow.csv;balance_sheet.csv:C011:2024")
    for c, k, f_, text in [("C005", "capex_int", "capex_intensity_pct",
                            "Cường độ đầu tư (capex intensity) của C005 năm 2023 là bao nhiêu phần trăm?"),
                           ("C012", "debt_mat", "debt_maturing_within_12m_pct",
                            "Tỷ lệ nợ đến hạn trả trong 12 tháng của C012 năm 2025 là bao nhiêu phần trăm?")]:
        y = 2023 if c == "C005" else 2025
        v = float(d(c, y)[k])
        add("DIRECT_VALUE", "EASY", text, "numeric_percentage", c, y, "financial_notes.csv", f_, 0.01, f"{v:.2f}", f"{v:.4f}",
            "Tra trực tiếp trong financial_notes.csv.", f"financial_notes.csv:{c}:{y}:{f_}")
    return Q, A


# Từ điển dữ liệu: mô tả do dự án biên soạn
DESC = {
    "company_id": "Mã doanh nghiệp (khóa chính, dùng để nối các bảng).", "fiscal_year": "Năm tài chính (kết thúc 31/12).",
    "company_name": "Tên doanh nghiệp hư cấu.", "ticker_simulated": "Mã chứng khoán giả lập (không phải mã thật).",
    "industry": "Ngành.", "subindustry": "Phân ngành.", "headquarters": "Tỉnh/thành đặt trụ sở.",
    "founded_year": "Năm thành lập (giả lập).", "listing_status_simulated": "Trạng thái niêm yết giả lập.",
    "fiscal_year_end": "Ngày kết thúc năm tài chính (MM-DD).", "reporting_currency": "Đồng tiền báo cáo.",
    "statement_unit": "Đơn vị số liệu trên báo cáo.", "company_size_band": "Nhóm quy mô theo doanh thu.",
    "data_is_synthetic": "Cờ dữ liệu tổng hợp (luôn TRUE).",
    "average_customer_credit_terms_days": "Thời hạn tín dụng bình quân cấp cho khách hàng (ngày).",
    "inventory_policy_days_target": "Mục tiêu số ngày tồn kho theo chính sách (ngày).",
    "average_borrowing_rate_pct": "Lãi suất vay bình quân (%/năm).",
    "debt_maturing_within_12m_pct": "Tỷ trọng nợ vay đến hạn trong 12 tháng (%).",
    "major_customer_concentration_pct": "Tỷ trọng doanh thu từ nhóm khách hàng lớn nhất (%).",
    "export_revenue_pct": "Tỷ trọng doanh thu xuất khẩu (%).", "capex_intensity_pct": "Chi đầu tư TSCĐ / doanh thu (%).",
    "auditor_opinion_simulated": "Ý kiến kiểm toán giả lập.", "note_text": "Ghi chú vận hành (văn bản tự do, giả lập).",
    "primary_scenario": "Kịch bản tài chính chính đã cài cho doanh nghiệp-năm.", "alert_tags": "Các tag cảnh báo, phân cách bằng dấu ;.",
    "severity": "Mức cảnh báo: LOW, MEDIUM, HIGH, CRITICAL.", "overall_health": "Sức khỏe: HEALTHY, WATCH, RECOVERING, HIGH_RISK.",
}


def describe(col):
    if col in DESC:
        return DESC[col]
    base = col.replace("_vnd_mn", "").replace("_", " ")
    return f"{base.capitalize()} (triệu VND)." if col.endswith("_vnd_mn") else base.capitalize() + "."


def main():
    rng = np.random.default_rng(SEED)
    data = {}
    for co in COMPANIES:
        for n in simulate(co, rng):
            data[(co.cid, n["fiscal_year"])] = n
    names = {co.cid: co.name for co in COMPANIES}
    keys = sorted(data)
    d01, d02, d03, d04 = DEST / "data", DEST / "metadata", DEST / "reference", DEST / "templates"

    files = {}
    company_hdr = ["company_id", "company_name", "ticker_simulated", "industry", "subindustry", "headquarters", "founded_year",
                   "listing_status_simulated", "fiscal_year_end", "reporting_currency", "statement_unit", "company_size_band",
                   "data_is_synthetic"]
    files["company_info.csv"] = (company_hdr, [[c.cid, c.name, c.ticker, "Industrial Manufacturing", "Building Materials Manufacturing",
                                                c.hq, c.founded, "LISTED_SIMULATED", "12-31", "VND", "VND_million", c.size, "TRUE"]
                                               for c in COMPANIES])
    for fname, cols in [("income_statement.csv", IS_COLS), ("balance_sheet.csv", BS_COLS), ("cashflow.csv", CF_COLS),
                        ("financial_notes.csv", NOTE_COLS)]:
        files[fname] = (["company_id", "fiscal_year"] + [c for c, _ in cols],
                        [[k[0], k[1]] + [fmt(data[k][s]) if fname == "financial_notes.csv" else data[k][s] for _, s in cols]
                         for k in keys])
    for fname, (hdr, rows) in files.items():
        write_csv(d01 / fname, hdr, rows)

    # ---- nhãn kịch bản, chỉ tiêu tham chiếu, câu hỏi
    write_csv(d03 / "scenario_labels.csv",
              ["company_id", "fiscal_year", "primary_scenario", "alert_tags", "severity", "overall_health"], [list(x) for x in LABELS])
    met = ref_metrics(data)
    mcols = list(next(iter(met.values())).keys())
    write_csv(d03 / "reference_metrics.csv", ["company_id", "fiscal_year"] + mcols,
              [[c, y] + [rnd(k, met[(c, y)][k]) for k in mcols] for c, y, *_ in LABELS])
    Q, A = build_questions(data, met, names)
    write_csv(d03 / "qa_questions.csv", ["question_id", "question_type", "difficulty", "question_text_vi", "expected_answer_type",
                                             "target_company_id", "target_fiscal_year", "source_files", "source_fields",
                                             "numeric_tolerance", "scoring_note"], Q)
    write_csv(d03 / "qa_answer_key.csv", ["question_id", "question_type", "difficulty", "reference_answer", "normalized_answer",
                                              "answer_unit_or_type", "numeric_tolerance", "reference_rationale", "evidence_reference",
                                              "grading_note"], A)

    # ---- template đầu ra
    out_cols = ["company_id", "fiscal_year", "revenue_growth_pct", "gross_margin_pct", "operating_margin_pct", "net_margin_pct",
                "current_ratio_x", "quick_ratio_x", "debt_to_assets_pct", "debt_to_equity_x", "roa_pct", "roe_pct", "cfo_margin_pct",
                "cfo_to_net_income_x", "free_cash_flow_vnd_mn", "dso_days", "inventory_days", "dpo_days", "interest_coverage_x",
                "working_capital_vnd_mn", "risk_score", "predicted_primary_scenario", "predicted_severity", "predicted_overall_health",
                "alert_tags", "alert_reason", "evidence_fields", "priority_rank", "confidence", "model_name", "processing_time_ms"]
    write_csv(d04 / "alerts_template.csv", out_cols, [[c, y] + [""] * (len(out_cols) - 2) for c, y in keys])
    qa_cols = ["question_id", "answer", "evidence_source_files", "evidence_source_fields", "explanation", "confidence", "model_name",
               "processing_time_ms"]
    write_csv(d04 / "qa_template.csv", qa_cols, [[q[0]] + [""] * (len(qa_cols) - 1) for q in Q])

    # ---- từ điển dữ liệu
    dd = []
    for fname, (hdr, rows) in [*files.items(), ("scenario_labels.csv",
                                               (["company_id", "fiscal_year", "primary_scenario", "alert_tags", "severity",
                                                 "overall_health"], [list(x) for x in LABELS]))]:
        for j, col in enumerate(hdr):
            ex = rows[0][j]
            dtype = "integer" if isinstance(ex, int) else "number" if isinstance(ex, float) or str(ex).replace(".", "", 1).lstrip("-").isdigit() else "string"
            unit = "VND_million" if col.endswith("_vnd_mn") else "days" if col.endswith("_days") or col.endswith("_target") else \
                "percent" if col.endswith("_pct") else ""
            dd.append([len(dd) + 1, fname, col, dtype, "YES" if col in ("alert_tags", "note_text") else "NO", unit, describe(col),
                       "", ex, "Dữ liệu tổng hợp; không đại diện cho doanh nghiệp thật."])
    write_csv(d02 / "data_dictionary.csv", ["field_order", "file_name", "field_name", "data_type", "nullable", "unit", "description",
                                            "allowed_values_or_format", "example_value", "usage_note"], dd)

    # ---- manifest
    man = []
    for rel, role, note in [("data/company_info.csv", "COMPANY_MASTER", "Hồ sơ 12 doanh nghiệp hư cấu."),
                            ("data/income_statement.csv", "INCOME_STATEMENT", "Kết quả kinh doanh 2021–2025."),
                            ("data/balance_sheet.csv", "BALANCE_SHEET", "Bảng cân đối; Tổng tài sản = Nợ phải trả + Vốn chủ."),
                            ("data/cashflow.csv", "CASH_FLOW_STATEMENT", "Lưu chuyển tiền tệ gián tiếp; tiền cuối kỳ khớp bảng cân đối."),
                            ("data/financial_notes.csv", "FINANCIAL_NOTES", "Thông tin vận hành bổ sung."),
                            ("reference/scenario_labels.csv", "LABEL_SAMPLE", "Kịch bản đã cài cho 18 doanh nghiệp-năm."),
                            ("reference/reference_metrics.csv", "METRIC_REFERENCE", "Chỉ tiêu tham chiếu tính độc lập."),
                            ("reference/qa_questions.csv", "QA_QUESTIONS", "30 câu hỏi số liệu tiếng Việt."),
                            ("reference/qa_answer_key.csv", "QA_ANSWER_KEY", "Đáp án tham chiếu."),
                            ("metadata/data_dictionary.csv", "DATA_DICTIONARY", "Từ điển dữ liệu.")]:
        p = DEST / rel
        b = p.read_bytes()
        with p.open(encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        man.append(["2.0", "FINREPORT_SYNTH", "FinReport Intelligence synthetic data", SNAPSHOT, p.name, rel, role, "PUBLIC",
                    len(rows) - 1, len(rows[0]), "UTF-8-SIG", ",", len(b), hashlib.sha256(b).hexdigest(), "TRUE",
                    f"generate_datapack.py seed={SEED}", note])
    write_csv(d02 / "dataset_manifest.csv", ["manifest_version", "dataset_id", "dataset_name", "dataset_snapshot", "file_name",
                                             "relative_path", "file_role", "release_scope", "row_count", "column_count", "encoding",
                                             "delimiter", "file_size_bytes", "sha256", "synthetic_data", "generator", "notes"], man)
    print(f"Đã ghi bộ dữ liệu vào {DEST} ({len(keys)} doanh nghiệp-năm, {len(Q)} câu hỏi, {len(LABELS)} nhãn)")


if __name__ == "__main__":
    main()
