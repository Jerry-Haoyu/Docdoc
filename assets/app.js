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
}
// Prescription pickers (pages/rx.py): a ticked row is prescribed and needs its quantity (or price)
function tick(box) {
  const amount = box.closest('tr').querySelector('.qty');
  amount.required = box.checked;
  if (box.checked && !amount.value) amount.focus();
}
function typed(amount) {  // typing a quantity ticks the row; clearing it unticks
  const box = amount.closest('tr').querySelector('.tick');
  box.checked = amount.value !== '';
  amount.required = box.checked;
}
function combo(box) {  // 联合用药: (un)tick each of its drugs, filling in the saved quantity; they show in their own pickers
  const form = box.form;
  let below = box.closest('tr');  // drugs in the same picker go right under the combo, in order
  for (const [id, qty] of JSON.parse(box.dataset.fill)) {
    const t = form.elements['t' + id];
    if (!t) continue;
    t.checked = box.checked;
    if (box.checked) {
      form.elements['q' + id].value = qty;
      const row = t.closest('tr');
      row.hidden = false;
      if (row.parentNode === below.parentNode) { below.after(row); below = row; }
    }
    tick(t);
  }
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
