"""Main portal (doctor's Mac). Left: data (近 [n] 周; two pages, ‹ ›), drugs and 联合用药, settings / 文档. Right: patient search, nurse station."""
import json
from collections import Counter
from datetime import date, datetime, timedelta

from ..db import SITES, db, one, setting, state
from ..search import match
from ..ui import age, esc, num, page, search_box, tag
from .combo import combos, new_combo_dialog
from .drug import new_drug_dialog
from . import photo
from .nurse import iv_lines, iv_queue, who


def since(weeks):  # the data panel's window (近 [weeks] 周): visits from the last 7 × weeks days, today included,
    # and nothing after today (a clock once set ahead): the weekly chart has no slot for it
    return (f"NOT deleted AND date(created) > date('now', 'localtime', '-{7 * int(weeks)} days') "
            f"AND date(created) <= date('now', 'localtime')")


def pie(title, column, items, weeks):  # visits by visit.<column> as a CSS conic-gradient; values not in items (typed in) count as 其他
    names = dict(items)
    n = Counter(v if v in names else "其他" for v, in db.execute(f"SELECT {column} FROM visit WHERE {since(weeks)}"))
    total, at, stops, legend = sum(n.values()) or 1, 0, [], ""
    for label, color in items:
        pct = n[label] * 100 / total
        stops.append(f"{color} {at:.1f}% {at + pct:.1f}%")
        legend += f'<span><b style="color:{color}">●</b> {label} {pct:.0f}%</span>'
        at += pct
    return f'<div class=piebox><small>{title}</small><div class=pie style="background:conic-gradient({", ".join(stops)})"></div>' \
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
    every = -(-weeks // 8)  # at most about 8 dates under the chart, counted back from this week
    days = {k: today - timedelta(7 * (weeks - 1 - k)) for k in range(weeks) if (weeks - 1 - k) % every == 0}
    ticks = "".join(f'<text x={k * dx:.1f} y=114>{d.month}/{d.day}</text>' for k, d in days.items())  # not %-m: no such thing on Windows
    key = " ".join(f'<span style="color:{c}">━</span> {n}' for n, (c, _) in series.items())
    svg = f'<svg viewBox="-22 -8 314 128" font-size=9 text-anchor=middle><line x1=0 y1=100 x2=280 y2=100 stroke=#ccc />' \
          f'<text x=-12 y=4>{top}</text><text x=-12 y=100>0</text>{lines}{ticks}</svg>'
    return f'<div><small>{key}</small>{svg}</div>'


def bars(title, labels, counts, ticks, step, missing):
    """Bar chart of a distribution: one bar per label, as high as its share of the people counted (hover: the numbers)."""
    total = sum(counts)
    top = max(counts) / total if total else 1  # the highest bar fills the chart
    w, h = step * len(labels), 160
    marks = "".join(f'<g><title>{label}：{n / total:.1%}（{n} 人）</title><rect x={k * step} y=0 width={step} height={h} fill=transparent />'
                    f'<rect class=bar x={k * step + step * .1:.1f} y={h - n * h / total / top:.1f} width={step * .8:.1f} height={n * h / total / top:.1f} /></g>'
                    for k, (label, n) in enumerate(zip(labels, counts)) if n)
    axis = "".join(f"<text x={(k + .5) * step:.1f} y={h + 13}>{text}</text>" for k, text in ticks)
    scale = f"<text x=-4 y=4 text-anchor=end>{top * 100:.3g}%</text><text x=-4 y={h} text-anchor=end>0%</text>" if total else f"<text x={w / 2} y={h / 2}>暂无数据</text>"
    return (f'<div><small>{title}（{total} 人{f"，另 {missing} 人未填写" if missing else ""}）</small>'
            f'<svg viewBox="-32 -8 {w + 44} {h + 26}" font-size=10 text-anchor=middle><path d="M0 0H{w}M0 {h // 2}H{w}" stroke=#e5e7eb />'
            f'{marks}<path d="M0 {h}H{w}" stroke=#9ca3af />{scale}{axis}</svg></div>')


def people(weeks):  # the data panel's second page: 年龄 and 性别 of the patients seen in the window, each counted once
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


def comeback(vid, done):  # done: when the nurse started the IV; + volume / flow + EXTRA. None: no IV running
    ml, = db.execute("""SELECT SUM(COALESCE(rx.fluid_ml, ?)) FROM rx JOIN drug d ON d.id = rx.drug_id
        WHERE rx.visit_id=? AND d.route = 1 AND rx.bottle IS NULL""", (BOTTLE, vid)).fetchone()  # bottle: a further drug in another one's bottle
    if done and ml:
        return datetime.fromisoformat(done) + timedelta(minutes=ml / float(setting("iv_flow") or FLOW) + EXTRA)


def waiting():
    """The data panel's first page: today's patients who have not paid, each with their number of the day. First those whose IV runs, the
    nearer to now they are expected back (before or after alike) the higher; then the others by number, 已关闭 last: both without a time."""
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
        rows.append(((0, abs(now - due)) if due else (1 + closed, who[0]), (*who, vid, due, sent, done, paid, edited)))
    return [row for _, row in sorted(rows, key=lambda x: x[0])]


def queue(q=None):  # GET /queue: 今日未结账 as HTML; app.js asks every 5 minutes. data-due: ranked, the tabs come in this order; data-open: a tab closes once it is no longer
    return "".join(f'''<a class=ticket data-id={i}{" data-due" if due else ""}{" data-open" if state(*st) != 4 else ""} href="/p?id={i}&v={v}"><b>{k}</b> {esc(n)} <small>{esc(sex or "")} {f"{age(dob)}岁" if dob else ""}</small> {tag(state(*st))}</a>'''
                   for k, i, n, sex, dob, v, due, *st in waiting()) or "<small>今天没有未结账的病人</small>"


def find_patients(q):  # GET /patients?q=: the search beside the tabs: table rows, the best 8
    ids = json.loads(match({"kind": "patients", "q": q["q"]})[0])[:8] if q.get("q", "").strip() else []
    rows = [one("SELECT id, name, sex, dob, phone FROM patient WHERE id=?", (i,)) for i in ids]
    return "".join(f'''<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a> <small>{esc(sex or "")} {f"{age(dob)}岁" if dob else ""} {esc(phone or "")}</small>''' for i, n, sex, dob, phone in rows)


def portal(q):  # ?weeks=: the data panel's window, remembered for next time; ?page=2, 3: its other pages (kept when weeks changes)
    if "weeks" in q:
        if not 1 <= int(q["weeks"]) <= 520:
            raise ValueError("近几周：1–520")
        with db:
            db.execute("INSERT OR REPLACE INTO setting VALUES('data_weeks', ?)", (str(int(q["weeks"])),))
    weeks, at = int(setting("data_weeks") or 8), int(q["page"]) if q.get("page") in ("2", "3") else 1
    total_patients, total_visits = db.execute("""SELECT (SELECT COUNT(*) FROM patient WHERE NOT deleted),
        (SELECT COUNT(*) FROM visit WHERE NOT deleted)""").fetchone()
    photo.open_visit = None  # no 病史 on screen: the phone shows 请先在电脑上打开一个病史
    patients = db.execute("""SELECT p.id, p.name, p.sex, p.dob, v.created, v.iv_sent, v.iv_done, v.paid, COALESCE(v.edited, v.created) FROM patient p
        LEFT JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id AND NOT deleted ORDER BY created DESC, id DESC LIMIT 1)
        WHERE NOT p.deleted ORDER BY v.created IS NOT NULL, v.created DESC""")
    prows = "".join(f'<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a><td>{age(dob)}<td>{esc(sex or "")}'
                    f'<td>{(c or "")[:10]}<td>{tag(state(*st)) if c else ""}' for i, n, sex, dob, c, *st in patients)
    drugs = db.execute("""SELECT d.id, d.name, d.maker, d.unit, (SELECT SUM(qty) FROM rx JOIN visit ON visit.id = visit_id
        WHERE drug_id = d.id AND NOT visit.deleted AND date(created) = date('now', 'localtime')) FROM drug d WHERE NOT d.deleted ORDER BY d.name""")
    drows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>今日 {num(used or 0)}{esc(u)}'
                    for i, n, m, u, used in drugs)
    crows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/combo?id={i}">{esc(n)}</a><td><small>{esc(ds)}</small><td>¥{p:.2f}'
                    for i, n, ds, p, *_ in combos())
    tickets = queue()
    show = "onclick=\"document.getElementById('{}').showModal()\""
    return page(f'''<div class=portal><div class=col>
<div class="block data" data-page={at}><h3><span class=today>今日未结账 <small>{tickets.count('<a class=ticket')} 人</small></span><span class=stats>数据</span> <form class=inline><small>近 <input class=weeks name=weeks type=number min=1 max=520 required value={weeks}
    onchange="this.form.requestSubmit()"> 周</small><input type=hidden name=page value={at}></form></h3>
  <div class=pages><div class=queue{"" if at == 1 else " hidden"}><div>{tickets}</div></div>
  <div class=charts{"" if at == 2 else " hidden"}>{pie("疾病定位", "site", SITES, weeks)}{weekly(weeks)}</div>
  <div class="charts people"{"" if at == 3 else " hidden"}>{people(weeks)}</div></div>
  <div class=totals>病人总数 <b>{total_patients}</b>　病史总数 <b>{total_visits}</b>　<button class=gray onclick="turn(this, -1)" title="上一页" aria-label="上一页"{" disabled" if at == 1 else ""}>&lt;</button>
    <button class=gray onclick="turn(this, 1)" title="下一页" aria-label="下一页"{" disabled" if at == 3 else ""}>&gt;</button></div></div>
<div class=block>
  <div class=head><h3><a href="/drugs">💊 药品 ›</a></h3><button {show.format("newdrug")}>+ 新增药品</button></div>
  <div class=drop>{search_box("drugs", "drows", "查询药品：名字 / 厂商 / 拼音", drop=True)}
  <div class=scroll><table><tbody id=drows>{drows}</tbody></table></div></div>
  <div class=head><h3><a href="/combos">💊💊 联合用药 ›</a></h3><button {show.format("newcombo")}>+ 新增联合模式</button></div>
  <div class="drop over">{search_box("combos", "crows", "查询联合用药：名称 / 药品", drop=True)}
  <div class=scroll><table><tbody id=crows>{crows}</tbody></table></div></div></div>
<div class=tiles><a class="block tile" href="/settings">⚙️ 设置</a><span class="block tile off" title="还没有内容">📖 文档</span></div>
</div><div class=col>
<div class=block>{search_box("patients", "prows", "病人：姓名 / 拼音 / 首字母 / 电话")}
  <div class=scroll><table><thead><tr><th>姓名<th>年纪<th>性别<th>上次到访时间<th>状态</thead><tbody id=prows>{prows}</tbody>
  <tfoot><tr><td colspan=5><a class=addnew href="/p" onclick="newPatient(this)">未找到？点击添加新病人</a></tfoot></table></div></div>
<div class=block><h3>护士站 💉</h3><iframe src="/station"></iframe></div>
</div></div>{new_drug_dialog()}{new_combo_dialog()}''')


def station(q):  # nurse-station block inside the portal (an iframe, so it refreshes without wiping the search boxes)
    cards = "".join(f'''<div class="card wait head{" skin" if skin else ""}"><a target=_top href="/p?id={pid}&v={vid}">{who(pid, n, *rest)}{"等待皮试" if skin else "等待注射"}（已等{m}m）
        {iv_lines(vid)}</a><a target=_top href="/p?id={pid}&v={vid}&edit=1"><button>编辑</button></a></div>''' for vid, pid, n, m, skin, *rest in iv_queue())
    return page("<body class=bare>" + (cards or "<small>暂无等待注射的病人</small>"), refresh=True)
