#!/usr/bin/env python3
"""ONE桌遊智慧定位與場地預約自動查詢系統：demo/update-stores/login/inspect/search
實測：不登入只能看分店列表，包廂需會員登入；帳密只輸入官方頁面，只保存 session。"""

import argparse, json, math, os, re, sys, time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus
import httpx
from bs4 import BeautifulSoup  # BeautifulSoup：解析官方詳情頁 HTML 備援判讀包廂

ROOT = Path(__file__).resolve().parent
BASE = "https://one.onegame.tw/#/"
DETAIL = "https://one.onegame.tw/#/pages/shopDetails/index?id={id}"
BOOK = "https://one.onegame.tw/#/pages/shopDetails/bookNow?id={room}&store_id={store}&date={date}"  # 官網訂購頁（日期可帶入，開始/時長官網不支援參數預填）
LOGIN = "https://one.onegame.tw/#/pages/login/index"
API = "https://www.onegame.tw/api/index/"  # 實測公開 API：storesList / getRoom
TW = timezone(timedelta(hours=8))
CACHE, AUTH, API_DUMP = ROOT / "stores.json", ROOT / "auth_state.json", ROOT / "api_dump.jsonl"
UA = {"User-Agent": "one-boardgame-finder/0.3 (personal project)"}  # Nominatim 要求誠實 UA
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
if (ROOT / ".env").exists():  # 讀 GOOGLE_MAPS_API_KEY（選配，沒 Key 也能跑）
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
TIME_RE = re.compile(r"(\d{1,2}:\d{2})\s*[-~～—–至]\s*(\d{1,2}:\d{2})")


def haversine(a, b, c, d):  # 兩座標直線距離 km，免費初篩用
    p1, p2 = math.radians(a), math.radians(c)
    h = (
        math.sin(math.radians(c - a) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    )
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def parse_time(text):
    if text == "24:00":
        return dtime(0, 0)
    hour, minute = text.split(":")
    return dtime(int(hour), int(minute))


def interval(day, start, end):  # 日期+起訖 -> 區間，結束<=開始視為跨日
    start_dt = datetime.combine(day, parse_time(start))
    end_dt = datetime.combine(day, parse_time(end))
    if end_dt <= start_dt:
        end_dt = end_dt + timedelta(days=1)
    return start_dt, end_dt


def judge(text, want):  # 判讀包廂是否可預約 -> (True/False/None, 已預約清單)
    booked = [
        (interval(want[0].date(), m.group(1), m.group(2)), m.group(0))
        for m in TIME_RE.finditer(text or "")
        if not (m.group(1) in ("00:00", "0:00") and m.group(2) in ("00:00", "24:00"))
    ]
    for (bs, be), _ in booked:
        for shift in (timedelta(0), timedelta(days=-1)):  # 前一天跨日過來的也算
            if want[0] < be + shift and bs + shift < want[1]:
                return False, [r for _, r in booked]
    if booked:
        return True, [r for _, r in booked]
    if re.search(r"額滿|客滿|已預約|不可預約|售完", text or ""):
        return False, []
    if re.search(r"可預約|立即預定|空位|可訂", text or ""):
        return True, []
    return None, []  # 沒時段資訊就待確認，不假裝有空位


def geocode(
    address, precise=False
):  # 地址/地標 -> (lat, lng)：Google(有Key) > Photon > ArcGIS > Nominatim
    plain = address.removeprefix("台灣").strip()
    no_house = re.sub(r"\d+號.*$", "", plain).strip()
    road = re.sub(r"(路|街|大道)([一二三四五六七八九十]+段)?.*$", r"\1\2", no_house).strip()
    if precise:
        order = [plain, address, no_house, road]
    else:
        order = [no_house, road, plain, address]
    queries = list(dict.fromkeys(order))

    def photon(q):
        r = httpx.get(
            "https://photon.komoot.io/api/", headers=UA, timeout=15, params={"q": q, "limit": 1}
        ).json()
        f = (r.get("features") or [None])[0]
        if not f:
            return None
        coords = f["geometry"]["coordinates"]
        return coords[1], coords[0]

    def arcgis(q):
        r = httpx.get(
            "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates",
            headers=UA,
            timeout=15,
            params={"f": "json", "SingleLine": q, "maxLocations": 1, "sourceCountry": "TWN"},
        ).json()
        c = (r.get("candidates") or [None])[0]
        if not c:
            return None
        return c["location"]["y"], c["location"]["x"]

    def nominatim(q):
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            headers=UA,
            timeout=15,
            params={"q": q, "format": "json", "limit": 1, "countrycodes": "tw"},
        )
        time.sleep(1.2)  # Nominatim 政策：每秒最多 1 次
        if resp.status_code == 200:
            r = resp.json()
        else:
            r = []
        if not r:
            return None
        return float(r[0]["lat"]), float(r[0]["lon"])

    if KEY:
        try:
            r = httpx.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                headers=UA,
                timeout=15,
                params={"address": address, "language": "zh-TW", "region": "tw", "key": KEY},
            ).json()
            if r.get("status") == "OK" and r.get("results"):
                loc = r["results"][0]["geometry"]["location"]
                return loc["lat"], loc["lng"]
        except Exception as e:
            print(f"  Google 定位失敗，改用免費服務：{e}", file=sys.stderr)
    for provider in (photon, arcgis, nominatim):  # 任一服務被擋/失敗就換下一個，不中斷
        for q in queries:
            if not q:
                continue
            try:
                hit = provider(q)
            except Exception as e:
                print(f"  定位服務 {provider.__name__} 失敗：{e}", file=sys.stderr)
                break
            if hit:
                return hit
    return None


def fill_routes(origin, stores, mode="driving"):  # 只對初篩候選店呼叫 Routes API，省費用
    if not KEY or not stores:
        return False
    wp = lambda lat, lng: {
        "waypoint": {"location": {"latLng": {"latitude": lat, "longitude": lng}}}
    }
    body = {
        "origins": [wp(*origin)],
        "destinations": [wp(s["lat"], s["lng"]) for s in stores],
        "travelMode": {
            "driving": "DRIVE",
            "walking": "WALK",
            "bicycling": "BICYCLE",
            "transit": "TRANSIT",
        }[mode],
    }
    if mode == "driving":
        body["routingPreference"] = "TRAFFIC_AWARE"
    try:
        r = httpx.post(
            "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix",
            json=body,
            timeout=30,
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": KEY,
                "X-Goog-FieldMask": "destinationIndex,duration,distanceMeters,condition",
            },
        )
        r.raise_for_status()
        for el in r.json():
            i = el.get("destinationIndex")
            if i is None or i >= len(stores) or el.get("condition") not in (None, "ROUTE_EXISTS"):
                continue
            if el.get("distanceMeters") is not None:
                stores[i]["route_km"] = el["distanceMeters"] / 1000
            dur = str(el.get("duration", "")).rstrip("s")
            if dur.replace(".", "", 1).isdigit():
                stores[i]["route_min"] = float(dur) / 60
    except httpx.HTTPStatusError as e:
        print(
            f"  Routes API 回應 {e.response.status_code}：{e.response.text[:200]}", file=sys.stderr
        )
        return False
    except (httpx.HTTPError, ValueError) as e:
        print(f"  Routes API 請求失敗：{e}", file=sys.stderr)
        return False
    stores.sort(key=lambda s: (s.get("route_min", 1e9), s.get("straight_km", 1e9)))
    return True


def walk(obj):  # 遞迴走訪 JSON，產出所有 dict
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def pick(obj, keys):
    low = {str(k).lower(): v for k, v in obj.items()}
    return next((low[k] for k in keys if low.get(k) not in (None, "")), None)


def browser_context(pw, headed):
    # Chromium 起不來時（spawn UNKNOWN，防毒攔截或下載不完整），改用已安裝的 Chrome/Edge
    browser, last_error = None, None
    for channel in (None, "chrome", "msedge"):
        try:
            browser = pw.chromium.launch(headless=not headed, channel=channel)
            break
        except Exception as e:
            last_error = e
    if browser is None:
        raise RuntimeError(
            "瀏覽器啟動失敗，請執行 python -m playwright install --force chromium"
        ) from last_error
    kw = {
        "user_agent": BROWSER_UA,
        "viewport": {"width": 430, "height": 932},
        "locale": "zh-TW",
        "timezone_id": "Asia/Taipei",
    }
    if AUTH.exists():
        kw["storage_state"] = str(AUTH)
    return browser, browser.new_context(**kw)


def capture_json(page, box):  # 攔截 XHR/Fetch JSON 回應
    def on_response(resp):
        try:
            if "json" in resp.headers.get("content-type", "") and "googleapis" not in resp.url:
                box.append(resp.json())
        except Exception:
            pass

    page.on("response", on_response)


def scroll_all(page, rounds=30):  # 捲到底觸發無限捲動載入
    last, stable = 0, 0
    for _ in range(rounds):
        h = page.evaluate(
            "() => {scrollTo(0, document.body.scrollHeight); return document.body.scrollHeight}"
        )
        page.wait_for_timeout(700)
        if h == last:
            stable = stable + 1
        else:
            stable = 0
        last = h
        if stable >= 2:
            break


def load_stores():
    if not CACHE.exists():
        return []
    return json.loads(CACHE.read_text(encoding="utf-8"))


def to_float(v):  # API 座標可能是 "null " 字串，轉不了就當沒有
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def api_get(path, params):  # 打 ONE桌遊公開 API（storesList/getRoom，免登入、免瀏覽器）
    r = httpx.get(
        API + path, params=params, timeout=20, headers={"User-Agent": BROWSER_UA, "Referer": BASE}
    )
    r.raise_for_status()
    d = r.json()
    if d.get("code") == 0 and not d.get("data"):
        return d  # storesList 分頁到底時 code=0、data 為空，視為結束不是錯誤
    if d.get("code") not in (1, 200):
        raise RuntimeError(f"{path} API 回應 code={d.get('code')} msg={d.get('msg')}")
    return d


def update_stores(headed=False, only=""):  # API 抓全台分店（含官方座標）-> stores.json，幾秒完成
    stores, page = [], 1
    while page <= 30:
        batch = (
            api_get(
                "storesList", {"page": page, "store_type": "", "lat": "", "lon": "", "city_id": ""}
            ).get("data")
            or []
        )
        if not batch:
            break
        for s in batch:
            stores.append(
                {
                    "id": str(s["id"]),
                    "name": re.sub(r"\s+", " ", s["name"]).strip(),
                    "address": (s.get("address") or "").strip(),
                    "lat": to_float(s.get("lat")),
                    "lng": to_float(s.get("lon")),
                    "preparing": "籌備中" in s["name"],
                    "category": s.get("store_type"),
                }
            )
        page += 1
    stores = list({s["id"]: s for s in stores}.values())
    CACHE.write_text(json.dumps(stores, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"擷取到 {len(stores)} 家分店（籌備中 {sum(s['preparing'] for s in stores)} 家，查詢時排除）"
    )
    print(f"官方座標 {sum(s['lat'] is not None for s in stores)}/{len(stores)} 家，不需逐店定位")
    return stores


def check_store_api(store, day, want):  # 直接打 getRoom API 查指定日期包廂空位（免登入、免點日期）
    if not store.get("id"):
        return {}, "無分店 ID，請先 update-stores"
    rooms, page = {}, 1
    while page <= 10:
        data = (
            api_get(
                "getRoom",
                {"store_id": store["id"], "page": page, "pro_id": "", "date": day.isoformat()},
            ).get("data")
            or {}
        )
        batch = data.get("room") or []
        for room in batch:  # 只取名稱/價格/已預約時段，不碰其他欄位
            booked, conflict = [], False
            for t in room.get("times") or []:
                bs = datetime.fromtimestamp(t["start"], TW).replace(tzinfo=None)
                be = datetime.fromtimestamp(t["end"], TW).replace(tzinfo=None)
                booked.append(f"{bs:%m-%d %H:%M}-{be:%H:%M}")
                conflict = conflict or (want[0] < be and bs < want[1])
            price = (
                f"（${to_float(room.get('price')):.0f}/小時）"
                if to_float(room.get("price"))
                else ""
            )
            rooms[room["name"] + price] = (not conflict, booked, room.get("id"))  # id 供訂購頁直連
        if not batch or len(rooms) >= (data.get("room_total") or 0):
            break
        page += 1
    if not rooms:
        return {}, "API 無包廂資料（該店可能未開放線上預約）"
    return rooms, ""


ROOM_RE = re.compile(r"包廂|房間|桌位|VIP|小包|中包|大包|豪華|主題房", re.I)
NOISE_RE = re.compile(
    r"只看空閒|全部|規範|異常|續單|遙控器|借用|換位|提前|⚠|📍"
)  # 公告/篩選 UI，不是包廂


def rooms_from_html(page_html, want):  # BeautifulSoup 解析詳情頁 HTML，找包廂區塊判讀空位
    soup = BeautifulSoup(page_html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()  # 去掉程式碼/樣式，只留看得見的文字
    rooms = {}
    for el in soup.find_all(string=ROOM_RE):  # 找含「包廂/VIP/小包」等關鍵字的文字節點
        name = el.strip()
        if not name or len(name) > 25 or NOISE_RE.search(name) or name in rooms:
            continue
        block = el.parent  # 往上找包住時段資訊的卡片區塊（最多爬 4 層）
        for _ in range(4):
            if block.parent is None or TIME_RE.search(block.get_text(" ", strip=True)):
                break
            up = block.parent.get_text(" ", strip=True)
            if len(up) > 200 or len(ROOM_RE.findall(up)) > 1:  # 再往上會包到別間包廂
                break
            block = block.parent
        rooms[name] = judge(block.get_text("\n", strip=True), want)
    if rooms:
        return rooms
    text = soup.get_text("\n")  # 找不到區塊就退回純文字切行
    return rooms_from([], text, want)


def site_snapshot():  # BeautifulSoup 解析官網首頁 HTML（標題/JS 模組），證明爬蟲有在跑
    try:
        r = httpx.get(
            "https://one.onegame.tw/",
            timeout=10,
            follow_redirects=True,
            headers={"User-Agent": BROWSER_UA},
        )
        soup = BeautifulSoup(r.text, "html.parser")
        return {
            "title": soup.title.get_text(strip=True) if soup.title else "",
            "scripts": len(soup.find_all("script", src=True)),
            "links": len(soup.find_all("link", href=True)),
        }
    except Exception:
        return None


def rooms_from(payloads, text, want):  # 先辨識 API JSON 包廂，不行再切頁面文字
    rooms = {}
    for p in payloads:
        for o in walk(p):
            name, blob = (
                pick(o, ("roomname", "spacename", "seatname", "name", "title")),
                json.dumps(o, ensure_ascii=False),
            )
            if (
                isinstance(name, str)
                and len(name) <= 60
                and not NOISE_RE.search(name)
                and not pick(o, ("address", "addr"))
                and (
                    TIME_RE.search(blob)
                    or re.search(r"book|reserv|status|預約|空位|額滿", blob, re.I)
                )
            ):
                rooms[name.strip()] = judge(blob, want)
    if any(v[0] is not None for v in rooms.values()):
        return rooms
    lines, i = [x.strip() for x in text.splitlines() if x.strip()], 0
    while i < len(lines):
        if ROOM_RE.search(lines[i]) and len(lines[i]) <= 25 and not NOISE_RE.search(lines[i]):
            block, j = [lines[i]], i + 1
            while (
                j < len(lines)
                and j < i + 9
                and not (
                    ROOM_RE.search(lines[j])
                    and len(lines[j]) <= 25
                    and not NOISE_RE.search(lines[j])
                )
            ):
                block.append(lines[j])
                j += 1
            rooms[lines[i]], i = judge("\n".join(block), want), j
        else:
            i += 1
    return rooms


def check_store(ctx, store, day, want):  # 查一家店包廂狀態 -> (rooms, error)
    page, payloads = ctx.new_page(), []
    capture_json(page, payloads)
    try:
        if store.get("id"):
            page.goto(DETAIL.format(id=store["id"]), wait_until="domcontentloaded", timeout=60000)
        else:  # 沒 ID 就回首頁：先捲到底載入全部卡片，再點店名（忽略 emoji/空格比對）
            page.goto(BASE, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            core = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", store["name"])
            for _ in range(30):  # 捲到這家店卡片出現就停，不必捲完整頁
                found = page.evaluate(
                    "(core) => document.body.innerText.replace(/[^0-9A-Za-z\u4e00-\u9fff]/g, '').includes(core)",
                    core,
                )
                if found:
                    break
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(700)
            clicked = page.evaluate(
                """(core) => {
                const norm = t => (t || '').replace(/[^0-9A-Za-z\u4e00-\u9fff]/g, '');
                const els = [...document.querySelectorAll('*')]
                    .filter(e => e.children.length === 0 && norm(e.textContent).includes(core));
                if (!els.length) return false;
                let el = els[0];
                for (let i = 0; i < 6 && el.parentElement; i++) {
                    if ((el.parentElement.textContent || '').includes('立即預定')) { el = el.parentElement; break; }
                    el = el.parentElement;
                }
                el.scrollIntoView(); el.click(); return true;
            }""",
                core,
            )
            if not clicked:
                return {}, "首頁找不到這家店，請先 update-stores"
        for _ in range(8):  # 登入提示可能是短暫 toast，輪詢檢查
            page.wait_for_timeout(500)
            if "請登入會員" in page.inner_text("body") or "/pages/login" in page.url:
                return {}, "需要登入：先執行 python main.py login"
        m = re.search(r"shopDetails/index\?id=(\d+)", page.url)
        if m:
            store["id"] = m.group(1)  # 記住分店 ID，下次直接開詳情頁

        def date_shown():
            body = page.inner_text("body")
            return day.isoformat() in body or f"{day.month}月{day.day}日" in body

        if not date_shown():  # 頁面預設顯示今天，要點「選擇日期」再選目標日
            page.evaluate("""() => {  // 點含「選擇日期」的最內層元素及其父層
                const els = [...document.querySelectorAll('*')]
                    .filter(e => e.children.length === 0 && (e.textContent || '').includes('選擇日期'));
                if (els.length) { els[0].scrollIntoView(); els[0].click();
                    if (els[0].parentElement) els[0].parentElement.click(); }
            }""")
            page.wait_for_timeout(1500)
            lines = [ln.strip() for ln in page.inner_text("body").splitlines() if ln.strip()][:80]
            print(
                f"  [除錯] {store['name']} 點選擇日期後：\n  [除錯] " + " | ".join(lines)[:2000],
                file=sys.stderr,
            )
            for t, exact in (
                (day.isoformat(), False),
                (f"{day.month}月{day.day}日", False),
                (f"{day.month}/{day.day}", False),
                (f"{day.day}日", False),
            ):
                try:
                    el = page.get_by_text(t, exact=exact).first
                    if el.count():
                        el.click(timeout=2000)
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue
            for t in ("確定", "確認", "完成"):  # 日期選擇器可能要按確定才生效
                try:
                    el = page.get_by_text(t, exact=True).first
                    if el.count() and el.is_visible():
                        el.click(timeout=2000)
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue
        if not date_shown():  # 日期沒選到就不報空位，避免拿今天的空位冒充目標日
            lines = [ln.strip() for ln in page.inner_text("body").splitlines() if ln.strip()][:60]
            print(
                f"  [除錯] {store['name']} 日期未選到 {day}，停在 {page.url}\n  [除錯] "
                + " | ".join(lines)[:1500],
                file=sys.stderr,
            )
            return {}, f"未能選到 {day} 日期，空位未確認（請用 inspect --headed 看日期選擇器）"
        scroll_all(page, rounds=12)
        page.wait_for_timeout(1500)
        body = page.inner_text("body")
        rooms = rooms_from(payloads, body, want)
        if not any(v[0] is not None for v in rooms.values()):
            rooms = (
                rooms_from_html(page.content(), want) or rooms
            )  # API/文字判讀不到時用 BeautifulSoup 解析 HTML
        if not rooms:  # 印出實際停留頁面，判斷是沒點進去、登入牆還是解析問題
            lines = [ln.strip() for ln in body.splitlines() if ln.strip()][:80]
            print(
                f"  [除錯] {store['name']} 停在 {page.url}\n  [除錯] " + " | ".join(lines)[:2000],
                file=sys.stderr,
            )
        if rooms:
            return rooms, ""
        return {}, "沒辨識到包廂資訊，請人工確認"
    except Exception as e:
        return {}, f"查詢失敗：{e}"
    finally:
        page.close()
        time.sleep(0.8)  # 禮貌間隔，避免觸發流量限制


def login():  # 開瀏覽器手動登入官方頁面，保存 session（不接觸密碼）
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser, ctx = browser_context(pw, headed=True)
        ctx.new_page().goto(LOGIN, wait_until="domcontentloaded", timeout=60000)
        print("請在瀏覽器視窗登入會員，完成後回終端機按 Enter。")
        input()
        ctx.storage_state(path=str(AUTH))
        browser.close()
    print(f"登入狀態已保存到 {AUTH.name}（含 session，請勿分享）")


def inspect_site(headed=False):
    """調研模式：記錄網站實際呼叫的 JSON API 到 api_dump.jsonl（可能含帳號回應，分享前先檢查）。"""
    from playwright.sync_api import sync_playwright

    records = []

    def on_response(resp):  # 記錄所有 XHR/fetch，不限 content-type（API 可能回 text/plain）
        try:
            if resp.request.resource_type not in ("xhr", "fetch"):
                return
            if "googleapis" in resp.url:
                return
            records.append(
                {
                    "url": resp.url,
                    "method": resp.request.method,
                    "status": resp.status,
                    "content_type": resp.headers.get("content-type", ""),
                    "post_data": resp.request.post_data,
                    "body_preview": resp.text()[:20000],
                }
            )
            print(f"  [攔截] {resp.request.method} {resp.url.split('?')[0]}")
        except Exception:
            pass

    with sync_playwright() as pw:
        browser, ctx = browser_context(pw, headed)
        page = ctx.new_page()
        page.on("response", on_response)
        page.goto(BASE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        scroll_all(page, rounds=10)
        if headed:
            print("請手動操作：登入 -> 點一間分店 -> 選日期看包廂，完成後回終端機按 Enter。")
            input()
            ctx.storage_state(path=str(AUTH))
        browser.close()
    with API_DUMP.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    urls = sorted({r["url"].split("?")[0] for r in records})
    print(f"共攔截 {len(records)} 筆 API 回應，寫入 {API_DUMP.name}")
    for url in urls:
        print(f"  {url}")
    if not urls:
        print("  （沒有攔截到 API，確認有在瀏覽器裡點分店和選日期再按 Enter）")


def report(results, day, start, end, used_routes):
    print(f"\n查詢日期：{day}　期望時段：{start} - {end}")
    if not used_routes:
        print("（未用 Google Routes API，距離為直線距離；設定 Key 後顯示路程時間）")
    print("=" * 60)
    for rank, (s, rooms, err) in enumerate(results, 1):
        bits = []
        if s.get("route_km") is not None:
            bits.append(f"路程約 {s['route_km']:.1f} km")
        if s.get("route_min") is not None:
            bits.append(f"預估 {s['route_min']:.0f} 分鐘")
        if s.get("straight_km") is not None and s.get("route_km") is None:
            bits.append(f"直線距離約 {s['straight_km']:.1f} km")
        states = [v[0] for v in rooms.values() if v[0] is not None]
        print(f"{rank}. {s['name']}\n   {'、'.join(bits)}\n   地址：{s['address']}")
        if err:
            status = f"無法查詢 — {err}"
        elif any(states):
            status = "✓ 有可預約包廂"
        elif states:
            status = "✗ 該時段皆已被預約"
        else:
            status = "？ 無法判讀，請人工確認"
        print(f"   狀態：{status}")
        for name, (ok, booked, *_) in rooms.items():
            if ok:
                mark = "✓ 可預約"
            elif ok is False:
                mark = "✗ 已被預約"
            else:
                mark = "？ 待確認"
            line = f"     - {name}：{mark}"
            if booked:
                line = line + f"（已預約：{', '.join(booked)}）"
            print(line)
        if s.get("lat"):
            nav = f"https://maps.google.com/?q={s['lat']:.6f},{s['lng']:.6f}"
        else:
            nav = f"https://maps.google.com/?q={quote_plus(s['name'] + ' ' + s['address'])}"
        print(f"   導航：{nav}")
        if s.get("id"):
            detail_url = DETAIL.format(id=s["id"])
        else:
            detail_url = BASE
        print(f"   預約頁：{detail_url}")
        print("-" * 60)


def search(a):
    day, stores = date.fromisoformat(a.date), load_stores()
    want = interval(day, a.start, a.end)
    if not stores or a.update:
        stores = update_stores(a.headed)
    used_routes = False
    if a.store:  # 模式二：店名關鍵字指定分店
        targets = [s for s in stores if not s["preparing"] and a.store in s["name"]][: a.top]
        if not targets:
            return print(f"找不到名稱含「{a.store}」的已營業分店")
    else:  # 模式一：依距離推薦（Haversine 初篩 -> Routes API 排序）
        if a.lat is not None:
            origin = (a.lat, a.lng)
        elif a.location:
            origin = geocode(f"台灣 {a.location}", precise=True)
        else:
            origin = None
        if not origin:
            return print("請提供 --location、--lat/--lng 或 --store；定位失敗請給完整地址")
        print(f"你的位置：{origin[0]:.5f}, {origin[1]:.5f}")
        cand = [s for s in stores if not s["preparing"] and s["lat"] is not None]
        for s in cand:
            s["straight_km"] = haversine(origin[0], origin[1], s["lat"], s["lng"])
        cand = sorted(cand, key=lambda s: s["straight_km"])[: max(a.top, 8)]
        used_routes, targets = fill_routes(origin, cand, a.mode), cand[: a.top]
        print("最近分店：" + "、".join(s["name"] for s in targets))
    if a.no_check:
        results = [(s, {}, "--no-check：只列分店，未查空位") for s in targets]
    else:  # 先打 API 查空位（快、日期準），失敗才開瀏覽器後備
        results, fallback = [], []
        for s in targets:
            try:
                rooms, err = check_store_api(s, day, want)
            except Exception as e:
                rooms, err = {}, f"API 查詢失敗：{e}"
            results.append([s, rooms, err])
            if err and "無包廂資料" not in err:
                fallback.append(len(results) - 1)
            time.sleep(0.3)  # 禮貌間隔
        if fallback:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                browser, ctx = browser_context(pw, a.headed)
                for i in fallback:
                    results[i][1], results[i][2] = check_store(ctx, results[i][0], day, want)
                browser.close()
        results = [tuple(r) for r in results]
    report(results, day, a.start, a.end, used_routes)
    if not a.no_check:  # 把學到的分店 ID 存回快取（report 印完才移除距離欄位）
        for s in stores:
            s.pop("straight_km", None)
        CACHE.write_text(json.dumps(stores, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.output:
        payload = [
            {"store": s, "error": err, "rooms": {name: ok for name, (ok, *_) in rooms.items()}}
            for s, rooms, err in results
        ]
        Path(a.output).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"結果已另存到 {a.output}")


def demo(a):  # 離線示範（示範資料，非即時空位）
    day = date.fromisoformat(a.date)
    want = interval(day, a.start, a.end)
    origin = (24.8016, 120.9715)
    print("== 離線示範模式 == 以下為示範資料，非即時空位。")  # 新竹火車站
    raw = [
        (
            "d1",
            "新竹站前店",
            "新竹市東區中華路二段1號",
            24.8039,
            120.9719,
            False,
            {"小包廂 A": "已預約 18:00-20:00", "中包廂 B": "已預約 13:00-17:00"},
        ),
        (
            "d2",
            "新竹巨城店",
            "新竹市東區中央路229號",
            24.8096,
            120.9755,
            False,
            {"小包廂 A": "已預約 19:00-23:00", "VIP 包廂": "已預約 20:00-22:00"},
        ),
        ("d3", "竹北店", "新竹縣竹北市縣政二路1號", 24.8387, 121.0119, False, {"大包廂": "可預約"}),
        (
            "d4",
            "台中逢甲店",
            "台中市西屯區逢甲路153號",
            24.1788,
            120.6469,
            False,
            {"小包廂": "已預約 10:00-12:00"},
        ),
        ("d5", "新竹籌備店（籌備中）", "新竹市東區光復路二段1號", 24.8000, 120.9700, True, {}),
    ]
    stores = [
        {
            "id": i,
            "name": f"ONE桌遊 {n}（示範）",
            "address": ad,
            "lat": la,
            "lng": ln,
            "preparing": p,
            "rooms": r,
        }
        for i, n, ad, la, ln, p, r in raw
    ]
    cand = [s for s in stores if not s["preparing"]]
    for s in cand:
        s["straight_km"] = haversine(*origin, s["lat"], s["lng"])
    cand.sort(key=lambda s: s["straight_km"])
    report(
        [(s, {n: judge(t, want) for n, t in s["rooms"].items()}, "") for s in cand[: a.top]],
        day,
        a.start,
        a.end,
        used_routes=False,
    )
    print(f"（籌備中已排除；台中店距離較遠未進前 {a.top} 名）")


def main():
    if sys.platform.startswith("win"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser(description="ONE桌遊智慧定位與預約查詢")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="手動登入一次並保存狀態")
    ins = sub.add_parser("inspect", help="記錄網站實際呼叫的 JSON API")
    ins.add_argument("--headed", action="store_true", help="顯示瀏覽器手動操作")
    u = sub.add_parser("update-stores", help="擷取分店清單並快取座標")
    u.add_argument("--headed", action="store_true")
    u.add_argument("--only", default="", help="只定位含關鍵字的分店，如「新竹,桃園」")
    s = sub.add_parser("search", help="找最近分店並查包廂空位")
    s.add_argument("--location", help="地址或地標，如「新竹火車站」")
    s.add_argument("--lat", type=float)
    s.add_argument("--lng", type=float)
    s.add_argument("--store", help="店名關鍵字，如「逢甲」")
    s.add_argument("--date", required=True)
    s.add_argument("--start", required=True)
    s.add_argument("--end", required=True, help="可跨日，如 02:00")
    s.add_argument("--top", type=int, default=5)
    s.add_argument(
        "--mode", default="driving", choices=["driving", "walking", "bicycling", "transit"]
    )
    s.add_argument("--no-check", action="store_true", help="只列分店不查空位")
    s.add_argument("--update", action="store_true")
    s.add_argument("--headed", action="store_true")
    s.add_argument("--output", help="結果另存 JSON 檔")
    d = sub.add_parser("demo", help="離線示範")
    d.add_argument("--date", default=date.today().isoformat())
    d.add_argument("--top", type=int, default=3)
    d.add_argument("--start", default="19:00")
    d.add_argument("--end", default="23:00")
    a = p.parse_args()
    {
        "login": login,
        "inspect": lambda: inspect_site(a.headed),
        "update-stores": lambda: update_stores(a.headed, a.only),
        "search": lambda: search(a),
        "demo": lambda: demo(a),
    }[a.cmd]()


if __name__ == "__main__":
    main()
