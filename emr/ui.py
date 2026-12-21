"""Shared HTML: the page wrapper and small formatters. What the browser gets as-is (CSS, script, drawing) is in assets/."""
import html
from datetime import date
from pathlib import Path

from .db import STATES

esc = html.escape
ASSETS = Path(__file__).parent.parent / "assets"
CSS, JS = (ASSETS / "style.css").read_text(), (ASSETS / "app.js").read_text()
BODY = (ASSETS / "body.svg").read_text()  # the human model in the 病史 dialog: see pick() in app.js


def tag(s):
    return f'<span class="tag {STATES[s][1]}">{STATES[s][0]}</span>'


def age(dob):
    if not dob:
        return ""
    b, t = date.fromisoformat(dob), date.today()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def num(x):
    return f"{x:g}"


def options(items, selected=None):  # items: [(value, label)]
    return "".join(f'<option value="{v}"{" selected" if v == selected else ""}>{esc(str(l))}</option>' for v, l in items)


def search_box(kind, tbody, placeholder, drop=False):
    # filters the rows of <tbody id=tbody> as you type; kind: see search.SOURCES
    # drop=True: a dropdown, showing nothing while the box is empty (rows already given a quantity always stay)
    return (f'<input class=search data-kind={kind} data-tbody={tbody} {"data-drop=1" if drop else ""} placeholder="🔍 {placeholder}" '
            f'autocomplete=off oninput="filter(this)" onkeydown="return event.key != \'Enter\' || event.isComposing">')


def page(body, refresh=False, title="小诊所"):
    # title is also the icon name when the page is added to an iPhone's Home Screen,
    # and "web-app-capable" makes it open full-screen from there, without Safari's bars
    meta = '<meta http-equiv="refresh" content="5">' if refresh else ""
    return f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title>' \
           f'<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="{title}">' \
           f'{meta}<style>{CSS}</style><script>{JS}</script>{body}'
