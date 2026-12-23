"""Shared HTML: the page wrapper and small formatters. What the browser gets as-is (CSS, script, drawing) is in assets/."""
import html
from datetime import date
from pathlib import Path

from .db import STATES

esc = html.escape
ASSETS = Path(__file__).parent.parent / "assets"
# encoding: Windows would otherwise read them as its own code page (e.g. GBK) and fail on the Chinese
CSS, JS = (ASSETS / "style.css").read_text(encoding="utf-8"), (ASSETS / "app.js").read_text(encoding="utf-8")
BODY = (ASSETS / "body.svg").read_text(encoding="utf-8")  # the human model in the 病史 dialog: see pick() in app.js


SAVED = "<small class=saved>自动保存</small>"  # in a form with data-autosave: what app.js last did, see save()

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
    return f"{x:g}"


def dose(qty, unit, per=None):  # 总量 2.25g; counted in 单位剂量 (per): 0.75g × 3 = 2.25g
    u = esc(unit or "")
    return (f"{num(per)}{u} × {num(qty / per)} = " if per else "") + f"{num(qty)}{u}"


def options(items, selected=None):  # items: [(value, label)]
    return "".join(f'<option value="{v}"{" selected" if v == selected else ""}>{esc(str(l))}</option>' for v, l in items)


def map_box(address="", lat="", lon=""):  # filled in by locate() / drawMap() in app.js; drawn at once if a spot is given
    show = "<script>showMap(document.currentScript.previousElementSibling)</script>" if lat else ""
    return (f'<div class=addrmap data-lat="{esc(lat)}" data-lon="{esc(lon)}" data-address="{esc(address)}" hidden>'
            f'<div class=map></div><small></small> <a target=_blank>在 Apple 地图中打开</a></div>{show}')


def search_box(kind, tbody, placeholder, drop=False):
    # filters the rows of <tbody id=tbody> as you type; kind: see search.SOURCES
    # drop=True: a dropdown, showing nothing while the box is empty (rows already given a quantity always stay)
    return (f'<input class=search data-kind={kind} data-tbody={tbody} {"data-drop=1" if drop else ""} placeholder="🔍 {placeholder}" '
            f'autocomplete=off oninput="filter(this)">')


def page(body, refresh=False, title="小诊所"):
    # title is also the icon name when the page is added to an iPhone's Home Screen,
    # and "web-app-capable" makes it open full-screen from there, without Safari's bars
    # refresh=True: the page keeps itself up to date, see live() in app.js
    return f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title>' \
           f'<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="{title}">' \
           f'<style>{CSS}</style><script>{JS}{"; live()" if refresh else ""}</script>{body}'
