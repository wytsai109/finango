# Finango | 台美股盤勢與量化決策工作台

**Finango** 是一套整合台股上市櫃即時行情、三大法人籌碼、110 大產業板塊資金潮汐、全球宏觀與美國聯準會（FRED）總經指標、個股即時五檔委託、DCF 現金流估值、多因子 AI 買賣決策評級、量化策略歷史回測與 Gmail 到價警報的個人本地端金融工作台。

---

## 核心功能

1. **熱門漲跌 & 全市場 AI 多空決策雷達**：即時成交量／成交值／強弱勢漲跌幅榜，搭配每日多因子掃描 Top 5 買入推薦與避險賣出警戒。
2. **三大法人籌碼**：外資、投信、自營商每日買賣超前 15 名追蹤。
3. **全球宏觀市場**：國際股市、大宗商品、匯率與聖路易聯儲（FRED）6 大核心總經指標（基準利率、CPI、失業率、10Y-2Y 利差等）。
4. **資金潮汐（法人數據）**：110 大產業板塊近 5 日／今日／近 20 日法人資金流向明細與核心成分股快速跳轉。
5. **個股研報與量化回測**：支援台股中文名稱／代碼與美股查詢，整合即時五檔委買委賣、歷史走勢圖、DCF 合理估值、AI 綜合買賣決策點位指引與 5 大量化策略回測。
6. **自選股 & 智慧到價警報**：背景常駐巡檢台股開休市與成交價，達標時自動透過 Gmail SMTP 發送即時通知。

---

## 目錄結構

```text
finango/
├── server.py           # 主後端服務（REST API、行情代理、快取與背景巡檢）
├── quant_engine.py     # 多因子決策評級、市場雷達與量化策略回測引擎
├── index.html          # 前端介面（淺色暖紙質編輯風）
├── styles.css          # 設計系統與樣式
├── app.js              # 前端互動邏輯與即時圖表
├── tw_stocks.json      # 台灣上市櫃股票代碼與中文名稱字典
├── PRODUCT.md          # 產品定位與反面設計準則
├── DESIGN.md           # 視覺設計系統規範
├── start.bat           # Windows 一鍵啟動腳本（純 ASCII/CRLF + 多埠號自動順延）
├── requirements.txt    # Python 相依套件清單
├── .env.example        # Gmail SMTP 警報設定範本
└── cli_notifier/       # 獨立 CLI 單機排程版本
```

---

## 快速啟動

### 1. 建立環境並安裝套件
```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
```

### 2. 設定 Gmail 到價警報（選用）
複製 `.env.example` 為 `.env` 並填入您的 Gmail 與應用程式密碼。

### 3. 啟動 Finango
- **Windows 一鍵啟動**：雙擊 `start.bat`（會自動偵測空埠 `8000` / `8080`–`8085` 並開啟瀏覽器）。
- **命令列啟動**：
  ```powershell
  .\venv\Scripts\python.exe server.py
  ```
  預設開啟 `http://localhost:8000/`（可透過環境變數 `PORT` 指定埠號）。
