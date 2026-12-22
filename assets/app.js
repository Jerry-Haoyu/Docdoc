// The page's only script; ui.page() puts it in every page.
// filter(): search-as-you-type. Asks /match for the ids that match (best first), then shows only those rows (<tr data-id=...>) in that order.
// Matching itself (pinyin, typos) is Python: see search.py.
async function filter(input) {
  const tbody = document.getElementById(input.dataset.tbody), n = input.n = (input.n || 0) + 1;
  tbody.all = tbody.all || [...tbody.rows];
  const q = input.value.trim();
  const ids = q ? await (await fetch(`/match?kind=${input.dataset.kind}&q=${encodeURIComponent(q)}`)).json() : null;
  if (n !== input.n) return;  // a newer keystroke is already being answered
  const rows = ids ? ids.map(id => tbody.querySelector(`tr[data-id="${id}"]`)).filter(Boolean) : input.dataset.drop ? [] : tbody.all;
  const kept = tbody.all.filter(row => row.querySelector('.tick:checked') && !rows.includes(row));  // ticked rows stay, on top
  for (const row of tbody.all) row.hidden = true;
  for (const row of [...kept, ...rows]) { row.hidden = false; tbody.append(row); }
  seatAll(tbody);  // a shared bottle stays together
}
// ➕未找到需要的药物？添加, next to a drug picker's search box: the full 新增药品 board, on top of whatever is open, with the
// picker's 种类 and what was typed in the search filled in. Always offered: the same drug may come from another 厂商.
function openDrug(button, prefix, route, fluids) {
  const dialog = document.getElementById('newdrug'), form = dialog.querySelector('form');
  form.reset();
  form.elements.route.value = route;
  form.elements.name.value = button.parentNode.querySelector('.search').value.trim();
  Object.assign(dialog.dataset, {prefix, fluids});
  dialog.onclose = () => { delete dialog.dataset.prefix; form.reset(); };  // the home page's own 新增药品 button opens it too
  dialog.showModal();
  form.elements[form.elements.name.value ? 'maker' : 'name'].focus();
}
function addRow(prefix, route, html) {  // a drug just made: its row (drug.drug_row_page), ticked, on top of the picker for its 种类
  const kind = {口服: 'oral', 静脉注射: 'iv', 外用: 'ext'}[route], id = html.match(/data-id=(\d+)/)[1];
  let mine;
  for (const tbody of document.querySelectorAll(`tbody[id$="${kind}"]`)) {  // 新增病史 and 修改病史 can both be on the page
    let row = tbody.querySelector(`tr[data-id="${id}"]`);
    const isNew = !row, box = () => row.querySelector('.tick');
    if (isNew) {
      tbody.insertAdjacentHTML('afterbegin', html);
      row = tbody.firstElementChild;
      if (tbody.all) tbody.all.unshift(row);
    }
    if (tbody.id === prefix + kind) {
      mine = row;
      row.hidden = false;
      tbody.prepend(row);
      if (!box().checked) { box().checked = true; tick(box()); }
    } else if (isNew) {  // there it can only be searched for
      box().checked = false;
      tick(box());
      for (const n of row.querySelectorAll('.qty, .count')) n.value = '';
      row.hidden = true;
    }
    seatAll(tbody);
  }
  return mine;
}
async function createDrug(e) {  // the board's 添加
  const form = e.target, dialog = form.closest('dialog'), button = form.querySelector('.big'), {prefix, fluids} = dialog.dataset;
  if (!prefix) return;  // not opened from a picker: an ordinary form
  e.preventDefault();  // stay here: the 病史 underneath is not saved yet
  button.disabled = true;  // one click, one drug
  try {
    const body = new URLSearchParams(new FormData(form));
    body.set('fluids', fluids);  // answer with the row
    const r = await fetch('/drug', {method: 'POST', body});
    if (!r.ok) throw r.status === 400 ? '请检查填写的数字（单位剂量和默认单位数须大于 0）' : r.status;
    const row = addRow(prefix, body.get('route'), await r.text());
    dialog.close();
    row.scrollIntoView({block: 'nearest'});
    row.querySelector('.count, .qty').focus();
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
    for (const k of ['f', 'm'])  // the next drug is the bottle's first now: the fluid is on it
      next.querySelector(`[name=${k}${next.dataset.id}]`).value = row.querySelector(`[name=${k}${row.dataset.id}]`).value;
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
document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.pick tbody').forEach(seatAll));  // as saved
// 同瓶 by dragging: an IV drug's name dropped on a ticked IV drug goes into that one's bottle (ticked too, if it wasn't).
let dragged = null;  // the row being dragged
function bottleAt(e) {  // the first drug of the bottle under the mouse, if the dragged drug can go in
  const over = dragged && e.target.closest?.('tr');
  if (!over || over.parentNode !== dragged.parentNode || !over.querySelector('.samebottle') || !over.querySelector('.tick').checked) return null;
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
  join(row, head);
  if (!box.checked) { box.checked = true; tick(box); }  // fills in its 默认单位数, or asks for the amount
});
document.addEventListener('dragend', () => { dragged = null; dropMark(null); });
// Double-click a drug's name in a picker: a popup to change its 单位 / 单位剂量 / 默认单位数 (for every 病史 from now on, and for
// this one). Saved at once; the row is redrawn from the server, keeping what was ticked and typed in it.
function editDrug(name) {
  const d = name.dataset, row = name.closest('tr'), dialog = document.createElement('dialog');
  dialog.className = 'editdrug';
  dialog.innerHTML = `<h3></h3>
    <label>单位 <input class=qty name=unit placeholder="g / 粒 / 片"></label>
    <label>单位剂量 <input class=qty name=dose type=number step=any min=0 placeholder="如 0.75"></label>
    <label>默认单位数 <input class=qty name=count type=number step=any min=0 placeholder="如 3"></label>
    <p><small>开处方时：单位数 × 单位剂量 = 总量；也可以直接填总量</small></p>
    <p class=pay><button type=button class=green>保存</button><button type=button class=gray>取消</button></p>`;
  dialog.querySelector('h3').textContent = '修改药品：' + d.name;
  const f = name => dialog.querySelector(`[name=${name}]`);
  f('unit').value = d.unit; f('dose').value = d.per; f('count').value = d.count;
  const [save, cancel] = dialog.querySelectorAll('button');
  cancel.onclick = () => dialog.close();
  dialog.onclose = () => dialog.remove();
  dialog.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); save.click(); } };  // Enter saves, not the 病史
  save.onclick = async () => {
    if (![...dialog.querySelectorAll('input')].every(i => i.reportValidity())) return;
    save.disabled = true;
    try {
      const body = new URLSearchParams({id: row.dataset.id, fluids: d.fluids, unit: f('unit').value, dose: f('dose').value, count: f('count').value});
      const r = await fetch('/drug/defaults', {method: 'POST', body});
      if (!r.ok) throw r.status === 400 ? '请检查单位剂量和默认单位数（大于 0 的数）' : r.status;
      // the new row, with this row's tick, quantity and IV fluid carried over
      const was = [...row.querySelectorAll('input, select')].map(el => [el.name, el.type === 'checkbox' ? el.checked : el.value]);
      row.insertAdjacentHTML('afterend', await r.text());
      const fresh = row.nextElementSibling, tbody = row.parentNode, bottle = row.dataset.bottle;
      for (const [n, v] of was) {
        if (n === 'd' + row.dataset.id && +f('dose').value !== +d.per) continue;  // 单位剂量 just changed: the new one
        const el = fresh.querySelector(`[name="${n}"]`); if (el) el[el.type === 'checkbox' ? 'checked' : 'value'] = v;
      }
      const box = fresh.querySelector('.tick');
      fresh.querySelector('.qty').required = box.checked;
      const n = fresh.querySelector('.count');
      if (n?.value) counted(n);  // 单位数 kept: 总量 by the new 单位剂量
      if (tbody.all) tbody.all[tbody.all.indexOf(row)] = fresh;
      row.remove();
      if (bottle) join(fresh, tbody.querySelector(`tr[data-id="${bottle}"]`));  // still in the same bottle
      seatAll(tbody);
      dialog.close();
    } catch (e) {
      alert('保存失败：' + e);
      save.disabled = false;
    }
  };
  document.body.append(dialog);
  dialog.showModal();
}
// Home page, 数据: < and > swap its two pages
function turn(button) {
  const data = button.closest('.data');
  for (const el of data.querySelectorAll('.pages > *')) el.hidden = !el.hidden;
  for (const b of data.querySelectorAll('.totals button')) b.disabled = !b.disabled;
  const page = data.querySelector('[name=page]');  // changing 周 stays on this page
  page.value = 3 - page.value;
}
// Home page: 未找到？点击添加新病人 takes a Chinese name typed in the patient search along to the new-patient form
function newPatient(link) {
  const q = document.querySelector('[data-tbody=prows]').value.trim();
  link.href = /^[\u4e00-\u9fff·]+$/.test(q) ? '/p?name=' + encodeURIComponent(q) : '/p';
}
// Pages made with page(refresh=True) (nurse queue, camera, photos, nurse station): every 2 s, fetch the page again
// and if it changed, swap in the new #live part (or the whole body if there is none). No reload, so nothing flickers,
// and on the camera page the photo picker, which is outside #live, is never disturbed.
function live() {
  setInterval(async () => {
    try {
      const fresh = new DOMParser().parseFromString(await (await fetch(location.href)).text(), 'text/html');
      const part = document.getElementById('live') ? '#live' : 'body', now = document.querySelector(part), next = fresh.querySelector(part);
      if (next && now.innerHTML !== next.innerHTML) now.innerHTML = next.innerHTML;
    } catch (e) {}  // server restarting or Wi-Fi gone: try again in 2 s
  }, 2000);
}
// Address -> approximate spot on an OpenStreetMap map (new patient, and 医院地址 in settings). Only the address is sent,
// to OpenStreetMap's free geocoder (Nominatim, max 1 request a second); it rarely knows Chinese house numbers, so it
// falls back to the street. data-near="lat,lon" (the clinic) limits the search to about 30 km around it, so a street
// name found in many cities means the one nearby. Hidden lat / lon inputs in the form, if any, get the spot found.
async function locate(input) {
  const box = input.form.querySelector('.addrmap'), note = box.querySelector('small'), q = input.value.trim();
  const spot = input.form.elements;
  if (spot.lat) spot.lat.value = spot.lon.value = '';  // until found again
  box.hidden = !q;
  if (!q) return;
  box.querySelector('a').href = 'https://maps.apple.com/?q=' + encodeURIComponent(q);
  note.textContent = '查找中…';
  const [lat0, lon0] = (input.dataset.near || '').split(',').map(Number);
  const near = input.dataset.near ? `&bounded=1&viewbox=${lon0 - .3},${lat0 + .3},${lon0 + .3},${lat0 - .3}` : '';
  const tries = [...new Set([q, q.replace(/\d+号.*$/, '').trim()])].filter(Boolean);
  try {
    for (const [n, text] of tries.entries()) {
      if (n) await new Promise(wait => setTimeout(wait, 1100));
      const [hit] = await (await fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language=zh'
                                       + near + '&q=' + encodeURIComponent(text))).json();
      if (hit) {
        if (spot.lat) { spot.lat.value = hit.lat; spot.lon.value = hit.lon; }
        drawMap(box.querySelector('.map'), +hit.lat, +hit.lon);
        note.textContent = n ? '找不到门牌号，显示街道：' + text : '';
        return;
      }
    }
    note.textContent = near ? '医院附近找不到这个地址' : '地图上找不到这个地址';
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
// Prescription pickers (pages/rx.py): a ticked row is prescribed and needs its quantity (or price)
function tick(box) {
  const amount = box.closest('tr').querySelector('.qty');
  amount.required = box.checked;
  if (!box.checked) {
    amount.setCustomValidity('');  // an unticked row is not prescribed, whatever its amount
    leave(box.closest('tr'));  // out of any shared bottle
  }
  if (box.checked && !amount.value) {  // its 默认单位数, if it has one
    const row = box.closest('tr'), n = row.querySelector('.count'), count = row.dataset.count;
    if (count && n) { n.value = count; counted(n); }
    else if (count) { amount.value = count; amount.setCustomValidity(''); }
    else (n || amount).focus();
  }
}
function counted(el) {  // 单位数 or 单位剂量 typed: 总量 = 单位数 × 单位剂量
  const row = el.closest('tr'), amount = row.querySelector('.qty'), n = row.querySelector('.count'), per = row.querySelector('.per');
  if (n.value === '' && el === per) return;  // the 总量 was typed in, or nothing yet
  amount.value = n.value === '' || per.value === '' ? '' : +(n.value * per.value).toFixed(6);
  if (n.value !== '' && per.value === '') return;  // being retyped: still prescribed, and the empty 总量 can't be saved
  typed(amount);
}
function typed(amount, direct) {  // typing a quantity ticks the row; clearing it unticks. direct: the 总量 typed in, not counted
  const count = direct && amount.closest('tr').querySelector('.count');
  if (count) count.value = '';
  const box = amount.closest('tr').querySelector('.tick');
  box.checked = amount.value !== '';
  amount.required = box.checked;
  amount.setCustomValidity(amount.dataset.positive && amount.value !== '' && +amount.value <= 0 ? '数量须大于 0' : '');
}
function combo(box) {  // 联合用药: (un)tick each of its drugs, filling in the saved quantity; they show in their own pickers
  const form = box.form;
  let below = box.closest('tr');  // drugs in the same picker go right under the combo, in order
  for (const [id, qty] of JSON.parse(box.dataset.fill)) {
    const t = form.elements['t' + id];
    if (!t) continue;
    t.checked = box.checked;
    if (box.checked) {
      form.elements['q' + id].value = qty;  // the 总量
      if (form.elements['n' + id]) form.elements['n' + id].value = '';
      form.elements['q' + id].setCustomValidity('');  // a combo's quantity is always above 0
      const row = t.closest('tr');
      row.hidden = false;
      if (row.parentNode === below.parentNode) { below.after(row); below = row; }
    }
    tick(t);
  }
  for (const tbody of form.querySelectorAll('.pick tbody')) seatAll(tbody);  // rows were moved: bottles back together
}
function node(link, e) {  // timeline: click = view that 病史, double click = edit it
  e.preventDefault();
  clearTimeout(link.wait);
  if (e.detail > 1) location = link.href + '&edit=1';
  else link.wait = setTimeout(() => location = link.href, 250);  // wait: a second click may be coming
}
// 病史 dialog pictures: the human model (assets/body.svg, data-site) and the 疾病成因 boxes (data-cause)
function pick(e) {  // click on a picture -> fill in 疾病定位 / 疾病成因
  const el = e.target.closest('[data-site], [data-cause]');
  if (!el) return;
  const name = 'site' in el.dataset ? 'site' : 'cause', input = e.currentTarget.closest('form').elements[name];
  input.value = el.dataset[name];
  show(input);
}
function show(input) {  // highlight the pictures that match what is in the input
  for (const el of input.form.querySelectorAll(`[data-${input.name}]`)) el.classList.toggle('on', el.dataset[input.name] === input.value);
}
