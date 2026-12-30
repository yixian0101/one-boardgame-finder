import hashlib, hmac, html, json, os, secrets, threading, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse
import main as core


def safe_date(value, fallback):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        return fallback

STYLE = """
body { font-family: system-ui, "Microsoft JhengHei", sans-serif; margin: 0; background: #faf6ef; color: #292524; }
main { max-width: 760px; margin: 0 auto; padding: 20px 16px 48px; }
h1 { font-size: 22px; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
header h1 { margin: 0; }
li { margin: 5px 0; }
a { color: #292524; }
.muted { color: #78716c; font-size: 14px; }
form, .card { background: #fff; border: 1px solid #e7ddd0; border-radius: 16px; padding: 16px; margin: 14px 0; box-shadow: 0 2px 8px rgba(120, 72, 20, .08); }
label { display: block; margin: 12px 0 4px; font-weight: 600; }
input, select, textarea { width: 100%; box-sizing: border-box; padding: 10px; border: 1px solid #e7ddd0; background: #fff; color: #292524; border-radius: 8px; font-size: 16px; min-width: 0; max-width: 100%; }
input[type=date] { -webkit-appearance: none; appearance: none; text-align: left; }
.row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.time24 { display: grid; grid-template-columns: 1fr auto 1fr; gap: 6px; align-items: center; }
.time24 span { font-weight: 700; }
button { width: 100%; margin-top: 16px; padding: 12px; border: 0; border-radius: 999px; background: #292524; color: #fff; font-size: 17px; font-weight: 700; cursor: pointer; }
button.ghost { background: #f5ede3; color: #44403c; }
.badge { display: inline-block; background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; border-radius: 999px; padding: 2px 10px; font-weight: 700; font-size: 14px; }
a.btn { display: inline-block; background: #dc2626; color: #fff; border-radius: 999px; padding: 6px 14px; text-decoration: none; font-weight: 700; }
.ok { color: #15803d; font-weight: 700; }
.no { color: #b91c1c; font-weight: 700; }
.unknown { color: #b45309; font-weight: 700; }
.authbar { display: flex; gap: 8px; align-items: center; white-space: nowrap; padding-top: 2px; }
.authbar button { width: auto; margin: 0; padding: 8px 16px; font-size: 15px; }
.authbar .who { font-weight: 700; }
.spinner { display: inline-block; width: 22px; height: 22px; border: 3px solid rgba(255, 255, 255, .35); border-top-color: #fff; border-radius: 50%; animation: spin .7s linear infinite; vertical-align: -5px; }
@keyframes spin { to { transform: rotate(360deg) } }
.modal { display: none; position: fixed; inset: 0; background: rgba(41, 37, 36, .55); z-index: 50; align-items: flex-start; justify-content: center; padding: 48px 16px; box-sizing: border-box; }
.modal.open { display: flex; }
.modal-box { background: #fff; border-radius: 16px; padding: 20px; width: 100%; max-width: 380px; box-shadow: 0 10px 30px rgba(0, 0, 0, .25); max-height: 85vh; overflow: auto; }
.modal-box h2 { margin: 0 0 4px; }
.modal-box form { box-shadow: none; padding: 0; margin: 0; border: 0; background: none; }
.close-x { float: right; background: none; color: #78716c; width: auto; margin: 0; padding: 0 4px; font-size: 22px; }
.toast { display: none; position: fixed; top: 24px; left: 50%; transform: translateX(-50%); z-index: 60; background: #292524; color: #fff8ee; padding: 12px 28px; border-radius: 999px; font-size: 17px; font-weight: 700; box-shadow: 0 8px 24px rgba(0, 0, 0, .3); }
.toast.show { display: block; }
.auth-switch { text-align: center; margin: 14px 0 2px; }
.auth-switch a { color: #dc2626; text-decoration: underline; cursor: pointer; font-weight: 700; }
.book-select { width: 100%; height: 100%; padding: 8px 4px; border: 1px solid #292524; border-radius: 999px; background: #fff; font-size: 15px; font-weight: 600; cursor: pointer; text-align: center; text-align-last: center; -webkit-appearance: none; appearance: none; }
.recruit-toggle { margin: 0; }
.recruit-toggle summary { list-style: none; text-align: center; padding: 14px; border-radius: 999px; background: #292524; color: #fff; font-size: 18px; font-weight: 700; cursor: pointer; }
.recruit-toggle summary::-webkit-details-marker { display: none; }
.recruit-toggle[open] summary { margin-bottom: 4px; padding: 2px; background: transparent; color: #a8a29e; display: flex; align-items: center; justify-content: center; min-height: 28px; margin-top: 10px; }
.recruit-toggle .toggle-icon { display: none; font-size: 26px; line-height: 1; }
.recruit-toggle[open] .toggle-label { display: none; }
.recruit-toggle[open] .toggle-icon { display: inline-block; transform: rotate(180deg); }
.actions { display: flex; flex-wrap: nowrap; gap: 8px; margin: 10px 0 4px; }
.actions>* { flex: 1; text-align: center; white-space: nowrap; }
.actions .btn { padding: 8px 4px; font-size: 15px; }
@media (max-width:700px) {.actions .btn, .actions .book-select { font-size: 14px; } }
"""
PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>三缺一</title><link rel="icon" type="image/png" href="/favicon.png?v=2"><link rel="apple-touch-icon" href="/favicon.png?v=2">
<style>{STYLE}</style></head><body><main>
<div class="toast" id="toast"></div>
<header><h1><a href="/" style="color:inherit;text-decoration:none"><img src="/favicon.png?v=2" alt="" width="40" height="40"
style="border-radius:10px;vertical-align:-9px;margin-right:8px">三缺一</a></h1>{account}</header>
<form method="get" action="/">
<label>你的位置（地址或地標）</label><input name="location" value="{location}" placeholder="例如：新竹火車站">
<button type="button" class="ghost" onclick="locate()">用目前定位</button>
<input type="hidden" name="lat" id="lat" value="{lat}"><input type="hidden" name="lng" id="lng" value="{lng}">
<p class="muted" id="locmsg">{locmsg}</p>
<label>日期</label><input type="date" name="date" value="{day}" required>
<div class="row"><div><label>開始</label>{start_select}</div><div><label>幾小</label>{hours_select}</div>
<div><label>交通</label>{mode_select}</div></div>
<button type="submit" id="search-btn">查詢空位</button></form>
{results}{recruit}
<script>
function locate(){{
  var msg=document.getElementById('locmsg');
  if(!navigator.geolocation){{msg.textContent='此瀏覽器不支援定位，請改輸入地址或地標';return;}}
  msg.textContent='定位中…';
  navigator.geolocation.getCurrentPosition(function(p){{
    document.getElementById('lat').value=p.coords.latitude;
    document.getElementById('lng').value=p.coords.longitude;
    msg.textContent='已取得目前定位，沒輸入地址時會使用';
  }},function(e){{
    if(e.code===1) msg.textContent='';
    else if(e.code===3) msg.textContent='定位逾時，請再按一次「用目前定位」，或改輸入地址或地標';
    else msg.textContent='定位失敗，請改輸入地址或地標';
  }},{{timeout:10000,maximumAge:60000}});
}}
document.querySelector('form[action="/"]').addEventListener('submit',function(){{
  var b=document.getElementById('search-btn'); b.disabled=true; b.innerHTML='<span class="spinner"></span>';
}});
// 進入網站自動定位（已查詢或已帶座標時不重複定位）
if(!document.getElementById('lat').value && !new URLSearchParams(location.search).get('location')) locate();
function openAuth(tab){{
  var m=document.getElementById('auth-modal'); if(m){{m.classList.add('open'); switchAuth(tab||'login');}}
}}
function closeAuth(){{var m=document.getElementById('auth-modal'); if(m) m.classList.remove('open');}}
function switchAuth(tab){{
  document.getElementById('auth-login').style.display = tab==='login' ? '' : 'none';
  document.getElementById('auth-register').style.display = tab==='register' ? '' : 'none';
}}
if(location.hash==='#account') openAuth('login');
function showToast(text){{
  var t=document.getElementById('toast'); t.textContent=text; t.classList.add('show');
  setTimeout(function(){{t.classList.remove('show');}},1500);
}}
if(new URLSearchParams(location.search).get('login')==='1'){{openAuth('login'); showToast('請先登錄');}}
</script></main></body></html>"""


def make_options(pairs, current):
    return "".join(
        f'<option value="{v}"{" selected" if str(v) == str(current) else ""}>{label}</option>'
        for v, label in pairs
    )


def time_select(value="19:00"):
    try:
        hour, minute = (int(x) for x in str(value).split(":")[:2])
    except ValueError:
        hour, minute = 19, 0
    hours = make_options([(f"{h:02d}", f"{h:02d}") for h in range(24)], f"{hour:02d}")
    minute_list = sorted({0, 10, 20, 30, 40, 50, minute})
    minutes = make_options([(f"{m:02d}", f"{m:02d}") for m in minute_list], f"{minute:02d}")
    return (
        f'<div class="time24"><select name="start_hour" aria-label="開始時">{hours}</select>'
        f'<span>:</span><select name="start_minute" aria-label="開始分">{minutes}</select></div>'
    )


def hours_select(value="4"):
    try:
        current = max(1, min(12, round(float(value))))
    except (TypeError, ValueError):
        current = 4
    options = make_options([(h, f"{h} 小時") for h in range(1, 13)], current)
    return f'<select name="hours" aria-label="打幾小時">{options}</select>'


MODES = [("driving", "開車"), ("transit", "大眾運輸"), ("walking", "走路"), ("bicycling", "腳踏車")]


def mode_select(value="driving"):
    return f'<select name="mode" aria-label="交通方式">{make_options(MODES, value)}</select>'


def render(results="", form=None, message="", prefill=None, user=None):
    form = form or {}
    now_tw = datetime.now(timezone(timedelta(hours=8)))
    def esc(key):
        return html.escape(form.get(key, ""), quote=True)
    return PAGE.format(
        location=esc("location"),
        lat=esc("lat"),
        lng=esc("lng"),
        locmsg="已取得目前定位，沒輸入地址時會使用" if form.get("lat") and not form.get("location") else "",
        day=safe_date(form.get("date"), now_tw.date().isoformat()),
        start_select=time_select(form.get("start") or now_tw.strftime("%H:%M")),
        hours_select=hours_select(form.get("hours", "4")),
        mode_select=mode_select(form.get("mode", "driving")),
        results=results,
        STYLE=STYLE,
        account=account_section(user, prefill),
        recruit=recruit_section(message, prefill, user),
    )


def store_card(store, form, user, day, want, mode):
    name = html.escape(store["name"])
    closed_words = ("暫停營業", "內部整修", "整修", "裝修", "停業", "休業", "籌備中")
    if any(word in store["name"] for word in closed_words):
        return (
            f'<div class="card"><h2>{name}</h2><p>直線距離約 {store["straight_km"]:.1f} km<br>'
            f'{html.escape(store["address"])}</p></div>'
        )
    try:
        rooms, err = core.check_store_api(store, day, want)
    except Exception as e:
        rooms, err = {}, f"API 查詢失敗：{e}"
    time.sleep(0.3)
    if store.get("route_km") is not None and store.get("route_min") is not None:
        dist = f"{dict(MODES)[mode]}路程約 {store['route_km']:.1f} km、預估 {store['route_min']:.0f} 分鐘"
    else:
        dist = f"直線距離約 {store['straight_km']:.1f} km"
    if form.get("location"):
        origin_text = form["location"]
    elif form.get("lat") and form.get("lng"):
        origin_text = f"{float(form['lat']):.6f},{float(form['lng']):.6f}"
    else:
        origin_text = ""
    nav = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={quote(origin_text)}&destination={store['lat']:.6f},{store['lng']:.6f}"
        f"&travelmode={mode}"
    )
    states = [room[0] for room in rooms.values() if room[0] is not None]
    if err:
        status = f'<span class="unknown">無法查詢 — {html.escape(err)}</span>'
    elif any(states):
        status = '<span class="ok">✓ 有可預約包廂</span>'
    elif states:
        status = '<span class="no">✗ 該時段皆已被預約</span>'
    else:
        status = '<span class="unknown">？ 無法判讀，請人工確認</span>'
    badge, here = "", recruits_for_store(store["name"])
    if here:
        titles = "、".join(html.escape(r["title"]) for r in here[:3])
        badge = (
            f'<p><span class="badge">🔥 本店有人招募中（{len(here)} 團）</span> '
            f'<a href="#recruit">{titles}</a></p>'
        )
    hours = (want[1] - want[0]).total_seconds() / 3600
    start = form.get("start", "19:00")
    room_items = book_options = ""
    for room_name, room in rooms.items():
        ok, booked = room[0], room[1]
        if ok:
            mark = '<span class="ok">✓</span>'
        elif ok is False:
            mark = '<span class="no">✗</span>'
        else:
            mark = '<span class="unknown">？</span>'
        room_items += f"<li>{html.escape(room_name)}：{mark}"
        if booked:
            room_items += (
                f'<br><span class="muted">已被預約（{html.escape(", ".join(booked))}）</span>'
            )
        room_items += "</li>"
        if ok and len(room) > 2 and room[2]:
            url = (
                core.BOOK.format(room=room[2], store=store["id"], date=day.isoformat())
                + f"&start={quote(start)}&hours={hours:g}"
            )
            book_options += f'<option value="{html.escape(url)}">{html.escape(room_name)}</option>'
    book_select = ""
    if book_options:
        book_select = (
            '<select class="book-select" aria-label="直接訂購" '
            'onchange="if(this.value){location.href=this.value;}">'
            '<option value="">🛒 直接訂購</option>' + book_options + "</select>"
        )
    recruit_link = (
        f"/?store={quote(store['name'])}&date={day.isoformat()}&start={start}"
        f"&hours={hours:g}" + ("" if user else "&login=1") + "#recruit"
    )
    card = (
        f'<div class="card"><h2>{name}</h2>{badge}'
        f'<p>{dist}　<a href="{nav}" target="_blank" rel="noopener">導航</a><br>'
        f'{html.escape(store["address"])}<br>{status}</p><ul>{room_items}</ul>'
    )
    if any(states):
        card += (
            f'<p style="color:#dc2626;font-weight:800;font-size:17px;margin:8px 0 2px">'
            f'<a href="{core.LOGIN}" target="_blank" rel="noopener" '
            f'style="color:#dc2626">未登入官網請先登入（登入完切回本頁）</a></p>'
            f'<p class="muted">訂購時開始時間選 {start}、時長選 {hours:g} 小時即可結帳付款。</p>'
        )
    card += (
        f'<p><a href="{core.DETAIL.format(id=store["id"])}" target="_blank" rel="noopener">預約頁</a></p>'
        f'<div class="actions">{book_select}<a class="btn" href="{recruit_link}">在此店招募</a></div></div>'
    )
    return card


def search(form, user=None):
    day = date.fromisoformat(form["date"])
    hours = max(1, min(12, round(float(form.get("hours", 4)))))
    start_dt = datetime.combine(day, datetime.strptime(form["start"], "%H:%M").time())
    want = (start_dt, start_dt + timedelta(hours=hours))
    stores = core.load_stores() or core.update_stores()
    if form.get("location"):
        origin = core.geocode(f"台灣 {form['location']}", precise=True)
    elif form.get("lat") and form.get("lng"):
        origin = (float(form["lat"]), float(form["lng"]))
    else:
        return '<div class="card"><p class="unknown">請輸入位置，或按「用目前定位」。</p></div>'
    if not origin:
        return '<div class="card"><p class="unknown">定位失敗，請給完整地址或地標。</p></div>'
    candidates = [dict(s) for s in stores if not s["preparing"] and s["lat"] is not None]
    for s in candidates:
        s["straight_km"] = core.haversine(origin[0], origin[1], s["lat"], s["lng"])
    candidates = sorted(candidates, key=lambda s: s["straight_km"])[:8]
    mode = form.get("mode", "driving")
    if mode not in dict(MODES):
        mode = "driving"
    cards = []
    if not core.fill_routes(origin, candidates, mode):
        cards.append('<p class="muted">未設定 Google Maps API Key，距離為直線距離。</p>')
    cards += [store_card(s, form, user, day, want, mode) for s in candidates[:5]]
    return "".join(cards)


SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
USER_DB = Path(os.getenv("USER_DB", Path(__file__).with_name("users.json")))
RECRUIT_DB = Path(os.getenv("RECRUIT_DB", Path(__file__).with_name("recruits.json")))
_lock = threading.Lock()


def supabase_configured():
    return bool(SUPABASE_URL and SUPABASE_KEY)


def supabase_request(method, key, value=None):
    if not supabase_configured():
        return None
    url = f"{SUPABASE_URL}/rest/v1/app_kv"
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    if method == "GET":
        req = urllib.request.Request(f"{url}?key=eq.{key}&select=value", headers=headers)
    else:
        headers.update(
            {"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
        )
        body = json.dumps({"key": key, "value": value}).encode("utf-8")
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            text = resp.read().decode("utf-8")
        return json.loads(text) if text else True
    except Exception:
        raise RuntimeError("資料庫連線失敗，請稍後再試。")


def load_data(key, path, default):
    if supabase_configured():
        rows = supabase_request("GET", key)
        if rows == []:
            return default
        if rows and isinstance(rows[0].get("value"), type(default)):
            return rows[0]["value"]
        raise RuntimeError("資料庫回應異常，請稍後再試。")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_data(key, path, data):
    if supabase_configured():
        supabase_request("POST", key, data)
        return
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


SESSION_DAYS = 30


def load_users():
    data = load_data("users", USER_DB, {})
    return {"users": data.get("users", {}), "sessions": data.get("sessions", {})}


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def new_session(data, account):
    token = secrets.token_urlsafe(32)
    key = hashlib.sha256(token.encode()).hexdigest()
    data["sessions"][key] = {
        "account": account,
        "expires": (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat(),
    }
    return token


def register_user(form):
    nickname, password = form.get("nickname", "")[:20], form.get("password", "")
    account = form.get("account", "").strip().lower()
    if not nickname:
        return None, None, "請填暱稱。"
    if not (3 <= len(account) <= 20 and all(c.isalnum() or c == "_" for c in account)):
        return None, None, "帳號需 3–20 個英文字母、數字或底線。"
    if len(password) < 6:
        return None, None, "密碼至少 6 個字元。"
    with _lock:
        data = load_users()
        if account in data["users"]:
            return None, None, "這個帳號已被註冊，換一個試試。"
        salt = secrets.token_hex(16)
        data["users"][account] = {
            "nickname": nickname,
            "salt": salt,
            "hash": hash_password(password, salt),
            "created": datetime.now().isoformat(timespec="seconds"),
        }
        token = new_session(data, account)
        save_data("users", USER_DB, data)
    return {"account": account, "nickname": nickname}, token, ""


def login_user(form):
    account = form.get("account", "").strip().lower()
    with _lock:
        data = load_users()
        rec = data["users"].get(account)
        password_hash = hash_password(form.get("password", ""), rec["salt"]) if rec else ""
        if not rec or not hmac.compare_digest(rec["hash"], password_hash):
            return None, None, "帳號或密碼不正確。"
        token = new_session(data, account)
        save_data("users", USER_DB, data)
    return {"account": account, "nickname": rec["nickname"]}, token, ""


def session_key(cookie_header):
    if not cookie_header:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return None
    morsel = cookie.get("session")
    return hashlib.sha256(morsel.value.encode()).hexdigest() if morsel else None


def user_from_cookie(cookie_header):
    key = session_key(cookie_header)
    if not key:
        return None
    data = load_users()
    sess = data["sessions"].get(key)
    if not sess or sess["expires"] < datetime.now().isoformat():
        return None
    rec = data["users"].get(sess["account"])
    return {"account": sess["account"], "nickname": rec["nickname"]} if rec else None


def logout_user(cookie_header):
    key = session_key(cookie_header)
    if not key:
        return
    with _lock:
        data = load_users()
        data["sessions"].pop(key, None)
        save_data("users", USER_DB, data)


def account_section(user, prefill=None):
    if user:
        return f"""
<div class="authbar"><span class="who">{html.escape(user['nickname'])}</span>
<form method="post" action="/logout" style="box-shadow:none;padding:0;margin:0">
<button type="submit" class="ghost">登出</button></form></div>"""
    next_field = ""
    if prefill and prefill.get("store"):
        nxt = (
            "/?store="
            + quote(prefill["store"])
            + "&date="
            + quote(prefill.get("date", ""))
            + "&start="
            + quote(prefill.get("start", "19:00"))
            + "&hours="
            + quote(str(prefill.get("hours", "4")))
            + "#recruit"
        )
        next_field = f'<input type="hidden" name="next" value="{html.escape(nxt, quote=True)}">'
    return f"""
<div class="authbar"><button type="button" class="ghost" onclick="openAuth('login')">登入</button>
<button type="button" onclick="openAuth('register')">註冊</button></div>
<div class="modal" id="auth-modal" onclick="if(event.target===this)closeAuth()"><div class="modal-box">
<button type="button" class="close-x" onclick="closeAuth()" aria-label="關閉">✕</button><h2>會員</h2>
<p class="muted">查詢包廂不用登入；發起或加入招募需要帳號。</p>
<form method="post" action="/login" id="auth-login">{next_field}
<label>帳號</label><input name="account" maxlength="20" required autocomplete="username">
<label>密碼</label><input type="password" name="password" required autocomplete="current-password">
<p class="auth-switch"><a onclick="switchAuth('register')">沒有帳號嗎？請註冊</a></p>
<button type="submit">登入</button></form>
<form method="post" action="/register" id="auth-register" style="display:none">{next_field}
<label>暱稱</label><input name="nickname" maxlength="20" required placeholder="例如：小明">
<label>帳號</label><input name="account" maxlength="20" required autocomplete="username" placeholder="3–20 個英文字母、數字或底線">
<label>密碼</label><input type="password" name="password" required autocomplete="new-password" placeholder="至少 6 個字元">
<p class="auth-switch"><a onclick="switchAuth('login')">已有帳號嗎？請登入</a></p>
<button type="submit">註冊並登入</button></form>
</div></div>"""


def load_recruits():
    return load_data("recruits", RECRUIT_DB, [])


def member_name(m):
    return m["nickname"] if isinstance(m, dict) else m


def member_account(m):
    return m.get("account") if isinstance(m, dict) else None


def recruits_for_store(store_name):
    key = "".join(c for c in store_name if c.isalnum()).lower()
    result = []
    for r in load_recruits():
        place = "".join(c for c in r["store"] if c.isalnum()).lower()
        if (
            r["date"] >= date.today().isoformat()
            and len(r["joined"]) < r["need"]
            and place
            and (place in key or key in place)
        ):
            result.append(r)
    return result


def recruit_card(r, user):
    joined, need = r["joined"], r["need"]
    members = "、".join(html.escape(member_name(m)) for m in joined) or "尚無"
    hours_text = ("%g" % r["hours"]) if r.get("hours") else "?"
    is_host = bool(user) and r.get("host_account") == user["account"]
    is_member = bool(user) and any(member_account(m) == user["account"] for m in joined)
    hidden = f'<input type="hidden" name="id" value="{r["id"]}">'
    if is_host:
        action = (
            f'<p class="ok">這是你發起的團。</p><form method="post" action="/recruit/cancel">{hidden}'
            f'<button type="submit" class="ghost">取消這一團</button></form>'
        )
    elif is_member:
        action = (
            f'<p class="ok">你已加入這一團。</p><form method="post" action="/recruit/leave">{hidden}'
            f'<button type="submit" class="ghost">退出這一團</button></form>'
        )
    elif user:
        action = (
            f'<form method="post" action="/recruit/join">{hidden}'
            f'<button type="submit">以「{html.escape(user["nickname"])}」加入這一團</button></form>'
        )
    else:
        action = (
            '<p class="muted"><a href="#account" onclick="openAuth(\'login\')">'
            "先登入或註冊</a>，就能加入這一團。</p>"
        )
    return f"""
<div class="card"><h2>{html.escape(r['title'])}</h2>
<p>{html.escape(r['store'])}<br>{r['date']} {r['start']} 開始，打 {hours_text} 小時（到 {r['end']}）<br>
主揪：{html.escape(r['host'])}　<span class="unknown">還缺 {need - len(joined)} 人</span>（{len(joined)}/{need}）<br>
已加入：{members}</p>
<p>{html.escape(r['note'])}</p>{action}</div>"""


def recruit_section(message="", prefill=None, user=None):
    items = sorted(
        [r for r in load_recruits() if r["date"] >= date.today().isoformat()],
        key=lambda r: (r["date"], r["start"]),
    )
    cards = [recruit_card(r, user) for r in items if len(r["joined"]) < r["need"]]
    pre = prefill or {}
    day_value = safe_date(pre.get("date"), (date.today() + timedelta(days=1)).isoformat())
    store_value = html.escape(pre.get("store", ""), quote=True)
    hint = (
        f'<p class="ok">已幫你填好「{store_value}」與查詢時段，填標題就能發起。</p>'
        if store_value
        else ""
    )
    my_groups = ""
    if user:
        mine = []
        for r in items:
            if r.get("host_account") == user["account"]:
                role = "我發起"
            elif any(member_account(m) == user["account"] for m in r["joined"]):
                role = "我加入"
            else:
                continue
            hours_text = ("%g" % r["hours"]) if r.get("hours") else "?"
            full = "・<b>已滿團成立 🎉</b>" if len(r["joined"]) >= r["need"] else ""
            mine.append(
                f'<div class="card"><p><b>{html.escape(r["title"])}</b>（{role}）<br>'
                f'{html.escape(r["store"])}・{r["date"]} {r["start"]} 開始，打 {hours_text} 小時・'
                f'已加入 {len(r["joined"])}/{r["need"]} 人{full}</p></div>'
            )
        my_groups = (
            "<h2>我的團</h2>" + "".join(mine)
            if mine
            else '<h2>我的團</h2><p class="muted">你還沒有發起或加入任何團。</p>'
        )
        create_form = '<form method="post" action="/recruit">'
    else:
        create_form = (
            '<div class="card"><p><a href="#account" onclick="openAuth(\'login\')">'
            "<b>先登入或註冊</b></a>，就能發起招募；查詢包廂不用登入。</p></div>"
            '<form method="post" action="/recruit" style="display:none">'
        )
    open_attr = " open" if store_value else ""
    return f"""
<section id="recruit"><h1>約人招募</h1>{message}{hint}{my_groups}
<div class="card"><details class="recruit-toggle"{open_attr}>
<summary><span class="toggle-label">發起招募</span><span class="toggle-icon">⌄</span></summary>
{create_form}<label>招募標題</label><input name="title" maxlength="40" required placeholder="例如：麻將三缺一">
<label>地點（分店或地點）</label><input name="store" maxlength="40" required value="{store_value}" placeholder="例如：IN FUN新竹店">
<div class="row"><div><label>日期</label><input type="date" name="date" value="{day_value}" required></div>
<div><label>還缺幾人</label><select name="need"><option value="1" selected>1 人</option>
<option value="2">2 人</option><option value="3">3 人</option></select></div></div>
<div class="row"><div><label>開始</label>{time_select(pre.get("start", "19:00"))}</div>
<div><label>幾小</label>{hours_select(pre.get("hours", "4"))}</div></div>
<label>備註（選填）</label><textarea name="note" maxlength="200" rows="2" placeholder="例如：新手友善、費用平分"></textarea>
<button type="submit">發起招募</button></form></details></div>
<h2>目前招募中</h2>{''.join(cards) or '<p class="muted">目前沒有招募中的團，當第一個主揪吧。</p>'}
</section>"""


NEED_LOGIN = ("請先登入或註冊，再發起或加入招募。", "unknown")


def create_recruit(form, user=None):
    if not user:
        return NEED_LOGIN
    if not form.get("title") or not form.get("store"):
        return "標題和地點都要填。", "unknown"
    day = date.fromisoformat(form["date"])
    if day < date.today():
        return "日期不能是過去。", "unknown"
    if day > date.today() + timedelta(days=90):
        return "日期最多只能選 90 天內。", "unknown"
    hours, start = max(1, min(12, round(float(form.get("hours", 4))))), form.get("start", "19:00")
    start_dt = datetime.combine(day, datetime.strptime(start, "%H:%M").time())
    item = {
        "id": secrets.token_hex(8),
        "title": form["title"][:40],
        "store": form["store"][:40],
        "date": day.isoformat(),
        "start": start,
        "hours": hours,
        "end": (start_dt + timedelta(hours=hours)).strftime("%H:%M"),
        "need": max(1, min(3, int(form.get("need", 1)))),
        "host": user["nickname"][:20],
        "host_account": user["account"],
        "note": form.get("note", "")[:200],
        "joined": [],
        "token": secrets.token_hex(3),
        "created": datetime.now().isoformat(timespec="seconds"),
    }
    with _lock:
        items = load_recruits()
        active = [
            r for r in items
            if r.get("host_account") == user["account"]
            and r["date"] >= date.today().isoformat()
            and len(r["joined"]) < r["need"]
        ]
        if len(active) >= 3:
            return "你同時最多只能發起 3 團未滿團的招募。", "unknown"
        for r in items:
            if (
                r.get("host_account") == user["account"]
                and r["title"] == item["title"]
                and r["store"] == item["store"]
                and r["date"] == item["date"]
                and r["start"] == item["start"]
            ):
                return "你已經發起過同一團了，沒有重複建立。", "unknown"
        items.append(item)
        save_data("recruits", RECRUIT_DB, items)
    return "招募已發起！在下方「我的團」可以查看，取消時直接按「取消這一團」即可。", "ok"


def join_recruit(form, user=None):
    if not user:
        return NEED_LOGIN
    with _lock:
        items = load_recruits()
        for r in items:
            if r["id"] != form.get("id"):
                continue
            if r["date"] < date.today().isoformat():
                return "這一團已經結束了。", "unknown"
            if r.get("host_account") == user["account"]:
                return "你是這一團的主揪。", "unknown"
            if any(member_account(m) == user["account"] for m in r["joined"]):
                return "你已經加入這一團了。", "unknown"
            if len(r["joined"]) >= r["need"]:
                return "這一團已經滿了。", "unknown"
            r["joined"].append({"account": user["account"], "nickname": user["nickname"]})
            save_data("recruits", RECRUIT_DB, items)
            return (
                "加入成功，這一團滿團了！" if len(r["joined"]) >= r["need"] else "加入成功！"
            ), "ok"
    return "找不到這一團，可能已被取消。", "unknown"


def leave_recruit(form, user=None):
    if not user:
        return NEED_LOGIN
    with _lock:
        items = load_recruits()
        for r in items:
            if r["id"] != form.get("id"):
                continue
            before = len(r["joined"])
            r["joined"] = [m for m in r["joined"] if member_account(m) != user["account"]]
            if len(r["joined"]) == before:
                return "你不在這一團裡。", "unknown"
            save_data("recruits", RECRUIT_DB, items)
            return "已退出這一團。", "ok"
    return "找不到這一團。", "unknown"


def cancel_recruit(form, user=None):
    if not user:
        return NEED_LOGIN
    with _lock:
        items = load_recruits()
        kept, removed = [], False
        for r in items:
            if r["id"] == form.get("id") and user and r.get("host_account") == user["account"]:
                removed = True
            else:
                kept.append(r)
        if not removed:
            return "只有主揪能取消這一團。", "unknown"
        save_data("recruits", RECRUIT_DB, kept)
    return "招募已取消。", "ok"


def fix_start_time(form):
    if form.get("start_hour") is None:
        return
    try:
        hour = max(0, min(23, int(form["start_hour"])))
        minute = max(0, min(59, int(form.get("start_minute", 0))))
        form["start"] = f"{hour:02d}:{minute:02d}"
    except ValueError:
        form["start"] = "19:00"


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def reply(self, code, body, content_type, cookies=None, location=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if location:
            self.send_header("Location", location)
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, text, cookies=None):
        self.reply(200, text.encode("utf-8"), "text/html; charset=utf-8", cookies)

    def secure_flag(self):
        return "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""

    def session_cookie(self, token):
        max_age = SESSION_DAYS * 86400 if token else 0
        return f"session={token or ''}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{self.secure_flag()}"

    def redirect_flash(self, text, kind="ok", location="/#recruit", extra_cookie=None):
        flash = f"flash={kind}|{quote(text)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=60{self.secure_flag()}"
        cookies = [flash] + ([extra_cookie] if extra_cookie else [])
        self.reply(303, b"", "text/html; charset=utf-8", cookies, location)

    def read_flash(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            part = part.strip()
            if part.startswith("flash="):
                kind, _, text = unquote(part[6:]).partition("|")
                if kind != "ok":
                    kind = "unknown"
                message = f'<div class="card"><p class="{kind}">{html.escape(text[:200])}</p></div>'
                return message, ["flash=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"]
        return "", None

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/favicon.png", "/favicon.ico"):
            try:
                data = Path(__file__).with_name("favicon.png").read_bytes()
            except OSError:
                return self.send_html(render())
            return self.reply(200, data, "image/png")
        query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        try:
            user = user_from_cookie(self.headers.get("Cookie"))
        except RuntimeError as e:
            return self.reply(503, str(e).encode("utf-8"), "text/plain; charset=utf-8")
        message, clear_flash = self.read_flash()
        if query.get("location") or (query.get("lat") and query.get("lng")):
            form = dict(query)
            fix_start_time(form)
            try:
                results = search(form, user)
            except Exception as e:
                results = f'<div class="card"><p class="unknown">查詢失敗：{html.escape(str(e))}</p></div>'
            return self.send_html(render(results, form, message=message, user=user), clear_flash)
        prefill = {k: query[k] for k in ("store", "date", "start", "hours") if query.get(k)}
        try:
            page = render(message=message, prefill=prefill or None, user=user)
        except RuntimeError as e:
            return self.reply(503, str(e).encode("utf-8"), "text/plain; charset=utf-8")
        self.send_html(page, clear_flash)

    def do_POST(self):
        origin = self.headers.get("Origin", "")
        if origin and urlparse(origin).netloc != self.headers.get("Host", ""):
            return self.reply(403, "Forbidden".encode("utf-8"), "text/plain; charset=utf-8")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply(403, "Forbidden".encode("utf-8"), "text/plain; charset=utf-8")
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.reply(400, "Bad Request".encode("utf-8"), "text/plain; charset=utf-8")
        if length < 0 or length > 65536:
            return self.reply(413, "Payload Too Large".encode("utf-8"), "text/plain; charset=utf-8")
        try:
            form = {
                k: v[0].strip()
                for k, v in parse_qs(self.rfile.read(length).decode("utf-8")).items()
            }
            user = user_from_cookie(self.headers.get("Cookie"))
        except (UnicodeDecodeError, RuntimeError) as e:
            return self.reply(503, str(e).encode("utf-8"), "text/plain; charset=utf-8")
        fix_start_time(form)
        path = urlparse(self.path).path
        try:
            if path in ("/register", "/login"):
                if path == "/register":
                    user, token, err = register_user(form)
                else:
                    user, token, err = login_user(form)
                if err:
                    return self.redirect_flash(err, "unknown", "/?login=1")
                nxt = form.get("next", "")
                safe_next = (
                    nxt.startswith("/")
                    and not nxt.startswith("//")
                    and "\\" not in nxt
                    and all(ord(c) >= 32 for c in nxt)
                )
                if safe_next:
                    return self.reply(303, b"", "text/html", [self.session_cookie(token)], nxt)
                return self.redirect_flash(
                    f"歡迎，{user['nickname']}！已登入，可以發起或加入招募了。",
                    "ok",
                    "/#recruit",
                    self.session_cookie(token),
                )
            if path == "/logout":
                logout_user(self.headers.get("Cookie"))
                return self.redirect_flash("已登出。", "ok", "/", self.session_cookie(None))
            actions = {
                "/recruit": create_recruit,
                "/recruit/join": join_recruit,
                "/recruit/leave": leave_recruit,
                "/recruit/cancel": cancel_recruit,
            }
            if path in actions:
                text, kind = actions[path](form, user)
                return self.redirect_flash(text, kind)
            results = search(form, user)
        except Exception as e:
            if path.startswith("/recruit") or path in ("/register", "/login", "/logout"):
                return self.redirect_flash(f"操作失敗：{e}", "unknown")
            results = (
                f'<div class="card"><p class="unknown">查詢失敗：{html.escape(str(e))}</p></div>'
            )
        self.send_html(render(results, form, user=user))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"三缺一網站啟動：http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
