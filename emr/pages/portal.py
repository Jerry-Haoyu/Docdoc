"""Main portal (doctor's Mac). Left: today's patients and data (近 [n] 周; two pages, < >), settings / 文档. Right: patient search, nurse station."""
import json
from collections import Counter
from datetime import date, datetime, timedelta
from math import cos, pi, sin

from ..db import SITES, db, one, setting, state
from ..search import match
from ..ui import age, esc, page, search_box, tag
from . import photo
from .nurse import iv_lines, iv_queue, who


def since(weeks):  # the data panel's window (近 [weeks] 周): visits from the last 7 × weeks days, today included,
    # and nothing after today (a clock once set ahead): the weekly chart has no slot for it
    return (f"NOT deleted AND date(created) > date('now', 'localtime', '-{7 * int(weeks)} days') "
            f"AND date(created) <= date('now', 'localtime')")


def pie(title, column, items, weeks):  # visits by visit.<column>; values not in items (typed in) count as 其他. data-tip: shown under the mouse, see app.js
    names = dict(items)
    n = Counter(v if v in names else "其他" for v, in db.execute(f"SELECT {column} FROM visit WHERE {since(weeks)}"))
    total, at, slices, legend = sum(n.values()) or 1, 0, "", ""
    point = lambda share: f"{60 + 60 * sin(2 * pi * share):.2f} {60 - 60 * cos(2 * pi * share):.2f}"  # on the edge, clockwise from the top
    for label, color in items:
        share = n[label] / total
        tip = f'data-tip="{label}：{share:.1%}（{n[label]} 次）"'
        if share == 1:  # an arc all the way round would be none
            slices += f'<circle {tip} cx=60 cy=60 r=60 fill="{color}" />'
        elif share:
            slices += f'<path {tip} fill="{color}" d="M60 60L{point(at)}A60 60 0 {int(share > .5)} 1 {point(at + share)}Z" />'
        legend += f'<span {tip}><b style="color:{color}">●</b> {label} {share:.0%}</span>'
        at += share
    return f'<div class=piebox><small>{title}</small><svg class=pie viewBox="0 0 120 120">{slices or "<circle cx=60 cy=60 r=60 fill=#e5e7eb />"}</svg>' \
           f'<div class=legend>{legend}</div></div>'


def weekly(weeks):  # line chart: visits per week, oldest week first
    today = date.today()
    new, old = [0] * weeks, [0] * weeks  # visits per week; "new" = the patient's first visit ever
    for day, first in db.execute(f"""SELECT date(created), created = (SELECT MIN(created) FROM visit
                                     WHERE patient_id = v.patient_id AND NOT deleted) FROM visit v WHERE {since(weeks)}"""):
        (new if first else old)[weeks - 1 - (today - date.fromisoformat(day)).days // 7] += 1
    series = {"新病人": ("#3b82f6", new), "老病人": ("#22c55e", old), "总共": ("#6b7280", [a + b for a, b in zip(new, old)])}
    top = max(series["总共"][1]) or 1

    dx = 280 / max(weeks - 1, 1)  # the weeks spread over x = 0..280

    def points(vals):  # y = 100 (zero) .. 0 (top)
        return " ".join(f"{k * dx:.1f},{100 - v * 100 / top:.0f}" for k, v in enumerate(vals))
    lines = "".join(f'<polyline fill=none stroke="{c}" stroke-width=2 points="{points(v)}"/>' for c, v in series.values())
    hover = ""  # a strip per week, for the mouse: its numbers, and dots on the lines
    for k in range(weeks):
        end = today - timedelta(7 * (weeks - 1 - k))
        start, dots = end - timedelta(6), "".join(f'<circle cx={k * dx:.1f} cy={100 - v[k] * 100 / top:.0f} r=3 fill="{c}" />' for c, v in series.values())
        hover += f'''<g data-tip="{start.month}/{start.day}–{end.month}/{end.day}：{"，".join(f"{name} {v[k]}" for name, (_, v) in series.items())}"><rect x={(k - .5) * dx:.1f} y=-8 width={dx:.1f} height=124 fill=transparent />{dots}</g>'''
    every = -(-weeks // 8)  # at most about 8 dates under the chart, counted back from this week
    days = {k: today - timedelta(7 * (weeks - 1 - k)) for k in range(weeks) if (weeks - 1 - k) % every == 0}
    ticks = "".join(f'<text x={k * dx:.1f} y=114>{d.month}/{d.day}</text>' for k, d in days.items())  # not %-m: no such thing on Windows
    key = " ".join(f'<span style="color:{c}">━</span> {n}' for n, (c, _) in series.items())
    svg = f'<svg viewBox="-22 -8 314 128" font-size=9 text-anchor=middle><line x1=0 y1=100 x2=280 y2=100 stroke=#ccc />' \
          f'<text x=-12 y=4>{top}</text><text x=-12 y=100>0</text>{lines}{ticks}{hover}</svg>'
    return f'<div class=weekly><small>{key}</small>{svg}</div>'


def bars(title, labels, counts, ticks, step, missing):
    """Bar chart of a distribution: one bar per label, as high as its share of the people counted (hover: the numbers)."""
    total = sum(counts)
    top = max(counts) / total if total else 1  # the highest bar fills the chart
    w, h = step * len(labels), 160
    marks = "".join(f'<g data-tip="{label}：{n / total:.1%}（{n} 人）"><rect x={k * step} y=0 width={step} height={h} fill=transparent />'
                    f'<rect class=bar x={k * step + step * .1:.1f} y={h - n * h / total / top:.1f} width={step * .8:.1f} height={n * h / total / top:.1f} /></g>'
                    for k, (label, n) in enumerate(zip(labels, counts)) if n)
    axis = "".join(f"<text x={(k + .5) * step:.1f} y={h + 13}>{text}</text>" for k, text in ticks)
    scale = f"<text x=-4 y=4 text-anchor=end>{top * 100:.3g}%</text><text x=-4 y={h} text-anchor=end>0%</text>" if total else f"<text x={w / 2} y={h / 2}>暂无数据</text>"
    return (f'<div><small>{title}（{total} 人{f"，另 {missing} 人未填写" if missing else ""}）</small>'
            f'<svg viewBox="-32 -8 {w + 44} {h + 26}" font-size=10 text-anchor=middle><path d="M0 0H{w}M0 {h // 2}H{w}" stroke=#e5e7eb />'
            f'{marks}<path d="M0 {h}H{w}" stroke=#9ca3af />{scale}{axis}</svg></div>')


def people(weeks):  # in the data panel, under pie() and weekly(): 年龄 and 性别 of the patients seen in the window, each counted once
    seen = db.execute(f"SELECT dob, sex FROM patient WHERE NOT deleted AND id IN (SELECT patient_id FROM visit WHERE {since(weeks)})").fetchall()
    ages = Counter(min(max(age(dob), 0), 100) // 5 for dob, _ in seen if dob)  # 5 years a bar: 0–4, 5–9 ... 95–99, 100 and over
    sexes = Counter(sex for _, sex in seen)
    return bars("年龄分布 · 概率", [f"{5 * k}–{5 * k + 4} 岁" for k in range(20)] + ["100 岁及以上"], [ages[k] for k in range(21)],
                [(k - .5, 5 * k) for k in range(0, 21, 2)], 24,  # - .5: under the left edge of its bar
                len(seen) - sum(ages.values())) + \
        bars("性别分布 · 概率", ["男", "女"], [sexes["男"], sexes["女"]],
             [(k, f"{x} {sexes[x] / (sexes['男'] + sexes['女'] or 1):.0%}") for k, x in enumerate("男女")], 60, len(seen) - sexes["男"] - sexes["女"])


# When a patient is expected back to pay, see comeback()
FLOW = 3  # ml a minute, about 60 drops; until 设置 says otherwise
BOTTLE = 250  # ml, of a bottle whose volume is left to the nurse (默认)
EXTRA = 5  # minutes on top
NEAR = timedelta(minutes=15)  # either side of that time: it is only a guess, so all within this half hour rank alike


def comeback(vid, done):  # done: when the nurse started the IV; + volume / flow + EXTRA. None: no IV running
    ml, = db.execute("""SELECT SUM(COALESCE(rx.fluid_ml, ?)) FROM rx JOIN drug d ON d.id = rx.drug_id
        WHERE rx.visit_id=? AND d.route = 1 AND rx.bottle IS NULL""", (BOTTLE, vid)).fetchone()  # bottle: a further drug in another one's bottle
    if done and ml:
        return datetime.fromisoformat(done) + timedelta(minutes=ml / float(setting("iv_flow") or FLOW) + EXTRA)


def waiting():
    """The data panel's first page, 未结账: today's patients who have not paid, each with their number of the day. First those whose IV runs: all
    expected back within NEAR of now, by number; the rest the nearer to now (before or after alike) the higher. Then the others by number, 已关闭 last: both without a time."""
    with db:  # numbers from 1 every day, in the order of the day's first 病史; once given, a patient keeps it for the day
        db.execute("""INSERT INTO ticket(day, number, patient_id) SELECT date('now', 'localtime'),
            (SELECT COALESCE(MAX(number), 0) FROM ticket WHERE day = date('now', 'localtime')) + ROW_NUMBER() OVER (ORDER BY MIN(v.id)), v.patient_id
            FROM visit v JOIN patient p ON p.id = v.patient_id WHERE date(v.created) = date('now', 'localtime') AND NOT v.deleted AND NOT p.deleted
            AND v.patient_id NOT IN (SELECT patient_id FROM ticket WHERE day = date('now', 'localtime')) GROUP BY v.patient_id""")
    rows, now = [], datetime.now()
    for *who, vid, sent, done, paid, edited in db.execute("""SELECT t.number, p.id, p.name, p.sex, p.dob, v.id, v.iv_sent, v.iv_done, v.paid, COALESCE(v.edited, v.created)
        FROM ticket t JOIN patient p ON p.id = t.patient_id JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id AND paid IS NULL
            AND NOT deleted AND date(created) = t.day ORDER BY created DESC, id DESC LIMIT 1)
        WHERE t.day = date('now', 'localtime') AND NOT p.deleted ORDER BY t.number""").fetchall():
        closed = state(sent, done, paid, edited) == 4
        due = comeback(vid, done)
        rows.append(((0, max(abs(now - due), NEAR), who[0]) if due else (1 + closed, who[0]), (*who, vid, due, sent, done, paid, edited)))
    return [row for _, row in sorted(rows, key=lambda x: x[0])]


def settled():  # today's patients with nothing left to pay, the last one to pay first: as waiting(), without the time
    return db.execute("""SELECT t.number, p.id, p.name, p.sex, p.dob, v.id, NULL, v.iv_sent, v.iv_done, v.paid, COALESCE(v.edited, v.created)
        FROM ticket t JOIN patient p ON p.id = t.patient_id JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id
            AND NOT deleted AND date(created) = t.day ORDER BY paid IS NOT NULL, paid DESC, id DESC LIMIT 1)
        WHERE t.day = date('now', 'localtime') AND NOT p.deleted AND v.paid IS NOT NULL ORDER BY v.paid DESC, v.id DESC""").fetchall()


def queue(q=None):  # GET /queue: 已结账 (one line, scrolled sideways) and 未结账 as HTML; app.js asks every 5 minutes. data-due: ranked, the tabs come in this order; data-open: a tab closes once it is no longer.
    # Every 未结账 is in it, for the tabs; style.css shows the first 15
    unpaid, paid = waiting(), settled()  # in this order: waiting() gives the numbers
    cards = lambda rows, none: "".join(f'''<a class=ticket data-id={i}{" data-due" if due else ""}{" data-open" if not st[2] and state(*st) != 4 else ""} href="/p?id={i}&v={v}"><b>{k}</b> <span>{esc(n)}</span> <small>{esc(sex or "")} {f"{age(dob)}岁" if dob else ""}</small> {tag(state(*st))}</a>'''
                                       for k, i, n, sex, dob, v, due, *st in rows) or f"<small>{none}</small>"
    return f'''<h4>已结账 <small>{len(paid)} 人</small></h4><div class=paid>{cards(paid, "今天还没有人结账")}</div>
        <h4>未结账 <small>{len(unpaid)} 人</small></h4><div class=unpaid>{cards(unpaid, "今天没有未结账的病人")}</div>'''


def find_patients(q):  # GET /patients?q=: the search beside the tabs: table rows, the best 8
    ids = json.loads(match({"kind": "patients", "q": q["q"]})[0])[:8] if q.get("q", "").strip() else []
    rows = [one("SELECT id, name, sex, dob, phone FROM patient WHERE id=?", (i,)) for i in ids]
    return "".join(f'''<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a> <small>{esc(sex or "")} {f"{age(dob)}岁" if dob else ""} {esc(phone or "")}</small>''' for i, n, sex, dob, phone in rows)


def portal(q):  # ?weeks=: the data panel's window, remembered for next time; ?page=2: its charts (kept when weeks changes)
    if "weeks" in q:
        if not 1 <= int(q["weeks"]) <= 520:
            raise ValueError("近几周：1–520")
        with db:
            db.execute("INSERT OR REPLACE INTO setting VALUES('data_weeks', ?)", (str(int(q["weeks"])),))
    weeks, at = int(setting("data_weeks") or 8), 2 if q.get("page") == "2" else 1
    total_patients, total_visits = db.execute("""SELECT (SELECT COUNT(*) FROM patient WHERE NOT deleted),
        (SELECT COUNT(*) FROM visit WHERE NOT deleted)""").fetchone()
    photo.open_visit = None  # no 病史 on screen: the phone shows 请先在电脑上打开一个病史
    patients = db.execute("""SELECT p.id, p.name, p.sex, p.dob, v.created, v.iv_sent, v.iv_done, v.paid, COALESCE(v.edited, v.created) FROM patient p
        LEFT JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id AND NOT deleted ORDER BY created DESC, id DESC LIMIT 1)
        WHERE NOT p.deleted ORDER BY v.created IS NOT NULL, v.created DESC""")
    prows = "".join(f'<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a><td>{age(dob)}<td>{esc(sex or "")}'
                    f'<td>{(c or "")[:10]}<td>{tag(state(*st)) if c else ""}' for i, n, sex, dob, c, *st in patients)
    return page(f'''<div class=portal><div class=col>
<div class="block data" data-page={at}><h3><span class=today>今日病人</span><span class=stats>数据</span> <form class=inline><small>近 <input class=weeks name=weeks type=number min=1 max=520 required value={weeks}
    onchange="this.form.requestSubmit()"> 周</small><input type=hidden name=page value={at}></form></h3>
  <div class=pages><div class=queue{"" if at == 1 else " hidden"}>{queue()}</div>
  <div{"" if at == 2 else " hidden"}><div class=charts>{pie("疾病定位", "site", SITES, weeks)}{weekly(weeks)}</div><div class="charts people">{people(weeks)}</div></div></div>
  <div class=totals>病人总数 <b>{total_patients}</b>　病史总数 <b>{total_visits}</b>　<button class=gray onclick="turn(this, -1)" title="上一页" aria-label="上一页"{" disabled" if at == 1 else ""}>&lt;</button>
    <button class=gray onclick="turn(this, 1)" title="下一页" aria-label="下一页"{" disabled" if at == 2 else ""}>&gt;</button></div></div>
<div class=tiles><a class="block tile" href="/settings">⚙️ 设置</a><span class="block tile off" title="还没有内容">📖 文档</span></div>
</div><div class=col>
<div class=block>{search_box("patients", "prows", "病人：姓名 / 拼音 / 首字母 / 电话")}
  <div class=scroll><table><thead><tr><th>姓名<th>年纪<th>性别<th>上次到访时间<th>状态</thead><tbody id=prows>{prows}</tbody>
  <tfoot><tr><td colspan=5><a class=addnew href="/p" onclick="newPatient(this)">未找到？点击添加新病人</a></tfoot></table></div></div>
<div class=block><h3>护士站 💉</h3><iframe src="/station"></iframe></div>
</div></div>''')


def station(q):  # nurse-station block inside the portal (an iframe, so it refreshes without wiping the search boxes)
    cards = "".join(f'''<div class="card wait head{" skin" if skin else ""}"><a target=_top href="/p?id={pid}&v={vid}">{who(pid, n, *rest)}{"等待皮试" if skin else "等待注射"}（已等{m}m）
        {iv_lines(vid)}</a><a target=_top href="/p?id={pid}&v={vid}&edit=1"><button>编辑</button></a></div>''' for vid, pid, n, m, skin, *rest in iv_queue())
    return page("<body class=bare>" + (cards or "<small>暂无等待注射的病人</small>"), refresh=True)
