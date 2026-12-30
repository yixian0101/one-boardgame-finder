import json, math, os, re, sys, time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus
import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
BASE = "https://one.onegame.tw/#/"
DETAIL = "https://one.onegame.tw/#/pages/shopDetails/index?id={id}"
BOOK = "https://one.onegame.tw/#/pages/shopDetails/bookNow?id={room}&store_id={store}&date={date}"
LOGIN = "https://one.onegame.tw/#/pages/login/index"
API = "https://www.onegame.tw/api/index/"
TW = timezone(timedelta(hours=8))
CACHE, AUTH = ROOT / "stores.json", ROOT / "auth_state.json"
UA = {"User-Agent": "one-boardgame-finder/0.3 (personal project)"}
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            if k.strip() == "GOOGLE_MAPS_API_KEY":
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
if KEY == "YOUR_API_KEY_HERE":
    KEY = ""
TIME_RE = re.compile(r"(\d{1,2}:\d{2})\s*[-~～—–至]\s*(\d{1,2}:\d{2})")


def haversine(a, b, c, d):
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


def interval(day, start, end):
    start_dt = datetime.combine(day, parse_time(start))
    end_dt = datetime.combine(day, parse_time(end))
    if end_dt <= start_dt:
        end_dt = end_dt + timedelta(days=1)
    return start_dt, end_dt


def judge(text, want):
    booked = []
    for m in TIME_RE.finditer(text or ""):
        if m.group(1) in ("00:00", "0:00") and m.group(2) in ("00:00", "24:00"):
            continue
        period = interval(want[0].date(), m.group(1), m.group(2))
        booked.append((period, m.group(0)))
    labels = []
    for _, r in booked:
        labels.append(r)
    for (bs, be), _ in booked:
        for shift in (timedelta(0), timedelta(days=-1)):
            if want[0] < be + shift and bs + shift < want[1]:
                return False, labels
    if booked:
        return True, labels
    if re.search(r"額滿|客滿|已預約|不可預約|售完", text or ""):
        return False, []
    if re.search(r"可預約|立即預定|空位|可訂", text or ""):
        return True, []
    return None, []


def geocode(
    address, precise=False
):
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
        r = httpx.get("https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates",
            headers=UA,timeout=15,params={"f": "json", "SingleLine": q, "maxLocations": 1, "sourceCountry": "TWN"},).json()
        c = (r.get("candidates") or [None])[0]
        if not c:
            return None
        return c["location"]["y"], c["location"]["x"]

    def nominatim(q):
        resp = httpx.get("https://nominatim.openstreetmap.org/search",headers=UA,timeout=15,
            params={"q": q, "format": "json", "limit": 1, "countrycodes": "tw"},)
        time.sleep(1.2)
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
    for provider in (photon, arcgis, nominatim):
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


def fill_routes(origin, stores, mode="driving"):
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
        print(f"  Routes API 回應 {e.response.status_code}：{e.response.text[:200]}", file=sys.stderr)
        return False
    except (httpx.HTTPError, ValueError) as e:
        print(f"  Routes API 請求失敗：{e}", file=sys.stderr)
        return False
    stores.sort(key=lambda s: (s.get("route_min", 1e9), s.get("straight_km", 1e9)))
    return True


def walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


def pick(obj, keys):
    low = {}
    for k, v in obj.items():
        low[str(k).lower()] = v
    for k in keys:
        value = low.get(k)
        if value is not None and value != "":
            return value
    return None


def browser_context(pw, headed):
    browser, last_error = None, None
    for channel in ("chrome", "msedge", None):
        try:
            browser = pw.chromium.launch(headless=not headed, channel=channel)
            break
        except Exception as e:
            last_error = e
    if browser is None:
        raise RuntimeError("瀏覽器啟動失敗，請先安裝 Chrome 或 Edge") from last_error
    kw = {
        "user_agent": BROWSER_UA,
        "viewport": {"width": 430, "height": 932},
        "locale": "zh-TW",
        "timezone_id": "Asia/Taipei",
    }
    if AUTH.exists():
        kw["storage_state"] = str(AUTH)
    return browser, browser.new_context(**kw)


def capture_json(page, box):
    def on_response(resp):
        try:
            if "json" in resp.headers.get("content-type", "") and "googleapis" not in resp.url:
                box.append(resp.json())
        except Exception:
            pass

    page.on("response", on_response)


def scroll_all(page, rounds=30):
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


def to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def api_get(path, params):
    r = httpx.get(API + path, params=params, timeout=20, headers={"User-Agent": BROWSER_UA, "Referer": BASE})
    r.raise_for_status()
    d = r.json()
    if d.get("code") == 0 and not d.get("data"):
        return d
    if d.get("code") not in (1, 200):
        raise RuntimeError(f"{path} API 回應 code={d.get('code')} msg={d.get('msg')}")
    return d


def update_stores(headed=False, only=""):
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
    print(f"擷取到 {len(stores)} 家分店（籌備中 {sum(s['preparing'] for s in stores)} 家，查詢時排除）")
    print(f"官方座標 {sum(s['lat'] is not None for s in stores)}/{len(stores)} 家，不需逐店定位")
    return stores


def check_store_api(store, day, want):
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
        for room in batch:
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
            rooms[room["name"] + price] = (not conflict, booked, room.get("id"))
        if not batch or len(rooms) >= (data.get("room_total") or 0):
            break
        page += 1
    if not rooms:
        return {}, "API 無包廂資料（該店可能未開放線上預約）"
    return rooms, ""


ROOM_RE = re.compile(r"包廂|房間|桌位|VIP|小包|中包|大包|豪華|主題房", re.I)
NOISE_RE = re.compile(r"只看空閒|全部|規範|異常|續單|遙控器|借用|換位|提前|⚠|📍")


def rooms_from_html(page_html, want):
    soup = BeautifulSoup(page_html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    rooms = {}
    for el in soup.find_all(string=ROOM_RE):
        name = el.strip()
        if not name or len(name) > 25 or NOISE_RE.search(name) or name in rooms:
            continue
        block = el.parent
        for _ in range(4):
            if block.parent is None or TIME_RE.search(block.get_text(" ", strip=True)):
                break
            up = block.parent.get_text(" ", strip=True)
            if len(up) > 200 or len(ROOM_RE.findall(up)) > 1:
                break
            block = block.parent
        rooms[name] = judge(block.get_text("\n", strip=True), want)
    if rooms:
        return rooms
    text = soup.get_text("\n")
    return rooms_from([], text, want)


def rooms_from(payloads, text, want):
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


def check_store(ctx, store, day, want):
    page, payloads = ctx.new_page(), []
    capture_json(page, payloads)
    try:
        if store.get("id"):
            page.goto(DETAIL.format(id=store["id"]), wait_until="domcontentloaded", timeout=60000)
        else:
            page.goto(BASE, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            core = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", store["name"])
            for _ in range(30):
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
        for _ in range(8):
            page.wait_for_timeout(500)
            if "請登入會員" in page.inner_text("body") or "/pages/login" in page.url:
                return {}, "需要登入：先執行 python main.py login"
        m = re.search(r"shopDetails/index\?id=(\d+)", page.url)
        if m:
            store["id"] = m.group(1)

        def date_shown():
            body = page.inner_text("body")
            return day.isoformat() in body or f"{day.month}月{day.day}日" in body

        if not date_shown():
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
            for t in ("確定", "確認", "完成"):
                try:
                    el = page.get_by_text(t, exact=True).first
                    if el.count() and el.is_visible():
                        el.click(timeout=2000)
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue
        if not date_shown():
            lines = [ln.strip() for ln in page.inner_text("body").splitlines() if ln.strip()][:60]
            print(
                f"  [除錯] {store['name']} 日期未選到 {day}，停在 {page.url}\n  [除錯] "
                + " | ".join(lines)[:1500],
                file=sys.stderr,
            )
            return {}, f"未能選到 {day} 日期，空位未確認"
        scroll_all(page, rounds=12)
        page.wait_for_timeout(1500)
        body = page.inner_text("body")
        rooms = rooms_from(payloads, body, want)
        if not any(v[0] is not None for v in rooms.values()):
            rooms = (
                rooms_from_html(page.content(), want) or rooms
            )
        if not rooms:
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
        time.sleep(0.8)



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



def search(location, day_text, start, end, mode="driving"):
    day, stores = date.fromisoformat(day_text), load_stores()
    want = interval(day, start, end)
    if not stores:
        stores = update_stores()
    origin = geocode(f"台灣 {location}", precise=True)
    if not origin:
        return print("定位失敗，請給完整地址")
    print(f"你的位置：{origin[0]:.5f}, {origin[1]:.5f}")
    cand = [s for s in stores if not s["preparing"] and s["lat"] is not None]
    for s in cand:
        s["straight_km"] = haversine(origin[0], origin[1], s["lat"], s["lng"])
    cand = sorted(cand, key=lambda s: s["straight_km"])[:8]
    used_routes, targets = fill_routes(origin, cand, mode), cand[:5]
    print("最近分店：" + "、".join(s["name"] for s in targets))
    results, fallback = [], []
    for s in targets:
        try:
            rooms, err = check_store_api(s, day, want)
        except Exception as e:
            rooms, err = {}, f"API 查詢失敗：{e}"
        results.append([s, rooms, err])
        if err and "無包廂資料" not in err:
            fallback.append(len(results) - 1)
        time.sleep(0.3)
    if fallback:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            sync_playwright = None
        if sync_playwright is not None:
            with sync_playwright() as pw:
                browser, ctx = browser_context(pw, False)
                for i in fallback:
                    results[i][1], results[i][2] = check_store(ctx, results[i][0], day, want)
                browser.close()
    results = [tuple(r) for r in results]
    report(results, day, start, end, used_routes)
    for s in stores:
        s.pop("straight_km", None)
    CACHE.write_text(json.dumps(stores, ensure_ascii=False, indent=2), encoding="utf-8")


def ask_search():
    location = input("location: ").strip()
    if not location:
        print("location 不能空白")
        return
    day = input("date: ").strip()
    if not day:
        day = date.today().isoformat()
    start = input("start: ").strip()
    if not start:
        start = "19:00"
    end = input("end: ").strip()
    if not end:
        end = "23:00"
    try:
        y, m, d = day.replace("/", "-").split("-")
        day = date(int(y), int(m), int(d)).isoformat()
        parse_time(start)
        parse_time(end)
    except ValueError:
        print("格式錯誤：date 要像 2026/1/1，start/end 要像 19:00")
        return
    mode = "driving"
    if KEY:
        print("交通方式：1 開車 2 大眾運輸 3 走路 4 腳踏車")
        choice = input("請輸入數字 (按 Enter ): ").strip()
        modes = {"1": "driving", "2": "transit", "3": "walking", "4": "bicycling"}
        if choice in modes:
            mode = modes[choice]
        elif choice:
            print("看不懂的選擇，用開車計算")
    search(location, day, start, end, mode)


def main():
    if sys.platform.startswith("win"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ask_search()


if __name__ == "__main__":
    main()
