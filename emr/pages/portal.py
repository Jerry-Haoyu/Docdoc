"""Main portal (doctor's Mac). Left: data (近 [n] 周), drugs and 联合用药, settings / 文档. Right: patient search, nurse station."""
from collections import Counter
from datetime import date, timedelta

from ..db import CAUSES, SITES, db, setting, state
from ..ui import age, esc, num, page, search_box, tag
from .combo import combos, new_combo_dialog
from .drug import new_drug_dialog
from . import photo
from .nurse import iv_queue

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


def count(table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def portal(q):  # ?weeks=: the data panel's window, remembered for next time
    if "weeks" in q:
        if not 1 <= int(q["weeks"]) <= 520:
            raise ValueError("近几周：1–520")
        with db:
            db.execute("INSERT OR REPLACE INTO setting VALUES('data_weeks', ?)", (str(int(q["weeks"])),))
    weeks = int(setting("data_weeks") or 8)
    photo.open_visit = None  # no 病史 on screen: the phone shows 请先在电脑上打开一个病史
    patients = db.execute("""SELECT p.id, p.name, p.sex, p.dob, v.created, v.iv_sent, v.iv_done, v.paid FROM patient p
        LEFT JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id AND NOT deleted ORDER BY created DESC LIMIT 1)
        WHERE NOT p.deleted ORDER BY v.created IS NOT NULL, v.created DESC""")
    prows = "".join(f'<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a><td>{age(dob)}<td>{esc(sex or "")}'
                    f'<td>{(c or "")[:10]}<td>{tag(state(*st)) if c else ""}' for i, n, sex, dob, c, *st in patients)
    drugs = db.execute("""SELECT d.id, d.name, d.maker, d.unit, (SELECT SUM(qty) FROM rx JOIN visit ON visit.id = visit_id
        WHERE drug_id = d.id AND NOT visit.deleted AND date(created) = date('now', 'localtime')) FROM drug d WHERE NOT d.deleted ORDER BY d.name""")
    drows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>今日 {num(used or 0)}{esc(u)}'
                    for i, n, m, u, used in drugs)
    crows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/combo?id={i}">{esc(n)}</a><td><small>{esc(ds)}</small><td>¥{p:.2f}'
                    for i, n, ds, p, *_ in combos())
    show = "onclick=\"document.getElementById('{}').showModal()\""
    return page(f'''<div class=portal><div class=col>
<div class="block data"><h3>数据 <form class=inline><small>近 <input class=weeks name=weeks type=number min=1 max=520 required value={weeks}
    onchange="this.form.requestSubmit()"> 周</small></form></h3>
  <div class=charts>{pie("疾病成因", "cause", CAUSES, weeks)}{pie("疾病定位", "site", SITES, weeks)}{weekly(weeks)}</div>
  <div class=totals>病人总数 <b>{count("patient WHERE NOT deleted")}</b>　病史总数 <b>{count("visit WHERE NOT deleted")}</b></div></div>
<div class=block>
  <div class=head><h3><a href="/drugs">💊 药品 ›</a></h3><button {show.format("newdrug")}>+ 新增药品</button></div>
  {search_box("drugs", "drows", "查询药品：名字 / 厂商 / 拼音", drop=True)}
  <div class=scroll><table><tbody id=drows>{drows}</tbody></table></div>
  <div class=head><h3><a href="/combos">💊💊 联合用药 ›</a></h3><button {show.format("newcombo")}>+ 新增联合模式</button></div>
  {search_box("combos", "crows", "查询联合用药：名称 / 药品", drop=True)}
  <div class=scroll><table><tbody id=crows>{crows}</tbody></table></div></div>
<div class=tiles><a class="block tile" href="/settings">⚙️ 设置</a><span class="block tile off" title="还没有内容">📖 文档</span></div>
</div><div class=col>
<div class=block>{search_box("patients", "prows", "病人：姓名 / 拼音 / 首字母 / 电话")}
  <div class=scroll><table><thead><tr><th>姓名<th>年纪<th>性别<th>上次到访时间<th>状态</thead><tbody id=prows>{prows}</tbody>
  <tfoot><tr><td colspan=5><a class=addnew href="/p" onclick="newPatient(this)">未找到？点击添加新病人</a></tfoot></table></div></div>
<div class=block><h3>护士站 💉</h3><iframe src="/station"></iframe></div>
</div></div>{new_drug_dialog()}{new_combo_dialog()}''')


def station(q):  # nurse-station block inside the portal (an iframe, so it refreshes without wiping the search boxes)
    cards = "".join(f'<a class="card wait" target=_top href="/p?id={pid}&v={vid}"><b>{esc(n)}</b> 　等待注射（已等{m}m）</a>'
                    for vid, pid, n, m in iv_queue())
    return page("<body class=bare>" + (cards or "<small>暂无等待注射的病人</small>"), refresh=True)
