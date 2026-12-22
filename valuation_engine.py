"""
Institutional Fundamental Valuation Engine (Comps Analysis & DCF Sensitivity)
Adapted from institutional equity-research & financial-analysis methodologies
(Comparable Company Analysis + 5x5 WACC/Terminal-Growth DCF Sensitivity Matrix)
using free yfinance fundamental data.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from statistics import mean, median

try:
    import yfinance as yf
except ImportError:
    yf = None

# Curated peer groups for Taiwan & US equities
PEER_GROUPS = [
    {
        "group": "台灣半導體晶圓代工與封測",
        "market": "TW",
        "members": [
            ("2330", "台積電", "TWSE"),
            ("2303", "聯電", "TWSE"),
            ("5347", "世界", "TPEx"),
            ("3711", "日月光投控", "TWSE"),
            ("6770", "力積電", "TWSE"),
        ],
    },
    {
        "group": "台灣 IC 設計龍頭",
        "market": "TW",
        "members": [
            ("2454", "聯發科", "TWSE"),
            ("3034", "聯詠", "TWSE"),
            ("2379", "瑞昱", "TWSE"),
            ("8299", "群聯", "TPEx"),
            ("3661", "世芯-KY", "TWSE"),
        ],
    },
    {
        "group": "台灣 AI 伺服器與電子代工",
        "market": "TW",
        "members": [
            ("2317", "鴻海", "TWSE"),
            ("2382", "廣達", "TWSE"),
            ("3231", "緯創", "TWSE"),
            ("6669", "緯穎", "TWSE"),
            ("2356", "英業達", "TWSE"),
        ],
    },
    {
        "group": "台灣 AI 散熱、PCB 與零組件",
        "market": "TW",
        "members": [
            ("2308", "台達電", "TWSE"),
            ("3017", "奇鋐", "TWSE"),
            ("3324", "雙鴻", "TPEx"),
            ("2383", "台光電", "TWSE"),
            ("3037", "欣興", "TWSE"),
        ],
    },
    {
        "group": "台灣金控與大型銀行",
        "market": "TW",
        "members": [
            ("2881", "富邦金", "TWSE"),
            ("2882", "國泰金", "TWSE"),
            ("2891", "中信金", "TWSE"),
            ("2886", "兆豐金", "TWSE"),
            ("2884", "玉山金", "TWSE"),
        ],
    },
    {
        "group": "台灣航運與航空",
        "market": "TW",
        "members": [
            ("2603", "長榮", "TWSE"),
            ("2609", "陽明", "TWSE"),
            ("2615", "萬海", "TWSE"),
            ("2618", "長榮航", "TWSE"),
            ("2610", "華航", "TWSE"),
        ],
    },
    {
        "group": "台灣電信三雄",
        "market": "TW",
        "members": [
            ("2412", "中華電", "TWSE"),
            ("3045", "台灣大", "TWSE"),
            ("4904", "遠傳", "TWSE"),
        ],
    },
    {
        "group": "台灣重電與機電能源",
        "market": "TW",
        "members": [
            ("1519", "華城", "TWSE"),
            ("1513", "中興電", "TWSE"),
            ("1503", "士電", "TWSE"),
            ("1514", "亞力", "TWSE"),
            ("1605", "華新", "TWSE"),
        ],
    },
    {
        "group": "台灣生技醫療代表",
        "market": "TW",
        "members": [
            ("6446", "藥華藥", "TWSE"),
            ("1795", "美時", "TWSE"),
            ("6472", "保瑞", "TWSE"),
            ("4743", "合一", "TPEx"),
        ],
    },
    {
        "group": "美股 AI 與半導體龍頭",
        "market": "US",
        "members": [
            ("NVDA", "NVIDIA", "US"),
            ("AMD", "AMD", "US"),
            ("AVGO", "Broadcom", "US"),
            ("TSM", "TSMC ADR", "US"),
            ("QCOM", "Qualcomm", "US"),
        ],
    },
    {
        "group": "美股大型科技與雲端平台",
        "market": "US",
        "members": [
            ("AAPL", "Apple", "US"),
            ("MSFT", "Microsoft", "US"),
            ("GOOGL", "Alphabet", "US"),
            ("AMZN", "Amazon", "US"),
            ("META", "Meta", "US"),
        ],
    },
    {
        "group": "美股電動車與自動駕駛",
        "market": "US",
        "members": [
            ("TSLA", "Tesla", "US"),
            ("F", "Ford", "US"),
            ("GM", "General Motors", "US"),
            ("TM", "Toyota ADR", "US"),
        ],
    },
    {
        "group": "美股大型投行與金融",
        "market": "US",
        "members": [
            ("JPM", "JPMorgan", "US"),
            ("BAC", "Bank of America", "US"),
            ("GS", "Goldman Sachs", "US"),
            ("MS", "Morgan Stanley", "US"),
        ],
    },
]


def _safe_float(val):
    try:
        if val is None:
            return None
        f = float(val)
        if f != f:  # NaN check
            return None
        return f
    except Exception:
        return None


def _fmt_mktcap(num):
    val = _safe_float(num)
    if val is None or val <= 0:
        return "--"
    if val >= 1e12:
        return f"{val / 1e12:.2f} 兆"
    if val >= 1e8:
        return f"{val / 1e8:.1f} 億"
    if val >= 1e4:
        return f"{val / 1e4:.1f} 萬"
    return f"{val:,.0f}"


def calculate_institutional_dcf(info):
    """
    Institutional 5-Year DCF Valuation with 5x5 WACC vs Terminal Growth Sensitivity Matrix.
    Preserves backward-compatible keys (available, fair_value, current_price, margin_of_safety_pct, status)
    and adds assumptions, bear/base/bull range, and a 5x5 sensitivity grid (center cell == base case).
    """
    try:
        fcf = _safe_float(info.get("freeCashflow")) or _safe_float(info.get("operatingCashflow"))
        shares = _safe_float(info.get("sharesOutstanding"))
        current_price = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice"))

        if not fcf or fcf <= 0 or not shares or shares <= 0 or not current_price or current_price <= 0:
            return {"available": False, "note": "自由現金流不足或為負值，不適用 DCF 折現模型"}

        # Auto-calibrate 5Y growth rate from revenueGrowth (clamped between 3% and 15%, default 8%)
        rev_g = _safe_float(info.get("revenueGrowth"))
        if rev_g is not None and -0.2 < rev_g < 1.0:
            growth_rate = round(max(0.03, min(0.15, rev_g * 0.75)), 4)
        else:
            growth_rate = 0.08

        base_wacc = 0.09       # 9.0% base WACC
        base_terminal_g = 0.025  # 2.5% base terminal growth
        years = 5

        total_debt = _safe_float(info.get("totalDebt")) or 0.0
        total_cash = _safe_float(info.get("totalCash")) or 0.0
        net_debt = total_debt - total_cash

        def _dcf_price(wacc, term_g):
            if wacc <= term_g + 0.005:
                return None
            pv_fcfs = 0.0
            cf = fcf
            for yr in range(1, years + 1):
                cf *= (1.0 + growth_rate)
                pv_fcfs += cf / ((1.0 + wacc) ** yr)
            term_val = (cf * (1.0 + term_g)) / (wacc - term_g)
            pv_term = term_val / ((1.0 + wacc) ** years)
            ev = pv_fcfs + pv_term
            eq_val = ev - net_debt
            return round(max(0.0, eq_val / shares), 2)

        fair_value = _dcf_price(base_wacc, base_terminal_g)
        if not fair_value or fair_value <= 0:
            return {"available": False, "note": "淨負債高於折現企業價值，DCF 估值不適用"}

        margin_of_safety = round(((fair_value - current_price) / fair_value) * 100, 1)

        # Build 5x5 Sensitivity Matrix (odd dimensions -> center cell [2][2] == base case)
        wacc_axis = [round(base_wacc + d, 4) for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]
        term_axis = [round(base_terminal_g + d, 4) for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]

        matrix = []
        for w in wacc_axis:
            row_vals = []
            for g in term_axis:
                row_vals.append(_dcf_price(w, g))
            matrix.append(row_vals)

        bear_price = matrix[4][0]  # highest WACC, lowest terminal g
        bull_price = matrix[0][4]  # lowest WACC, highest terminal g

        if margin_of_safety > 15:
            status = "低估 (具安全邊際)"
        elif margin_of_safety < -15:
            status = "高估 (溢價偏高)"
        else:
            status = "合理區間"

        return {
            "available": True,
            "fair_value": fair_value,
            "current_price": round(current_price, 2),
            "margin_of_safety_pct": margin_of_safety,
            "status": status,
            "assumptions": {
                "growth_rate_pct": round(growth_rate * 100, 1),
                "wacc_pct": round(base_wacc * 100, 1),
                "terminal_g_pct": round(base_terminal_g * 100, 1),
                "fcf_formatted": _fmt_mktcap(fcf),
                "net_debt_formatted": _fmt_mktcap(abs(net_debt)) + (" (淨負債)" if net_debt > 0 else " (淨現金)"),
            },
            "range": {
                "bear": bear_price,
                "base": fair_value,
                "bull": bull_price,
            },
            "sensitivity": {
                "wacc_labels": [f"{w * 100:.1f}%" for w in wacc_axis],
                "term_labels": [f"{g * 100:.1f}%" for g in term_axis],
                "matrix": matrix,
            },
        }
    except Exception as e:
        return {"available": False, "note": f"估值模型計算異常: {str(e)}"}


def extract_fundamentals_snapshot(info):
    """Extracts key institutional fundamental ratios from yfinance info dict."""
    if not info:
        return {}
    pe = _safe_float(info.get("trailingPE")) or _safe_float(info.get("forwardPE"))
    pb = _safe_float(info.get("priceToBook"))
    ev_ebitda = _safe_float(info.get("enterpriseToEbitda"))
    roe = _safe_float(info.get("returnOnEquity"))
    gm = _safe_float(info.get("grossMargins"))
    dy = _safe_float(info.get("dividendYield"))
    rev_g = _safe_float(info.get("revenueGrowth"))
    eps = _safe_float(info.get("trailingEps")) or _safe_float(info.get("forwardEps"))
    bvps = _safe_float(info.get("bookValue"))

    # yfinance dividendYield can be decimal (0.025) or percentage (2.5) depending on version/ticker
    if dy is not None and dy < 0.35:
        dy_pct = round(dy * 100, 2)
    elif dy is not None:
        dy_pct = round(dy, 2)
    else:
        dy_pct = None

    return {
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        "pe": round(pe, 2) if pe and 0 < pe < 500 else None,
        "pb": round(pb, 2) if pb and 0 < pb < 100 else None,
        "ev_ebitda": round(ev_ebitda, 2) if ev_ebitda and 0 < ev_ebitda < 200 else None,
        "roe_pct": round(roe * 100, 1) if roe is not None else None,
        "gross_margin_pct": round(gm * 100, 1) if gm is not None else None,
        "dividend_yield_pct": dy_pct,
        "revenue_growth_pct": round(rev_g * 100, 1) if rev_g is not None else None,
        "eps": round(eps, 2) if eps is not None else None,
        "book_value": round(bvps, 2) if bvps is not None else None,
    }


def _fetch_single_comp_row(code, display_name, market_type, is_target=False):
    """Fetches a single comparable company's trading & operating multiples via yfinance."""
    if not yf:
        return None

    if market_type == "US":
        yf_sym = code.upper()
    elif market_type == "TPEx":
        yf_sym = f"{code}.TWO"
    else:
        yf_sym = f"{code}.TW"

    try:
        t = yf.Ticker(yf_sym)
        info = t.info or {}
        price = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice")) or _safe_float(info.get("previousClose"))

        # Fallback .TW <-> .TWO for Taiwan stocks
        if price is None and market_type in ("TWSE", "TPEx"):
            alt_sym = f"{code}.TWO" if yf_sym.endswith(".TW") else f"{code}.TW"
            t = yf.Ticker(alt_sym)
            info = t.info or {}
            price = _safe_float(info.get("currentPrice")) or _safe_float(info.get("regularMarketPrice")) or _safe_float(info.get("previousClose"))

        if price is None:
            return None

        snap = extract_fundamentals_snapshot(info)
        mkt_cap = _safe_float(info.get("marketCap"))

        return {
            "symbol": code,
            "name": display_name or info.get("shortName") or code,
            "market_type": market_type,
            "is_target": is_target,
            "price": round(price, 2),
            "market_cap_raw": mkt_cap,
            "market_cap": _fmt_mktcap(mkt_cap),
            "pe": snap["pe"],
            "pb": snap["pb"],
            "ev_ebitda": snap["ev_ebitda"],
            "roe_pct": snap["roe_pct"],
            "gross_margin_pct": snap["gross_margin_pct"],
            "dividend_yield_pct": snap["dividend_yield_pct"],
            "revenue_growth_pct": snap["revenue_growth_pct"],
            "eps": snap["eps"],
            "book_value": snap["book_value"],
        }
    except Exception:
        return None


def _resolve_peer_group(code, name, market_type):
    """Finds the best comparable peer group for a given ticker."""
    upper_code = code.upper()
    for grp in PEER_GROUPS:
        for m_code, _, _ in grp["members"]:
            if m_code.upper() == upper_code:
                peers = [m for m in grp["members"] if m[0].upper() != upper_code]
                return grp["group"], peers[:4]

    # Fallback: use representative market leaders for comparison
    if market_type == "US":
        return "美股大型科技基準組", [
            ("AAPL", "Apple", "US"),
            ("MSFT", "Microsoft", "US"),
            ("NVDA", "NVIDIA", "US"),
            ("GOOGL", "Alphabet", "US"),
        ]
    return "台股權值電子基準組", [
        ("2330", "台積電", "TWSE"),
        ("2454", "聯發科", "TWSE"),
        ("2317", "鴻海", "TWSE"),
        ("2308", "台達電", "TWSE"),
    ]


def build_comps_analysis(code, name="", market_type="TWSE"):
    """
    Builds institutional-grade Comparable Company Analysis (Comps):
    - Target + up to 4 peers fetched in parallel
    - Peer Median & Mean statistical benchmarks (excluding target)
    - Implied valuation price based on Peer Median P/E and P/B
    """
    if not yf:
        return {"success": False, "message": "yfinance 模組不可用"}

    group_name, peers = _resolve_peer_group(code, name, market_type)
    tasks = [(code, name or code, market_type, True)] + [
        (p[0], p[1], p[2], False) for p in peers
    ]

    rows_by_sym = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        fut_map = {
            ex.submit(_fetch_single_comp_row, sym, nm, mkt, is_t): sym
            for sym, nm, mkt, is_t in tasks
        }
        for fut in as_completed(fut_map):
            res = fut.result()
            if res:
                rows_by_sym[res["symbol"].upper()] = res

    ordered_rows = []
    for sym, _, _, _ in tasks:
        row = rows_by_sym.get(sym.upper())
        if row:
            ordered_rows.append(row)

    target_row = next((r for r in ordered_rows if r["is_target"]), None)
    peer_rows = [r for r in ordered_rows if not r["is_target"]]

    if not target_row:
        return {"success": False, "message": f"無法取得 {code} 之財務估值倍數資料"}

    metric_keys = ["pe", "pb", "ev_ebitda", "roe_pct", "gross_margin_pct", "dividend_yield_pct"]
    peer_median = {}
    peer_mean = {}

    for k in metric_keys:
        vals = [r[k] for r in peer_rows if r.get(k) is not None]
        if vals:
            peer_median[k] = round(median(vals), 2)
            peer_mean[k] = round(mean(vals), 2)
        else:
            peer_median[k] = None
            peer_mean[k] = None

    # Implied Valuation from Peer Median P/E & P/B
    implied_pe_price = None
    implied_pb_price = None
    upside_pe_pct = None

    if peer_median.get("pe") and target_row.get("eps") and target_row["eps"] > 0:
        implied_pe_price = round(peer_median["pe"] * target_row["eps"], 2)
        if target_row["price"] > 0:
            upside_pe_pct = round(((implied_pe_price - target_row["price"]) / target_row["price"]) * 100, 1)

    if peer_median.get("pb") and target_row.get("book_value") and target_row["book_value"] > 0:
        implied_pb_price = round(peer_median["pb"] * target_row["book_value"], 2)

    # Valuation positioning summary
    positioning = "貼近同業中位數"
    if target_row.get("pe") and peer_median.get("pe"):
        ratio = (target_row["pe"] - peer_median["pe"]) / peer_median["pe"]
        if ratio <= -0.12:
            positioning = "相對同業折價"
        elif ratio >= 0.15:
            positioning = "相對同業溢價"

    return {
        "success": True,
        "group_name": group_name,
        "target": target_row,
        "rows": ordered_rows,
        "peer_median": peer_median,
        "peer_mean": peer_mean,
        "implied": {
            "pe_price": implied_pe_price,
            "pe_upside_pct": upside_pe_pct,
            "pb_price": implied_pb_price,
            "positioning": positioning,
        },
    }

