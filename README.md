# ONE桌遊智慧定位與場地預約自動查詢系統

輸入你的位置與想預約的日期時段，自動找出距離最近的 ONE桌遊分店，
並逐店查核包廂在該時段是否可預約，最後依距離由近到遠輸出報告
（含可用包廂、已預約時段、Google Maps 導航連結）。

## 先知道一件事（2026-12-14 實測）

ONE桌遊網站（https://one.onegame.tw/#/）是手機版 SPA，網頁上點分店
會跳「請登入會員」；但它背後的公開 API 可以直接查詢：

- `www.onegame.tw/api/index/storesList`：全台分店，含官方經緯度。
- `www.onegame.tw/api/index/getRoom?store_id=..&date=YYYY-MM-DD`：
  指定日期的包廂清單與已預約時段（`room[].times`）。

所以本程式**找分店和查空位都不需要登入、不用開瀏覽器**，幾秒完成；
`login` + 瀏覽器查詢保留為 API 失效時的後備。實際預約仍請到官方網站
或 App 完成，本程式只查詢、不訂位。
- 首頁營業時間普遍顯示 `00:00-00:00`，看起來是預設值，程式不會拿它
  當真實營業時間判讀。
- 籌備中分店靠店名後綴「（籌備中）」辨識，查詢時自動排除。

## 安裝（只需做一次）

需要 Python 3.11 以上。在專案資料夾開啟終端機：

Windows（PowerShell / CMD；若 `playwright` 指令找不到，代表虛擬環境沒啟用，請用下面 `python -m playwright` 的寫法，並確認提示字元前方有 `(.venv)`）：

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## 操作流程

### 步驟 0：先跑離線示範，確認程式正常（免網路、免登入）

```bash
python main.py demo --date 2026-12-19 --start 19:00 --end 23:00 --top 3
```

用示範資料跑完整條邏輯：Haversine 距離初篩 → 排除籌備中 →
時段衝突判讀。適合課堂展示演算法。

### 步驟 1：擷取全台分店清單並快取座標（第一次與分店異動時）

```bash
python main.py update-stores
```

程式直接打 `storesList` API 分頁抓全台分店（實測 116 家，含官方座標），
存到 `stores.json`，幾秒完成，不需逐店地址定位。

### 步驟 2：只找最近分店（不需登入）

```bash
python main.py search --location "新竹火車站" --date 2026-12-19 --start 19:00 --end 23:00 --top 5 --no-check
```

`--location` 可填地址或地標；也可以用 `--lat 24.8016 --lng 120.9715`
直接給座標，或用 `--store "逢甲"` 以店名關鍵字指定分店。

### 步驟 3：登入一次（選配，API 失效時的瀏覽器後備）

```bash
python main.py login
```

會開啟瀏覽器視窗並停在官方登入頁，你手動輸入會員帳密登入，
完成後回到終端機按 Enter。登入狀態存在 `auth_state.json`，
**這個檔案等同登入憑證，不要分享給任何人，也不要上傳到 GitHub**。

### 步驟 4：完整查詢（最近分店 + 包廂空位）

```bash
python main.py search --location "逢甲夜市" --date 2026-12-19 --start 19:00 --end 23:00 --top 5
```

輸出範例（格式示意）：

```text
查詢日期：2026-12-19　期望時段：19:00 - 23:00
============================================================
1. ONE桌遊 ○○店
   路程約 1.2 km、預估 6 分鐘
   地址：台中市西屯區逢甲路153號
   狀態：✓ 有可預約包廂
     - 小包廂 A：✓ 可預約 期望時段無衝突（當日已預約：13:00-17:00）
     - 中包廂 B：✗ 已被預約 與已預約時段 18:00-20:00 重疊
   導航：https://www.google.com/maps/search/?api=1&query=...
   預約頁：https://one.onegame.tw/#/pages/shopDetails/index?id=...
------------------------------------------------------------
```

其他常用參數：`--mode walking|bicycling|transit|driving`（交通方式）、
`--update`（查詢前先更新分店）、`--output result.json`（結果另存 JSON）、
`--headed`（顯示瀏覽器畫面除錯）。結束時間小於開始時間視為跨日，
例如 `--start 22:00 --end 02:00`。

### 步驟 5（需要時）：記錄網站實際 API

```bash
python main.py inspect --headed
```

手動操作「登入 -> 點分店 -> 選日期看包廂」後按 Enter，程式把攔截到的
JSON API 請求寫入 `api_dump.jsonl`，之後可依此把爬蟲改寫成方案 A
（直接呼叫 API）。注意該檔案可能含帳號相關回應，分享前先檢查內容。

主程式 `main.py` 控制在 600 行內（597 行），逐店依序查詢、每店間隔
0.8 秒，避免對平台造成流量壓力。

## Google Maps API Key（選配，建議設定）

沒有 Key 也能跑：地址定位改用免費 OpenStreetMap Nominatim，
距離排序只用直線距離。有 Key 才能用 Google Geocoding（定位較準）
與 Routes API（實際路程距離 + 預估交通時間，依交通時間排序）。

設定方式：

1. 到 Google Cloud Console 建立專案，啟用 **Geocoding API** 與 **Routes API**。
2. 建立 API Key，並限制只能呼叫這兩個 API（避免外洩被盜用）。
3. 在專案資料夾把 `.env.example` 複製改名為 `.env`，填入
   `GOOGLE_MAPS_API_KEY=你的Key`。
4. 在 Google Cloud Console 設定每日配額上限與預算警示，避免費用超支。

成本優化（已內建）：分店座標用官方 API 資料快取，不需付費定位；
每次查詢先用免費 Haversine 公式初篩最近 5–8 家，
只對候選店呼叫 Routes API，API 呼叫量大幅降低。

## 程式架構（對應企劃書）

| 企劃書模組 | 實作位置（main.py） |
|---|---|
| 智慧定位與最近分店搜尋 | `geocode()`、`haversine()`、`fill_routes()` |
| 地址清洗（補縣市） | `clean_address()` |
| 分店清單爬蟲 + 座標快取 | `update_stores()`、`load_stores()` |
| API 逆向攔截（方案 A 調研） | `capture_json()`、`stores_from_json()`、`rooms_from()` |
| 無頭瀏覽器自動化（方案 B） | Playwright：`update_stores()`、`check_store()` |
| 預約衝突判讀 | `interval()`、`judge()` |
| 登入狀態持久化 | `login` 指令 + `auth_state.json`（Playwright storage_state） |
| 流量禮貌 | 逐店依序查詢、每店間隔 0.8 秒 |

判讀原則：頁面沒有顯示時段資訊時，狀態一律回報「？ 待確認」，
不會假裝有空位；最終預約前請以官方頁面顯示為準。

## 測試

```bash
python -m unittest test_main -v
```

離線測試涵蓋時段衝突（含跨日、端點相接）、距離計算、籌備中排除、
地址清洗、首頁文字解析與 API JSON 分店辨識，不需要網路。

## 疑難排解

- `BrowserType.launch: spawn UNKNOWN`：Playwright 下載的 Chromium
  無法啟動，常見於防毒攔截或下載不完整。程式會自動改用電腦已安裝的
  Chrome、Edge；若仍失敗，執行
  `python -m playwright install --force chromium` 重新下載後再試。

## 已知限制

- 包廂空位以 `getRoom` API 的 `room[].times` 已預約時段判讀，
  已於 2026-12-14 以新竹三家分店、2026-12-19 19:00-23:00 實測；
  程式以「攔截 JSON 通用辨識 + 頁面文字解析」雙軌處理，
  若某店回報無法辨識，需依登入後實際頁面/API 欄位微調解析。
- 日期點選以常見格式（`2026-12-19`、`12月19日`、`12/19`）嘗試；
  若網站日期選擇器不同，查詢結果可能對應到頁面預設日期，請用
  `--headed` 目視確認一次。
- 網站改版可能使解析失效；`update-stores` 與解析函式是修復入口。

## 使用倫理

僅供個人查詢與學術/技術研究：不實作自動搶訂、惡意佔位；
逐店依序查詢、請求間隔 0.8 秒，避免影響平台正常營運；
請遵守 Google Maps Platform 服務條款與 ONE桌遊平台規範。

包廂空位主要用官方公開 API（`storesList`/`getRoom`）查詢；API 判讀不到時，
備援流程會用 BeautifulSoup（`rooms_from_html`）解析官方分店詳情頁 HTML，
找包廂區塊並判讀已預約時段。

## 網站版（app.py）

先在本機跑（Windows 最簡單）：解壓縮後直接雙擊專案資料夾裡的
`run-web.bat`。它會自動建立 `.venv`、安裝 `httpx`、`beautifulsoup4`、啟動網站並開啟
瀏覽器，不用自己打指令。要停止網站，在它開的視窗按 `Ctrl+C`
或直接關閉視窗。

也可以手動執行：

```powershell
.\.venv\Scripts\python.exe app.py
```

瀏覽器開 `http://localhost:8000`，就能用表單或目前定位查詢。

部署成公開網站（Render 免費方案）：

1. 把專案推到 GitHub（`.env`、`auth_state.json`、`api_dump.jsonl` 不要上傳）。
2. 到 Render 選 New → Blueprint，連接該 GitHub repo；專案內的
   `render.yaml` 已設定 Build Command `pip install httpx beautifulsoup4`、
   Start Command `python app.py`。
3. 若要用 Google 路程時間，在 Render 的 Environment 設定
   `GOOGLE_MAPS_API_KEY`（不要寫進程式碼或 GitHub）。
4. 部署完成後 Render 會給一個 `https://...onrender.com` 網址。

免費方案閒置一段時間會休眠，第一次開啟可能要等約一分鐘喚醒。

### 約人招募

招募區和查詢在同一頁：首頁查詢表單下方就是約人招募，查詢結果的
每家店旁有「在此店招募」按鈕（自動填好店名與查詢時段）；該店有人
招募中時，店名下方會顯示「本店有人招募中」標示。

- 發起招募：填標題（例如「麻將三缺一」）、地點、日期時段、還缺幾人、主揪暱稱。
  發起後會給一組管理碼，取消招募時要用，請記下來。
- 加入：別人看到招募後填暱稱按「加入這一團」，人數滿了會自動顯示已滿團，
  之後的人不能再加入。
- 資料存在同資料夾的 `recruits.json`（可用環境變數 `RECRUIT_DB` 改路徑）。

注意：本機跑的時候只有你自己看得到；要讓別人連進來加入，必須把網站
部署到公開網址（例如 Render）。Render 免費方案的檔案系統是暫時的，
重新部署或休眠喚醒後 `recruits.json` 可能消失；正式多人使用建議改接
資料庫（例如 Render Postgres 或 Supabase 免費方案）。
