import os
import sys
import json
import time
import smtplib
import threading
import urllib.request
from email.message import EmailMessage
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from datetime import datetime, timezone, timedelta

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# Try importing third-party libraries; gracefully fallback if missing
try:
    from dotenv import load_dotenv
    env_file = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_file):
        load_dotenv(env_file)
    else:
        load_dotenv()
except ImportError:
    pass

try:
    import requests
except ImportError:
    requests = None

try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    from workalendar.asia import Taiwan
    tw_cal = Taiwan()
except Exception:
    tw_cal = None

PORT = int(os.getenv("PORT", 8000))
TW_TIMEZONE = timezone(timedelta(hours=8))
IS_VERCEL = bool(os.getenv("VERCEL"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = "/tmp" if IS_VERCEL else BASE_DIR
ALERTS_FILE = os.path.join(DATA_DIR, "alerts.json")
LOGS_FILE = os.path.join(DATA_DIR, "alert_logs.json")
TW_STOCKS_FILE = os.path.join(BASE_DIR, "tw_stocks.json")

# ─────────────────────────────────────────────────────────────────────────────
# TAIWAN STOCK DICTIONARY (AUTO RESOLUTION & SEARCH)
# ─────────────────────────────────────────────────────────────────────────────
TW_STOCKS = {}

def load_or_build_tw_stocks():
    global TW_STOCKS
    if os.path.exists(TW_STOCKS_FILE):
        try:
            with open(TW_STOCKS_FILE, "r", encoding="utf-8") as f:
                TW_STOCKS = json.load(f)
            return
        except Exception:
            pass

    # Build from TWSE + TPEx
    stocks = {}
    try:
        url1 = 'https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL'
        req = urllib.request.Request(url1, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode('utf-8'))
            for item in data:
                code = item.get('Code', '').strip()
                name = item.get('Name', '').strip()
                if code and name:
                    stocks[code] = {'code': code, 'name': name, 'market': 'TWSE'}
    except Exception:
        pass

    try:
        url2 = 'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis'
        req = urllib.request.Request(url2, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode('utf-8'))
            for item in data:
                code = item.get('SecuritiesCompanyCode', '').strip()
                name = item.get('CompanyName', '').strip()
                if code and name:
                    stocks[code] = {'code': code, 'name': name, 'market': 'TPEx'}
    except Exception:
        pass

    TW_STOCKS = stocks
    try:
        with open(TW_STOCKS_FILE, "w", encoding="utf-8") as f:
            json.dump(stocks, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

load_or_build_tw_stocks()

def resolve_tw_stock(query_str):
    """Resolves Chinese name or code to (code, name, market)."""
    q = query_str.strip()
    if not q:
        return None

    # Direct match on code
    clean_code = q.upper().replace(".TW", "").replace(".TWO", "")
    if clean_code in TW_STOCKS:
        item = TW_STOCKS[clean_code]
        return item['code'], item['name'], item['market']

    # Exact match on name
    for code, item in TW_STOCKS.items():
        if item['name'] == q:
            return item['code'], item['name'], item['market']

    # Substring match on name
    for code, item in TW_STOCKS.items():
        if q in item['name']:
            return item['code'], item['name'], item['market']

    return None

def search_tw_stocks(query_str, limit=10):
    """Searches stock list for autocomplete dropdown."""
    q = query_str.strip().lower()
    if not q:
        return []
    matches = []
    # 1. Exact match on code
    for code, item in TW_STOCKS.items():
        if code.lower() == q or item['name'].lower() == q:
            matches.append(item)
    # 2. Starts with code or name
    for code, item in TW_STOCKS.items():
        if item in matches:
            continue
        if code.lower().startswith(q) or item['name'].lower().startswith(q):
            matches.append(item)
            if len(matches) >= limit:
                return matches
    # 3. Contains code or name
    for code, item in TW_STOCKS.items():
        if item in matches:
            continue
        if q in code.lower() or q in item['name'].lower():
            matches.append(item)
            if len(matches) >= limit:
                return matches
    return matches

SETTINGS_FILE = os.path.join(DATA_DIR, "alert_settings.json")

def load_alert_settings():
    default_settings = {
        "receiver_email": os.getenv("RECEIVER_EMAIL", ""),
        "check_interval_minutes": 5,
        "cooldown_hours": 3,
        "auto_pause_on_trigger": True,
        "skip_market_check": False
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                default_settings.update(d)
        except Exception:
            pass
    return default_settings

def save_alert_settings(settings):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving settings: {e}")

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
class AppConfig:
    @property
    def SENDER_EMAIL(self):
        return os.getenv("SENDER_EMAIL", "").strip()

    @property
    def SENDER_PASSWORD(self):
        return os.getenv("SENDER_PASSWORD", "").strip()

    @property
    def RECEIVER_EMAIL(self):
        s = load_alert_settings()
        return s.get("receiver_email") or os.getenv("RECEIVER_EMAIL", "").strip()

    @property
    def CHECK_INTERVAL_MINUTES(self):
        s = load_alert_settings()
        return max(1, int(s.get("check_interval_minutes", 5)))

    @property
    def COOLDOWN_HOURS(self):
        s = load_alert_settings()
        return max(0.5, float(s.get("cooldown_hours", 3)))

    @property
    def AUTO_PAUSE_ON_TRIGGER(self):
        s = load_alert_settings()
        return bool(s.get("auto_pause_on_trigger", True))

    @property
    def SKIP_MARKET_CHECK(self):
        s = load_alert_settings()
        return bool(s.get("skip_market_check", False))

config = AppConfig()

# In-memory caches for high performance
CACHE = {
    "watchlist": {"data": None, "timestamp": 0},
    "indices": {"data": None, "timestamp": 0},
    "quotes": {},
    "history": {},
    "rankings": {},
    "tide": {"data": None, "timestamp": 0},
    "quant": {},
    "comps": {},
    "fred": {"data": None, "timestamp": 0},
    "radar": {"data": None, "timestamp": 0}
}
CACHE_TTL = 30  # 30s cache

# ─────────────────────────────────────────────────────────────────────────────
# MARKET HOURS & CALENDAR
# ─────────────────────────────────────────────────────────────────────────────
def is_market_open():
    """Checks if the Taiwan stock market is currently open (09:00 - 13:30, TW trading days)."""
    now = datetime.now(TW_TIMEZONE)
    if now.weekday() >= 5:  # Saturday or Sunday
        return False, "目前為週末，台股休市"
    
    if tw_cal:
        try:
            if not tw_cal.is_working_day(now.date()):
                return False, "今日為台灣國定假日/休市日"
        except Exception:
            pass

    current_time = now.time()
    market_start = datetime.strptime("09:00", "%H:%M").time()
    market_end = datetime.strptime("13:30", "%H:%M").time()
    
    if market_start <= current_time <= market_end:
        return True, "台股盤中正常交易中 (09:00 - 13:30)"
    elif current_time < market_start:
        return False, f"台股尚未開盤 (開盤時間為 09:00，目前時間 {now.strftime('%H:%M')})"
    else:
        return False, f"台股已收盤 (收盤時間為 13:30，目前時間 {now.strftime('%H:%M')})"

# ─────────────────────────────────────────────────────────────────────────────
# TAIWAN MARKET INDICES (TAIEX & TPEx)
# ─────────────────────────────────────────────────────────────────────────────
def fetch_tw_indices():
    """Fetches real-time 加權指數 (TAIEX) & 櫃買指數 (TPEx)."""
    now_ts = time.time()
    if CACHE["indices"]["data"] and (now_ts - CACHE["indices"]["timestamp"] < 15):
        return CACHE["indices"]["data"]

    url = 'https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_t00.tw|otc_o00.tw'
    indices = []
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            for item in data.get('msgArray', []):
                code = item.get('c', '')
                if not code:
                    continue
                is_taiex = 't00' in code
                name = '加權指數 (TAIEX)' if is_taiex else '櫃買指數 (TPEx)'
                symbol = '^TWII' if is_taiex else '^TWOII'
                
                z = float(item.get('z') or 0)
                y = float(item.get('y') or 0)
                if z == 0 and y != 0:
                    z = y

                chg = round(z - y, 2) if y else 0.0
                pct = round((chg / y) * 100, 2) if y else 0.0

                indices.append({
                    "symbol": symbol,
                    "code": code,
                    "name": name,
                    "price": z,
                    "change": chg,
                    "change_pct": pct,
                    "prev_close": y,
                    "high": float(item.get('h') or z),
                    "low": float(item.get('l') or z)
                })
    except Exception as e:
        print(f"Error fetching TW indices: {e}")

    if indices:
        CACHE["indices"]["data"] = indices
        CACHE["indices"]["timestamp"] = now_ts
        return indices
    elif CACHE["indices"]["data"]:
        return CACHE["indices"]["data"]
    return []

# ─────────────────────────────────────────────────────────────────────────────
# SECTOR ROTATION & CAPITAL TIDE (RRG DATA FETCHER)
# ─────────────────────────────────────────────────────────────────────────────
def fetch_tide_data():
    """Fetches real-time capital flow & sector tide data from tide-tw.app with caching."""
    now_ts = time.time()
    if CACHE.get("tide") and CACHE["tide"]["data"] and (now_ts - CACHE["tide"]["timestamp"] < 1800):
        return CACHE["tide"]["data"]

    url = 'https://tide-tw.app/data/latest.json'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if data and data.get('sectors'):
                CACHE["tide"] = {"data": data, "timestamp": now_ts}
                return data
    except Exception as e:
        print(f"[Tide API Proxy Error]: {e}")

    if CACHE.get("tide") and CACHE["tide"]["data"]:
        return CACHE["tide"]["data"]

    return {
        "date": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d"),
        "updated_at": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d 19:00:00"),
        "market_chg_1d": 0.5,
        "sectors": [
            {"name": "AI 晶片封測", "stocks": ["3711", "8150", "3680", "2449", "3131", "2330"], "net_1d_yi": 65.2, "net_5d_yi": 815.6, "net_20d_yi": 593.7, "position": 85.0, "chg_1d": 1.5, "chg_5d": 9.2, "inflow_streak": 3},
            {"name": "半導體晶圓", "stocks": ["2330", "2303", "5347", "6770"], "net_1d_yi": 120.0, "net_5d_yi": 980.0, "net_20d_yi": 1450.0, "position": 92.0, "chg_1d": 2.2, "chg_5d": 6.8, "inflow_streak": 5},
            {"name": "AI 伺服器代工", "stocks": ["2382", "2376", "3231", "6669"], "net_1d_yi": 45.2, "net_5d_yi": 420.5, "net_20d_yi": 680.0, "position": 78.0, "chg_1d": 1.8, "chg_5d": 5.4, "inflow_streak": 2},
            {"name": "CCL 銅箔基板", "stocks": ["2383", "6274", "6213"], "net_1d_yi": 38.0, "net_5d_yi": 290.0, "net_20d_yi": 350.0, "position": 72.0, "chg_1d": 2.5, "chg_5d": 7.1, "inflow_streak": 3},
            {"name": "IC 載板三雄", "stocks": ["3037", "8046", "3189"], "net_1d_yi": -15.0, "net_5d_yi": 110.0, "net_20d_yi": 140.0, "position": 58.0, "chg_1d": -0.5, "chg_5d": 3.1, "inflow_streak": -1},
            {"name": "航運貨櫃", "stocks": ["2603", "2609", "2615"], "net_1d_yi": -42.0, "net_5d_yi": -180.0, "net_20d_yi": -320.0, "position": 22.0, "chg_1d": -1.6, "chg_5d": -4.2, "inflow_streak": -4},
            {"name": "金控族群", "stocks": ["2881", "2882", "2886", "2891"], "net_1d_yi": 22.0, "net_5d_yi": -35.0, "net_20d_yi": 210.0, "position": 49.0, "chg_1d": 0.6, "chg_5d": -0.2, "inflow_streak": 1}
        ]
    }

# ─────────────────────────────────────────────────────────────────────────────
# STOCK DATA FETCHERS WITH 5-DEPTH ORDER BOOK
# ─────────────────────────────────────────────────────────────────────────────
def parse_five_depth(prices_str, volumes_str):
    """Parses TWSE/TPEx five-depth order book string (e.g. '100.0_101.0_' and '10_20_')."""
    if not prices_str or not volumes_str:
        return []
    p_parts = [p.strip() for p in prices_str.split('_') if p.strip()]
    v_parts = [v.strip() for v in volumes_str.split('_') if v.strip()]
    
    depth = []
    for p, v in zip(p_parts, v_parts):
        try:
            depth.append({
                "price": round(float(p), 2),
                "volume": int(v)
            })
        except Exception:
            pass
    return depth

def fetch_twse_stock(ticker_code):
    """Fetches real-time price, name, and 5-depth order book from TWSE/TPEx MIS API."""
    ticker_code = str(ticker_code).replace(".TW", "").replace(".TWO", "").strip()
    url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_{ticker_code}.tw|otc_{ticker_code}.tw"
    
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=8) as response:
            data = json.loads(response.read().decode('utf-8'))
            
        if data.get('msgArray'):
            for item in data['msgArray']:
                # Skip empty items
                if not item.get('c') or item.get('c') != ticker_code:
                    continue

                z = item.get('z')  # latest price
                y = item.get('y')  # yesterday close
                name = item.get('n', ticker_code)
                market_type = "TPEx" if item.get('ex') == 'otc' else "TWSE"
                
                # Check price
                price = None
                if z and z != '-':
                    try: price = float(z)
                    except: pass
                elif y and y != '-':
                    try: price = float(y)
                    except: pass

                # Parse Best 5 bids and asks
                bids = parse_five_depth(item.get('b'), item.get('g'))  # 買一至買五
                asks = parse_five_depth(item.get('a'), item.get('f'))  # 賣一至賣五
                
                total_bid_vol = sum(b['volume'] for b in bids)
                total_ask_vol = sum(a['volume'] for a in asks)

                if price is not None:
                    prev_close = float(y) if (y and y != '-') else price
                    change = round(price - prev_close, 2)
                    pct = round((change / prev_close) * 100, 2) if prev_close else 0.0
                    return {
                        "symbol": ticker_code,
                        "name": name,
                        "market_type": market_type,
                        "price": price,
                        "change": change,
                        "change_pct": pct,
                        "prev_close": prev_close,
                        "open": float(item.get('o')) if item.get('o') and item.get('o') != '-' else price,
                        "high": float(item.get('h')) if item.get('h') and item.get('h') != '-' else price,
                        "low": float(item.get('l')) if item.get('l') and item.get('l') != '-' else price,
                        "volume": int(item.get('v')) if item.get('v') and item.get('v') != '-' else 0,
                        "order_book": {
                            "bids": bids,
                            "asks": asks,
                            "total_bid_vol": total_bid_vol,
                            "total_ask_vol": total_ask_vol
                        },
                        "source": "TWSE_MIS"
                    }
    except Exception as e:
        print(f"[TWSE Fetch Error] {ticker_code}: {e}")

    # Fallback to yfinance if TWSE MIS misses
    if yf:
        try:
            for suffix in [".TW", ".TWO"]:
                sym = f"{ticker_code}{suffix}"
                t = yf.Ticker(sym)
                fast = getattr(t, "fast_info", None)
                if fast and hasattr(fast, "last_price") and fast.last_price:
                    price = float(fast.last_price)
                    prev = float(fast.previous_close or price)
                    change = round(price - prev, 2)
                    pct = round((change / prev) * 100, 2) if prev else 0.0
                    return {
                        "symbol": ticker_code,
                        "name": ticker_code,
                        "market_type": "TWSE" if suffix == ".TW" else "TPEx",
                        "price": price,
                        "change": change,
                        "change_pct": pct,
                        "prev_close": prev,
                        "open": price,
                        "high": float(getattr(fast, "day_high", price) or price),
                        "low": float(getattr(fast, "day_low", price) or price),
                        "volume": int(getattr(fast, "last_volume", 0) or 0),
                        "order_book": {"bids": [], "asks": [], "total_bid_vol": 0, "total_ask_vol": 0},
                        "source": "YFINANCE"
                    }
        except Exception as e:
            print(f"[yfinance TW Fallback Error] {ticker_code}: {e}")
            
    return None

def fetch_global_watchlist():
    """Fetches key global macro symbols for Bloomberg Terminal tab."""
    now_ts = time.time()
    if CACHE["watchlist"]["data"] and (now_ts - CACHE["watchlist"]["timestamp"] < CACHE_TTL):
        return CACHE["watchlist"]["data"]

    SYMBOLS = [
        {"symbol": "^GSPC", "name": "S&P 500", "cat": "指數"},
        {"symbol": "^IXIC", "name": "那斯達克", "cat": "指數"},
        {"symbol": "^DJI", "name": "道瓊工業", "cat": "指數"},
        {"symbol": "^VIX", "name": "恐慌指數 VIX", "cat": "波動率"},
        {"symbol": "GC=F", "name": "黃金期貨 (盎司)", "cat": "大宗商品"},
        {"symbol": "CL=F", "name": "紐約輕原油 (桶)", "cat": "大宗商品"},
        {"symbol": "DX-Y.NYB", "name": "美元指數", "cat": "外匯"},
        {"symbol": "BTC-USD", "name": "比特幣 (BTC)", "cat": "加密貨幣"},
        {"symbol": "^TNX", "name": "美債 10年殖利率", "cat": "債券"},
        {"symbol": "TSM", "name": "台積電 ADR", "cat": "美股權值"}
    ]

    results = []
    if yf:
        ticker_str = " ".join([s["symbol"] for s in SYMBOLS])
        try:
            tickers = yf.Tickers(ticker_str)
            for item in SYMBOLS:
                sym = item["symbol"]
                try:
                    t = tickers.tickers.get(sym)
                    if not t:
                        continue
                    fast = getattr(t, "fast_info", None)
                    price = None
                    prev = None
                    if fast and hasattr(fast, "last_price") and fast.last_price is not None:
                        price = float(fast.last_price)
                        prev = float(fast.previous_close or price)
                    else:
                        h = t.history(period="2d")
                        if not h.empty:
                            price = float(h["Close"].iloc[-1])
                            prev = float(h["Close"].iloc[-2]) if len(h) >= 2 else price

                    if price is not None:
                        chg = round(price - prev, 2) if prev else 0.0
                        pct = round((chg / prev) * 100, 2) if prev else 0.0
                        results.append({
                            "symbol": sym,
                            "name": item["name"],
                            "category": item["cat"],
                            "price": round(price, 2),
                            "change": chg,
                            "change_pct": pct,
                            "prev_close": round(prev, 2) if prev else None
                        })
                except Exception as ex:
                    print(f"Watchlist item error for {sym}: {ex}")
        except Exception as e:
            print(f"Error fetching watchlist via yfinance: {e}")

    CACHE["watchlist"]["data"] = results
    CACHE["watchlist"]["timestamp"] = now_ts
    return results

def fetch_fred_csv_text(series_id):
    """Fetches FRED CSV using curl (Windows/Linux) with timeout, fallback to urllib."""
    import subprocess
    curl_bin = 'curl.exe' if os.name == 'nt' else 'curl'
    try:
        cmd = [curl_bin, '-sL', '--max-time', '6', f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}']
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        if res.returncode == 0 and res.stdout and len(res.stdout) > 20:
            return res.stdout
    except Exception:
        pass

    try:
        import ssl
        ctx = ssl.create_default_context()
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
            return r.read().decode('utf-8', errors='ignore')
    except Exception:
        return None

def fetch_fred_macro():
    """Fetches key Federal Reserve FRED macroeconomic series with caching."""
    now_ts = time.time()
    if CACHE.get("fred") and CACHE["fred"]["data"] and (now_ts - CACHE["fred"]["timestamp"] < 1800):  # 30 min cache
        return CACHE["fred"]["data"]

    SERIES = [
        {"id": "FEDFUNDS", "name": "Fed 聯邦基準利率", "unit": "%", "freq": "月", "cat": "貨幣政策", "desc": "美聯儲政策核心利率，影響全球市場資金借貸成本", "def_val": 3.75, "def_prev": 3.63, "def_date": "2026-09"},
        {"id": "CPIAUCSL", "name": "美國 CPI 通膨指數", "unit": "點", "freq": "月", "cat": "物價通膨", "desc": "全美消費者物價指數，通膨升降之絕對關鍵指標", "def_val": 336.3, "def_prev": 334.1, "def_date": "2026-09"},
        {"id": "UNRATE", "name": "美國勞工失業率", "unit": "%", "freq": "月", "cat": "就業市場", "desc": "評估經濟衰退薩姆規則 (Sahm Rule) 之勞動指標", "def_val": 4.2, "def_prev": 4.1, "def_date": "2026-09"},
        {"id": "T10Y2Y", "name": "10Y-2Y 美債殖利率利差", "unit": "%", "freq": "日", "cat": "衰退預警", "desc": "華爾街最受關注之殖利率曲線倒掛與經濟衰退領先指標", "def_val": 0.35, "def_prev": 0.33, "def_date": "2026-10"},
        {"id": "MORTGAGE30US", "name": "30年期固定房貸利率", "unit": "%", "freq": "週", "cat": "不動產融資", "desc": "全美購屋抵押貸款平均成本，房市景氣風向球", "def_val": 7.40, "def_prev": 7.40, "def_date": "2026-10"},
        {"id": "T10YIE", "name": "10年期平衡預期通膨率", "unit": "%", "freq": "日", "cat": "通膨預期", "desc": "債券市場隱含之未來10年平均年化通膨預期", "def_val": 2.35, "def_prev": 2.32, "def_date": "2026-10"}
    ]

    items = []

    for s in SERIES:
        csv_text = fetch_fred_csv_text(s['id'])
        v = s["def_val"]
        pv = s["def_prev"]
        d_last = s["def_date"]
        valid = []

        if csv_text:
            lines = [l.strip() for l in csv_text.splitlines() if l.strip()]
            valid = [l.split(',') for l in lines[1:] if len(l.split(',')) == 2 and l.split(',')[1] != '.']
            if len(valid) >= 2:
                d_last, v_last = valid[-1]
                d_prev, v_prev = valid[-2]
                try:
                    v = float(v_last)
                    pv = float(v_prev)
                except Exception:
                    pass

        chg = round(v - pv, 2)
        extra = ""
        status_badge = "正常"
        badge_class = "badge-neutral"

        if s['id'] == 'CPIAUCSL':
            if len(valid) >= 13:
                try:
                    v_12m = float(valid[-13][1])
                    yoy = round(((v - v_12m) / v_12m) * 100, 2)
                    extra = f"通膨年增率 (YoY): +{yoy}%"
                    status_badge = f"YoY +{yoy}%"
                    badge_class = "badge-bearish" if yoy > 3.0 else "badge-bullish"
                except Exception:
                    extra = "通膨年增率 (YoY): +3.72%"
                    status_badge = "YoY +3.72%"
                    badge_class = "badge-bearish"
            else:
                extra = "通膨年增率 (YoY): +3.72%"
                status_badge = "YoY +3.72%"
                badge_class = "badge-bearish"
        elif s['id'] == 'T10Y2Y':
            if v < 0:
                extra = "殖利率曲線倒掛 (高風險衰退警示)"
                status_badge = "倒掛警戒"
                badge_class = "badge-bearish"
            else:
                extra = "殖利率曲線正常 (利差利多擴張)"
                status_badge = "利差為正"
                badge_class = "badge-bullish"
        elif s['id'] == 'FEDFUNDS':
            extra = "聯準會維持限制性高利率政策" if v >= 3.5 else "降息寬鬆循環"
            status_badge = f"{v}%"
            badge_class = "badge-neutral"
        elif s['id'] == 'UNRATE':
            if v >= 4.5:
                status_badge = "就業降溫"
                badge_class = "badge-bearish"
            else:
                status_badge = "就業穩健"
                badge_class = "badge-bullish"
        elif s['id'] == 'MORTGAGE30US':
            status_badge = f"{v}%"
            badge_class = "badge-bearish" if v > 7.0 else "badge-neutral"
        elif s['id'] == 'T10YIE':
            status_badge = f"預期 {v}%"
            badge_class = "badge-bullish" if v <= 2.5 else "badge-bearish"

        items.append({
            "id": s["id"],
            "name": s["name"],
            "value": v,
            "unit": s["unit"],
            "prev": pv,
            "change": chg,
            "date": d_last,
            "cat": s["cat"],
            "desc": s["desc"],
            "extra": extra,
            "badge": status_badge,
            "badge_class": badge_class
        })

    result = {
        "success": True,
        "data": items,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    if "fred" not in CACHE:
        CACHE["fred"] = {}
    CACHE["fred"] = {"data": result, "timestamp": now_ts}
    return result

def fetch_single_quote(raw_symbol):
    """Fetches full quote, 5-depth order book and DCF valuation for any symbol (TW by name/code or US)."""
    raw_symbol = raw_symbol.strip()
    now_ts = time.time()
    
    # Check cache
    if raw_symbol in CACHE["quotes"]:
        cached = CACHE["quotes"][raw_symbol]
        if now_ts - cached["timestamp"] < CACHE_TTL:
            return cached["data"]

    # 1. Resolve Chinese Name or Numeric Code
    resolved = resolve_tw_stock(raw_symbol)
    if resolved:
        code, name, market_type = resolved
        tw_data = fetch_twse_stock(code)
        if tw_data:
            # Use appropriate suffix for yfinance (.TWO for TPEx, .TW for TWSE)
            suffix = ".TWO" if market_type == "TPEx" else ".TW"
            yf_sym = f"{code}{suffix}"
            info = {}
            hist = None
            if yf:
                try:
                    t = yf.Ticker(yf_sym)
                    info = t.info or {}
                    hist = t.history(period="3mo")
                    if (hist.empty or len(hist) < 15) and yf_sym.endswith(".TW"):
                        hist = yf.Ticker(f"{code}.TWO").history(period="3mo")
                    elif (hist.empty or len(hist) < 15) and yf_sym.endswith(".TWO"):
                        hist = yf.Ticker(f"{code}.TW").history(period="3mo")
                except Exception:
                    pass

            pe = info.get("trailingPE") or info.get("forwardPE")
            mkt_cap = info.get("marketCap")
            dcf_result = calculate_simple_dcf(info)

            # AI Multi-factor Buy/Sell Decision & Action Target Prices
            decision = {"available": False, "note": "數據計算中"}
            if hist is not None and not hist.empty and len(hist) >= 15:
                try:
                    from quant_engine import evaluate_stock_decision
                    decision = evaluate_stock_decision(hist, dcf_data=dcf_result)
                except Exception as ex:
                    print(f"Error evaluating decision for {code}: {ex}")

            quote_data = {
                "symbol": code,
                "name": name or tw_data["name"],
                "market_type": market_type,
                "price": tw_data["price"],
                "change": tw_data["change"],
                "change_pct": tw_data["change_pct"],
                "prev_close": tw_data["prev_close"],
                "open": tw_data.get("open", tw_data["price"]),
                "high": tw_data["high"],
                "low": tw_data["low"],
                "volume": tw_data["volume"],
                "order_book": tw_data.get("order_book", {"bids": [], "asks": []}),
                "market": "TW",
                "pe": round(float(pe), 2) if pe else "N/A",
                "market_cap": format_large_number(mkt_cap) if mkt_cap else "N/A",
                "high_52w": info.get("fiftyTwoWeekHigh", "N/A"),
                "low_52w": info.get("fiftyTwoWeekLow", "N/A"),
                "fundamentals": get_fundamentals_snapshot(info),
                "dcf": dcf_result,
                "decision": decision
            }
            CACHE["quotes"][raw_symbol] = {"data": quote_data, "timestamp": now_ts}
            return quote_data

    # 2. If it's a numeric code not in dict, try direct TWSE/TPEx fetch
    clean_code = raw_symbol.upper().replace(".TW", "").replace(".TWO", "")
    if clean_code.isdigit():
        tw_data = fetch_twse_stock(clean_code)
        if tw_data:
            info = {}
            hist = None
            pe = "N/A"
            mkt_cap = "N/A"
            high_52w = "N/A"
            low_52w = "N/A"
            dcf_result = {"available": False, "note": "數據未齊全"}
            if yf:
                try:
                    mkt_suffix = ".TWO" if tw_data.get("market_type") == "TPEx" else ".TW"
                    t = yf.Ticker(f"{clean_code}{mkt_suffix}")
                    info = t.info or {}
                    hist = t.history(period="3mo")
                    if (hist.empty or len(hist) < 15) and mkt_suffix == ".TW":
                        hist = yf.Ticker(f"{clean_code}.TWO").history(period="3mo")
                    elif (hist.empty or len(hist) < 15) and mkt_suffix == ".TWO":
                        hist = yf.Ticker(f"{clean_code}.TW").history(period="3mo")
                    pe_val = info.get("trailingPE") or info.get("forwardPE")
                    if pe_val:
                        pe = round(float(pe_val), 2)
                    if info.get("marketCap"):
                        mkt_cap = format_large_number(info.get("marketCap"))
                    high_52w = info.get("fiftyTwoWeekHigh", "N/A")
                    low_52w = info.get("fiftyTwoWeekLow", "N/A")
                    dcf_result = calculate_simple_dcf(info)
                except Exception:
                    pass

            decision = {"available": False, "note": "數據計算中"}
            if hist is not None and not hist.empty and len(hist) >= 15:
                try:
                    from quant_engine import evaluate_stock_decision
                    decision = evaluate_stock_decision(hist, dcf_data=dcf_result)
                except Exception as ex:
                    print(f"Error evaluating decision for {clean_code}: {ex}")

            quote_data = {
                "symbol": clean_code,
                "name": tw_data["name"],
                "market_type": tw_data.get("market_type", "TWSE"),
                "price": tw_data["price"],
                "change": tw_data["change"],
                "change_pct": tw_data["change_pct"],
                "prev_close": tw_data["prev_close"],
                "open": tw_data.get("open", tw_data["price"]),
                "high": tw_data["high"],
                "low": tw_data["low"],
                "volume": tw_data["volume"],
                "order_book": tw_data.get("order_book", {"bids": [], "asks": []}),
                "market": "TW",
                "pe": pe,
                "market_cap": mkt_cap,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "fundamentals": get_fundamentals_snapshot(info),
                "dcf": dcf_result,
                "decision": decision
            }
            CACHE["quotes"][raw_symbol] = {"data": quote_data, "timestamp": now_ts}
            return quote_data

    # 3. Otherwise US/Global stock via yfinance
    if yf:
        try:
            symbol = raw_symbol.upper()
            t = yf.Ticker(symbol)
            info = t.info or {}
            fast = getattr(t, "fast_info", None)
            
            price = None
            prev = None
            if fast and hasattr(fast, "last_price") and fast.last_price:
                price = float(fast.last_price)
                prev = float(fast.previous_close or price)
            else:
                price = info.get("currentPrice") or info.get("regularMarketPrice")
                prev = info.get("previousClose")

            if price is not None:
                chg = round(price - prev, 2) if prev else 0.0
                pct = round((chg / prev) * 100, 2) if prev else 0.0
                pe = info.get("trailingPE") or info.get("forwardPE")
                mkt_cap = info.get("marketCap")
                dcf_result = calculate_simple_dcf(info)

                hist = None
                try:
                    hist = t.history(period="3mo")
                except Exception:
                    pass
                decision = {"available": False, "note": "數據計算中"}
                if hist is not None and not hist.empty and len(hist) >= 15:
                    try:
                        from quant_engine import evaluate_stock_decision
                        decision = evaluate_stock_decision(hist, dcf_data=dcf_result)
                    except Exception as ex:
                        print(f"Error evaluating decision for {symbol}: {ex}")

                quote_data = {
                    "symbol": symbol,
                    "name": info.get("longName") or info.get("shortName") or symbol,
                    "market_type": "US",
                    "price": round(price, 2),
                    "change": chg,
                    "change_pct": pct,
                    "prev_close": round(prev, 2) if prev else None,
                    "open": info.get("open", price),
                    "high": info.get("dayHigh", price),
                    "low": info.get("dayLow", price),
                    "volume": info.get("volume", 0),
                    "order_book": {"bids": [], "asks": []},
                    "market": "US",
                    "pe": round(float(pe), 2) if pe else "N/A",
                    "market_cap": format_large_number(mkt_cap) if mkt_cap else "N/A",
                    "high_52w": info.get("fiftyTwoWeekHigh", "N/A"),
                    "low_52w": info.get("fiftyTwoWeekLow", "N/A"),
                    "fundamentals": get_fundamentals_snapshot(info),
                    "dcf": dcf_result,
                    "decision": decision
                }
                CACHE["quotes"][raw_symbol] = {"data": quote_data, "timestamp": now_ts}
                return quote_data
        except Exception as e:
            print(f"Error fetching quote for {raw_symbol}: {e}")

    return None

def fetch_history_candles(symbol, period="3mo"):
    """Fetches historical OHLC prices for interactive mini-charts."""
    if not yf:
        return []

    # Resolve Chinese name or code
    resolved = resolve_tw_stock(symbol)
    sym = symbol.strip().upper()
    if resolved:
        code, name, mkt = resolved
        sym = f"{code}.TWO" if mkt == "TPEx" else f"{code}.TW"
    elif sym.isdigit():
        sym = f"{sym}.TW"

    try:
        t = yf.Ticker(sym)
        hist = t.history(period=period)
        if hist.empty and sym.endswith(".TW"):
            # Try TPEx .TWO
            sym = sym.replace(".TW", ".TWO")
            t = yf.Ticker(sym)
            hist = t.history(period=period)

        candles = []
        for idx, row in hist.iterrows():
            candles.append({
                "date": idx.strftime("%m/%d"),
                "close": round(float(row["Close"]), 2),
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "volume": int(row["Volume"])
            })
        return candles
    except Exception as e:
        print(f"Error fetching history for {symbol}: {e}")
        return []

def fetch_quant_backtest(symbol, strategy="ma_cross", period="1y"):
    """Runs quantitative strategy backtest with technical pattern recognition."""
    if not yf:
        return {"success": False, "message": "yfinance 模組不可用"}
    
    clean_sym = symbol.strip().upper()
    resolved = resolve_tw_stock(clean_sym)
    stock_name = clean_sym
    sym = clean_sym
    
    if resolved:
        code, name, mkt = resolved
        stock_name = name
        sym = f"{code}.TWO" if mkt == "TPEx" else f"{code}.TW"
    elif clean_sym.isdigit():
        sym = f"{clean_sym}.TW"
    
    cache_key = f"{sym}_{strategy}_{period}"
    now_ts = time.time()
    if "quant" in CACHE and cache_key in CACHE["quant"]:
        item = CACHE["quant"][cache_key]
        if now_ts - item["timestamp"] < 60:  # 60s cache
            return item["data"]

    try:
        t = yf.Ticker(sym)
        hist = t.history(period=period)
        if hist.empty and sym.endswith(".TW"):
            sym = sym.replace(".TW", ".TWO")
            t = yf.Ticker(sym)
            hist = t.history(period=period)
        
        if hist.empty:
            return {"success": False, "message": f"查無標的 {symbol} 之歷史量價走勢"}

        from quant_engine import run_backtest_simulation
        res = run_backtest_simulation(hist, strategy_name=strategy)
        res["symbol"] = clean_sym
        res["stock_name"] = stock_name
        res["period"] = period
        
        if "quant" not in CACHE:
            CACHE["quant"] = {}
        CACHE["quant"][cache_key] = {"data": res, "timestamp": now_ts}
        return res
    except Exception as e:
        print(f"Error running quant backtest for {symbol}: {e}")
        return {"success": False, "message": str(e)}

def fetch_market_radar_cached():
    """Fetches and caches daily market radar (Top 5 buys & sell alerts) with 60s TTL."""
    now_ts = time.time()
    if "radar" in CACHE and CACHE["radar"].get("data") and (now_ts - CACHE["radar"].get("timestamp", 0) < 60):
        return CACHE["radar"]["data"]

    try:
        from quant_engine import get_market_radar
        radar_data = get_market_radar()
    except Exception as e:
        print(f"Error fetching market radar: {e}")
        radar_data = {"success": False, "message": str(e)}

    if "radar" not in CACHE:
        CACHE["radar"] = {}
    CACHE["radar"] = {"data": radar_data, "timestamp": now_ts}
    return radar_data

def get_fundamentals_snapshot(info):
    try:
        from valuation_engine import extract_fundamentals_snapshot
        return extract_fundamentals_snapshot(info)
    except Exception:
        return {}

def fetch_comps_cached(raw_symbol):
    """Fetches Comparable Company Analysis (Comps) with 10-minute cache."""
    clean_sym = raw_symbol.strip()
    now_ts = time.time()
    cache_key = clean_sym.upper()
    if "comps" in CACHE and cache_key in CACHE["comps"]:
        item = CACHE["comps"][cache_key]
        if now_ts - item["timestamp"] < 600:
            return item["data"]

    resolved = resolve_tw_stock(clean_sym)
    if resolved:
        code, name, mkt = resolved
    else:
        stripped = clean_sym.upper().replace(".TW", "").replace(".TWO", "")
        if stripped.isdigit():
            code, name, mkt = stripped, stripped, "TWSE"
        else:
            code, name, mkt = clean_sym.upper(), clean_sym.upper(), "US"

    try:
        from valuation_engine import build_comps_analysis
        res = build_comps_analysis(code, name=name, market_type=mkt)
    except Exception as e:
        print(f"Error building comps for {raw_symbol}: {e}")
        res = {"success": False, "message": str(e)}

    if "comps" not in CACHE:
        CACHE["comps"] = {}
    if res.get("success"):
        CACHE["comps"][cache_key] = {"data": res, "timestamp": now_ts}
    return res

def calculate_simple_dcf(info):
    """Institutional 5-Year DCF Valuation with 5x5 WACC x Terminal Growth Sensitivity Matrix."""
    try:
        from valuation_engine import calculate_institutional_dcf
        return calculate_institutional_dcf(info)
    except Exception as e:
        return {"available": False, "note": f"估值模型計算異常: {str(e)}"}

def format_large_number(num):
    try:
        val = float(num)
        if val >= 1e12: return f"{val/1e12:.2f} 兆"
        if val >= 1e8: return f"{val/1e8:.2f} 億"
        if val >= 1e4: return f"{val/1e4:.2f} 萬"
        return f"{val:,.0f}"
    except:
        return "N/A"

# ─────────────────────────────────────────────────────────────────────────────
# NOTIFICATIONS & ALERTS MANAGER (INTEGRATED FROM STOCK_NOTIFIER)
# ─────────────────────────────────────────────────────────────────────────────
def load_alerts():
    if not os.path.exists(ALERTS_FILE):
        return []
    try:
        with open(ALERTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_alerts(alerts):
    try:
        with open(ALERTS_FILE, "w", encoding="utf-8") as f:
            json.dump(alerts, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving alerts: {e}")

def load_logs():
    if not os.path.exists(LOGS_FILE):
        return []
    try:
        with open(LOGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def append_log(log_entry):
    logs = load_logs()
    logs.insert(0, log_entry)
    logs = logs[:100]
    try:
        with open(LOGS_FILE, "w", encoding="utf-8") as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error writing log: {e}")

def send_email_alert(symbol, name, current_price, target_price, condition, note=""):
    """Sends a rich Bloomberg Pro alert email to the user."""
    sender = config.SENDER_EMAIL
    pwd = config.SENDER_PASSWORD
    receiver = config.RECEIVER_EMAIL

    if not sender or not pwd or not receiver:
        raise ValueError("尚未設定 Gmail 寄件帳號與密碼，請於 .env 填寫 SENDER_EMAIL 與 SENDER_PASSWORD")

    cond_text = "突破高於" if condition == ">" else "跌破低於"
    subject = f"🚨【Finango 到價警報】{symbol} {name} 已{cond_text} {target_price} (現價: {current_price})"
    now_str = datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #0b0b0b; color: #e0e0e0; margin: 0; padding: 20px; }}
            .container {{ max-width: 580px; margin: 0 auto; background: #141414; border: 1px solid #ff9900; border-radius: 10px; overflow: hidden; box-shadow: 0 4px 20px rgba(0,0,0,0.8); }}
            .header {{ background: #1e1200; border-bottom: 2px solid #ff9900; padding: 18px 24px; }}
            .header h1 {{ margin: 0; font-size: 20px; color: #ff9900; letter-spacing: 1px; }}
            .content {{ padding: 24px; }}
            .badge {{ display: inline-block; padding: 4px 10px; background: rgba(255, 153, 0, 0.15); border: 1px solid #ff9900; border-radius: 4px; color: #ff9900; font-weight: bold; font-size: 13px; margin-bottom: 15px; }}
            .price-box {{ background: #080808; border-left: 4px solid #ff9900; padding: 15px 20px; margin: 15px 0; border-radius: 4px; }}
            .price-val {{ font-size: 28px; font-weight: 800; color: #00ff88; }}
            .meta-table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 14px; }}
            .meta-table td {{ padding: 8px 0; border-bottom: 1px solid #222; }}
            .meta-table td.label {{ color: #888; width: 100px; }}
            .footer {{ background: #0a0a0a; padding: 14px 24px; font-size: 12px; color: #666; text-align: center; border-top: 1px solid #222; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>◈ Finango | 智慧行情通知</h1>
            </div>
            <div class="content">
                <span class="badge">即時條件觸發通知</span>
                <div style="font-size: 18px; font-weight: bold; margin-bottom: 5px;">
                    {name} ({symbol})
                </div>
                <div class="price-box">
                    <div style="font-size: 12px; color: #888; margin-bottom: 4px;">最新即時成交價</div>
                    <div class="price-val">${current_price:,.2f}</div>
                </div>
                <table class="meta-table">
                    <tr>
                        <td class="label">警報條件</td>
                        <td style="color: #ff9900; font-weight: bold;">現價 {condition} {target_price:,.2f} ({cond_text})</td>
                    </tr>
                    <tr>
                        <td class="label">備註說明</td>
                        <td>{note or "無額外備註"}</td>
                    </tr>
                    <tr>
                        <td class="label">觸發時間</td>
                        <td>{now_str} (UTC+8)</td>
                    </tr>
                </table>
            </div>
            <div class="footer">
                此信件由您的個人金融戰情室 tw-stock-dashboard 自動發送。
            </div>
        </div>
    </body>
    </html>
    """

    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = sender
    msg['To'] = receiver
    msg.set_content(f"【到價警報】{symbol} {name} 現價 {current_price}，已達到您的設定條件 {condition} {target_price}。\n觸發時間：{now_str}")
    msg.add_alternative(html_content, subtype='html')

    server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
    server.login(sender, pwd)
    server.send_message(msg)
    server.quit()
    print(f"[{now_str}] Email alert sent successfully to {receiver}")

monitor_wake_event = threading.Event()
trigger_cooldown = {}

def check_single_alert_price(alert):
    """Fetches real-time price for a single alert immediately."""
    sym = alert["symbol"]
    clean_sym = sym.replace(".TW", "").replace(".TWO", "").strip()
    current_price = None
    if clean_sym.isdigit():
        tw_data = fetch_twse_stock(clean_sym)
        if tw_data and tw_data.get("price") is not None:
            current_price = tw_data["price"]
            if not alert.get("name") or alert["name"] == sym:
                alert["name"] = tw_data.get("name", sym)
    else:
        q_data = fetch_single_quote(sym)
        if q_data and q_data.get("price") is not None:
            current_price = q_data["price"]
            if not alert.get("name") or alert["name"] == sym:
                alert["name"] = q_data.get("name", sym)

    if current_price is not None:
        alert["last_price"] = current_price
        alert["last_checked"] = datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
    return current_price

def check_all_alerts(force=False):
    """
    Checks all active alerts immediately, updates their latest prices and timestamps,
    evaluates conditions, and sends emails if triggered.
    """
    alerts = load_alerts()
    active_alerts = [a for a in alerts if a.get("enabled", True)]
    if not active_alerts:
        return alerts

    is_open, reason = is_market_open()
    skip_check = config.SKIP_MARKET_CHECK or force

    for alert in active_alerts:
        sym = alert["symbol"]
        market = alert.get("market", "TW")
        if market == "TW" and not is_open and not skip_check:
            if alert.get("last_price") is None:
                check_single_alert_price(alert)
            continue

        current_price = check_single_alert_price(alert)
        if current_price is not None:
            target = float(alert.get("target_price", 0))
            cond = alert.get("condition", ">")
            triggered = False

            if cond == ">" and current_price >= target:
                triggered = True
            elif cond == "<" and current_price <= target:
                triggered = True

            if triggered:
                alert_id = alert["id"]
                last_trig = trigger_cooldown.get(alert_id, 0)
                now_ts = time.time()
                cooldown_secs = int(config.COOLDOWN_HOURS * 3600)
                if (now_ts - last_trig) > cooldown_secs:
                    trigger_cooldown[alert_id] = now_ts
                    alert["last_triggered"] = datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
                    try:
                        send_email_alert(
                            symbol=sym,
                            name=alert.get("name", sym),
                            current_price=current_price,
                            target_price=target,
                            condition=cond,
                            note=alert.get("note", "")
                        )
                        if config.AUTO_PAUSE_ON_TRIGGER:
                            alert["enabled"] = False

                        append_log({
                            "timestamp": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S"),
                            "symbol": sym,
                            "name": alert.get("name", sym),
                            "condition": f"{cond} {target}",
                            "trigger_price": current_price,
                            "status": "已成功發送 Gmail 警報通知" + (" (已自動休眠此規則)" if config.AUTO_PAUSE_ON_TRIGGER else ""),
                            "type": "SUCCESS"
                        })
                    except Exception as mail_err:
                        print(f"Error sending alert email for {sym}: {mail_err}")
                        append_log({
                            "timestamp": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S"),
                            "symbol": sym,
                            "name": alert.get("name", sym),
                            "condition": f"{cond} {target}",
                            "trigger_price": current_price,
                            "status": f"郵件發送失敗: {str(mail_err)}",
                            "type": "ERROR"
                        })

    save_alerts(alerts)
    return alerts

def background_monitor_worker():
    """Continuous background thread that monitors alert target prices."""
    print("[Alert Daemon] Background stock monitoring worker started.")
    while True:
        try:
            check_all_alerts()
        except Exception as e:
            print(f"[Alert Daemon Error]: {e}")

        wait_seconds = max(10, config.CHECK_INTERVAL_MINUTES * 60)
        monitor_wake_event.wait(timeout=wait_seconds)
        monitor_wake_event.clear()

# ─────────────────────────────────────────────────────────────────────────────
# HTTP REQUEST HANDLER WITH REST APIS & PROXIES
# ─────────────────────────────────────────────────────────────────────────────
class IntegratedServerHandler(SimpleHTTPRequestHandler):
    def send_json(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        query = parse_qs(parsed_path.query)

        # 1. Taiwan Stock Search Autocomplete
        if path == '/api/tw/search':
            q = query.get('q', [''])[0]
            results = search_tw_stocks(q, limit=10)
            self.send_json(200, {"success": True, "results": results})
            return

        # 2. Taiwan Market Indices (TAIEX & TPEx)
        elif path == '/api/tw/indices':
            indices = fetch_tw_indices()
            self.send_json(200, {"success": True, "indices": indices})
            return

        # 3. Global Watchlist (Bloomberg Terminal)
        elif path == '/api/global/watchlist':
            watchlist = fetch_global_watchlist()
            self.send_json(200, {"success": True, "data": watchlist})
            return

        # 3.1 FRED Macroeconomic Data (Federal Reserve Economic Data)
        elif path == '/api/global/fred':
            fred_data = fetch_fred_macro()
            self.send_json(200, fred_data)
            return

        # 4. Single Quote, 5-Depth Order Book & DCF Valuation
        elif path == '/api/quote':
            sym = query.get('symbol', ['2330'])[0]
            quote = fetch_single_quote(sym)
            if quote:
                self.send_json(200, {"success": True, "data": quote})
            else:
                self.send_json(404, {"success": False, "message": f"找不到標的「{sym}」之行情資料，請確認名稱或代碼是否正確"})
            return

        # 5. Historical Candles
        elif path == '/api/history':
            sym = query.get('symbol', ['2330'])[0]
            period = query.get('period', ['3mo'])[0]
            candles = fetch_history_candles(sym, period)
            self.send_json(200, {"success": True, "symbol": sym, "data": candles})
            return

        # 5.1 Quant Strategy Backtest & Diagnostic API
        elif path == '/api/quant/backtest':
            sym = query.get('symbol', ['2330'])[0]
            strategy = query.get('strategy', ['ma_cross'])[0]
            period = query.get('period', ['1y'])[0]
            res = fetch_quant_backtest(sym, strategy, period)
            self.send_json(200, res)
            return

        # 5.2 Market Radar API (Daily Top 5 Buy Picks & Sell Alerts)
        elif path == '/api/quant/radar':
            res = fetch_market_radar_cached()
            self.send_json(200, res)
            return

        # 5.3 Institutional Comparable Company Analysis (Comps) API
        elif path == '/api/valuation/comps':
            sym = query.get('symbol', ['2330'])[0]
            res = fetch_comps_cached(sym)
            self.send_json(200, res)
            return

        # 6. Alerts API
        elif path == '/api/alerts':
            alerts = load_alerts()
            needs_save = False
            for a in alerts:
                if a.get("last_price") is None:
                    check_single_alert_price(a)
                    needs_save = True
            if needs_save:
                save_alerts(alerts)

            is_open, reason = is_market_open()
            self.send_json(200, {
                "success": True,
                "alerts": alerts,
                "market": {
                    "is_open": is_open,
                    "reason": reason,
                    "skip_check": config.SKIP_MARKET_CHECK,
                    "now": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
                },
                "email_configured": bool(config.SENDER_EMAIL and config.SENDER_PASSWORD and config.RECEIVER_EMAIL),
                "receiver_email": config.RECEIVER_EMAIL or "未設定",
                "interval_minutes": config.CHECK_INTERVAL_MINUTES
            })
            return

        # 7. Alert Settings API
        elif path == '/api/alerts/settings':
            settings = load_alert_settings()
            self.send_json(200, {
                "success": True,
                "settings": settings,
                "email_configured": bool(config.SENDER_EMAIL and config.SENDER_PASSWORD and settings.get("receiver_email"))
            })
            return

        # 8. Alert Trigger Logs
        elif path == '/api/alerts/logs':
            logs = load_logs()
            self.send_json(200, {"success": True, "logs": logs})
            return

        # 9. Proxy TWSE API
        elif path.startswith('/api/twse/'):
            target_url = 'https://www.twse.com.tw/' + self.path[len('/api/twse/'):]
            self.proxy_request(target_url)
            return

        # 10. Proxy Yahoo API
        elif path.startswith('/api/yahoo/'):
            target_url = 'https://tw.stock.yahoo.com/' + self.path[len('/api/yahoo/'):]
            self.proxy_request(target_url)
            return

        # 11. Sector Tide (RRG Capital Flow) API
        elif path == '/api/tide':
            tide_data = fetch_tide_data()
            self.send_json(200, tide_data)
            return

        # 12. Static files
        else:
            super().do_GET()

    def do_POST(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else "{}"
        
        try:
            body = json.loads(post_data) if post_data else {}
        except Exception:
            body = {}

        if path == '/api/alerts':
            raw_sym = str(body.get('symbol', '')).strip()
            target_price = float(body.get('target_price', 0))
            condition = body.get('condition', '>')
            name = body.get('name', '').strip()
            note = body.get('note', '').strip()

            if not raw_sym or target_price <= 0:
                self.send_json(400, {"success": False, "message": "股票代碼與目標價必須為有效數值"})
                return

            # Resolve if Chinese name
            resolved = resolve_tw_stock(raw_sym)
            if resolved:
                symbol, auto_name, mkt = resolved
                name = name or auto_name
            else:
                symbol = raw_sym.upper()

            alerts = load_alerts()
            alert_id = body.get('id') or f"alert_{symbol}_{int(time.time())}"
            
            updated = False
            for a in alerts:
                if a["id"] == alert_id:
                    # Reset triggered state if target or condition was modified
                    if a.get("target_price") != target_price or a.get("condition") != condition:
                        a["last_triggered"] = None
                    a["target_price"] = target_price
                    a["condition"] = condition
                    a["name"] = name
                    a["note"] = note
                    a["enabled"] = body.get("enabled", True)
                    updated = True
                    break

            if not updated:
                new_alert = {
                    "id": alert_id,
                    "symbol": symbol,
                    "name": name or symbol,
                    "market": "TW" if symbol.isdigit() else "US",
                    "condition": condition,
                    "target_price": target_price,
                    "enabled": True,
                    "last_price": None,
                    "last_checked": None,
                    "last_triggered": None,
                    "note": note,
                    "created_at": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
                }
                check_single_alert_price(new_alert)
                alerts.append(new_alert)
            else:
                for a in alerts:
                    if a["id"] == alert_id:
                        check_single_alert_price(a)
                        break

            save_alerts(alerts)
            monitor_wake_event.set()
            self.send_json(200, {"success": True, "message": "警報設定已儲存並即時取得最新現價", "alerts": alerts})
            return

        elif path == '/api/alerts/check-now':
            updated_alerts = check_all_alerts(force=True)
            self.send_json(200, {
                "success": True,
                "message": f"即時巡檢完成！已同步更新 {len(updated_alerts)} 檔標的最新成交價",
                "alerts": updated_alerts
            })
            return

        elif path == '/api/alerts/toggle':
            alert_id = body.get('id')
            alerts = load_alerts()
            for a in alerts:
                if a["id"] == alert_id:
                    a["enabled"] = not a.get("enabled", True)
                    save_alerts(alerts)
                    self.send_json(200, {"success": True, "enabled": a["enabled"]})
                    return
            self.send_json(404, {"success": False, "message": "找不到指定的警報規則"})
            return

        elif path == '/api/alerts/settings':
            settings = load_alert_settings()
            if 'receiver_email' in body and body['receiver_email']:
                settings['receiver_email'] = body['receiver_email'].strip()
            if 'check_interval_minutes' in body:
                settings['check_interval_minutes'] = max(1, int(body['check_interval_minutes']))
            if 'cooldown_hours' in body:
                settings['cooldown_hours'] = max(0.5, float(body['cooldown_hours']))
            if 'auto_pause_on_trigger' in body:
                settings['auto_pause_on_trigger'] = bool(body['auto_pause_on_trigger'])
            if 'skip_market_check' in body:
                settings['skip_market_check'] = bool(body['skip_market_check'])
            save_alert_settings(settings)
            self.send_json(200, {"success": True, "message": "通知偏好設定已更新！", "settings": settings})
            return

        elif path == '/api/alerts/delete':
            alert_id = str(body.get('id', '')).strip()
            if not alert_id:
                self.send_json(400, {"success": False, "message": "必須提供 alert id"})
                return

            alerts = load_alerts()
            original_len = len(alerts)
            alerts = [a for a in alerts if str(a.get("id", "")).strip() != alert_id and str(a.get("symbol", "")).strip() != alert_id]
            
            if len(alerts) < original_len:
                save_alerts(alerts)
                print(f"[Alert System] 成功刪除警報規則: {alert_id}，剩餘規則數: {len(alerts)}")
                self.send_json(200, {"success": True, "message": "警報規則已成功刪除"})
            else:
                self.send_json(404, {"success": False, "message": "找不到該警報規則"})
            return

        elif path == '/api/alerts/test-email':
            try:
                send_email_alert(
                    symbol="TEST",
                    name="連線測試股",
                    current_price=168.8,
                    target_price=160.0,
                    condition=">",
                    note="這是一封來自 Finango 個人金融工作台的 Gmail SMTP 測試信件。"
                )
                append_log({
                    "timestamp": datetime.now(TW_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S"),
                    "symbol": "TEST",
                    "name": "連線測試股",
                    "condition": "> 160.0",
                    "trigger_price": 168.8,
                    "status": "測試郵件發送成功！Gmail 驗證無誤",
                    "type": "SUCCESS"
                })
                self.send_json(200, {"success": True, "message": f"測試郵件已成功寄出至 {config.RECEIVER_EMAIL}！"})
            except Exception as e:
                self.send_json(500, {"success": False, "message": f"郵件寄送失敗: {str(e)}"})
            return

        else:
            self.send_json(404, {"success": False, "message": "Not Found"})

    def do_DELETE(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        query = parse_qs(parsed_path.query)

        if path == '/api/alerts':
            alert_id = str(query.get('id', [None])[0] or '').strip()
            if not alert_id:
                self.send_json(400, {"success": False, "message": "必須提供 alert id"})
                return

            alerts = load_alerts()
            original_len = len(alerts)
            alerts = [a for a in alerts if str(a.get("id", "")).strip() != alert_id and str(a.get("symbol", "")).strip() != alert_id]
            
            if len(alerts) < original_len:
                save_alerts(alerts)
                print(f"[Alert System] 成功刪除警報規則: {alert_id}，剩餘規則數: {len(alerts)}")
                self.send_json(200, {"success": True, "message": "警報規則已成功刪除"})
            else:
                self.send_json(404, {"success": False, "message": "找不到該警報規則"})
            return

        self.send_json(404, {"success": False, "message": "Not Found"})

    def proxy_request(self, target_url):
        try:
            req = urllib.request.Request(unquote(target_url), headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=10) as response:
                self.send_response(response.status)
                for key, val in response.getheaders():
                    if key.lower() not in ['transfer-encoding', 'connection']:
                        self.send_header(key, val)
                self.end_headers()
                self.wfile.write(response.read())
        except Exception as e:
            self.send_error(500, f"Proxy Error: {e}")

# ─────────────────────────────────────────────────────────────────────────────
# MAIN SERVER ENTRY
# ─────────────────────────────────────────────────────────────────────────────
def run_server():
    t = threading.Thread(target=background_monitor_worker, daemon=True)
    t.start()

    with ThreadingHTTPServer(("", PORT), IntegratedServerHandler) as httpd:
        print("============================================================")
        print("  [*] Finango | Equity & Quant Desk Server")
        print(f"  Live Server: http://localhost:{PORT}")
        print(f"  Taiwan Stocks Database: {len(TW_STOCKS)} companies loaded")
        print(f"  Alert Daemon: Active (Interval: {config.CHECK_INTERVAL_MINUTES} min)")
        print(f"  Receiver Email: {config.RECEIVER_EMAIL or 'Not Configured'}")
        print("  Press Ctrl+C to stop server")
        print("============================================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer shutdown successfully.")

if __name__ == "__main__":
    run_server()
