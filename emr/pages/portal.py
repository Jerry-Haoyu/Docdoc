"""Main portal (doctor's Mac). Left: data, drugs and 联合用药, settings / 文档. Right: patient search, nurse station."""
from collections import Counter
from datetime import date, timedelta

from ..db import CAUSES, SITES, db, state
from ..ui import age, esc, num, page, search_box, tag
from .combo import new_combo_dialog
from .drug import new_drug_dialog
from .nurse import iv_queue

SINCE = "created > date('now', 'localtime', '-56 days')"  # the data panel shows the last 8 weeks


def pie(title, column, items):  # visits by visit.<column> as a CSS conic-gradient; values not in items (typed in) count as 其他
    names = dict(items)
    n = Counter(v if v in names else "其他" for v, in db.execute(f"SELECT {column} FROM visit WHERE {SINCE}"))
    total, at, stops, legend = sum(n.values()) or 1, 0, [], ""
    for label, color in items:
        pct = n[label] * 100 / total
        stops.append(f"{color} {at:.1f}% {at + pct:.1f}%")
        legend += f'<span><b style="color:{color}">●</b> {label} {pct:.0f}%</span>'
        at += pct
    return f'<div class=piebox><small>{title}</small><div class=pie style="background:conic-gradient({", ".join(stops)})"></div>' \
           f'<div class=legend>{legend}</div></div>'


def weekly():  # line chart: visits per week
    today = date.today()
    new, old = [0] * 8, [0] * 8  # visits per week; "new" = the patient's first visit ever
    for day, first in db.execute(f"""SELECT date(created), created = (SELECT MIN(created) FROM visit
                                     WHERE patient_id = v.patient_id) FROM visit v WHERE {SINCE}"""):
        (new if first else old)[7 - (today - date.fromisoformat(day)).days // 7] += 1
    series = {"新病人": ("#3b82f6", new), "老病人": ("#22c55e", old), "总共": ("#6b7280", [a + b for a, b in zip(new, old)])}
    top = max(series["总共"][1]) or 1

    def points(vals):  # 8 weeks over x = 0..280, y = 100 (zero) .. 0 (top)
        return " ".join(f"{k * 40},{100 - v * 100 / top:.0f}" for k, v in enumerate(vals))
    lines = "".join(f'<polyline fill=none stroke="{c}" stroke-width=2 points="{points(v)}"/>' for c, v in series.values())
    ticks = "".join(f'<text x={k * 40} y=114>{(today - timedelta(7 * (7 - k))).strftime("%-m/%-d")}</text>' for k in range(8))
    key = " ".join(f'<span style="color:{c}">━</span> {n}' for n, (c, _) in series.items())
    svg = f'<svg viewBox="-22 -8 314 128" font-size=9 text-anchor=middle><line x1=0 y1=100 x2=280 y2=100 stroke=#ccc />' \
          f'<text x=-12 y=4>{top}</text><text x=-12 y=100>0</text>{lines}{ticks}</svg>'
    return f'<div><small>{key}</small>{svg}</div>'


def count(table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def portal(q):
    patients = db.execute("""SELECT p.id, p.name, p.sex, p.dob, v.created, v.iv_sent, v.iv_done, v.paid FROM patient p
        LEFT JOIN visit v ON v.id = (SELECT id FROM visit WHERE patient_id = p.id ORDER BY created DESC LIMIT 1)
        ORDER BY v.created IS NOT NULL, v.created DESC""")
    prows = "".join(f'<tr data-id={i}><td><a class=row href="/p?id={i}">{esc(n)}</a><td>{age(dob)}<td>{esc(sex or "")}'
                    f'<td>{(c or "")[:10]}<td>{tag(state(*st)) if c else ""}' for i, n, sex, dob, c, *st in patients)
    drugs = db.execute("""SELECT d.id, d.name, d.maker, d.unit, (SELECT SUM(qty) FROM rx JOIN visit ON visit.id = visit_id
        WHERE drug_id = d.id AND date(created) = date('now', 'localtime')) FROM drug d WHERE NOT d.deleted ORDER BY d.name""")
    drows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/drug?id={i}">{esc(n)}</a><td>{esc(m or "")}<td>今日 {num(used or 0)}{esc(u)}'
                    for i, n, m, u, used in drugs)
    combos = db.execute("""SELECT c.id, c.name, group_concat(d.name, '、'), SUM(d.price * cd.qty) FROM combo c
        JOIN combo_drug cd ON cd.combo_id = c.id JOIN drug d ON d.id = cd.drug_id GROUP BY c.id ORDER BY c.name""")
    crows = "".join(f'<tr data-id={i} hidden><td><a class=row href="/combo?id={i}">{esc(n)}</a><td><small>{esc(ds)}</small><td>¥{p:.2f}'
                    for i, n, ds, p in combos)
    show = "onclick=\"document.getElementById('{}').showModal()\""
    return page(f'''<div class=portal><div class=col>
<div class="block data"><h3>数据 <small>近8周</small></h3>
  <div class=charts>{pie("疾病成因", "cause", CAUSES)}{pie("疾病定位", "site", SITES)}{weekly()}</div>
  <div class=totals>病人总数 <b>{count("patient")}</b>　病史总数 <b>{count("visit")}</b></div></div>
<div class=block>
  <div class=head><h3>💊 药品</h3><button {show.format("newdrug")}>+ 新增药品</button></div>
  {search_box("drugs", "drows", "查询药品：名字 / 厂商 / 拼音", drop=True)}
  <div class=scroll><table><tbody id=drows>{drows}</tbody></table></div>
  <div class=head><h3>💊💊 联合用药</h3><button {show.format("newcombo")}>+ 新增联合模式</button></div>
  {search_box("combos", "crows", "查询联合用药：名称 / 药品", drop=True)}
  <div class=scroll><table><tbody id=crows>{crows}</tbody></table></div></div>
<div class=tiles><a class="block tile" href="/settings">⚙️ 设置</a><span class="block tile off" title="还没有内容">📖 文档</span></div>
</div><div class=col>
<div class=block><div class=head>{search_box("patients", "prows", "病人：姓名 / 拼音 / 首字母 / 电话")}<a href="/p"><button>+ 新病人</button></a></div>
  <div class=scroll><table><thead><tr><th>姓名<th>年纪<th>性别<th>上次到访时间<th>状态</thead><tbody id=prows>{prows}</tbody></table></div></div>
<div class=block><h3>护士站 💉</h3><iframe src="/station"></iframe></div>
</div></div>{new_drug_dialog()}{new_combo_dialog()}''')


def station(q):  # nurse-station block inside the portal (an iframe, so it refreshes without wiping the search boxes)
    cards = "".join(f'<a class="card wait" target=_top href="/p?id={pid}&v={vid}"><b>{esc(n)}</b> 　等待注射（已等{m}m）</a>'
                    for vid, pid, n, m in iv_queue())
    return page("<body class=bare>" + (cards or "<small>暂无等待注射的病人</small>"), refresh=True)
