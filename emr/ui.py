"""Shared HTML: the page wrapper and small formatters. What the browser gets as-is (CSS, script, drawing) is in assets/."""
import html, json, re
from datetime import date
from pathlib import Path

from .db import STATES, setting

esc = html.escape
ASSETS = Path(__file__).parent.parent / "assets"
# encoding: Windows would otherwise read them as its own code page (e.g. GBK) and fail on the Chinese
CSS, JS = (ASSETS / "style.css").read_text(encoding="utf-8"), (ASSETS / "app.js").read_text(encoding="utf-8")
# archived for now, with its place in patient.visit_dialog (pick() and the CSS still know it):
# BODY = (ASSETS / "body.svg").read_text(encoding="utf-8")  # the human model in the 病史 dialog: see pick() in app.js


SAVED = "<small class=saved>自动保存</small>"  # in a form with data-autosave: what app.js last did, see save()
SAVED_LEAVING = "<small class=saved>离开时自动保存</small>"  # data-autosave=close: nothing is saved before, so 另存为新 leaves the old one as it was

# First in a form whose only buttons delete something: Enter in a box presses a form's first button, and this one does nothing
NO_ENTER = "<button disabled hidden></button>"


def tag(s):
    return f'<span class="tag {STATES[s][1]}">{STATES[s][0]}</span>'


def age(dob):  # dob: "YYYY-MM-DD", or just "YYYY" when only the age was given
    if not dob:
        return ""
    t = date.today()
    if len(dob) == 4:
        return t.year - int(dob)
    b = date.fromisoformat(dob)
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def num(x):
    return f"{round(x, 6):.12g}"  # 12 digits: 1600000, not 1.6e+06


def measured(unit, per=None):
    """A unit that is itself an amount, 160万 (or （160万）): 1 of it is 160 of 万, so 4 of them are 640万, not "4160万".
    -> (how many of the plain unit one is, per in the plain unit, the plain unit). measured() in app.js does the same."""
    unit = unit or ""
    if m := re.fullmatch(r"[（(]?\s*(\d+(?:\.\d+)?)\s*([^\d\s/:：（）()]+)\s*[)）]?", unit):
        return float(m[1]), (per or 1) * float(m[1]), m[2]
    return 1, per, f"（{unit}）" if unit[:1].isdigit() else unit  # 10ml:0.5g: kept apart from the number before it


def dose(qty, unit, per=None):  # 总量 2.25g; counted in 单位剂量 (per): 0.75g × 3 = 2.25g
    if not qty:
        return "默认量"
    each, per, unit = measured(unit, per)
    qty, u = qty * each, esc(unit)
    return (f"{num(per)}{u} × {num(qty / per)} = " if per else "") + f"{num(qty)}{u}"


def options(items, selected=None):  # items: [(value, label)]
    return "".join(f'<option value="{v}"{" selected" if v == selected else ""}>{esc(str(l))}</option>' for v, l in items)


def map_box(address="", lat="", lon=""):  # filled in by locate() / drawMap() in app.js; drawn at once if a spot is given
    show = "<script>showMap(document.currentScript.previousElementSibling)</script>" if lat else ""
    return (f'<div class=addrmap data-lat="{esc(lat)}" data-lon="{esc(lon)}" data-address="{esc(address)}" hidden>'
            f'<div class=map></div><small></small> <a target=_blank>在 Apple 地图中打开</a></div>{show}')


def search_box(kind, tbody, placeholder, drop=False):
    # filters the rows of <tbody id=tbody> as you type; kind: see search.SOURCES
    # drop=True: a drug picker's (rx.picker) or the home page's drop-down lists: shows nothing while the box is empty
    return (f'<input class=search data-kind={kind} data-tbody={tbody} {"data-drop=1" if drop else ""} placeholder="🔍 {placeholder}" '
            f'autocomplete=off oninput="filter(this)">')


# The doctor's shortcuts (设置, 快捷键), as pressed() in app.js names keys: one layer up (病史 -> patient -> main page), down again, the patient's other 病史, the other patients' tabs, and 创建 on the 新病人 page
KEYS = {"home": ("返回上一层", "Meta+ArrowLeft"), "back": ("回到下一层", "Meta+ArrowRight"),
        "older": ("同一病人的上一次病史", "Meta+ArrowUp"), "newer": ("同一病人的下一次病史", "Meta+ArrowDown"),
        "save": ("新病人页：创建病人", "Double+Enter"),  # Double: pressed twice quickly; only this one may be
        "left": ("左边标签的病人", "Alt+ArrowLeft"), "right": ("右边标签的病人", "Alt+ArrowRight")}


def page(body, refresh=False, title="小诊所"):
    # title is also the icon name when the page is added to an iPhone's Home Screen,
    # and "web-app-capable" makes it open full-screen from there, without Safari's bars
    # refresh=True: the page keeps itself up to date, see live() in app.js
    return f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title>' \
           f'<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="{title}">' \
           f'<style>{CSS}</style><script>const KEYS = {json.dumps({k: setting("key_" + k) or default for k, (_, default) in KEYS.items()})};{JS}{"; live()" if refresh else ""}</script>{body}'
