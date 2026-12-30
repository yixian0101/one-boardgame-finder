# ONE桌遊智慧定位與場地預約自動查詢系統

輸入你的位置與想預約的日期時段，自動找出距離最近的 ONE桌遊分店，
並逐店查核包廂在該時段是否可預約，最後依距離由近到遠輸出報告
（含可用包廂、已預約時段、Google Maps 導航連結）。

## 前言

ONE桌遊網站（https://one.onegame.tw/#/）是手機版 SPA，網頁上點分店
會跳「請登入會員」；但它背後的公開 API 可以直接查詢：

- `www.onegame.tw/api/index/storesList`：全台分店，含官方經緯度。
- `www.onegame.tw/api/index/getRoom?store_id=..&date=2026/12/19`：
  指定日期的包廂清單與已預約時段（`room[].times`）。

所以本程式**找分店和查空位都不需要登入、不用開瀏覽器**，幾秒完成；
瀏覽器查詢保留為 API 失效時的後備。實際預約仍請到官方網站
或 App 完成，本程式只查詢、不訂位。
- 首頁營業時間普遍顯示 `00:00-00:00`，看起來是預設值，程式不會拿它
  當真實營業時間判讀。
- 籌備中分店靠店名後綴「（籌備中）」辨識，查詢時自動排除。

## 安裝

需要 Python 3.11 以上。在專案資料夾開啟終端機，安裝套件：

```
python -m pip install -r requirements.txt
```


## 操作流程

在專案資料夾開啟終端機，執行：

```
python main.py
```

程式會依序詢問，直接打字回答（後三項按 Enter 用預設）：

```
location: 新竹火車站
date: 2026/12/19
start: 19:00
end: 23:00
交通方式：1 開車 2 大眾運輸 3 走路 4 腳踏車
請輸入數字 (按 Enter ): 1
```

- `location` 可填地址或地標。
- `date` 可打 `2026/12/19` 或 `2026-12-19`，按 Enter 用今天。
- `start`、`end` 按 Enter 用預設 19:00、23:00；結束時間小於開始
  時間視為跨日，例如 start 打 22:00、end 打 02:00。
- 有設定 Google Maps API key 時，會再問交通方式：
  1 開車、2 大眾運輸、3 走路、4 腳踏車，按 Enter 用開車；
  沒有 key 不會問，距離用直線距離排序。
- 分店清單已附在 `stores.json`（全台 100 多家，含官方座標），
  查詢直接讀這份算距離，不需另外抓取。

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

主程式 `main.py` 逐店依序查詢，避免對平台造成流量壓力。

## Google Maps API Key

沒有 Key 也能跑：地址定位改用免費 OpenStreetMap Nominatim，
距離排序只用直線距離。有 Key 才能用 Google Geocoding（定位較準）
與 Routes API（實際路程距離 + 預估交通時間，依交通時間排序）。

設定方式：

1. 到 Google Cloud Console 建立專案，啟用 **Geocoding API** 與 **Routes API**。
2. 建立 API Key，並限制只能呼叫這兩個 API（避免外洩被盜用）。
3. 在專案資料夾打開 `.env`，把 YOUR_API_KEY_HERE 換成你的金鑰。
4. 在 Google Cloud Console 設定每日配額上限與預算警示，避免費用超支。

成本優化（已內建）：分店座標用官方 API 資料快取，不需付費定位；
每次查詢先用免費 Haversine 公式初篩最近 5–8 家，
只對候選店呼叫 Routes API，API 呼叫量大幅降低。

## 程式架構

| 企劃書模組 | 實作位置（main.py） |
|---|---|
| 智慧定位與最近分店搜尋 | `geocode()`、`haversine()`、`fill_routes()` |
| 地址清洗（補縣市） | `clean_address()` |
| 分店清單爬蟲 + 座標快取 | `update_stores()`、`load_stores()` |
| 無頭瀏覽器自動化（方案 B） | Playwright：`update_stores()`、`check_store()` |
| 預約衝突判讀 | `interval()`、`judge()` |
| 登入狀態持久化 | `auth_state.json`（Playwright storage_state） |
| 流量禮貌 | 逐店依序查詢 |

判讀原則：頁面沒有顯示時段資訊時，狀態一律回報「？ 待確認」，
不會假裝有空位；最終預約前請以官方頁面顯示為準。


## 疑難排解

- 瀏覽器備援（選配）：平常查詢走 API 不需要。想用備援，
  先執行 `python -m pip install playwright`，程式會自動用電腦已安裝的
  Chrome 或 Edge，不需要另外下載瀏覽器。

## 已知限制

- 包廂空位以 `getRoom` API 的 `room[].times` 已預約時段判讀，
  已於 2026-12-14 以新竹三家分店、2026-12-19 19:00-23:00 實測；
  程式以「攔截 JSON 通用辨識 + 頁面文字解析」雙軌處理，
  若某店回報無法辨識，需依登入後實際頁面/API 欄位微調解析。
- 日期點選以常見格式（`2026-12-19`、`12月19日`、`12/19`）嘗試；
  若網站日期選擇器不同，查詢結果可能對應到頁面預設日期，請目視確認一次。
- 網站改版可能使解析失效；`update_stores()` 與解析函式是修復入口。

## 使用倫理

僅供個人查詢與學術/技術研究：不實作自動搶訂、惡意佔位；
逐店依序查詢，避免影響平台正常營運；
請遵守 Google Maps Platform 服務條款與 ONE桌遊平台規範。

包廂空位主要用官方公開 API（`storesList`/`getRoom`）查詢；API 判讀不到時，
備援流程會用 BeautifulSoup（`rooms_from_html`）解析官方分店詳情頁 HTML，
找包廂區塊並判讀已預約時段。

## 網站版（app.py）

先安裝套件（見上方「安裝」），再執行：

```
python app.py
```

打開 Chrome，網址列輸入 `http://localhost:8000`，就能用表單或目前定位查詢。

部署成公開網站（Render 免費方案）：

1. 把專案推到 GitHub（`.env`、`auth_state.json`、`api_dump.jsonl` 不要上傳）。
2. 到 Render 選 New → Blueprint，連接該 GitHub repo；Build Command 設定 `pip install httpx beautifulsoup4`、
   Start Command 設定 `python app.py`。
3. 若要用 Google 路程時間，在 Render 的 Environment 設定
   `GOOGLE_MAPS_API_KEY`（不要寫進程式碼或 GitHub）。
4. 部署完成後 Render 會給一個 `https://...onrender.com` 網址。

免費方案閒置一段時間會休眠，第一次開啟可能要等約一分鐘喚醒。

### 約人招募

招募區和查詢在同一頁：首頁查詢表單下方就是約人招募，查詢結果的
每家店旁有「在此店招募」按鈕（自動填好店名與查詢時段）；該店有人
招募中時，店名下方會顯示「本店有人招募中」標示。

- 發起招募：先註冊登入，填標題（例如「麻將三缺一」）、地點、日期時段、還缺幾人。
  只有主揪本人可以取消自己發起的招募。
- 加入：登入後按「加入」，人數滿了該團會從列表消失，之後的人不能再加入。
- 資料存在同資料夾的 `recruits.json`（可用環境變數 `RECRUIT_DB` 改路徑）。

注意：本機跑的時候只有你自己看得到；要讓別人連進來加入，必須把網站
部署到公開網址（例如 Render）。Render 免費方案的檔案系統是暫時的，
重新部署或休眠喚醒後 `recruits.json` 可能消失；正式多人使用建議改接
資料庫（例如 Render Postgres 或 Supabase 免費方案）。

## 快速開始

環境：Windows、Python 3.11 以上。

1. 解壓縮後在資料夾開啟終端機，安裝套件：`python -m pip install -r requirements.txt`，再執行 `python app.py`，打開 Chrome 在網址列輸入 http://localhost:8000。
2. 終端機查詢：在資料夾開啟終端機，執行 `python main.py`，依序輸入 location / date / start / end（後三者可按 Enter 用預設）。

## API Key

- Google Maps API Key：沒有 Key 時，地址定位改用免費服務（Photon / ArcGIS / Nominatim），距離只算直線；有 Key 才能用 Google Geocoding 定位並以 Routes API 算實際路程與交通時間。要使用自己的 Key：到 Google Cloud Console 建立專案、啟用 Geocoding API 與 Routes API、建立 API 金鑰，然後打開資料夾裡的 `.env`，把 `YOUR_API_KEY_HERE` 換成你的金鑰。
- Supabase（網站帳號與招募資料的雲端儲存）：本機執行不需要設定，沒設定時自動改存本機檔案（users.json / recruits.json）。線上部署版才有設定 `SUPABASE_URL` 與 `SUPABASE_SERVICE_KEY` 環境變數，本繳交包不含任何金鑰。

## JSON 資料檔

- `stores.json`：全台分店清單快取（id、name、address、lat、lng、preparing、category），共 100 多家，查詢時直接讀這份算距離；分店異動時程式的 `update_stores()` 可從官方 API 重新抓最新清單覆蓋。
- `users.json` / `recruits.json`：網站帳號與招募資料，本機執行時自動產生；線上版改存 Supabase。
- `auth_state.json`（官網登入狀態）含登入資訊，不附在繳交包裡。
