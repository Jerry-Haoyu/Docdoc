// The page's only script; ui.page() puts it in every page.
// filter(): search-as-you-type. Asks /match for the ids that match (best first), then shows only those rows (<tr data-id=...>) in that order.
// Matching itself (pinyin, typos) is Python: see search.py.
function filter(input) {
  return input.pending = input.closest('.jump') ? findPatient(input) : search(input);  // choose() waits for it
}
async function search(input) {
  const tbody = document.getElementById(input.dataset.tbody), n = input.n = (input.n || 0) + 1, picker = input.dataset.drop && input.closest('.picker');
  if (!picker) tbody.all = tbody.all || [...tbody.rows];
  const q = input.value.trim();
  const ids = q ? await (await fetch(`/match?kind=${input.dataset.kind}&q=${encodeURIComponent(q)}`)).json() : null;
  if (n !== input.n) return;  // a newer keystroke is already being answered
  const all = picker ? [...tbody.rows] : tbody.all;
  let rows = ids ? ids.map(id => picker ? tbody.querySelector(`tr[data-drug="${id}"]`) || picker.querySelector(`tr[data-drug="${id}"]`)  // an operation added already
    : tbody.querySelector(`tr[data-id="${id}"]`)).filter(Boolean) : input.dataset.drop ? [] : all;
  input.hits = ids && rows;
  const heads = ids ? all.filter(row => row.matches('.class')) : [];  // 基础疾病 in classes: the class of the best match first
  if (heads.length) rows = [...new Set(rows.map(row => row.dataset.class))].flatMap(c => [heads.find(h => h.dataset.class === c), ...rows.filter(row => row.dataset.class === c)]);
  const best = ids && rows.find(row => row.dataset.id);
  for (const row of all) row.hidden = true;
  for (const row of rows) if (row.parentNode === tbody) { row.hidden = false; tbody.append(row); }
  if (ids && picker) tbody.closest('.scroll').scrollTop = 0;
  mark(input, input.closest('.areas') && !/^[a-z' ]+$/i.test(q) ? null : best);  // an address typed in Chinese stays as typed, unless ↓ or a click chooses
}
function setArea(button) {  // a place chosen for 住址 / 籍贯: in its box, the street and number to be typed after it
  const input = button.closest('.areas').querySelector('input');
  input.value = button.textContent;
  input.n = (input.n || 0) + 1;  // an answer still on its way is too late
  mark(input, null);
  for (const row of button.closest('tbody').rows) row.hidden = true;
}
// BMI beside 身高 and 体重: 🔺 above, 🔻 below, ✅ within the Chinese adult range (WS/T 428: 18.5 to under 24). A child's range goes by age: only the number
function showBmi(form) {
  const {height, weight, age, dob} = form.elements, bmi = Math.round(weight.value / (height.value / 100) ** 2 * 10) / 10;
  const ok = height.value && weight.value && height.validity.valid && weight.validity.valid;
  const grown = new Date(); grown.setFullYear(grown.getFullYear() - 18);
  const child = dob.value ? new Date(dob.value) > grown : age.value && age.value < 18;
  form.querySelector('.bmi output').textContent = !ok ? '' : bmi.toFixed(1) + (child ? ' 未满18岁，不按成人标准' : bmi >= 24 ? ' 🔺 偏高' : bmi < 18.5 ? ' 🔻 偏低' : ' ✅');
}
document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.person').forEach(showBmi));
// Any search box: Enter chooses the marked entry, the best match unless ↑ ↓ moved the mark (which they also do in an unsearched list)
function entries(input) {
  const rows = [...document.getElementById(input.dataset.tbody).rows].filter(row => row.dataset.id && !row.hidden);
  return input.value.trim() ? rows.filter(row => input.hits?.includes(row)) : rows;
}
function mark(input, row) {
  input.at?.classList.remove('at');
  input.at = row;
  row?.classList.add('at');
}
let choosing = null;  // the last choose()
async function choose(input) {
  const q = input.value;
  try { await input.pending; } catch (e) { return; }  // Enter right after the last letter: its answer first
  const row = input.at, box = row?.querySelector('.tick');
  if (input.value !== q) return;
  if (!row && input.hits && !input.hits.length)  // nothing found: what makes a new one, a drug or (home page) a patient
    return void (input.parentNode.querySelector(':scope > .adddrug') || input.parentNode.querySelector('.addnew'))?.click();
  if (!row?.isConnected || row.hidden) return;
  if (!box) row.querySelector('a.row, button').click();  // a page to open, or a 基础疾病 to add
  else if (!box.checked) box.click();
  else { chosen(row); (row.querySelector('.qty') || input).focus(); }  // there already: to its amount
}
function searchKey(e) {  // -> was the key for the search box?
  const input = e.target;
  if (e.key === 'Enter') {
    if (!input.value.trim() && !input.at) return false;
    if (input.closest('.areas') && !input.at && (!/^[a-z' ]+$/i.test(input.value) || input.hits && !input.hits.length)) return false;  // as typed: on to the next box
    if (!e.repeat) choosing = choose(input);
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    const rows = entries(input), i = rows.indexOf(input.at);
    if (!rows.length) return false;
    mark(input, rows[e.key === 'ArrowDown' ? Math.min(i + 1, rows.length - 1) : Math.max(i - 1, 0)]);
    input.at.scrollIntoView({block: 'nearest'});
  } else if (e.key === 'Escape' && input.closest('.ask')) input.blur();  // closes the list
  else return false;
  e.preventDefault();
  return true;
}
// Something was chosen: its search box is emptied, ready for the next one
const searchOf = row => row.closest('.picker')?.querySelector('.search') || document.querySelector(`.search[data-tbody="${row.parentNode.id}"]`);
function chosen(row, next) {  // next: put the cursor in the search box too
  const input = searchOf(row);
  if (!input) return;
  mark(input, null);
  if (input.value) {
    input.value = '';
    input.n = (input.n || 0) + 1;  // an answer still on its way is too late
    for (const r of document.getElementById(input.dataset.tbody).rows) r.hidden = true;
  }
  if (next) input.focus();
}
// A picker (rx.picker) is two lists: what the search finds (stock), and what was added. take() moves a row over and leaves a new one of the
// same drug behind, so it can be added again; drop() is the way back. Rows are told apart by their line number (db.LINE).
const COPY = 1000000;
const stockOf = row => row.closest('.picker').querySelector('.find tbody'), addedOf = row => row.closest('.picker').querySelector('.added tbody');
const inStock = row => !!row.closest('.find');
function rekey(row, id) {  // another line number: its form fields are named after it
  for (const el of row.querySelectorAll('[name]')) el.name = el.name[0] + id;
  row.dataset.id = id;
}
function clear(row) {  // as if never touched
  for (const el of row.querySelectorAll('[type=hidden]')) el.remove();  // 同瓶, 联合用药
  for (const el of row.querySelectorAll('[type=checkbox]')) el.checked = false;
  for (const el of row.querySelectorAll('.qty, select')) el.value = '';
  const per = row.querySelector('.per');
  if (per) per.value = row.querySelector('.dname').dataset.per || 1;
  delete row.dataset.bottle;
  row.classList.remove('member', 'bottle', 'at', 'dropinto');
  row.hidden = true;
  update(row);
}
function take(row) {
  if (!inStock(row)) return;
  const form = row.closest('form'), drug = +row.dataset.drug, stock = row.parentNode;
  if (row.querySelector('.per')) {  // a drug; an operation or a 联合用药 is added once
    const next = row.cloneNode(true);
    let id = drug;
    while (form.elements['t' + id]) id += COPY;
    rekey(next, id);
    clear(next);
    stock.append(next);
  }
  row.hidden = false;
  addedOf(row).append(row);
}
function drop(row) {  // unticked: it is the one to be found again, instead of the one left behind
  if (inStock(row)) return;
  leave(row);
  const stock = stockOf(row), other = stock.querySelector(`tr[data-drug="${row.dataset.drug}"]`), unit = r => r.querySelector('.dname')?.dataset.unit;
  clear(row);
  if (other && unit(other) !== unit(row)) return row.remove();  // a paid 处方's, still in the unit of then
  other?.remove();
  stock.append(row);
}
function lineRow(form, id) {  // the row for this line number, added or (then given that number) still to be; none: the drug was deleted
  const there = form.elements['t' + id]?.closest('tr');
  if (there) return there;
  const row = form.querySelector(`.find tr[data-drug="${id % COPY}"]`);
  if (row) rekey(row, id);
  return row;
}
document.addEventListener('click', e => {  // anywhere on what was found adds it
  const row = e.target.closest?.('.find tr');
  if (row && !e.target.closest('a, input')) row.querySelector('.tick').click();
});
document.addEventListener('click', e => {  // home page: a patient, drug or 联合用药 opened; the box is empty on coming back
  const row = e.target.closest?.('a.row')?.closest('tr'), input = row && searchOf(row);
  if (input?.value) { input.value = ''; filter(input); }
});
// ➕未找到需要的药物？添加, next to a drug picker's search box: the full 新增药品 board, on top of whatever is open, with the
// picker's 种类 and what was typed in the search filled in. Always offered: the same drug may come from another 厂商.
function openDrug(button, prefix, route) {
  const dialog = document.getElementById('newdrug'), form = dialog.querySelector('form');
  form.reset();
  form.elements.route.value = route;
  form.elements.name.value = button.parentNode.querySelector('.search').value.trim();
  dialog.dataset.prefix = prefix;
  dialog.onclose = () => { delete dialog.dataset.prefix; form.reset(); };  // the home page's own 新增药品 button opens it too
  dialog.showModal();
  form.elements[form.elements.name.value ? 'maker' : 'name'].focus();
}
function addRow(prefix, route, html) {  // a drug just made: its row (drug.drug_row_page) into every picker for its 种类, and added in this one
  const kind = {口服: 'oral', 静脉注射: 'iv', 外用: 'ext'}[route], id = html.match(/data-id=(\d+)/)[1];
  for (const stock of document.querySelectorAll(`tbody[id$="${kind}find"]`)) {  // 新增病史 and 修改病史 can both be on the page
    if (stock.querySelector(`tr[data-drug="${id}"]`)) continue;
    stock.insertAdjacentHTML('beforeend', html);
    clear(stock.lastElementChild);
  }
  const added = document.getElementById(prefix + kind), there = added.querySelector(`tr[data-drug="${id}"]`);
  const row = there || document.querySelector(`#${prefix}${kind}find tr[data-drug="${id}"]`), box = row.querySelector('.tick');
  chosen(row);
  if (!there) { box.checked = true; tick(box); }
  return row;
}
async function createDrug(e) {  // the board's 添加
  const form = e.target, dialog = form.closest('dialog'), button = form.querySelector('.big'), {prefix} = dialog.dataset;
  if (!prefix) return;  // not opened from a picker: an ordinary form
  e.preventDefault();  // stay here: the 病史 underneath is not saved yet
  button.disabled = true;  // one click, one drug
  try {
    const body = new URLSearchParams(new FormData(form));
    body.set('row', 1);  // answer with the row
    const r = await fetch('/drug', {method: 'POST', body});
    if (!r.ok) throw r.status === 400 ? '请检查填写的数字（单位剂量和默认单位数须大于 0）' : r.status;
    const row = addRow(prefix, body.get('route'), await r.text());
    dialog.close();
    row.scrollIntoView({block: 'nearest'});
    row.querySelector('.qty').focus();
  } catch (err) {
    alert('添加失败：' + err);
  } finally {
    button.disabled = false;
  }
}
// 同瓶, several IV drugs in one bottle: the bottle's first drug has its fluid; the others (members) sit right under it, sharing
// it (form field b<id> = the first's id). paint() marks them all with a 同瓶 bar and one pale colour per bottle.
const BOTTLES = [['#fef9e7', '#fcd34d'], ['#ecfdf5', '#6ee7b7'], ['#fdf2f8', '#f9a8d4'], ['#f5f3ff', '#c4b5fd'], ['#fff4ed', '#fdba74']];  // row, bar
const members = head => [...head.parentNode.querySelectorAll(`tr[data-bottle="${head.dataset.id}"]`)];
function paint(tbody) {
  let n = 0;
  for (const r of tbody.querySelectorAll('tr.bottle')) r.classList.remove('bottle');
  for (const head of tbody.querySelectorAll('tr:not([data-bottle])')) {
    const others = members(head);
    if (!others.length) continue;
    const [pale, bar] = BOTTLES[n++ % BOTTLES.length];
    for (const r of [head, ...others]) {
      r.classList.add('bottle');
      r.style.setProperty('--pale', pale);
      r.style.setProperty('--bar', bar);
    }
  }
}
function setBottle(row, head) {  // head: a row, or null = a bottle of its own
  row.querySelector(`[name="b${row.dataset.id}"]`)?.remove();
  row.classList.toggle('member', !!head);
  if (!head) return void delete row.dataset.bottle;
  row.dataset.bottle = head.dataset.id;
  const b = Object.assign(document.createElement('input'), {type: 'hidden', name: 'b' + row.dataset.id, value: head.dataset.id});
  row.querySelector('.samebottle').append(b);
}
function join(row, head) {
  for (const m of members(row)) join(m, head);  // its own bottle comes along
  leave(row);
  setBottle(row, head);
  seat(row);
  paint(row.parentNode);
}
function leave(row) {  // 移出 (or unticked): back to a bottle of its own; the others stay together, with their fluid
  if (row.dataset.bottle) {
    const last = [...row.parentNode.querySelectorAll(`tr[data-bottle="${row.dataset.bottle}"]`)].pop();
    if (last !== row) last.after(row);  // out from between them
    setBottle(row, null);
  } else {
    const [next, ...rest] = members(row);
    if (!next) return;
    const to = next.querySelectorAll('select');  // the next drug is the bottle's first now: the fluid is on it
    row.querySelectorAll('select').forEach((from, k) => { to[k].value = from.value; });
    setBottle(next, null);
    for (const m of rest) setBottle(m, next);
  }
  paint(row.parentNode);
}
function seat(row) {  // right under its bottle's first drug and the others already in it
  const head = row.parentNode.querySelector(`tr[data-id="${row.dataset.bottle}"]`);
  if (!head) return leave(row);
  let last = head;
  while (last.nextElementSibling && last.nextElementSibling !== row && last.nextElementSibling.dataset.bottle === head.dataset.id)
    last = last.nextElementSibling;
  last.after(row);
}
function seatAll(tbody) {  // after rows were moved or added
  for (const m of tbody.querySelectorAll('tr[data-bottle]')) seat(m);
  paint(tbody);
}
document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.added tbody').forEach(seatAll));  // as saved
function move(button, by) {  // ▲ (-1) ▼ (1): a ticked drug's place in the 处方, which is saved in the order shown. A bottle moves as one, by
  // its first drug; the others in it move within it, and one that comes out on top is its first drug from then on
  const row = button.closest('tr'), tbody = row.parentNode;
  if (row.dataset.bottle) {
    const head = tbody.querySelector(`tr[data-id="${row.dataset.bottle}"]`), all = [head, ...members(head)], to = all[all.indexOf(row) + by];
    if (!to) return;
    if (to === head) {
      const mine = row.querySelectorAll('select');
      head.querySelectorAll('select').forEach((from, k) => { mine[k].value = from.value; });  // the fluid is on the first
      setBottle(row, null);
      for (const other of all) if (other !== row) setBottle(other, row);
    }
    by < 0 ? to.before(row) : to.after(row);
  } else {
    const heads = [...tbody.rows].filter(r => !r.matches('.combo') && !r.dataset.bottle && r.querySelector('.tick:checked')), to = heads[heads.indexOf(row) + by];
    if (!to) return;
    by < 0 ? to.before(row, ...members(row)) : [to, ...members(to)].pop().after(row, ...members(row));
  }
  paint(tbody);
  button.focus();  // moving a row takes the cursor out of it
}
// 同瓶 by dragging: an IV drug's name dropped on a ticked IV drug goes into that one's bottle (added too, if it wasn't).
let dragged = null;  // the row being dragged
function bottleAt(e) {  // the first drug of the bottle under the mouse, if the dragged drug can go in
  const over = dragged && e.target.closest?.('tr');
  if (!over || over.closest('.picker') !== dragged.closest('.picker') || !over.querySelector('.samebottle') || !over.querySelector('.tick').checked) return null;
  const head = over.dataset.bottle ? over.parentNode.querySelector(`tr[data-id="${over.dataset.bottle}"]`) : over;
  return head === dragged || dragged.dataset.bottle === head.dataset.id ? null : head;  // null: already the same bottle
}
function dropMark(head) {  // highlight the bottle it would go into
  for (const r of document.querySelectorAll('tr.dropinto')) if (r !== head) r.classList.remove('dropinto');
  head?.classList.add('dropinto');
}
document.addEventListener('dragstart', e => {
  const name = e.target.closest?.('.dname[draggable]');
  if (!name) return;
  dragged = name.closest('tr');
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', name.dataset.name);
  e.dataTransfer.setDragImage(dragged, 20, 10);
});
document.addEventListener('dragover', e => {
  const head = bottleAt(e);
  if (dragged) dropMark(head);
  if (head) e.preventDefault();  // = may be dropped here
});
document.addEventListener('drop', e => {
  const head = bottleAt(e), row = dragged;
  if (!row) return;
  e.preventDefault();  // never types the name into a box
  if (!head) return;
  const box = row.querySelector('.tick');
  if (!box.checked) { box.checked = true; tick(box); }
  join(row, head);  // tick() fills in its 默认单位数, or asks for the amount
});
document.addEventListener('dragend', () => { dragged = null; dropMark(null); });
// 病史, 静脉注射: a bottle's card dropped on another one swaps the two, there and for the nurse
let held = null;  // the card being dragged
const cardAt = e => { const card = held && e.target.closest?.('.ivcard'); return card && card !== held ? card : null; };
const markCard = card => { for (const c of document.querySelectorAll('.ivcard')) c.classList.toggle('over', c === card); };
document.addEventListener('dragstart', e => {
  held = e.target.closest?.('.ivcard[draggable]');
  if (held && document.activeElement.matches('.ivcard input')) { held = null; return e.preventDefault(); }  // selecting the text in a box
  if (!held) return;
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', '');
});
document.addEventListener('dragover', e => {
  if (!held) return;
  const card = cardAt(e);
  markCard(card);
  if (card) e.preventDefault();
});
document.addEventListener('dragend', () => { held = null; markCard(null); });
document.addEventListener('drop', async e => {
  const card = cardAt(e);
  if (!card) return;
  e.preventDefault();
  const body = new URLSearchParams({v: card.dataset.v, a: held.dataset.id, b: card.dataset.id});
  try {
    const r = await fetch('/iv/order', {method: 'POST', body});
    if (!r.ok) throw r.status === 400 ? '处方已改动，请刷新页面' : r.status;
    history.replaceState(null, '', r.url);  // without edit=1
    location.reload();  // 修改病史 has the order too; the page stays scrolled where it is
  } catch (err) {
    alert('没有保存：' + (err instanceof TypeError ? '连不上服务器' : err));
  }
});
// A bottle's card changed: the same change made in the 修改病史 window's form, fetched fresh, and that sent as the window does, so the
// price, 皮试 and the nurse's message follow the same rules. change(form) makes it. One at a time.
let pouring = Promise.resolve();
const parsed = async r => new DOMParser().parseFromString(await r.text(), 'text/html');
function editBottle(v, change) {
  return pouring = pouring.then(async () => {
    try {
      const readings = document.querySelector('.visit [action="/vitals"]');
      if (readings && !await save(readings)) throw '测量数据没有保存';  // first: that window's form has them too
      const form = (await parsed(await fetch(`/p?id=${patientId}&v=${v}&edit=1`))).querySelector('#edit form');
      form.querySelectorAll('.added tbody').forEach(seatAll);
      change(form);
      if (!form.checkValidity()) throw '请检查填写的数字';
      const r = await fetch('/visit', {method: 'POST', body: fields(form)});
      if (!r.ok) throw r.status === 400 ? '请检查填写的内容' : r.status;
      if (document.getElementById('edit')) return location = r.url;  // that window is on the page too, with the old 处方
      const fresh = await parsed(r), box = document.activeElement, {name, value} = box, typing = box.matches('.ivcard input') && value !== box.defaultValue;
      if (readings) fresh.querySelector('.visit [action="/vitals"]').replaceWith(readings);  // with what is being typed in it
      for (const part of ['.visit', '.hist']) document.querySelector(part).replaceWith(fresh.querySelector(part));
      if (readings?.contains(box)) box.focus();
      const again = name && document.querySelector(`.ivcard [name="${name}"]`);  // the cursor stays where it went meanwhile
      if (again) { again.focus(); if (typing) again.value = value; }
    } catch (err) {
      alert('没有保存：' + (err instanceof TypeError ? '连不上服务器' : err));
      location.reload();
    }
  });
}
document.addEventListener('change', e => {
  const box = e.target, card = box.closest('.ivcard');
  if (!card || !box.name) return;
  const line = box.name.slice(1), boxes = box.matches('input') ? ['d', 'n'].map(k => card.querySelector(`[name=${k + line}]`)) : [box];
  if (box.matches('input') && !(+box.value > 0)) return void (box.value = box.defaultValue);  // emptied, or 0: as it was
  if (boxes.some(b => !b.value) && !box.matches('select')) return;  // 默认量: until there is a 单位数
  const values = boxes.map(b => [b.name, b.value]);
  editBottle(card.dataset.v, form => {
    for (const [name, value] of values) form.elements[name].value = value;
    if (box.matches('input')) form.elements['u' + line].checked = false;
  });
});
function takeOut(button, line) {
  const card = button.closest('.ivcard'), name = button.parentNode.firstChild.textContent.trim();
  if (confirm(`从处方中去掉 ${name}？`)) editBottle(card.dataset.v, form => drop(form.elements['t' + line].closest('tr')));
}
function addTo(button) {  // ＋ 加药: the window with the IV drugs, for this bottle
  const dialog = document.getElementById('addto'), card = button.closest('.ivcard');
  dialog.card = card;
  dialog.querySelector('h2 span').textContent = [...card.parentNode.children].indexOf(card) + 1;
  dialog.showModal();
  dialog.querySelector('.search').focus();
}
function pour(button, drug) {
  const dialog = button.closest('dialog'), {id, v} = dialog.card.dataset, {name, count, dose} = button.dataset;
  const n = count || prompt(`${name}：几个单位？（每个 ${dose}）`);
  if (n === null) return;
  if (!(+n > 0)) return alert('请填大于 0 的数');
  dialog.close();
  editBottle(v, form => {
    const row = form.querySelector(`.find tr[data-drug="${drug}"]`), box = row.querySelector('.tick');
    row.querySelector('.qty').value = n;
    box.checked = true;
    tick(box);
    join(row, form.elements['t' + id].closest('tr'));
  });
}
document.addEventListener('DOMContentLoaded', () => {  // a 基础疾病 just added: the window for its 目前治疗, then on to the next one
  const dialog = document.querySelector('dialog[data-new]');
  if (!dialog) return;
  dialog.showModal();
  dialog.addEventListener('close', () => document.querySelector('[data-tbody=diseaserows]').focus());
});
// Double-click a drug's name in a picker: a popup to change its 单位 / 单位剂量 / 默认单位数 (for every 病史 from now on, and for
// this one). Saved at once; the row is redrawn from the server, keeping what was ticked and typed in it.
function editDrug(name) {
  const d = name.dataset, row = name.closest('tr'), dialog = document.createElement('dialog');
  dialog.className = 'editdrug';
  dialog.innerHTML = `<div class=head><h3></h3><small class=saved>关闭时自动保存</small><button type=button class=x>⊗</button></div>
    <p>单位剂量（单位）× 默认单位数</p>
    <div class=amounts><input name=dose autofocus type=number step=any min=0 placeholder="单位剂量" title="单位剂量，如 0.75">
      (<input name=unit placeholder="单位" title="单位：g / mg / 粒 / 片 / 支">) × <input name=count type=number step=any min=0 placeholder="默认单位数" title="默认单位数，如 3"><small>阿奇霉素：0.5(g)*3</small></div>
    <label>单价（元 / <b class=pack></b>） <input class=qty name=price type=number step=any min=0></label>
    <p><button type=button class="green asnew">另存为新药品…</button></p>`;
  dialog.querySelector('h3').textContent = '修改药品：' + d.name;
  const f = name => dialog.querySelector(`[name=${name}]`);
  f('unit').value = d.unit; f('dose').value = d.per; f('count').value = d.count; f('price').value = d.price;
  showUnit(f('unit'));
  dialog.oninput = e => showUnit(e.target);
  const values = () => ['unit', 'dose', 'count', 'price'].map(k => f(k).value).join('|'), before = values(), save = dialog.querySelector('.x');
  dialog.onclose = () => dialog.remove();
  dialog.querySelector('.asnew').onclick = () => {  // the 新增药品 board, filled in from this one, which stays as it was
    const form = document.querySelector('#newdrug form'), box = form.elements, kept = Object.fromEntries(['unit', 'dose', 'count', 'price'].map(k => [k, f(k).value]));
    dialog.close();
    row.closest('.picker').querySelector('.adddrug').click();
    for (const [k, v] of Object.entries({...kept, name: d.name, maker: d.maker, cost: d.cost, note: d.note})) box[k].value = v;
    setTimeout(() => { showUnit(box.unit); box.name.focus(); box.name.select(); });
  };
  save.onclick = async () => {
    if (values() === before) return dialog.close();
    if (![...dialog.querySelectorAll('input')].every(i => i.checkValidity())) {
      if (confirm('还有修改没有保存。\n\n确定：放弃这些修改　取消：回去继续填')) dialog.close();
      return;
    }
    save.disabled = true;
    try {
      const body = new URLSearchParams({id: row.dataset.drug, unit: f('unit').value, dose: f('dose').value, count: f('count').value, price: f('price').value || 0});
      const r = await fetch('/drug/defaults', {method: 'POST', body});
      if (!r.ok) throw r.status === 400 ? '请检查单位剂量、默认单位数（大于 0 的数）和单价' : r.status;
      // the new row in place of each line of this drug, with that line's quantity and IV fluid carried over
      const html = await r.text(), added = addedOf(row);
      for (const old of row.closest('form').querySelectorAll(`tr[data-drug="${row.dataset.drug}"]`)) {
        const {id, bottle} = old.dataset, stock = inStock(old), was = [...old.querySelectorAll('input:not([type=hidden]), select')].map(el => [el.name, el.type === 'checkbox' ? el.checked : el.value]);
        old.insertAdjacentHTML('afterend', html);
        const fresh = old.nextElementSibling;
        rekey(fresh, id);
        if (stock) clear(fresh);
        else for (const [n, v] of was) {
          if (n === 'd' + id && +f('dose').value !== +d.per) continue;  // 单位剂量 just changed: the new one
          const el = fresh.querySelector(`[name="${n}"]`); if (el) el[el.type === 'checkbox' ? 'checked' : 'value'] = v;
        }
        const came = old.querySelector('[name^=k]');
        if (came) fresh.cells[1].append(came);
        old.remove();
        if (bottle) setBottle(fresh, added.querySelector(`tr[data-id="${bottle}"]`));  // still in the same bottle
        update(fresh);
      }
      seatAll(added);
      dialog.close();
    } catch (e) {
      alert('保存失败：' + e);
      save.disabled = false;
    }
  };
  document.body.append(dialog);
  dialog.showModal();
}
// Charts: what is under the mouse (data-tip), in a small window beside it
document.addEventListener('mouseover', e => {
  const text = e.target.closest?.('[data-tip]')?.dataset.tip, tip = document.getElementById('tip');
  if (tip) tip.hidden = !text;
  if (text) (tip || document.body.appendChild(Object.assign(document.createElement('div'), {id: 'tip'}))).textContent = text;
});
document.addEventListener('mousemove', e => {
  const tip = document.getElementById('tip');
  if (!tip || tip.hidden) return;
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + 'px';
  tip.style.top = (e.clientY + tip.offsetHeight + 24 > innerHeight ? e.clientY - tip.offsetHeight - 10 : e.clientY + 16) + 'px';
});
document.documentElement.addEventListener('mouseleave', () => { const tip = document.getElementById('tip'); if (tip) tip.hidden = true; });
// Home page: < and > turn the pages of its first block: 今日病人, and 数据
function turn(button, by) {
  const data = button.closest('.data'), pages = [...data.querySelectorAll('.pages > *')], [prev, next] = data.querySelectorAll('.totals button');
  const at = data.dataset.page = +data.dataset.page + by;
  pages.forEach((el, i) => el.hidden = i !== at - 1);
  prev.disabled = at === 1;
  next.disabled = at === pages.length;
  data.querySelector('[name=page]').value = at;  // changing 周 stays on this page
}
// Thin text boxes (.grow) as high as their text: while typing, and when they come into view or change width
function grow(box) {
  box.style.height = 'auto';
  box.style.height = box.scrollHeight + box.offsetHeight - box.clientHeight + 'px';
}
document.addEventListener('input', e => { if (e.target.matches('.grow')) grow(e.target); });
document.addEventListener('DOMContentLoaded', () => {
  const seen = new ResizeObserver(all => { for (const {target, contentRect} of all) if (contentRect.width !== target.wide) { target.wide = contentRect.width; grow(target); } });
  for (const box of document.querySelectorAll('.grow')) seen.observe(box);
});
function addHistory(k) {  // ＋ 其他病史, type chosen: its box, ready to type in
  const form = document.getElementById('hist' + k);
  document.getElementById('histnew').close();
  form.hidden = false;
  form.elements.text.focus();
}
// Drug forms: .pack, what the price is for (0.25g × 24), follows the boxes 单位剂量, 单位 and 默认单位数
function measured(unit, per) {  // [times, per, unit]: 160万 is 160 of 万; as measured() in ui.py
  const m = unit.match(/^[（(]?\s*(\d+(?:\.\d+)?)\s*([^\d\s/:：（）()]+)\s*[)）]?$/);
  return m ? [+m[1], (per || 1) * m[1], m[2]] : [1, per, /^\d/.test(unit) ? `（${unit}）` : unit];
}
function showUnit(input) {
  const box = input.form || input.closest('dialog'), get = k => box.querySelector(`[name=${k}]`).value.trim();
  const [, per, unit] = measured(get('unit') || '单位', +get('dose')), count = +get('count'), amount = +((per || count || 1).toFixed(6));
  for (const p of box.querySelectorAll('.pack')) p.textContent = amount + unit + (per && count ? ' × ' + count : '');
}
// Autosave: every form that edits something saved has data-autosave. What is in it (fields()) is compared with what was last
// saved: once a second, and at ✕, 返回, Enter in the last box of a window and Esc on a page, which all save and then leave (done()). data-autosave = on; new: a new 病史,
// made at its first change; close: saved only on leaving. data-back: the page to show afterwards; without it (其他病史, edited
// right on the patient's page) there is nothing to leave: saved also when the cursor leaves the box, or at Esc.
const autosaved = () => [...document.querySelectorAll('form[data-autosave]')];
const pageForm = () => document.querySelector('dialog[open]') ? null : autosaved().find(f => f.dataset.back && !f.closest('dialog'));
// What is not filled in properly and can be left out, so that all the rest is saved: drugs and operations, a device's boxes, the 日期.
// -> their elements; null: something else is wrong (a name missing), and nothing can be saved
function unfinished(form) {
  const out = new Set();
  for (const el of form.elements) {
    if (!el.willValidate || el.validity.valid) continue;
    const part = el.closest('.added tr, .vitals > div') || el.matches('.when') && el;
    if (!part) return null;
    out.add(part);
  }
  return out;
}
const called = part => part.querySelector?.('.dname')?.dataset.name || (part.matches('tr') ? part.cells[1].innerText.trim() : part.querySelector('small')?.textContent || '日期');
function fields(form) {  // as the server gets them: nothing empty, nothing of a drug that isn't ticked; in the order shown, which is the order of the 处方
  // unfinished: a drug that was saved before keeps the amount it was saved with, a new one is left out
  const out = new URLSearchParams(), off = unfinished(form) || new Set(), old = new URLSearchParams(form.saved || ''), gone = [];
  const amounts = /^[ndup]\d+$/, isGone = row => off.has(row) && !old.has(row.querySelector('.tick').name);
  for (const el of form.elements) {
    if (!el.name || el.value === '' || el.type === 'submit' || (el.type === 'checkbox' || el.type === 'radio') && !el.checked) continue;
    const row = el.closest('tr[data-id]');
    if (row?.querySelector('.tick:not(:checked)')) continue;
    if (row && off.has(row)) {
      if (el.matches('.tick') && isGone(row)) gone.push(row);
      if (isGone(row) || amounts.test(el.name)) continue;
      out.append(el.name, el.value);
      if (el.matches('.tick')) for (const [k, x] of old) if (amounts.test(k) && k.slice(1) === row.dataset.id.replace(/^\D/, '') && row.querySelector(`[name="${k}"]`)) out.append(k, x);
      continue;
    }
    if (off.has(el)) { if (old.has(el.name)) out.append(el.name, old.get(el.name)); continue; }
    if (el.type !== 'hidden' && off.has(el.closest('.vitals > div'))) continue;
    out.append(el.name, el.value);
  }
  for (const head of gone) {  // the first drug of a bottle left out: the next one is its first, with the fluid
    const [next, ...rest] = members(head).filter(m => !isGone(m)).map(m => m.dataset.id);
    if (!next) continue;
    out.delete('b' + next);
    for (const k of ['f', 'm']) {
      out.delete(k + next);
      const {value} = head.querySelector(`[name="${k + head.dataset.id}"]`);
      if (value) out.append(k + next, value);
    }
    for (const id of rest) out.set('b' + id, next);
  }
  return out;
}
function say(form, text, bad) {
  const note = form.querySelector('.saved');
  note.textContent = text;
  note.classList.toggle('bad', !!bad);
}
async function save(form) {  // -> is everything in it saved, but for what is unfinished()?
  while (form.busy) await form.busy;  // one at a time, so a new 病史 is made only once
  const body = fields(form), text = body.toString();
  if (text === form.saved) return true;
  const off = unfinished(form);
  if (!off) {
    say(form, '还没保存：有内容没填好', true);
    return false;
  }
  form.busy = (async () => {
    try {
      const making = form.dataset.autosave === 'new' && !form.elements.v;
      const r = await fetch(form.action, {method: 'POST', body, redirect: making ? 'follow' : 'manual'});
      if (!r.ok && r.type !== 'opaqueredirect') {
        form.failed = text;  // no use sending the same again
        throw r.status === 400 ? '请检查填写的内容' : r.status;
      }
      if (making) {  // from now on it changes that one
        form.made = new URL(r.url).searchParams.get('v');
        form.append(Object.assign(document.createElement('input'), {type: 'hidden', name: 'v', value: form.made}));
        body.append('v', form.made);
      }
      form.saved = body.toString();
      form.changed = true;
      say(form, '✓ 已自动保存' + (off.size ? `，没填好的不算：${[...off].map(called).join('、')}` : ''), off.size);
      return true;
    } catch (e) {
      say(form, '还没保存：' + (e instanceof TypeError ? '连不上服务器' : e), true);
      return false;
    } finally {
      form.busy = null;
    }
  })();
  return form.busy;
}
async function settled(form) {  // saves it. -> may one leave?
  if (!await save(form)) return confirm(LOST);
  const off = [...unfinished(form)].map(called);
  return !off.length || confirm(`没填好：${off.join('、')}。其他内容都已保存。\n\n确定：离开，不管没填好的　取消：回去继续填`);
}
async function done(form) {
  if (form.leaving) return;
  form.leaving = true;
  stored('left', Date.now());
  const dialog = form.closest('dialog');
  if (!await settled(form)) {
    form.leaving = false;
    if (dialog && !dialog.open) dialog.showModal();
    form.reportValidity();
    return;
  }
  const whole = form.checkValidity();
  form.saved = fields(form).toString();
  if (dialog && whole && !form.changed) {  // nothing new to show
    if (dialog.open) { dialog.close(); document.activeElement?.blur(); }  // not back on the button that opened it: Enter now leaves the page
    else form.leaving = false;
  } else location = form.dataset.back + (form.made ? '&v=' + form.made : '');
}
function newVisit() {  // 新增病史: its 日期 starts at the current minute, which alone is no change to save
  const form = document.querySelector('#new form'), box = form.elements.created, d = new Date();
  if (box.value === box.defaultValue && fields(form).toString() === form.saved) {
    box.value = box.defaultValue = new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16).replace('T', ' ');
    form.saved = fields(form).toString();
  }
  for (const p of form.querySelectorAll('[data-hist]')) {  // 其他病史 as it is on the page by now
    const text = document.querySelector(`#hist${p.dataset.hist} textarea`).value.trim();
    p.hidden = !text;
    p.lastChild.textContent = text;
  }
  document.getElementById('new').showModal();
}
function pickDay(button) {  // 日期's 📅: the browser's own calendar, opened at the day in the box
  const day = button.nextElementSibling, [y, m = '', d = ''] = button.form.elements.created.value.match(/\d+/g) || [''];
  day.value = `${y}-${m.padStart(2, 0)}-${d.padStart(2, 0)}`;
  day.showPicker();
}
function setDay(day) {  // a day picked: into the box, the time there stays
  const box = day.form.elements.created, time = (box.value.match(/\d+/g) || []).slice(3, 5).join(':');
  if (day.value) box.value = `${day.value} ${time}`.trim();
}
document.addEventListener('beforeinput', e => {  // 日期: the first key clears what was filled in ...
  if (e.target.matches?.('.when') && e.target.value === e.target.defaultValue) e.target.value = '';
});
document.addEventListener('focusout', e => {  // ... and left empty, it comes back
  if (e.target.matches?.('.when') && !e.target.value.trim()) e.target.value = e.target.defaultValue;
});
function saveNew(button) {  // 另存为新: the edit pages save nothing before one leaves them, so the old one stays as it was
  const form = button.form, {name} = form.elements, same = name.value.trim() === name.defaultValue.trim();
  if (form.getAttribute('action') === '/combo' ? !same : fields(form).toString() !== form.saved) return true;
  alert(same ? '请先改名字，再另存为新的' : '还没有改动');
  name.focus();
  name.select();
  return false;
}
async function editCombo(e) {  // 编辑, on a 联合用药 in a 病史: what is filled in is saved first; the edit page comes back here
  e.preventDefault();
  const {href} = e.target, form = e.target.closest('form');
  if (!await settled(form)) return form.reportValidity();
  const v = form.elements.v?.value;
  location = `${href}&p=${form.elements.id.value}` + (v ? `&v=${v}&edit=1` : '');
}
function finish(dialog) {  // Enter in a window's last box: as its ⊗ if it saves itself, else as its 添加
  const form = dialog.querySelector('form');
  if (!form) dialog.querySelector('.x').click();  // 修改药品
  else if (form.matches('[data-autosave]')) done(form);
  else if (!form.querySelector('.pick') || form.querySelector('.tick:checked')) form.requestSubmit();  // a 联合用药 needs a drug
}
for (const type of ['keydown', 'cancel']) document.addEventListener(type, e => {  // Esc closes no window (cancel: Esc pressed some other way)
  if (type === 'cancel' ? e.target.matches('dialog') : e.key === 'Escape' && !e.isComposing && document.querySelector('dialog[open]')) e.preventDefault();
}, true);
function closeTwice(dialog) {  // Enter twice in a window: as its last box's Enter, but one that adds something also closes empty, or (asked first) half filled in
  const form = dialog.querySelector('form:not([data-autosave])');
  if (!form) return finish(dialog);
  const ticked = form.querySelector('.tick:checked'), typed = ticked || [...form.querySelectorAll('input:not([type=checkbox], [type=radio]), textarea')].some(el => el.value !== el.defaultValue);
  if (typed && form.checkValidity() && (ticked || !form.querySelector('.pick'))) form.requestSubmit();
  else if (!typed || confirm(LOST)) dialog.querySelector('.x').click();
  else form.reportValidity();
}
let clicked = null;  // the button last pressed with the mouse: the cursor is on it only because of that
document.addEventListener('pointerdown', e => { clicked = e.target.closest?.('button'); }, true);
document.addEventListener('keydown', e => { if (e.key === 'Tab') clicked = null; }, true);
let entered = 0, enteredIn = null, sent = 0;  // when Enter was last pressed, and in which window; when a form was last sent
document.addEventListener('submit', e => { sent = e.timeStamp; if (e.target.matches('.person')) stored('left', Date.now()); }, true);  // left: one Enter too many does not leave the new patient's page again
document.addEventListener('keydown', e => {  // Enter twice quickly, anywhere in a window: save and close it. The first one does what it always does
  if (e.key !== 'Enter' || e.repeat || e.shiftKey || e.isComposing || e.keyCode === 229) return;
  const twice = e.timeStamp - entered < 300, top = () => [...document.querySelectorAll('dialog[open]')].pop(), dialog = top(), first = entered, last = enteredIn;
  const same = twice && last && (last === dialog || !last.open);  // not one that the first Enter opened
  entered = same ? 0 : e.timeStamp;
  enteredIn = dialog;
  if (!same) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  if (last !== dialog || sent >= first) return;  // the first one closed it, or sent it, already
  Promise.resolve(choosing).then(() => { if (top() === dialog) closeTwice(dialog); });  // the drug the first one chose is in first
}, true);
document.addEventListener('keydown', e => {  // Enter with the cursor nowhere: ←, one page up; on the 新病人 page: 创建, on to the patient's
  if (e.key !== 'Enter' || e.repeat || e.isComposing || e.keyCode === 229) return;
  const from = e.target, windows = document.querySelectorAll('dialog[open]');
  if (windows.length) {  // a 病史's window, the cursor in no text box: save and close it. A button got to by keyboard, or a list of them, is pressed
    const form = windows.length === 1 && windows[0].querySelector('form[data-autosave]');
    if (!form || !(from === document.body || from === windows[0] || from.matches('select, [type=checkbox]') || from === clicked && !from.closest('[data-arrows]'))) return;
    e.preventDefault();
    e.stopImmediatePropagation();  // not on to the next box
    return void done(form);
  }
  if (from !== document.body || Date.now() - stored('left') < 700) return;  // just closed a window with Enter: one too many
  const made = document.querySelector('form[action="/patient"]:not([data-autosave])');
  if (made) made.requestSubmit();
  else document.querySelector('a.back')?.click();
});
document.addEventListener('keydown', e => {  // Enter: on to the next box of the same form; Shift+Enter: a new line in a text box
  const from = e.target;
  if (e.isComposing || e.keyCode === 229) return;  // Chinese input: Enter and ↑ ↓ pick the word (229: Safari)
  const group = from.matches?.('button') && from.closest('[data-arrows]');
  if (group && e.key.startsWith('Arrow')) {  // a row of buttons: arrows move, Enter presses
    const all = [...group.querySelectorAll('button')], i = all.indexOf(from) + (/Left|Up/.test(e.key) ? -1 : 1);
    e.preventDefault();
    return void all[i]?.focus();
  }
  if (from.matches?.('.search[data-tbody]') && searchKey(e) || e.key !== 'Enter') return;
  if (from.list && from.value.trim()) {  // 疾病定位, 种类: the first suggestion that fits what was typed, if any
    const all = [...from.list.options].map(o => o.value), q = from.value.trim(), hit = all.includes(q) ? q : all.find(x => x.startsWith(q)) || all.find(x => x.includes(q));
    if (hit) { from.value = hit; from.dispatchEvent(new Event('input', {bubbles: true})); }
  }
  if (!from.matches?.('input:not([type=submit]), textarea, select') || from.matches('textarea') && e.shiftKey) return;
  if (from.matches('.vitals input') && !measure(from)) return e.preventDefault();
  const scope = from.closest('dialog, form');
  if (!scope) return;  // the home page's search boxes: each on its own
  const next = [...scope.querySelectorAll('input:not([type=checkbox], [type=radio], [type=hidden]), textarea')].find(
    el => from.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING && el.offsetWidth && !el.disabled && !el.readOnly);
  const dialog = from.closest('dialog');
  if (!next && dialog) {
    e.preventDefault();
    if (!e.repeat) finish(dialog);
    return;
  }
  // the last box: Enter adds a line, or sends a plain form (设置, 新病人); never one that saves itself, or has drugs to tick
  // (nor from a search box: that would press the form's first button, a ✕)
  if (next || !from.matches('textarea') && scope.querySelector('.pick, .saved, .ask:not(.areas)')) e.preventDefault();
  if (!next || e.repeat) return;  // repeat: held down
  next.focus();
  if (next.matches('input')) next.select();  // as Tab does
});
document.addEventListener('DOMContentLoaded', () => {
  for (const form of autosaved()) {
    form.saved = fields(form).toString();
    const dialog = form.closest('dialog');
    if (!dialog) continue;
    dialog.addEventListener('close', () => { if (form.leaving) form.leaving = false; else done(form); });
  }
  setInterval(() => {
    for (const form of autosaved()) {
      if (form.dataset.autosave === 'close' || form.leaving || form.busy) continue;
      const now = fields(form).toString();
      // changed, and nothing typed for a second; a number or date still being typed waits until its box is left
      if (now !== form.saved && now === form.seen && now !== form.failed && !(form.contains(document.activeElement) && document.activeElement.matches('[type=number], .when'))) save(form);
      form.seen = now;
    }
  }, 1000);
});
document.addEventListener('submit', e => {  // a button with its own formaction (删除) goes through as it is
  if (!e.target.matches('[data-autosave]')) return;
  if (e.submitter?.hasAttribute('formaction')) return void (e.target.saved = fields(e.target).toString());
  e.preventDefault();
  done(e.target);
});
document.addEventListener('click', e => {
  const form = e.target.closest?.('a.back') && !e.metaKey && pageForm();
  if (form) { e.preventDefault(); done(form); }
});
document.addEventListener('change', e => {
  const form = e.target.form;
  if (form?.matches('[data-autosave]:not([data-back])')) save(form);  // before a click elsewhere loads the page again
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !e.isComposing && e.target.form?.matches('[data-autosave]:not([data-back])')) return e.target.blur();
  const form = e.key === 'Escape' && !e.isComposing && pageForm();
  if (form) { e.preventDefault(); done(form); }
});
addEventListener('pageshow', e => {  // the browser's own Back, to an edit page left by 另存为新: as it is stored, not as it was changed
  if (e.persisted && autosaved().length) location.reload();
});
addEventListener('pagehide', () => {  // the window closed, or another link clicked: send what is left
  for (const form of autosaved())
    if (!form.busy && !form.leaving && fields(form).toString() !== form.saved && unfinished(form)) navigator.sendBeacon(form.action, fields(form));
});
// Patients open side by side: a strip of tabs on the doctor's pages, also inside a 病史's window (nothing outside an open window can be
// clicked). Each remembers where one was: the page, the window open on it, how far down, the cursor. Kept until closed: with ✕, by rank(), or with the browser's own tab.
const DOCTOR = self === top && !/^\/(nurse|camera)/.test(location.pathname);
const patientId = location.pathname === '/p' && new URLSearchParams(location.search).get('id');
const stored = (key, x) => x === undefined ? JSON.parse(sessionStorage.getItem(key) || 'null') : sessionStorage.setItem(key, JSON.stringify(x));
const tabs = () => stored('tabs') || [];  // [{id, name, place}]
const LOST = '还有修改没有保存。\n\n确定：放弃这些修改　取消：回去继续填';
function place() {  // where one is now, for restore()
  const q = new URLSearchParams(location.search), dialog = document.querySelector('#new[open], #edit[open]'), v = dialog?.querySelector('[name=v]')?.value, box = document.activeElement;
  if (patientId) for (const k of ['edit', 'add', 'care']) q.delete(k);
  if (v) { q.set('v', v); q.set('edit', 1); }
  return {url: location.pathname + (`${q}` && '?' + q), blank: !!dialog && !v, y: scrollY, down: dialog?.scrollTop, box: box?.name, caret: box?.name && box.matches('textarea, [type=tel], input:not([type])') ? box.selectionStart : null};
}
function restore(to) {
  if (to.blank) newVisit();
  const dialog = document.querySelector('dialog[open]'), box = to.box ? (dialog || document).querySelector(`[name="${to.box}"]`) : null;
  box?.focus({preventScroll: true});
  if (box && to.caret !== null) box.setSelectionRange(to.caret, to.caret);
  requestAnimationFrame(() => requestAnimationFrame(() => {  // once the text boxes have their height
    scrollTo(0, to.y);
    if (dialog) dialog.scrollTop = to.down;
  }));
}
async function ready() {  // before leaving the page: saves what saves itself, asks about the rest. -> leave?
  const typed = [...document.querySelectorAll('input:not([type=checkbox], [type=radio], [type=hidden], [readonly], .search, .weeks), textarea')]
    .some(el => el.offsetWidth && !el.closest('form[data-autosave]') && el.value !== el.defaultValue);
  if (typed && !confirm(LOST)) return false;
  const forms = autosaved();
  if (forms.some(f => f.leaving)) return false;  // on the way out already
  for (const form of forms) {
    form.leaving = true;
    if (await settled(form)) continue;
    for (const f of forms) f.leaving = false;
    form.reportValidity();
    return false;
  }
  return true;
}
async function goTo(url, to) {  // to: a place() to restore there
  if (!await ready()) return;
  if (to) stored('goto', to);
  location = url;
}
async function closeTab(id) {  // the patient on screen: their page too
  if (id === patientId && !await ready()) return;
  stored('tabs', tabs().filter(t => t.id !== id));
  if (id === patientId) location = '/'; else showTabs();
}
function showTabs() {
  for (const [i, host] of document.querySelectorAll('body, #new, #edit').entries()) {
    let nav = host.querySelector(':scope > nav.tabs');
    if (!tabs().length && !patientId) { nav?.remove(); continue; }
    if (!nav) {
      nav = document.createElement('nav');
      nav.className = 'tabs';
      nav.onmousedown = e => { if (!e.target.matches('input')) e.preventDefault(); };  // the cursor stays in its box, to come back to
      nav.innerHTML = '<div class=strip></div>' + (patientId ? `<div class=jump><input class=search data-tbody=jump${i} placeholder="🔍 其他病人：姓名 / 拼音 / 电话" autocomplete=off oninput="filter(this)">
        <div class=scroll><table><tbody id=jump${i}></tbody></table></div></div>` : '');
      host.prepend(nav);
    }
    nav.firstChild.replaceChildren(...tabs().map(t => {
      const tab = document.createElement('span'), [name, x] = [t.name, '✕'].map(text => Object.assign(document.createElement('button'), {type: 'button', textContent: text}));
      tab.className = t.id === patientId ? 'now' : '';
      name.onclick = () => openTab(t.id);
      x.onclick = () => closeTab(t.id);
      x.title = '关闭标签';
      tab.append(name, x);
      return tab;
    }));
  }
}
function openTab(id) {  // a patient's page, as it was left if they have a tab; else it makes one
  const t = tabs().find(t => t.id === id);
  if (id !== patientId) goTo(t ? t.place.url : '/p?id=' + id, t?.place);
}
async function findPatient(input) {  // the search beside the tabs
  const n = input.n = (input.n || 0) + 1, r = await fetch('/patients?q=' + encodeURIComponent(input.value.trim())), rows = r.ok ? await r.text() : '';
  if (n !== input.n) return;  // a newer keystroke is already being answered
  const tbody = document.getElementById(input.dataset.tbody);
  tbody.innerHTML = rows;
  input.hits = [...tbody.rows];
  mark(input, input.hits[0]);
}
document.addEventListener('click', e => {
  const row = e.target.closest?.('.jump a.row')?.closest('tr');
  if (!row || e.metaKey || e.ctrlKey) return;
  e.preventDefault();  // not as a plain link: what is open is saved first
  openTab(row.dataset.id);
});
async function rank() {  // tabs and the home page's 未结账: whoever should be back to pay about now comes first (portal.waiting); the other tabs keep their order
  try {
    const r = await fetch('/queue');
    if (!r.ok) return;
    const fresh = new DOMParser().parseFromString(await r.text(), 'text/html').body, list = document.querySelector('.queue:not(:has(>div:hover))');  // nothing moves under the mouse
    if (list && list.innerHTML !== fresh.innerHTML) {
      const at = [...list.querySelectorAll(':scope>div')].map(x => [x.scrollLeft, x.scrollTop]);
      list.innerHTML = fresh.innerHTML;
      list.querySelectorAll(':scope>div').forEach((x, i) => x.scrollTo(...at[i]));  // as far along as it was
    }
    const ids = which => [...fresh.querySelectorAll(which)].map(a => a.dataset.id), due = ids('[data-due]'), open = ids('[data-open]'), nth = t => due.indexOf(t.id) + 1 || due.length + 1;
    const all = tabs();
    for (const t of all) if (open.includes(t.id)) t.open = true;
    stored('tabs', all);
    // paid or 已关闭 since: the tab closes, unless it is the one on screen. One opened just to look somebody up never was open, and stays
    const next = all.filter(t => !t.open || open.includes(t.id) || t.id === patientId).sort((a, b) => nth(a) - nth(b));
    if (document.querySelector('.tabs:hover') || next.length === all.length && next.every((t, i) => t === all[i])) return;
    stored('tabs', next);
    showTabs();
  } catch (e) {}  // server restarting: again in 5 minutes
}
if (DOCTOR) {
  document.addEventListener('DOMContentLoaded', () => {
    const name = document.querySelector('[data-patient]')?.dataset.patient, all = tabs(), mine = all.find(t => t.id === patientId), to = stored('goto');
    if (name && mine) mine.name = name;
    else if (name) all.push({id: patientId, name, place: {url: '/p?id=' + patientId, y: 0}});
    stored('tabs', all);
    showTabs();
    rank();
    setInterval(rank, 5 * 60000);
    sessionStorage.removeItem('goto');
    if (to?.url === location.pathname + location.search) restore(to);
  });
  addEventListener('pagehide', () => {
    if (location.pathname === '/') return;
    const all = tabs(), mine = all.find(t => t.id === patientId), now = place();
    if (mine) mine.place = now;
    stored('tabs', all);
    stored('last', now);
  });
  document.addEventListener('submit', e => {  // 删除病人: no tab, and nothing to come back to
    if (e.target.getAttribute('action') !== '/patient/delete') return;
    stored('tabs', tabs().filter(t => t.id !== patientId));
    addEventListener('pagehide', () => sessionStorage.removeItem('last'));
  });
}
// Shortcuts (设置, 快捷键; KEYS from ui.page): home saves and goes one layer up: 病史 -> its patient -> main page; back goes down again the
// same way, each as it was left ('down', the places gone up from; forgotten once one goes elsewhere). On the main page without any: to the last page
const MODIFIERS = {Meta: '⌘', Control: '⌃', Alt: '⌥', Shift: '⇧'}, KEYNAMES = {ArrowLeft: '←', ArrowRight: '→', ArrowUp: '↑', ArrowDown: '↓', Space: '空格', Double: '连按两次', ...MODIFIERS};
const pressed = e => [...Object.keys(MODIFIERS).filter(m => e.getModifierState(m)), e.code].join('+');  // by the key's place: ⌥ changes its letter
const shown = keys => keys.split('+').map(k => KEYNAMES[k] || k.replace(/^(Key|Digit)/, '')).join(' ');
const newForm = () => document.querySelector('form.person:not([data-autosave])');
function shortcut(which) {  // -> was there anything to do?
  if (!DOCTOR) return false;
  if (which === 'save') {  // 创建, once: not if the first Enter sent it already. What that Enter chose in a search box is in first
    const form = newForm();
    if (form && performance.now() - (sent || -1e4) > 1500) Promise.resolve(choosing).then(() => form.requestSubmit());
    return !!form;
  }
  if (which === 'older' || which === 'newer') return visitBy(which === 'older' ? -1 : 1);
  if (which === 'left' || which === 'right') return tabBy(which === 'left' ? -1 : 1);
  if (which === 'home') return up();
  const down = stored('down') || [], to = down.pop() || location.pathname === '/' && stored('last');
  if (!to) return false;
  layer(to.url, () => down, to);
  return true;
}
function visitBy(by) {  // the same patient's 病史 before / after the one shown, in its window if one is open now
  const boxes = [...document.querySelectorAll('.hist .tl .box')], dialog = document.querySelector('#new[open], #edit[open]');
  const to = boxes[(dialog?.id === 'new' ? boxes.length : boxes.findIndex(b => b.matches('.sel'))) + by];  // a new one comes after them all
  if (!patientId || !to) return false;
  const url = to.querySelector('a').getAttribute('href').replace(dialog ? '' : '&edit=1', '');
  goTo(url, {url, y: scrollY, down: dialog?.scrollTop, caret: null});  // as far down as here, to compare
  return true;
}
function tabBy(by) {  // the patient's page in the next tab, round from the last to the first
  const all = tabs(), to = all[(all.findIndex(t => t.id === patientId) + by + all.length) % all.length];
  if (!patientId || !to || to.id === patientId) return false;
  goTo(to.place.url, to.place);
  return true;
}
function up() {
  const dialog = [...document.querySelectorAll('dialog[open]')].pop(), form = dialog?.querySelector('form[data-back]');
  if (dialog && !form) return dialog.querySelector('.x').click(), true;  // a small window: its ⊗
  const link = document.querySelector('a.back');
  if (!form && !link) return false;
  layer(() => form ? form.dataset.back + (form.made ? '&v=' + form.made : '') : link.href, () => [...stored('down') || [], place()]);
  return true;
}
async function layer(url, down, to) {  // url, down: worked out after saving, which gives a new 病史 its number
  if (!await ready()) return;
  stored('down', down());
  stored('layer', 1);  // the next page keeps 'down'
  if (to) stored('goto', to);
  location = typeof url === 'string' ? url : url();
}
let enterAt = -1e4;  // the last Enter, for Double+Enter
if (DOCTOR) {
  if (!stored('layer')) sessionStorage.removeItem('down');
  sessionStorage.removeItem('layer');
}
document.addEventListener('keydown', e => {
  if (e.isComposing || e.keyCode === 229) return;
  let keys = pressed(e);
  if (keys === 'Enter' && !e.repeat) {
    if (e.timeStamp - enterAt < 300) keys = 'Double+Enter';
    enterAt = keys === 'Enter' ? e.timeStamp : -1e4;
  } else if (!e.repeat) enterAt = -1e4;
  const which = Object.keys(KEYS).find(k => KEYS[k] === keys && (k !== 'save' || newForm()));
  if (e.target.matches?.('.keybox') && e.key !== 'Tab') return setKey(e, keys);
  if (!which || self === top && !DOCTOR) return;
  // in the 护士站 and 图片 frames too. Nothing to do: it moves the cursor in a text box as usual, but never goes through the browser's history
  const did = !e.repeat && top.shortcut(which);
  if (did || !e.target.matches?.('input, textarea')) e.preventDefault();
  if (did) e.stopImmediatePropagation();
}, true);
function setKey(e, keys) {  // 设置: the next keys pressed in the box are the new shortcut
  e.preventDefault();
  e.stopImmediatePropagation();
  if (e.key in MODIFIERS || e.repeat) return;
  const {form, dataset: {key}} = e.target, ok = /^(Meta|Control|Alt)\+|^(Shift\+)?F\d/.test(keys) || key === 'save' && keys === 'Double+Enter', taken = Object.keys(KEYS).some(k => k !== key && KEYS[k] === keys);
  if (!ok || taken) return void (form.querySelector('.said').textContent = key === 'save' && keys === 'Enter' ? '再快按一次 Enter' : taken ? '另一个快捷键已经用了 ' + shown(keys) : shown(keys) + ' 不行：要带 ⌘、⌃ 或 ⌥');
  for (const k in KEYS) form.elements[k].value = k === key ? keys : KEYS[k];
  form.submit();
}
document.addEventListener('DOMContentLoaded', () => { for (const box of document.querySelectorAll('.keybox')) box.value = shown(KEYS[box.dataset.key]); });
// Home page: 未找到？点击添加新病人 takes a Chinese name typed in the patient search along to the new-patient form
function newPatient(link) {
  const q = document.querySelector('[data-tbody=prows]').value.trim();
  link.href = /^[\u4e00-\u9fff·]+$/.test(q) ? '/p?name=' + encodeURIComponent(q) : '/p';
  document.querySelector('[data-tbody=prows]').value = '';
}
// Pages made with page(refresh=True) (nurse queue, camera, photos, nurse station): every 2 s, fetch the page again
// and if it changed, swap in the new #live part (or the whole body if there is none). No reload, so nothing flickers,
// and on the camera page the photo picker, which is outside #live, is never disturbed.
function live() {
  setInterval(async () => {
    try {
      const fresh = new DOMParser().parseFromString(await (await fetch(location.href)).text(), 'text/html');
      const part = document.getElementById('live') ? '#live' : 'body', now = document.querySelector(part), next = fresh.querySelector(part);
      if (next && !now.querySelector('button:active') && now.innerHTML !== next.innerHTML) now.innerHTML = next.innerHTML;
    } catch (e) {}  // server restarting or Wi-Fi gone: try again in 2 s
  }, 2000);
}
// Nurse's phone, 查询病人: the patients found, while typing; the address keeps what was typed, for coming back
async function findRecords(input) {
  const n = input.n = (input.n || 0) + 1, url = '/nurse/search?q=' + encodeURIComponent(input.value.trim());
  const r = await fetch(url);
  if (!r.ok) return;
  const found = (await parsed(r)).getElementById('found');
  if (n !== input.n) return;  // a newer keystroke is already being answered
  document.getElementById('found').replaceWith(found);
  history.replaceState(null, '', url);
}
addEventListener('pageshow', e => { if (e.persisted && location.pathname.startsWith('/nurse')) location.reload(); });  // back to a page the phone kept: ask the server again
// Address -> approximate spot on an OpenStreetMap map (医院地址 in settings). Only that address is sent,
// to OpenStreetMap's free geocoder (Nominatim, max 1 request a second); it rarely knows Chinese house numbers, so it
// falls back to the street. Hidden lat / lon inputs in the form get the spot found.
async function locate(input) {
  const box = input.form.querySelector('.addrmap'), note = box.querySelector('small'), q = input.value.trim();
  const spot = input.form.elements;
  if (spot.lat) spot.lat.value = spot.lon.value = '';  // until found again
  box.hidden = !q;
  if (!q) return;
  box.querySelector('a').href = 'https://maps.apple.com/?q=' + encodeURIComponent(q);
  note.textContent = '查找中…';
  const tries = [...new Set([q, q.replace(/\d+号.*$/, '').trim()])].filter(Boolean);
  try {
    for (const [n, text] of tries.entries()) {
      if (n) await new Promise(wait => setTimeout(wait, 1100));
      const [hit] = await (await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language=zh'
                                       + '&q=' + encodeURIComponent(text))).json();
      if (input.value.trim() !== q) return;  // changed since: that one is being looked up
      if (hit) {
        if (spot.lat) { spot.lat.value = hit.lat; spot.lon.value = hit.lon; }
        drawMap(box.querySelector('.map'), +hit.lat, +hit.lon);
        note.textContent = n ? '找不到门牌号，显示街道：' + text : '';
        return;
      }
    }
    note.textContent = '地图上找不到这个地址';
  } catch (e) {
    note.textContent = '连不上地图（没有网络？）';
  }
}
function showMap(box) {  // a spot already known (the saved 医院地址): ui.map_box puts it in data-lat / data-lon
  box.hidden = false;
  box.querySelector('a').href = 'https://maps.apple.com/?q=' + encodeURIComponent(box.dataset.address);
  drawMap(box.querySelector('.map'), +box.dataset.lat, +box.dataset.lon);
}
function drawMap(map, lat, lon) {  // OpenStreetMap's map pictures (256 px tiles) around (lat, lon), 📍 in the middle
  const z = 16, n = 2 ** z, rad = lat * Math.PI / 180;  // zoom 16: a few streets across
  const x = (lon + 180) / 360 * n, y = (1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2 * n;  // tile coordinates
  let html = '<b class=pin>📍</b><small class=osm>© OpenStreetMap</small>';
  for (let i = Math.floor(x) - 2; i <= Math.floor(x) + 2; i++)
    for (let j = Math.floor(y) - 1; j <= Math.floor(y) + 1; j++)
      html += `<img src="https://tile.openstreetmap.org/${z}/${i}/${j}.png" style="left:calc(50% + ${(i - x) * 256}px);top:calc(50% + ${(j - y) * 256}px)">`;
  map.innerHTML = html;
}
// Vital signs: Enter in a device's last box makes what is in its boxes one measurement, a line under them with the time (as vitals_cards() in
// patient.py writes them), and empties them for the next. -> on to the next box?
function measure(from) {
  const card = from.closest('.vitals > div'), boxes = [...card.querySelectorAll('input.qty')], {form} = from;
  if (from !== boxes.at(-1) || !boxes.some(b => b.value || b.validity.badInput)) return true;
  if (!boxes.every(b => b.reportValidity())) return false;
  const d = new Date(), now = new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16).replace('T', ' ');
  const n = Math.max(0, ...[...form.querySelectorAll('.readings [type=hidden]')].map(x => +x.name.slice(5))) + 1, row = card.querySelector('.readings tbody').insertRow();
  row.insertCell().textContent = now.slice(11);
  for (const b of boxes) row.insertCell().innerHTML = b.value && `<b>${+b.value}</b>${b.dataset.unit}`;
  row.insertCell().innerHTML = `<button type=button class=link title="删除这次测量" onclick="unmeasure(this)">✕</button><input type=hidden name=vital${n}>`;
  row.querySelector('[type=hidden]').value = now + boxes.filter(b => b.value).map(b => ` ${b.name}=${+b.value}`).join('');
  for (const b of boxes) { b.value = ''; b.required = false; }
  if (form.dataset.autosave !== 'close') save(form);  // else with the rest, on closing
  return true;
}
function unmeasure(button) {  // ✕ on a line
  const {form} = button;
  button.closest('tr').remove();
  if (form.dataset.autosave !== 'close') save(form);
}
// Prescription pickers (pages/rx.py): a ticked row is prescribed and needs its quantity (or price)
function tick(box) {
  const row = box.closest('tr'), n = row.querySelector('.qty');
  if (!box.checked) return drop(row);
  take(row);
  if (!row.querySelector('.open input')?.checked) {  // not 默认量
    if (!n.value && row.dataset.count) n.value = row.dataset.count;  // its 默认单位数, if it has one
    chosen(row, n.value && window.event?.target === box);  // ticked by hand, nothing left to fill in: on to the next
    if (!n.value) n.focus();
  }
  update(row);
}
function typed(input) {  // in an added row. Emptied, it stays there and needs a number; ✕ takes it out
  const row = input.closest('tr'), open = row.querySelector('.open input');
  if (open && input.matches('.qty')) open.checked = false;
  update(row);
}
function leaveOpen(open) {  // 默认: the amount is left open; pressed again, it needs one after all
  const row = open.closest('tr'), n = row.querySelector('.qty');
  if (open.checked) {
    n.value = '';
  } else n.focus();
  update(row);
}
function update(row) {  // what a ticked row needs, and a drug's 总量 = 单位剂量 × 单位数
  const on = row.querySelector('.tick').checked, n = row.querySelector('.qty'), per = row.querySelector('.per');
  for (const el of [n, per]) {
    if (!el) continue;
    el.required = on && !(el === n && row.querySelector('.open input')?.checked);
    el.setCustomValidity(on && el.dataset.positive && el.value !== '' && +el.value <= 0 ? '数量须大于 0' : '');
  }
  const sum = row.querySelector('output');
  if (per) sum.textContent = n.value && per.value ? +(n.value * per.value * sum.dataset.times).toFixed(6) : '—';
}
function combo(box) {  // 联合用药: add (take out) each of its drugs, filling in the saved quantity; they show in their own pickers,
  // those in the same picker right under the combo, in order
  const row = box.closest('tr'), {form} = box, id = box.name.slice(1), lines = JSON.parse(box.dataset.fill);
  if (box.checked) {
    chosen(row, true);
    row.dataset.marked = 1;
    take(row);
    return fill(form, lines, row);
  }
  const mine = [...form.querySelectorAll('.added [name^=k]')].filter(k => k.value === id).map(k => k.closest('tr'));
  if (!mine.length && !row.dataset.marked)  // from before its lines said so (k<line>): one of each of its drugs
    for (const [line] of lines) { const t = form.elements['t' + line]; if (t?.checked && !form.elements['k' + line]) mine.push(t.closest('tr')); }
  mine.forEach(drop);
  drop(row);
}
function rxDays(button) {  // 使用上次相同处方: the time axis of earlier 处方, the latest in view; one is filled in: takes it out again
  const axis = button.parentNode.querySelector('.tl'), {form} = button;
  if (form.reused) {
    unfill(form);
    for (const b of axis.querySelectorAll('.sel')) b.classList.remove('sel');
    button.textContent = '使用上次相同处方';
    button.className = '';
    return;
  }
  axis.hidden = !axis.hidden;
  axis.scrollLeft = axis.scrollWidth;
  if (!axis.hidden) [...axis.querySelectorAll('button')].pop().focus();  // Enter: the latest; ← → another day
}
function unfill(form) {  // what sameRx() did, undone: what it added goes, and a drug ticked before has its own amount and bottle again
  for (const name of form.reused || []) {
    const t = form.elements[name];
    if (t?.checked) drop(t.closest('tr'));
  }
  const own = (form.own || []).filter(([id]) => form.elements['t' + id]?.checked);
  if (own.length) fill(form, own);
  form.reused = form.own = null;
}
function sameRx(day) {  // a day on it (patient.past_rx): added to what is ticked already; a drug that is gets that day's amounts
  const form = day.closest('form'), [drugs, combos] = JSON.parse(day.dataset.fill);
  const ticked = () => [...form.querySelectorAll('.pick .tick:checked')].map(t => t.name);
  unfill(form);  // another day was chosen before: its drugs go again
  const before = ticked(), head = row => row.dataset.bottle || row.dataset.id;
  const had = [...form.querySelectorAll('.added tr')].filter(row => row.querySelector('.per')), given = drugs.map(([id]) => `${id}`);
  const touched = had.filter(row => given.includes(row.dataset.id)).map(head);  // the bottles that change, for unfill(): as fill() takes them
  form.own = had.filter(row => touched.includes(head(row))).map(row => {
    const value = k => form.elements[k + row.dataset.id]?.value;
    return [row.dataset.id, row.querySelector('.open input')?.checked ? 0 : value('n'), value('d'), row.dataset.bottle, value('f'), value('m'), value('k')];
  });
  for (const id of combos) {  // only ticked: its drugs are among the others, as they were prescribed
    const box = form.elements['c' + id];
    if (box) { box.checked = true; take(box.closest('tr')); box.closest('tr').dataset.marked = 1; }
  }
  fill(form, drugs);
  form.reused = ticked().filter(name => !before.includes(name));
  const axis = day.parentNode, button = axis.parentNode.querySelector('button');
  for (const b of axis.querySelectorAll('.box')) b.classList.toggle('sel', b === day);
  axis.hidden = true;
  button.textContent = `✓ 已填入 ${day.dataset.day} 的处方，再点取消`;
  button.className = 'green';
}
function fill(form, drugs, below) {  // add drugs [line, 单位数, 单位剂量, 同瓶 with, fluid, ml, 联合用药 it came with]. below: the 联合用药's row; without it (sameRx) bottles and fluids are set anew
  const rows = {}, combo = below?.dataset.id.slice(1);
  for (const [id, n, per, , fl, ml, came] of drugs) {
    let row = lineRow(form, id);
    // there already: it gets this amount, but an IV drug of a 联合用药 is in a bottle of its own: one more
    if (row && below && !inStock(row) && row.querySelector('.samebottle')) row = form.querySelector(`.find tr[data-drug="${id % COPY}"]`) || row;
    if (!row) continue;
    const was = !inStock(row), key = row.dataset.id, from = combo || came, field = k => form.elements[k + key];
    rows[id] = row;
    if (!below) leave(row);
    field('t').checked = true;
    take(row);
    if (field('f') && (!below || fl != null || ml != null)) { field('f').value = fl ?? ''; field('m').value = ml ?? ''; }  // a 联合用药 without a fluid (默认) leaves the one chosen
    field('n').value = n || '';
    field('u').checked = n === 0;  // 默认量
    field('d').value = per;
    field('k')?.remove();
    if (from) row.cells[1].append(Object.assign(document.createElement('input'), {type: 'hidden', name: 'k' + key, value: from}));
    if (row.parentNode === below?.parentNode) { below.after(row); below = row; }
    else if (!was) row.parentNode.append(row);  // last, so they come in their order
    tick(field('t'));
  }
  for (const [id, , , bottle] of drugs) {  // 同瓶, as saved
    const row = rows[id];
    let head = bottle && rows[bottle];
    if (head?.dataset.bottle) head = lineRow(form, head.dataset.bottle);  // that one is in another's bottle already: all in there
    if (row && head && head !== row && row.dataset.bottle !== head.dataset.id) join(row, head);
  }
  for (const tbody of form.querySelectorAll('.added tbody')) seatAll(tbody);  // rows were moved: bottles back together
}
// The human model in the 病史 dialog (assets/body.svg, data-site), archived, see ui.BODY
function pick(e) {  // a click on it -> 疾病定位
  const el = e.target.closest('[data-site]');
  if (!el) return;
  const input = e.currentTarget.closest('form').elements.site;
  input.value = el.dataset.site;
  show(input);
}
function show(input) {  // highlight the pictures that match what is in the input
  for (const el of input.form.querySelectorAll(`[data-${input.name}]`)) el.classList.toggle('on', el.dataset[input.name] === input.value);
}
