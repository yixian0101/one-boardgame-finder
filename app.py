#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ONE桌遊查詢網站版：python app.py 後開 http://localhost:8000
部署到 Render 等平台時，平台會用環境變數 PORT 指定埠號。
Google Maps API Key 放在平台的環境變數 GOOGLE_MAPS_API_KEY，不要寫進程式碼。
"""
import html
import json
import os
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import main as core  # 重用 CLI 的 API 查詢、距離、路程時間邏輯

STYLE = """
body{font-family:system-ui,"Microsoft JhengHei",sans-serif;margin:0;background:#f4f6f8;color:#1c2733}
main{max-width:760px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px} form,.card{background:#fff;border-radius:14px;padding:16px;margin:14px 0;
box-shadow:0 1px 6px rgba(0,0,0,.08)}
label{display:block;margin:12px 0 4px;font-weight:600}
input,select,textarea{width:100%;box-sizing:border-box;padding:10px;border:1px solid #cbd5e1;border-radius:8px;font-size:16px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
button{width:100%;margin-top:16px;padding:12px;border:0;border-radius:10px;background:#0f766e;
color:#fff;font-size:17px;font-weight:700;cursor:pointer}
button.ghost{background:#e2e8f0;color:#1c2733}
.badge{display:inline-block;background:#fef3c7;color:#92400e;border:1px solid #f59e0b;border-radius:999px;padding:2px 10px;font-weight:700;font-size:14px}
a.btn{display:inline-block;background:#b45309;color:#fff;border-radius:8px;padding:6px 14px;text-decoration:none;font-weight:700}
.ok{color:#15803d;font-weight:700} .no{color:#b91c1c;font-weight:700} .unknown{color:#b45309;font-weight:700}
li{margin:5px 0} a{color:#0f766e} .muted{color:#64748b;font-size:14px}
"""

PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ONE桌遊智慧定位與場地預約自動查詢</title>
<style>{STYLE}</style></head><body><main>
<h1>ONE桌遊智慧定位與場地預約自動查詢</h1>
<p class="muted">輸入位置與想預約的日期時段，自動找最近分店並查包廂空位。只查詢，不訂位。</p>
<p><a href="#recruit"><b>約人招募在下方：發起或加入一團 ↓</b></a></p>
<form method="post" action="/search">
<label>你的位置（地址或地標）</label>
<input name="location" value="{location}" placeholder="例如：新竹火車站">
<button type="button" class="ghost" onclick="locate()">用目前定位</button>
<input type="hidden" name="lat" id="lat" value="{lat}">
<input type="hidden" name="lng" id="lng" value="{lng}">
<p class="muted" id="locmsg">{locmsg}</p>
<div class="row"><div><label>日期</label><input type="date" name="date" value="{day}" required></div>
<div><label>顯示幾家最近分店</label>
<select name="top"><option>3</option><option selected>5</option><option>8</option></select></div></div>
<div class="row"><div><label>開始</label><input type="time" name="start" value="{start}" required></div>
<div><label>打幾小時</label><input type="number" name="hours" value="{hours}" min="1" max="12" step="0.5" required></div></div>
<button type="submit">查詢空位</button>
</form>
{results}
{recruit}
<script>
function locate(){{
  if(!navigator.geolocation){{document.getElementById('locmsg').textContent='此瀏覽器不支援定位';return;}}
  navigator.geolocation.getCurrentPosition(function(p){{
    document.getElementById('lat').value=p.coords.latitude;
    document.getElementById('lng').value=p.coords.longitude;
    document.getElementById('locmsg').textContent='已取得目前定位，查詢時會優先使用';
  }},function(){{document.getElementById('locmsg').textContent='定位失敗，請改輸入地址或地標';}});
}}
</script></main></body></html>"""


def render(results="", form=None, message="", prefill=None):
    form = form or {}
    values = {
        "location": html.escape(form.get("location", ""), quote=True),
        "lat": html.escape(form.get("lat", ""), quote=True),
        "lng": html.escape(form.get("lng", ""), quote=True),
        "locmsg": "已取得目前定位，查詢時會優先使用" if form.get("lat") else "",
        "day": form.get("date") or (date.today() + timedelta(days=1)).isoformat(),
        "start": form.get("start", "19:00"), "hours": form.get("hours", "4"),
        "results": results, "STYLE": STYLE,
        "recruit": recruit_section(message, prefill),
    }
    return PAGE.format(**values)


def search(form):
    day = date.fromisoformat(form["date"])
    hours = max(0.5, min(12, float(form.get("hours", 4))))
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
    top = max(1, min(8, int(form.get("top", 5))))
    cand = [dict(s) for s in stores if not s["preparing"] and s["lat"] is not None]
    for s in cand:
        s["straight_km"] = core.haversine(origin[0], origin[1], s["lat"], s["lng"])
    cand = sorted(cand, key=lambda s: s["straight_km"])[: max(top, 8)]
    used_routes = core.fill_routes(origin, cand, "driving")
    cards = []
    if not used_routes:
        cards.append('<p class="muted">未設定 Google Maps API Key，距離為直線距離。</p>')
    for s in cand[:top]:
        try:
            rooms, err = core.check_store_api(s, day, want)
        except Exception as e:  # API 暫時失敗時顯示原因，不讓整頁掛掉
            rooms, err = {}, f"API 查詢失敗：{e}"
        time.sleep(0.3)
        dist = (f"路程約 {s['route_km']:.1f} km、預估 {s['route_min']:.0f} 分鐘"
                if s.get("route_km") is not None and s.get("route_min") is not None
                else f"直線距離約 {s['straight_km']:.1f} km")
        states = [v[0] for v in rooms.values() if v[0] is not None]
        status = (f'<span class="unknown">無法查詢 — {html.escape(err)}</span>' if err else
                  '<span class="ok">✓ 有可預約包廂</span>' if any(states) else
                  '<span class="no">✗ 該時段皆已被預約</span>' if states else
                  '<span class="unknown">？ 無法判讀，請人工確認</span>')
        def room_li(name, v):
            ok, booked = v[0], v[1]
            room_id = v[2] if len(v) > 2 else None
            book = ""
            if ok and room_id:  # 先到本站訂購步驟頁：登入 -> 官網訂購（官網不自動跳登入）
                hrs = (want[1] - want[0]).total_seconds() / 3600
                url = (f"/book?room={room_id}&store={s['id']}&date={day.isoformat()}"
                       f"&start={quote(form.get('start', '19:00'))}&hours={hrs:g}"
                       f"&store_name={quote(s['name'])}&room_name={quote(name)}")
                book = f' <a class="btn" href="{url}" target="_blank" rel="noopener">直接訂購</a>'
            return (f"<li>{html.escape(name)}："
                    + ('<span class="ok">✓ 可預約</span>' if ok else
                       '<span class="no">✗ 已被預約</span>' if ok is False else
                       '<span class="unknown">？ 待確認</span>')
                    + (f"（已預約：{html.escape(', '.join(booked))}）" if booked else "")
                    + book + "</li>")
        items = "".join(room_li(name, v) for name, v in rooms.items())
        nav = f"https://maps.google.com/?q={s['lat']:.6f},{s['lng']:.6f}"
        here = recruits_for_store(s["name"])  # 這家店目前有人招募嗎
        badge = ""
        if here:
            titles = "、".join(html.escape(r["title"]) for r in here[:3])
            badge = (f'<p><span class="badge">🔥 本店有人招募中（{len(here)} 團）</span> '
                     f'<a href="#recruit">{titles}</a></p>')
        hours = (want[1] - want[0]).total_seconds() / 3600
        recruit_link = (f"/?store={quote(s['name'])}&date={day.isoformat()}"
                        f"&start={form.get('start', '19:00')}&hours={hours:g}#recruit")
        cards.append(
            (f'<div class="card"><h2>{html.escape(s["name"])}</h2>{badge}<p>{dist}<br>'
            f'{html.escape(s["address"])}<br>{status}</p><ul>{items}</ul>')
            + (f'<p class="muted">訂購提示：點「直接訂購」先到訂購步驟頁（未登入先登入，再進官網訂購頁，日期已帶入），'
             f'開始時間選 {form.get("start", "19:00")}、時長選 {hours:g} 小時即可結帳付款；'
             f'未登入會員的話，<a href="{core.LOGIN}" target="_blank" rel="noopener">先點此登入</a>'
             f'再回來點直接訂購。</p>' if any(states) else "")
            + f'<p><a href="{nav}" target="_blank" rel="noopener">導航</a>　'
            f'<a href="{core.DETAIL.format(id=s["id"])}" target="_blank" rel="noopener">預約頁</a>　'
            f'<a href="{core.LOGIN}" target="_blank" rel="noopener">會員登入</a>　'
            f'<a class="btn" href="{recruit_link}">在此店招募</a></p></div>')
    return "".join(cards)


# ---------- 約人招募 ----------
# 招募資料存在 recruits.json；部署到雲端時可用環境變數 RECRUIT_DB 改路徑。
# 注意：Render 免費方案檔案系統是暫時的，重新部署/休眠喚醒後招募可能消失，
# 正式多人使用建議改接資料庫（見 README）。
RECRUIT_DB = Path(os.getenv("RECRUIT_DB", Path(__file__).with_name("recruits.json")))
_lock = threading.Lock()


def load_recruits():
    try:
        return json.loads(RECRUIT_DB.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_recruits(items):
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


def recruit_section(message="", prefill=None):
    items = [r for r in load_recruits() if r["date"] >= date.today().isoformat()]
    items.sort(key=lambda r: (r["date"], r["start"]))
    cards = []
    for r in items:
        joined, need = r["joined"], r["need"]
        full = len(joined) >= need
        status = ('<span class="ok">已滿團</span>' if full
                  else f'<span class="unknown">還缺 {need - len(joined)} 人</span>')
        members = "、".join(html.escape(n) for n in joined) or "尚無"
        join_form = "" if full else f"""
<form method="post" action="/recruit/join">
<input type="hidden" name="id" value="{r['id']}">
<label>你的暱稱</label><input name="name" maxlength="20" required placeholder="例如：小明">
<button type="submit">加入這一團</button></form>"""
        cards.append(f"""
<div class="card"><h2>{html.escape(r['title'])}</h2>
<p>{html.escape(r['store'])}<br>{r['date']} {r['start']} 開始，打 {('%g' % r['hours']) if r.get('hours') else '?'} 小時（到 {r['end']}）<br>
主揪：{html.escape(r['host'])}　{status}（{len(joined)}/{need}）<br>
已加入：{members}</p>
<p>{html.escape(r['note'])}</p>{join_form}
<details><summary class="muted">主揪取消招募</summary>
<form method="post" action="/recruit/cancel">
<input type="hidden" name="id" value="{r['id']}">
<label>管理碼</label><input name="token" required>
<button type="submit" class="ghost">取消這一團</button></form></details></div>""")
    pre = prefill or {}
    day_value = pre.get("date") or (date.today() + timedelta(days=1)).isoformat()
    store_value = html.escape(pre.get("store", ""), quote=True)
    start_value = html.escape(pre.get("start", "19:00"), quote=True)
    hours_value = html.escape(str(pre.get("hours", "4")), quote=True)
    hint = (f'<p class="ok">已幫你填好「{store_value}」與查詢時段，填標題和暱稱就能發起。</p>'
            if store_value else "")
    return f"""
<section id="recruit"><h1>約人招募</h1>
<p class="muted">在這裡發起招募（例如麻將三缺一），別人看到就能按加入。查詢結果的店家旁也有「在此店招募」按鈕。</p>
{message}{hint}
<form method="post" action="/recruit">
<label>招募標題</label><input name="title" maxlength="40" required placeholder="例如：麻將三缺一">
<label>地點（分店或地點）</label><input name="store" maxlength="40" required value="{store_value}" placeholder="例如：IN FUN新竹店">
<div class="row"><div><label>日期</label><input type="date" name="date" value="{day_value}" required></div>
<div><label>還缺幾人</label><input type="number" name="need" value="1" min="1" max="20" required></div></div>
<div class="row"><div><label>開始</label><input type="time" name="start" value="{start_value}" required></div>
<div><label>打幾小時</label><input type="number" name="hours" value="{hours_value}" min="1" max="12" step="0.5" required></div></div>
<label>你的暱稱（主揪）</label><input name="host" maxlength="20" required>
<label>備註（選填）</label><textarea name="note" maxlength="200" rows="2"
placeholder="例如：新手友善、費用平分、請自備飲料"></textarea>
<button type="submit">發起招募</button></form>
<h2>目前招募中</h2>
{''.join(cards) or '<p class="muted">目前沒有招募，當第一個主揪吧。</p>'}
</section>"""


def recruit_page(message=""):  # 招募已併入查詢頁，舊 /recruit 連結也回到同一頁
    return render(message=message)


def create_recruit(form):
    title, store, host = form.get("title", ""), form.get("store", ""), form.get("host", "")
    if not title or not store or not host:
        return recruit_page('<div class="card"><p class="unknown">標題、地點、暱稱都要填。</p></div>')
    day = date.fromisoformat(form["date"])
    if day < date.today():
        return recruit_page('<div class="card"><p class="unknown">日期不能是過去。</p></div>')
    need = max(1, min(20, int(form.get("need", 1))))
    hours = max(0.5, min(12, float(form.get("hours", 4))))
    start_dt = datetime.combine(day, datetime.strptime(form.get("start", "19:00"), "%H:%M").time())
    end_text = (start_dt + timedelta(hours=hours)).strftime("%H:%M")
    token = secrets.token_hex(3)
    item = {"id": secrets.token_hex(4), "title": title[:40], "store": store[:40],
            "date": day.isoformat(), "start": form.get("start", "19:00"),
            "hours": hours, "end": end_text, "need": need, "host": host[:20],
            "note": form.get("note", "")[:200], "joined": [], "token": token,
            "created": datetime.now().isoformat(timespec="seconds")}
    with _lock:
        items = load_recruits()
        items.append(item)
        save_recruits(items)
    return recruit_page(
        f'<div class="card"><p class="ok">招募已發起！</p>'
        f'<p>你的管理碼是 <b>{token}</b>，取消招募時會用到，請先記下來。</p></div>')


def join_recruit(form):
    name = form.get("name", "")[:20]
    if not name:
        return recruit_page('<div class="card"><p class="unknown">請填暱稱。</p></div>')
    with _lock:
        items = load_recruits()
        for r in items:
            if r["id"] == form.get("id"):
                if name == r["host"] or name in r["joined"]:
                    return recruit_page('<div class="card"><p class="unknown">這個暱稱已經在團裡了。</p></div>')
                if len(r["joined"]) >= r["need"]:
                    return recruit_page('<div class="card"><p class="unknown">這一團已經滿了。</p></div>')
                r["joined"].append(name)
                save_recruits(items)
                full = len(r["joined"]) >= r["need"]
                msg = "加入成功，這一團滿團了！" if full else "加入成功！"
                return recruit_page(f'<div class="card"><p class="ok">{msg}</p></div>')
    return recruit_page('<div class="card"><p class="unknown">找不到這一團，可能已被取消。</p></div>')


def cancel_recruit(form):
    with _lock:
        items = load_recruits()
        kept = [r for r in items
                if not (r["id"] == form.get("id") and secrets.compare_digest(r["token"], form.get("token", "")))]
        if len(kept) == len(items):
            return recruit_page('<div class="card"><p class="unknown">管理碼不正確，或這一團已不存在。</p></div>')
        save_recruits(kept)
    return recruit_page('<div class="card"><p class="ok">招募已取消。</p></div>')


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
    def send_html(self, body):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if urlparse(self.path).path == "/book":
            return self.send_html(book_page(query))
        prefill = {k: query[k] for k in ("store", "date", "start", "hours") if query.get(k)}
        self.send_html(render(prefill=prefill or None))

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = parse_qs(self.rfile.read(length).decode("utf-8"))
        form = {k: v[0].strip() for k, v in raw.items()}
        path = urlparse(self.path).path
        try:
            if path == "/recruit":
                return self.send_html(create_recruit(form))
            if path == "/recruit/join":
                return self.send_html(join_recruit(form))
            if path == "/recruit/cancel":
                return self.send_html(cancel_recruit(form))
            results = search(form)
        except Exception as e:
            if path.startswith("/recruit"):
                return self.send_html(recruit_page(
                    f'<div class="card"><p class="unknown">操作失敗：{html.escape(str(e))}</p></div>'))
            results = f'<div class="card"><p class="unknown">查詢失敗：{html.escape(str(e))}</p></div>'
        self.send_html(render(results, form))

    def log_message(self, *args):  # 保持主控台乾淨
        pass


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"ONE桌遊查詢網站啟動：http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
