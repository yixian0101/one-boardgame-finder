#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ONE桌遊查詢網站版：python app.py 後開 http://localhost:8000
部署到 Render 等平台時，平台會用環境變數 PORT 指定埠號。
Google Maps API Key 放在平台的環境變數 GOOGLE_MAPS_API_KEY，不要寫進程式碼。
"""
import hashlib
import hmac
import html
import json
import os
import secrets
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import main as core  # 重用 CLI 的 API 查詢、距離、路程時間邏輯

STYLE = """
body{font-family:system-ui,"Microsoft JhengHei",sans-serif;margin:0;background:#faf6ef;color:#292524}
main{max-width:760px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px} form,.card{background:#ffffff;border:1px solid #e7ddd0;border-radius:16px;padding:16px;margin:14px 0;
box-shadow:0 2px 8px rgba(120,72,20,.08)}
label{display:block;margin:12px 0 4px;font-weight:600}
input,select,textarea{width:100%;box-sizing:border-box;padding:10px;border:1px solid #e7ddd0;background:#ffffff;color:#292524;border-radius:8px;font-size:16px;min-width:0;max-width:100%}
input[type=date]{-webkit-appearance:none;appearance:none;text-align:left}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.time24{display:grid;grid-template-columns:1fr auto 1fr;gap:6px;align-items:center}
.time24 span{font-weight:700}
button{width:100%;margin-top:16px;padding:12px;border:0;border-radius:999px;background:#292524;
color:#fff;font-size:17px;font-weight:700;cursor:pointer}
button.ghost{background:#f5ede3;color:#44403c}
.badge{display:inline-block;background:#fef3c7;color:#92400e;border:1px solid #f59e0b;border-radius:999px;padding:2px 10px;font-weight:700;font-size:14px}
a.btn{display:inline-block;background:#dc2626;color:#fff;border-radius:999px;padding:6px 14px;text-decoration:none;font-weight:700}
.ok{color:#15803d;font-weight:700} .no{color:#b91c1c;font-weight:700} .unknown{color:#b45309;font-weight:700}
li{margin:5px 0} a{color:#292524} .muted{color:#78716c;font-size:14px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
header h1{margin:0}
.authbar{display:flex;gap:8px;align-items:center;white-space:nowrap;padding-top:2px}
.authbar button{width:auto;margin:0;padding:8px 16px;font-size:15px}
.spinner{display:inline-block;width:22px;height:22px;border:3px solid rgba(255,255,255,.35);
border-top-color:#fff;border-radius:50%;animation:spin .7s linear infinite;vertical-align:-5px}
@keyframes spin{to{transform:rotate(360deg)}}
.authbar .who{font-weight:700}
.modal{display:none;position:fixed;inset:0;background:rgba(41,37,36,.55);z-index:50;
align-items:flex-start;justify-content:center;padding:48px 16px;box-sizing:border-box}
.modal.open{display:flex}
.modal-box{background:#ffffff;border-radius:16px;padding:20px;width:100%;max-width:380px;
box-shadow:0 10px 30px rgba(0,0,0,.25);max-height:85vh;overflow:auto}
.modal-box h2{margin:0 0 4px}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0 4px}
.tabs button{margin:0;background:#f5ede3;color:#44403c}
.tabs button.active{background:#292524;color:#fff}
.modal-box form{box-shadow:none;padding:0;margin:0;border:0;background:none}
.close-x{float:right;background:none;color:#78716c;width:auto;margin:0;padding:0 4px;font-size:22px}
.toast{display:none;position:fixed;top:24px;left:50%;transform:translateX(-50%);z-index:60;
background:#292524;color:#fff8ee;padding:12px 28px;border-radius:999px;font-size:17px;font-weight:700;
box-shadow:0 8px 24px rgba(0,0,0,.3)}
.toast.show{display:block}
.auth-switch{text-align:center;margin:14px 0 2px}
.book-select{width:100%;height:100%;padding:8px 4px;border:1px solid #292524;border-radius:999px;background:#ffffff;font-size:15px;font-weight:600;cursor:pointer;text-align:center;text-align-last:center;
-webkit-appearance:none;appearance:none}
.mobile-login{display:none;background:#fff;border:2px solid #d97706;color:#b45309;
border-radius:8px;padding:4px 12px;text-decoration:none;font-weight:700}
@media (max-width:700px){.mobile-login{display:block}}
.recruit-toggle{margin:0}
.recruit-toggle summary{list-style:none;text-align:center;padding:14px;border-radius:999px;
background:#292524;color:#fff;font-size:18px;font-weight:700;cursor:pointer}
.recruit-toggle summary::-webkit-details-marker{display:none}
.recruit-toggle[open] summary{margin-bottom:4px;padding:2px;background:transparent;color:#a8a29e;
display:flex;align-items:center;justify-content:center;min-height:28px;margin-top:10px}
.recruit-toggle .toggle-icon{display:none;font-size:26px;line-height:1}
.recruit-toggle[open] .toggle-label{display:none}
.recruit-toggle[open] .toggle-icon{display:inline-block;transform:rotate(180deg)}
.actions{display:flex;flex-wrap:nowrap;gap:8px;margin:10px 0 4px}
.actions>*{flex:1;text-align:center;white-space:nowrap}
.actions .btn,.actions .mobile-login{padding:8px 4px;font-size:15px}
@media (max-width:700px){.actions .btn,.actions .mobile-login,.actions .book-select{font-size:14px}}
.auth-switch a{color:#dc2626;text-decoration:underline;cursor:pointer;font-weight:700}
"""

PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>三缺一</title>
<link rel="icon" type="image/png" href="/favicon.png?v=2">
<link rel="apple-touch-icon" href="/favicon.png?v=2">
<style>{STYLE}</style></head><body><main>
<div class="toast" id="toast"></div>
<header><h1><a href="/" style="color:inherit;text-decoration:none"><img src="/favicon.png?v=2" alt="" width="40" height="40"
style="border-radius:10px;vertical-align:-9px;margin-right:8px">三缺一</a></h1>{account}</header>
<form method="get" action="/">
<label>你的位置（地址或地標）</label>
<input name="location" value="{location}" placeholder="例如：新竹火車站">
<button type="button" class="ghost" onclick="locate()">用目前定位</button>
<input type="hidden" name="lat" id="lat" value="{lat}">
<input type="hidden" name="lng" id="lng" value="{lng}">
<p class="muted" id="locmsg">{locmsg}</p>
<label>日期</label><input type="date" name="date" value="{day}" required>
<div class="row"><div><label>開始</label>{start_select}</div>
<div><label>幾小</label>{hours_select}</div>
<div><label>交通</label>{mode_select}</div></div>
<button type="submit" id="search-btn">查詢空位</button>
</form>
{results}
{recruit}
<script>
function locate(){{
  var msg=document.getElementById('locmsg');
  if(!navigator.geolocation){{msg.textContent='此瀏覽器不支援定位，請改輸入地址或地標';return;}}
  msg.textContent='定位中…';
  navigator.geolocation.getCurrentPosition(function(p){{
    document.getElementById('lat').value=p.coords.latitude;
    document.getElementById('lng').value=p.coords.longitude;
    msg.textContent='已取得目前定位，查詢時會優先使用';
  }},function(e){{
    if(e.code===1) msg.textContent='';
    else if(e.code===3) msg.textContent='定位逾時，請再按一次「用目前定位」，或改輸入地址或地標';
    else msg.textContent='定位失敗，請改輸入地址或地標';
  }},{{timeout:10000,maximumAge:60000}});
}}
document.querySelector('form[action="/"]').addEventListener('submit',function(){{
  var b=document.getElementById('search-btn');
  b.disabled=true; b.innerHTML='<span class="spinner"></span>';
}});
// 進入網站自動定位（已查詢或已帶座標時不重複定位）
if(!document.getElementById('lat').value && !new URLSearchParams(location.search).get('location')) locate();
function openAuth(tab){{
  var m=document.getElementById('auth-modal'); if(!m) return;
  m.classList.add('open'); switchAuth(tab||'login');
}}
function closeAuth(){{var m=document.getElementById('auth-modal'); if(m) m.classList.remove('open');}}
function switchAuth(tab){{
  document.getElementById('auth-login').style.display = tab==='login' ? '' : 'none';
  document.getElementById('auth-register').style.display = tab==='register' ? '' : 'none';
  var tl=document.getElementById('tab-login'), tr=document.getElementById('tab-register');
  if(tl) tl.classList.toggle('active', tab==='login');
  if(tr) tr.classList.toggle('active', tab==='register');
}}
if(location.hash==='#account') openAuth('login');
function showToast(text){{
  var t=document.getElementById('toast'); t.textContent=text; t.classList.add('show');
  setTimeout(function(){{t.classList.remove('show');}},1500);
}}
if(new URLSearchParams(location.search).get('login')==='1'){{
  openAuth('login'); showToast('請先登錄');
}}
</script></main></body></html>"""


def time_select(value="19:00"):  # 24 小時制開始時間：時 00–23、分 00/10/…/50
    try:
        hh, mm = (int(x) for x in str(value).split(":")[:2])
    except ValueError:
        hh, mm = 19, 0
    hours = "".join(f'<option value="{h:02d}"{" selected" if h == hh else ""}>{h:02d}</option>'
                    for h in range(24))
    minutes = sorted({0, 10, 20, 30, 40, 50, mm})
    mins = "".join(f'<option value="{m:02d}"{" selected" if m == mm else ""}>{m:02d}</option>'
                   for m in minutes)
    return (f'<div class="time24"><select name="start_hour" aria-label="開始時">{hours}</select>'
            f'<span>:</span><select name="start_minute" aria-label="開始分">{mins}</select></div>')


def hours_select(value="4"):  # 打幾小時：整數下拉選單 1–12
    try:
        current = max(1, min(12, round(float(value))))
    except (TypeError, ValueError):
        current = 4
    options = "".join(f'<option value="{h}"{" selected" if h == current else ""}>{h} 小時</option>'
                      for h in range(1, 13))
    return f'<select name="hours" aria-label="打幾小時">{options}</select>'

MODES = [("driving", "開車"), ("transit", "大眾運輸"), ("walking", "走路"), ("bicycling", "腳踏車")]


def mode_select(value="driving"):  # 交通方式下拉選單
    options = "".join(f'<option value="{v}"{" selected" if v == value else ""}>{label}</option>'
                      for v, label in MODES)
    return f'<select name="mode" aria-label="交通方式">{options}</select>'


_bs_cache = {"at": 0, "text": ""}
def bs_info():  # BeautifulSoup 解析官網首頁，結果快取 1 小時顯示在頁尾
    import time as _t
    if _t.time() - _bs_cache["at"] > 3600:
        snap = core.site_snapshot()
        _bs_cache["at"] = _t.time()
        _bs_cache["text"] = (f'<p class="muted">BeautifulSoup 解析官網首頁：標題「{html.escape(snap["title"])}」、'
                             f'JS 模組 {snap["scripts"]} 個、樣式表 {snap["links"]} 個</p>') if snap else ""
    return _bs_cache["text"]


def render(results="", form=None, message="", prefill=None, user=None):
    form = form or {}
    now_tw = datetime.now(timezone(timedelta(hours=8)))  # 預設為進入網站當下時間（台灣）
    values = {
        "location": html.escape(form.get("location", ""), quote=True),
        "lat": html.escape(form.get("lat", ""), quote=True),
        "lng": html.escape(form.get("lng", ""), quote=True),
        "locmsg": "已取得目前定位，查詢時會優先使用" if form.get("lat") else "",
        "day": form.get("date") or now_tw.date().isoformat(),
        "start_select": time_select(form.get("start") or now_tw.strftime("%H:%M")),
        "hours_select": hours_select(form.get("hours", "4")),
        "mode_select": mode_select(form.get("mode", "driving")),
        "results": results, "STYLE": STYLE,
        "account": account_section(user, prefill),
        "recruit": recruit_section(message, prefill, user),
    }
    return PAGE.format(**values)


def search(form, user=None):
    day = date.fromisoformat(form["date"])
    hours = max(1, min(12, round(float(form.get("hours", 4)))))
    start_dt = datetime.combine(day, datetime.strptime(form["start"], "%H:%M").time())
    want = (start_dt, start_dt + timedelta(hours=hours))
    stores = core.load_stores() or core.update_stores()
    if form.get("lat") and form.get("lng"):
        origin = (float(form["lat"]), float(form["lng"]))
    elif form.get("location"):
        origin = core.geocode(f"台灣 {form['location']}", precise=True)
    else:
        return '<div class="card"><p class="unknown">請輸入位置，或按「用目前定位」。</p></div>'
    if not origin:
        return '<div class="card"><p class="unknown">定位失敗，請給完整地址或地標。</p></div>'
    top = 5  # 固定顯示最近 5 家
    cand = [dict(s) for s in stores if not s["preparing"] and s["lat"] is not None]
    for s in cand:
        s["straight_km"] = core.haversine(origin[0], origin[1], s["lat"], s["lng"])
    cand = sorted(cand, key=lambda s: s["straight_km"])[: max(top, 8)]
    mode = form.get("mode", "driving")
    if mode not in dict(MODES):
        mode = "driving"
    used_routes = core.fill_routes(origin, cand, mode)
    cards = []
    if not used_routes:
        cards.append('<p class="muted">未設定 Google Maps API Key，距離為直線距離。</p>')
    for s in cand[:top]:
        # 整修/暫停營業等非預約因素整店沒營業：只顯示店名、距離、地址
        if any(k in s["name"] for k in ("暫停營業", "內部整修", "整修", "裝修", "停業", "休業", "籌備中")):
            cards.append(
                f'<div class="card"><h2>{html.escape(s["name"])}</h2>'
                f'<p>直線距離約 {s["straight_km"]:.1f} km<br>{html.escape(s["address"])}</p></div>')
            continue
        try:
            rooms, err = core.check_store_api(s, day, want)
        except Exception as e:  # API 暫時失敗時顯示原因，不讓整頁掛掉
            rooms, err = {}, f"API 查詢失敗：{e}"
        time.sleep(0.3)
        dist = (f"{dict(MODES)[mode]}路程約 {s['route_km']:.1f} km、預估 {s['route_min']:.0f} 分鐘"
                if s.get("route_km") is not None and s.get("route_min") is not None
                else f"直線距離約 {s['straight_km']:.1f} km")
        states = [v[0] for v in rooms.values() if v[0] is not None]
        status = (f'<span class="unknown">無法查詢 — {html.escape(err)}</span>' if err else
                  '<span class="ok">✓ 有可預約包廂</span>' if any(states) else
                  '<span class="no">✗ 該時段皆已被預約</span>' if states else
                  '<span class="unknown">？ 無法判讀，請人工確認</span>')
        def room_li(name, v):
            ok, booked = v[0], v[1]
            return (f"<li>{html.escape(name)}："
                    + ('<span class="ok">✓</span>' if ok else
                       '<span class="no">✗</span>' if ok is False else
                       '<span class="unknown">？</span>')
                    + (f'<br><span class="muted">已被預約（{html.escape(", ".join(booked))}）</span>' if booked else "")
                    + "</li>")
        # 直接訂購：一個圖標下拉選單，選包廂自動跳官網訂購頁
        book_options = ""
        for name, v in rooms.items():
            if v[0] and len(v) > 2 and v[2]:
                hrs = (want[1] - want[0]).total_seconds() / 3600
                url = (core.BOOK.format(room=v[2], store=s["id"], date=day.isoformat())
                       + f"&start={quote(form.get('start', '19:00'))}&hours={hrs:g}")
                book_options += f'<option value="{html.escape(url)}">{html.escape(name)}</option>'
        book_select = ""
        if book_options:
            book_select = ('<select class="book-select" aria-label="直接訂購" '
                           'onchange="if(this.value){location.href=this.value;}">'
                           '<option value="">🛒 直接訂購</option>' + book_options + '</select>')
        items = "".join(room_li(name, v) for name, v in rooms.items())
        origin_text = (f"{origin[0]:.6f},{origin[1]:.6f}" if form.get("lat")
                       else form.get("location", ""))
        nav = ("https://www.google.com/maps/dir/?api=1"
               f"&origin={quote(origin_text)}"
               f"&destination={s['lat']:.6f},{s['lng']:.6f}"
               f"&travelmode={mode}")
        here = recruits_for_store(s["name"])  # 這家店目前有人招募嗎
        badge = ""
        if here:
            titles = "、".join(html.escape(r["title"]) for r in here[:3])
            badge = (f'<p><span class="badge">🔥 本店有人招募中（{len(here)} 團）</span> '
                     f'<a href="#recruit">{titles}</a></p>')
        hours = (want[1] - want[0]).total_seconds() / 3600
        recruit_link = (f"/?store={quote(s['name'])}&date={day.isoformat()}"
                        f"&start={form.get('start', '19:00')}&hours={hours:g}"
                        + ("" if user else "&login=1") + "#recruit")
        cards.append(
            (f'<div class="card"><h2>{html.escape(s["name"])}</h2>{badge}<p>{dist}　'
            f'<a href="{nav}" target="_blank" rel="noopener">導航</a><br>'
            f'{html.escape(s["address"])}<br>{status}</p><ul>{items}</ul>')
            + (f'<p style="color:#dc2626;font-weight:800;font-size:17px;margin:8px 0 2px">'
             f'<a href="{core.LOGIN}" target="_blank" rel="noopener" style="color:#dc2626">未登入官網請先登入（登入完切回本頁）</a></p>'
             f'<p class="muted">訂購時開始時間選 {form.get("start", "19:00")}、時長選 {hours:g} 小時即可結帳付款。</p>'
             if any(states) else "")
            + f'<p><a href="{core.DETAIL.format(id=s["id"])}" target="_blank" rel="noopener">預約頁</a></p>'
            + '<div class="actions">' + book_select
            + f'<a class="btn" href="{recruit_link}">在此店招募</a></div></div>')
    return "".join(cards)




# ---------- Supabase 儲存（設定環境變數後啟用，否則用本機檔案） ----------
# Render Environment 設定 SUPABASE_URL 與 SUPABASE_SERVICE_KEY（不要寫進程式碼）。
# 資料存在 app_kv 表（key/value jsonb），帳號與招募重新部署後不會消失。
import urllib.request as _urlreq

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")


def _sb_get(key):
    if not (SUPABASE_URL and SUPABASE_KEY):
        return None
    req = _urlreq.Request(
        f"{SUPABASE_URL}/rest/v1/app_kv?key=eq.{key}&select=value",
        headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"})
    try:
        with _urlreq.urlopen(req, timeout=10) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
        return rows[0]["value"] if rows else None
    except Exception:
        return None


def _sb_set(key, value):
    if not (SUPABASE_URL and SUPABASE_KEY):
        return False
    body = json.dumps({"key": key, "value": value}).encode("utf-8")
    req = _urlreq.Request(
        f"{SUPABASE_URL}/rest/v1/app_kv", data=body, method="POST",
        headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}",
                 "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates"})
    try:
        with _urlreq.urlopen(req, timeout=10):
            return True
    except Exception:
        return False


# ---------- 帳號（暱稱＋帳號＋密碼） ----------
# 帳號存在 users.json（可用環境變數 USER_DB 改路徑）；密碼只存加鹽雜湊，不存明碼。
# 注意：Render 免費方案檔案系統是暫時的，重新部署後帳號可能消失，正式使用建議改接資料庫。
USER_DB = Path(os.getenv("USER_DB", Path(__file__).with_name("users.json")))
_lock = threading.Lock()
SESSION_DAYS = 30


def load_users():
    data = _sb_get("users")
    if isinstance(data, dict):
        return {"users": data.get("users", {}), "sessions": data.get("sessions", {})}
    try:
        data = json.loads(USER_DB.read_text(encoding="utf-8"))
        return {"users": data.get("users", {}), "sessions": data.get("sessions", {})}
    except (OSError, ValueError):
        return {"users": {}, "sessions": {}}


def save_users(data):
    if _sb_set("users", data):
        return
    USER_DB.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _hash_pw(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def _new_session(data, account):
    token = secrets.token_urlsafe(32)
    key = hashlib.sha256(token.encode()).hexdigest()
    data["sessions"][key] = {"account": account,
                             "expires": (datetime.now() + timedelta(days=SESSION_DAYS)).isoformat()}
    return token


def register_user(form):
    nickname = form.get("nickname", "")[:20]
    account = form.get("account", "").strip().lower()
    password = form.get("password", "")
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
        data["users"][account] = {"nickname": nickname, "salt": salt,
                                  "hash": _hash_pw(password, salt),
                                  "created": datetime.now().isoformat(timespec="seconds")}
        token = _new_session(data, account)
        save_users(data)
    return {"account": account, "nickname": nickname}, token, ""


def login_user(form):
    account = form.get("account", "").strip().lower()
    password = form.get("password", "")
    with _lock:
        data = load_users()
        rec = data["users"].get(account)
        if not rec or not hmac.compare_digest(rec["hash"], _hash_pw(password, rec["salt"])):
            return None, None, "帳號或密碼不正確。"
        token = _new_session(data, account)
        save_users(data)
    return {"account": account, "nickname": rec["nickname"]}, token, ""


def user_from_cookie(cookie_header):
    if not cookie_header:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return None
    morsel = cookie.get("session")
    if not morsel:
        return None
    key = hashlib.sha256(morsel.value.encode()).hexdigest()
    data = load_users()
    sess = data["sessions"].get(key)
    if not sess or sess["expires"] < datetime.now().isoformat():
        return None
    rec = data["users"].get(sess["account"])
    if not rec:
        return None
    return {"account": sess["account"], "nickname": rec["nickname"]}


def logout_user(cookie_header):
    if not cookie_header:
        return
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_header)
    except Exception:
        return
    morsel = cookie.get("session")
    if not morsel:
        return
    key = hashlib.sha256(morsel.value.encode()).hexdigest()
    with _lock:
        data = load_users()
        data["sessions"].pop(key, None)
        save_users(data)


def account_section(user, prefill=None):  # 右上角登入/註冊按鈕＋彈出視窗
    if user:
        return f"""
<div class="authbar"><span class="who">{html.escape(user['nickname'])}</span>
<form method="post" action="/logout" style="box-shadow:none;padding:0;margin:0">
<button type="submit" class="ghost">登出</button></form></div>"""
    next_field = ""
    if prefill and prefill.get("store"):
        nxt = ("/?store=" + quote(prefill["store"])
               + "&date=" + quote(prefill.get("date", ""))
               + "&start=" + quote(prefill.get("start", "19:00"))
               + "&hours=" + quote(str(prefill.get("hours", "4"))) + "#recruit")
        next_field = f'<input type="hidden" name="next" value="{html.escape(nxt, quote=True)}">'
    return f"""
<div class="authbar">
<button type="button" class="ghost" onclick="openAuth('login')">登入</button>
<button type="button" onclick="openAuth('register')">註冊</button></div>
<div class="modal" id="auth-modal" onclick="if(event.target===this)closeAuth()">
<div class="modal-box">
<button type="button" class="close-x" onclick="closeAuth()" aria-label="關閉">✕</button>
<h2>會員</h2>
<p class="muted">查詢包廂不用登入；發起或加入招募需要帳號。</p>
<form method="post" action="/login" id="auth-login">{next_field}
<label>帳號</label><input name="account" maxlength="20" required autocomplete="username">
<label>密碼</label><input type="password" name="password" required autocomplete="current-password">
<p class="auth-switch"><a onclick="switchAuth('register')">沒有帳號嗎？請註冊</a></p>
<button type="submit">登入</button></form>
<form method="post" action="/register" id="auth-register" style="display:none">{next_field}
<label>暱稱</label><input name="nickname" maxlength="20" required placeholder="例如：小明">
<label>帳號</label><input name="account" maxlength="20" required autocomplete="username"
placeholder="3–20 個英文字母、數字或底線">
<label>密碼</label><input type="password" name="password" required autocomplete="new-password"
placeholder="至少 6 個字元">
<p class="auth-switch"><a onclick="switchAuth('login')">已有帳號嗎？請登入</a></p>
<button type="submit">註冊並登入</button></form>
</div></div>"""


# ---------- 約人招募 ----------
# 招募資料存在 recruits.json；部署到雲端時可用環境變數 RECRUIT_DB 改路徑。
# 注意：Render 免費方案檔案系統是暫時的，重新部署/休眠喚醒後招募可能消失，
# 正式多人使用建議改接資料庫（見 README）。
RECRUIT_DB = Path(os.getenv("RECRUIT_DB", Path(__file__).with_name("recruits.json")))


def load_recruits():
    data = _sb_get("recruits")
    if isinstance(data, list):
        return data
    try:
        return json.loads(RECRUIT_DB.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_recruits(items):
    if _sb_set("recruits", items):
        return
    RECRUIT_DB.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def _norm(text):  # 店名比對忽略空白/標點/emoji
    return "".join(c for c in (text or "") if c.isalnum()).lower()


def recruits_for_store(store_name):  # 未過期、未滿團、且地點對得上這家店的招募
    key = _norm(store_name)
    out = []
    for r in load_recruits():
        if r["date"] < date.today().isoformat() or len(r["joined"]) >= r["need"]:
            continue
        place = _norm(r["store"])
        if place and (place in key or key in place):
            out.append(r)
    return out


def _member_name(m):  # joined 新格式是 dict，舊資料是暱稱字串
    return m["nickname"] if isinstance(m, dict) else m


def _member_account(m):
    return m.get("account") if isinstance(m, dict) else None


def recruit_section(message="", prefill=None, user=None):
    items = [r for r in load_recruits() if r["date"] >= date.today().isoformat()]
    items.sort(key=lambda r: (r["date"], r["start"]))
    cards = []
    for r in items:
        if len(r["joined"]) >= r["need"]:
            continue  # 已滿團成立，從招募列表消失（參加者仍可在「我的團」看到）
        joined, need = r["joined"], r["need"]
        full = len(joined) >= need
        status = ('<span class="ok">已滿團</span>' if full
                  else f'<span class="unknown">還缺 {need - len(joined)} 人</span>')
        members = "、".join(html.escape(_member_name(m)) for m in joined) or "尚無"
        mine = bool(user) and r.get("host_account") == user["account"]
        joined_me = bool(user) and any(_member_account(m) == user["account"] for m in joined)
        if mine:
            join_form = f"""
<p class="ok">這是你發起的團。</p>
<form method="post" action="/recruit/cancel">
<input type="hidden" name="id" value="{r['id']}">
<button type="submit" class="ghost">取消這一團</button></form>"""
        elif joined_me:
            join_form = f"""
<p class="ok">你已加入這一團。</p>
<form method="post" action="/recruit/leave">
<input type="hidden" name="id" value="{r['id']}">
<button type="submit" class="ghost">退出這一團</button></form>"""
        elif full:
            join_form = ""
        elif user:
            join_form = f"""
<form method="post" action="/recruit/join">
<input type="hidden" name="id" value="{r['id']}">
<button type="submit">以「{html.escape(user['nickname'])}」加入這一團</button></form>"""
        else:
            join_form = '<p class="muted"><a href="#account" onclick="openAuth(\'login\')">先登入或註冊</a>，就能加入這一團。</p>'
        cards.append(f"""
<div class="card"><h2>{html.escape(r['title'])}</h2>
<p>{html.escape(r['store'])}<br>{r['date']} {r['start']} 開始，打 {('%g' % r['hours']) if r.get('hours') else '?'} 小時（到 {r['end']}）<br>
主揪：{html.escape(r['host'])}　{status}（{len(joined)}/{need}）<br>
已加入：{members}</p>
<p>{html.escape(r['note'])}</p>{join_form}
</div>""")
    pre = prefill or {}
    day_value = pre.get("date") or (date.today() + timedelta(days=1)).isoformat()
    store_value = html.escape(pre.get("store", ""), quote=True)
    start_value = html.escape(pre.get("start", "19:00"), quote=True)
    hours_value = html.escape(str(pre.get("hours", "4")), quote=True)
    hint = (f'<p class="ok">已幫你填好「{store_value}」與查詢時段，填標題就能發起。</p>'
            if store_value else "")
    if user:
        my = [r for r in items if r.get("host_account") == user["account"]
              or any(_member_account(m) == user["account"] for m in r["joined"])]
        my_groups = ("<h2>我的團</h2>" + "".join(
            f'<div class="card"><p><b>{html.escape(r["title"])}</b>（'
            f'{"我發起" if r.get("host_account") == user["account"] else "我加入"}）<br>'
            f'{html.escape(r["store"])}・{r["date"]} {r["start"]} 開始，打 '
            f'{("%g" % r["hours"]) if r.get("hours") else "?"} 小時・'
            f'已加入 {len(r["joined"])}/{r["need"]} 人'
            f'{"・<b>已滿團成立 🎉</b>" if len(r["joined"]) >= r["need"] else ""}</p></div>' for r in my)
            if my else '<h2>我的團</h2><p class="muted">你還沒有發起或加入任何團。</p>')
        create_form = f'''<form method="post" action="/recruit">'''
    else:
        my_groups = ""
        create_form = ('<div class="card"><p><a href="#account" onclick="openAuth(\'login\')"><b>先登入或註冊</b></a>'
                       '，就能發起招募；查詢包廂不用登入。</p></div>'
                       '<form method="post" action="/recruit" style="display:none">')
    return f"""
<section id="recruit"><h1>約人招募</h1>
{message}{hint}
{my_groups}
<div class="card"><details class="recruit-toggle"{" open" if store_value else ""}><summary><span class="toggle-label">發起招募</span><span class="toggle-icon">⌄</span></summary>
{create_form}
<label>招募標題</label><input name="title" maxlength="40" required placeholder="例如：麻將三缺一">
<label>地點（分店或地點）</label><input name="store" maxlength="40" required value="{store_value}" placeholder="例如：IN FUN新竹店">
<div class="row"><div><label>日期</label><input type="date" name="date" value="{day_value}" required></div>
<div><label>還缺幾人</label><select name="need"><option value="1" selected>1 人</option><option value="2">2 人</option><option value="3">3 人</option></select></div></div>
<div class="row"><div><label>開始</label>{time_select(start_value)}</div>
<div><label>幾小</label>{hours_select(hours_value)}</div></div>
<label>備註（選填）</label><textarea name="note" maxlength="200" rows="2"
placeholder="例如：新手友善、費用平分、請自備飲料"></textarea>
<button type="submit">發起招募</button></form></details></div>
<h2>目前招募中</h2>
{''.join(cards) or '<p class="muted">目前沒有招募中的團，當第一個主揪吧。</p>'}
</section>"""


def recruit_page(message="", user=None):  # 招募已併入查詢頁，舊 /recruit 連結也回到同一頁
    return render(message=message, user=user)


NEED_LOGIN = ('<div class="card"><p class="unknown">請先<a href="#account" onclick="openAuth(\'login\')">登入或註冊</a>'
              '，再發起或加入招募。</p></div>')


def create_recruit(form, user=None):
    if not user:
        return recruit_page(NEED_LOGIN)
    title, store, host = form.get("title", ""), form.get("store", ""), user["nickname"]
    if not title or not store:
        return recruit_page('<div class="card"><p class="unknown">標題和地點都要填。</p></div>', user)
    day = date.fromisoformat(form["date"])
    if day < date.today():
        return recruit_page('<div class="card"><p class="unknown">日期不能是過去。</p></div>', user)
    need = max(1, min(3, int(form.get("need", 1))))
    hours = max(1, min(12, round(float(form.get("hours", 4)))))
    start_dt = datetime.combine(day, datetime.strptime(form.get("start", "19:00"), "%H:%M").time())
    end_text = (start_dt + timedelta(hours=hours)).strftime("%H:%M")
    token = secrets.token_hex(3)
    item = {"id": secrets.token_hex(4), "title": title[:40], "store": store[:40],
            "date": day.isoformat(), "start": form.get("start", "19:00"),
            "hours": hours, "end": end_text, "need": need, "host": host[:20],
            "note": form.get("note", "")[:200], "joined": [], "token": token,
            "host_account": user["account"],
            "created": datetime.now().isoformat(timespec="seconds")}
    with _lock:
        items = load_recruits()
        dup = any(r.get("host_account") == user["account"] and r["title"] == item["title"]
                  and r["store"] == item["store"] and r["date"] == item["date"]
                  and r["start"] == item["start"] for r in items)
        if dup:
            return recruit_page(
                '<div class="card"><p class="unknown">你已經發起過同一團了，沒有重複建立。</p></div>', user)
        items.append(item)
        save_recruits(items)
    return recruit_page(
        '<div class="card"><p class="ok">招募已發起！</p>'
        '<p>在下方「我的團」可以查看，取消時直接按「取消這一團」即可。</p></div>', user)


def join_recruit(form, user=None):
    if not user:
        return recruit_page(NEED_LOGIN)
    with _lock:
        items = load_recruits()
        for r in items:
            if r["id"] == form.get("id"):
                if r.get("host_account") == user["account"]:
                    return recruit_page('<div class="card"><p class="unknown">你是這一團的主揪。</p></div>', user)
                if any(_member_account(m) == user["account"] for m in r["joined"]):
                    return recruit_page('<div class="card"><p class="unknown">你已經加入這一團了。</p></div>', user)
                if len(r["joined"]) >= r["need"]:
                    return recruit_page('<div class="card"><p class="unknown">這一團已經滿了。</p></div>', user)
                r["joined"].append({"account": user["account"], "nickname": user["nickname"]})
                save_recruits(items)
                full = len(r["joined"]) >= r["need"]
                msg = "加入成功，這一團滿團了！" if full else "加入成功！"
                return recruit_page(f'<div class="card"><p class="ok">{msg}</p></div>', user)
    return recruit_page('<div class="card"><p class="unknown">找不到這一團，可能已被取消。</p></div>', user)


def leave_recruit(form, user=None):
    if not user:
        return recruit_page(NEED_LOGIN)
    with _lock:
        items = load_recruits()
        for r in items:
            if r["id"] == form.get("id"):
                before = len(r["joined"])
                r["joined"] = [m for m in r["joined"] if _member_account(m) != user["account"]]
                if len(r["joined"]) == before:
                    return recruit_page('<div class="card"><p class="unknown">你不在這一團裡。</p></div>', user)
                save_recruits(items)
                return recruit_page('<div class="card"><p class="ok">已退出這一團。</p></div>', user)
    return recruit_page('<div class="card"><p class="unknown">找不到這一團。</p></div>', user)


def cancel_recruit(form, user=None):
    with _lock:
        items = load_recruits()
        kept = []
        removed = False
        for r in items:
            own = bool(user) and r.get("host_account") == user["account"]
            if r["id"] == form.get("id") and own:
                removed = True
                continue
            kept.append(r)
        if not removed:
            return recruit_page(
                '<div class="card"><p class="unknown">只有主揪能取消這一團。</p></div>', user)
        save_recruits(kept)
    return recruit_page('<div class="card"><p class="ok">招募已取消。</p></div>', user)


def book_page(q):  # 訂購步驟頁：官網「請登入會員」不跳轉，所以先在這裡給登入入口
    room, store, day = q.get("room", ""), q.get("store", ""), q.get("date", "")
    start, hours = q.get("start", "19:00"), q.get("hours", "4")
    if not (room.isdigit() and store.isdigit() and len(day) == 10):
        return render('<div class="card"><p class="unknown">訂購連結不完整，請回查詢頁重新查詢。</p></div>')
    order = core.BOOK.format(room=room, store=store, date=day)
    body = f"""<div class="card"><h2>訂購步驟</h2>
    <p>{html.escape(q.get('store_name', ''))}・{html.escape(q.get('room_name', ''))}<br>
    {html.escape(day)} {html.escape(start)} 開始，打 {html.escape(hours)} 小時</p>
    <p><b>第 1 步：先登入會員</b>（官網不會自動跳登入頁；已登入可跳過）<br>
    <a class="btn" href="{core.LOGIN}" target="_blank" rel="noopener">前往會員登入</a></p>
    <p><b>第 2 步：進官網訂購頁</b>（日期已帶入，開始時間選 {html.escape(start)}、時長選 {html.escape(hours)} 小時）<br>
    <a class="btn" href="{order}" target="_blank" rel="noopener">前往訂購付款</a></p>
    <p class="muted">若官網跳「請登入會員」又不轉頁，回到本頁點第 1 步登入，登入完再點第 2 步即可。</p></div>"""
    return render(body)


class Handler(BaseHTTPRequestHandler):
    def send_html(self, body, cookie=None):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for c in ([cookie] if isinstance(cookie, str) else cookie or []):
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(data)

    def send_redirect(self, location, cookie=None):
        self.send_response(303)
        self.send_header("Location", location)
        for c in ([cookie] if isinstance(cookie, str) else cookie or []):
            self.send_header("Set-Cookie", c)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def flash_cookie(self, text, kind="ok"):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return (f"flash={kind}|{quote(text)}; Path=/; HttpOnly; SameSite=Lax; "
                f"Max-Age=60{secure}")

    def redirect_flash(self, text, kind="ok", loc="/#recruit", cookie=None):
        cookies = [self.flash_cookie(text, kind)]
        if cookie:
            cookies.append(cookie)
        return self.send_redirect(loc, cookie=cookies)

    def redirect_msg(self, page_html, cookie=None):
        # POST 後轉址到 GET 頁面，重新整理不會重送表單（PRG）；訊息放一次性 cookie，不進網址
        import re as _re
        m = _re.search(r'<p class="(ok|unknown)">(.*?)</p>', page_html, _re.S)
        text = _re.sub(r'<[^>]+>', '', m.group(2)).strip() if m else "完成"
        kind = m.group(1) if m else "ok"
        return self.redirect_flash(text, kind, cookie=cookie)

    def session_cookie(self, token):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        if token:
            return (f"session={token}; Path=/; HttpOnly; SameSite=Lax; "
                    f"Max-Age={SESSION_DAYS * 86400}{secure}")
        return f"session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0{secure}"

    def do_GET(self):
        if urlparse(self.path).path in ("/favicon.png", "/favicon.ico"):
            try:
                data = Path(__file__).with_name("favicon.png").read_bytes()
            except OSError:
                return self.send_html(render())
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
            return
        query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if urlparse(self.path).path == "/book":
            return self.send_html(book_page(query))
        prefill = {k: query[k] for k in ("store", "date", "start", "hours") if query.get(k)}
        user = user_from_cookie(self.headers.get("Cookie"))
        message, clear_flash = "", None
        for part in (self.headers.get("Cookie") or "").split(";"):
            if part.strip().startswith("flash="):
                from urllib.parse import unquote as _uq
                raw = _uq(part.strip()[6:])
                kind, _, text = raw.partition("|")
                kind = "ok" if kind == "ok" else "unknown"
                message = (f'<div class="card"><p class="{kind}">'
                           f'{html.escape(text[:120])}</p></div>')
                clear_flash = "flash=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
        if query.get("location") or (query.get("lat") and query.get("lng")):
            form = dict(query)
            if form.get("start_hour") is not None:
                try:
                    form["start"] = (f"{max(0, min(23, int(form['start_hour']))):02d}:"
                                     f"{max(0, min(59, int(form.get('start_minute', 0)))):02d}")
                except ValueError:
                    form["start"] = "19:00"
            try:
                results = search(form, user)
            except Exception as e:
                results = f'<div class="card"><p class="unknown">查詢失敗：{html.escape(str(e))}</p></div>'
            return self.send_html(render(results, form, message=message, user=user), cookie=clear_flash)
        self.send_html(render(message=message, prefill=prefill or None, user=user), cookie=clear_flash)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = parse_qs(self.rfile.read(length).decode("utf-8"))
        form = {k: v[0].strip() for k, v in raw.items()}
        if form.get("start_hour") is not None:  # 24 小時制下拉選單組回 HH:MM
            try:
                form["start"] = (f"{max(0, min(23, int(form['start_hour']))):02d}:"
                                 f"{max(0, min(59, int(form.get('start_minute', 0)))):02d}")
            except ValueError:
                form["start"] = "19:00"
        path = urlparse(self.path).path
        user = user_from_cookie(self.headers.get("Cookie"))
        try:
            if path in ("/register", "/login"):
                user, token, err = (register_user(form) if path == "/register"
                                    else login_user(form))
                if err:
                    return self.redirect_flash(err, "unknown", "/?login=1")
                nxt = form.get("next", "")
                if nxt.startswith("/") and not nxt.startswith("//"):
                    return self.send_redirect(nxt, cookie=self.session_cookie(token))
                return self.redirect_flash(
                    '歡迎，' + user['nickname'] + '！已登入，可以發起或加入招募了。',
                    "ok", "/#recruit", cookie=self.session_cookie(token))
            if path == "/logout":
                logout_user(self.headers.get("Cookie"))
                return self.redirect_flash('已登出。', "ok", "/",
                                          cookie=self.session_cookie(None))
            if path == "/recruit":
                return self.redirect_msg(create_recruit(form, user))
            if path == "/recruit/join":
                return self.redirect_msg(join_recruit(form, user))
            if path == "/recruit/leave":
                return self.redirect_msg(leave_recruit(form, user))
            if path == "/recruit/cancel":
                return self.redirect_msg(cancel_recruit(form, user))
            results = search(form, user)
        except Exception as e:
            if path.startswith("/recruit") or path in ("/register", "/login", "/logout"):
                return self.send_html(recruit_page(
                    f'<div class="card"><p class="unknown">操作失敗：{html.escape(str(e))}</p></div>', user))
            results = f'<div class="card"><p class="unknown">查詢失敗：{html.escape(str(e))}</p></div>'
        self.send_html(render(results, form, user=user))

    def log_message(self, *args):  # 保持主控台乾淨
        pass


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"ONE桌遊查詢網站啟動：http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
