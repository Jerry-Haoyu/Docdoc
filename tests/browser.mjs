// The page's script (assets/app.js), driven in a real browser: started by test_browser.py as
//   node browser.mjs <drag | drugs | dose | keys | autosave | dates | history | order | twice | forms | nav | tabs | nurse | windows> <web port> <Chrome debugging port>
const [part, WEB, CDP] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
let tab; for (let i = 0; i < 60 && !tab; i++) { try { tab = (await (await fetch(`http://127.0.0.1:${CDP}/json`)).json()).find(x => x.type === 'page'); } catch {} await sleep(250); }
const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let bad = 0, data = null, n = 0; const wait = {};
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (d.id) wait[d.id](d);
  else if (d.method === 'Input.dragIntercepted') data = d.params.data;
  else if (d.method === 'Fetch.requestPaused') cmd('Fetch.continueRequest', {requestId: d.params.requestId});
  else if (d.method === 'Fetch.authRequired')  // the browser's own login box, filled in once; it remembers
    cmd('Fetch.continueWithAuth', {requestId: d.params.requestId, authChallengeResponse: {response: 'ProvideCredentials', username: 'doctor', password: 'pw'}});
  // a confirm / alert would hold everything up: say so, and give up what was asked
  else if (d.method === 'Page.javascriptDialogOpening') { bad++; console.log('ASKED', d.params.message); cmd('Page.handleJavaScriptDialog', {accept: true}); }
  else if (d.method === 'Runtime.exceptionThrown') { bad++; console.log('ERROR ON THE PAGE', JSON.stringify(d.params.exceptionDetails.exception?.description || d.params).slice(0, 400)); }
};
const cmd = (method, params = {}) => new Promise(r => { wait[++n] = r; ws.send(JSON.stringify({id: n, method, params})); });
const ev = async x => {  // run it in the page
  const r = (await cmd('Runtime.evaluate', {expression: x, awaitPromise: true, returnByValue: true})).result;
  if (r.exceptionDetails) { bad++; console.log('ERROR', x.slice(0, 120), JSON.stringify(r.exceptionDetails).slice(0, 300)); }
  return r.result.value;
};
const check = (label, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log('FAIL', label, JSON.stringify(got)); } };
await cmd('Runtime.enable'); await cmd('Page.enable'); await cmd('Input.setInterceptDrags', {enabled: true});
await cmd('Emulation.setFocusEmulationEnabled', {enabled: true});  // keys reach the page as in a window in front
await cmd('Emulation.setDeviceMetricsOverride', {width: 1300, height: 1000, deviceScaleFactor: 1, mobile: false});
const open = async u => { await cmd('Page.navigate', {url: `http://127.0.0.1:${WEB}${u}`}); await sleep(700); };
await cmd('Fetch.enable', {handleAuthRequests: true}); await open('/'); await cmd('Fetch.disable');
check('logged in', await ev(`!!document.querySelector('.portal')`), true);
const key = async (k, code) => { for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: k, code: k, windowsVirtualKeyCode: code}); };
const enter = async (o = {}) => { await sleep(320); for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : undefined, ...o}); };
const photo = async f => { if (process.env.SHOTS) (await import('fs')).writeFileSync(process.env.SHOTS + f, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64')); };  // to look at
const row = i => `document.querySelector('dialog[open] tr[data-id="${i}"]')`;
const mouse = (type, [x, y], b = 1) => cmd('Input.dispatchMouseEvent', {type, x, y, button: 'left', buttons: b, clickCount: 1});
const drag = async (a, b) => {  // drug a's name onto drug b's, with the mouse
  const nm = i => row(i) + `.querySelector('.dname')`;
  for (const i of [b, a]) await ev(`${nm(i)}.scrollIntoView({block: 'nearest'})`);
  const pos = i => ev(`(()=>{const r=${nm(i)}.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`), to = await pos(b), from = await pos(a);
  data = null; await mouse('mouseMoved', from, 0); await mouse('mousePressed', from);
  for (let k = 1; k <= 4; k++) { await mouse('mouseMoved', [from[0] + k * 4, from[1] + k * 2]); await sleep(25); }
  if (!data) { bad++; console.log('NO DRAG STARTED', a, b); return mouse('mouseReleased', from, 0); }
  for (const type of ['dragEnter', 'dragOver', 'drop']) await cmd('Input.dispatchDragEvent', {type, x: to[0], y: to[1], data});
  await mouse('mouseReleased', to, 0); await sleep(120);
};
const fill = async o => { await ev(`(()=>{const f=document.querySelector('#newdrug form'); for (const [k,v] of Object.entries(${JSON.stringify(o)})) f.elements[k].value=v; f.querySelector('.big').click()})()`); await sleep(450); };
const names = tb => ev(`[...document.querySelectorAll('#${tb} tr')].filter(r=>!r.hidden).map(r=>[r.querySelector('.dname').dataset.name, (r.cells[1].querySelector('small')?.textContent||''), r.querySelector('.tick').checked].join('|'))`);
const st = i => ev(`(()=>{const r=${row(i)};return [r.querySelector('.tick').checked, r.querySelector('.qty').value, r.dataset.bottle||null]})()`);

const sql = async u => ev(`fetch('${u}').then(r => r.text()).then(t => new DOMParser().parseFromString(t, 'text/html')).then(d => [...d.querySelectorAll('.box > a')].map(a => a.innerText.replace(/\\s+/g, ' ').trim().slice(11)).join('|'))`);
const visits = () => sql('/p?id=1'); const esc = async () => { for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27}); await sleep(900); };
const shut = async () => { await ev(`[...document.querySelectorAll('dialog[open]')].pop().querySelector('.x').click()`); await sleep(900); };  // ⊗
const write = (sel, x) => ev(`document.querySelector('${sel}').value = '${x}'`), said = sel => ev(`document.querySelector('${sel} .saved').textContent`);
const at = () => ev(`location.pathname + location.search`), isOpen = id => ev(`document.getElementById('${id}').open`);
const on = () => ev(`document.activeElement.name || document.activeElement.dataset.tbody`), focus = sel => ev(`document.querySelector('${sel}').focus()`);
const press = async (k, code, modifiers = 4) => { for (const type of ['rawKeyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: k, code: k, windowsVirtualKeyCode: code, modifiers}); await sleep(1100); };
if (part === 'drag') {  // 同瓶 by dragging
await open('/p?id=1');
await ev(`document.getElementById('new').showModal(); ${row(1)}.hidden=false; ${row(1)}.querySelector('.tick').click(); ${row(1)}.querySelector('[name=f1]').value='1'; ${row(1)}.querySelector('[name=m1]').value='250'; [2,3,4].forEach(i=>document.querySelector('#new tr[data-id="'+i+'"]').hidden=false)`);
await drag(2, 4); check('dropping on an unticked drug does nothing', await st(2), [false, '', null]);
await drag(2, 1); check('unticked drug joins, default amount', await st(2), [true, '5', '1']);
await drag(3, 2); check('drop on a member joins same bottle, no amount yet', await st(3), [true, '', '1']);
check('missing amount is required', await ev(`${row(3)}.querySelector('.qty').required`), true);
await ev(`${row(3)}.querySelector('.qty').value='1'; ${row(4)}.querySelector('.tick').click()`);
await drag(1, 4); check('whole bottle moves', [await st(1), await st(2), await st(3), await st(4)].map(x => x[2]), ['4','4','4',null]);
await drag(4, 1); check('head onto own member: nothing', (await st(4))[2], null);
await ev(`${row(1)}.querySelector('.samebottle button').click()`); check('移出', (await st(1))[2], null);
await drag(2, 1); await drag(3, 1); check('moved between bottles', [(await st(2))[2], (await st(3))[2]], ['1','1']);
check('one bottle field each', await ev(`document.querySelectorAll('#new [name=b2], #new [name=b3]').length`), 2);
check('no highlight left', await ev(`document.querySelectorAll('.dropinto').length`), 0);
check('oral not draggable', await ev(`document.querySelector('#new tr[data-id="5"] .dname').draggable`), false);
await ev(`document.querySelector('#new form').requestSubmit()`); await sleep(900);
check('saved together', await ev(`document.querySelector('.visit > table').innerText.replace(/\\s+/g,' ')`),
  '项目 剂量 溶媒 溶媒量 金额 利巴韦林 1g 默认 默认 ¥1.00 头孢 0.75g × 3 = 2.25g 5%葡萄糖 250ml ¥1.00 ↳ 地塞米松 5g ↑ 同瓶 ¥1.00 ↳ 维生素C 1g ↑ 同瓶 ¥1.00');
await ev(`document.querySelector('[action="/send_iv"] button').click()`); await sleep(500); await open('/nurse');
check('nurse sees the bottle', await ev(`document.querySelector('.wait p').innerText`), '利巴韦林 1g\n5%葡萄糖 250ml + 头孢 0.75g × 3 = 2.25g + 地塞米松 5g + 维生素C 1g');
// 使用上次相同处方: what was just prescribed, in a new 病史
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`); await ev(`${row(4)}.hidden = false; ${row(4)}.querySelector('.tick').click(); join(${row(4)}, ${row(4)}.parentNode.querySelector('[data-id="1"]'))`);
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, created: '2020-1-2', t5: 'on', n5: 4, t4: 'on', n4: 9, note3: '旧方'})})`); await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`);
const axis = () => ev(`(a => a.offsetHeight > 0)(document.querySelector('.reuse .tl'))`), day = i => ev(`document.querySelectorAll('.reuse .box')[${i}].click()`);
check('time axis closed', await axis(), false); await ev(`document.querySelector('.reuse button').click()`); check('and opened', [await axis(), await ev(`document.querySelectorAll('.reuse .box').length`)], [true, 2]); await photo('axis.png');
check('cursor on the latest day', await ev(`document.activeElement.dataset.day > '2026'`), true); await key('ArrowLeft', 37); check('← an earlier one', await ev(`document.activeElement.dataset.day`), '2020-01-02');
await enter(); check('the older day', [await axis(), await ev(`[...document.querySelectorAll('#new .pick .tick:checked')].map(t => t.name).sort().join()`), await ev(`document.querySelector('.reuse button').textContent`)], [false, 't4,t5', '✓ 已填入 2020-01-02 的处方，再点取消']);
const again = () => ev(`document.querySelector('.reuse button').click()`), all = () => ev(`[[...document.querySelectorAll('#new .added tr')].map(r => r.dataset.id + ':' + r.querySelector('.qty').value + (r.dataset.bottle ? '>' + r.dataset.bottle : '')).sort().join(), document.querySelector('.reuse button').textContent, document.querySelectorAll('.reuse .sel').length]`);
await write('#new [name=note1]', '留着'); await again(); check('the button again: blank, what was typed stays', [await all(), await axis(), await ev(`document.querySelector('#new [name=note1]').value`)], [['', '使用上次相同处方', 0], false, '留着']);
// ticked by hand before: its own amount and bottle again, whatever the days did to it
await ev(`for (const i of [3, 4]) { const r = ${'${row(i)}'.replace('${row(i)}', "document.querySelector('#new tr[data-id=\"' + i + '\"]')")}; r.hidden = false; r.querySelector('.tick').click(); r.querySelector('.qty').value = i + 3; } join(document.querySelector('#new .added tr[data-id="4"]'), document.querySelector('#new .added tr[data-id="3"]'))`); const mine = await all();
await day(0); await day(1); check('a day on top of it', (await all())[0] !== mine[0], true); await again(); check('as ticked by hand', [mine[0], await all()], ['3:6,4:7>3', mine]);
await ev(`document.querySelectorAll('#new .added .tick').forEach(t => t.click())`); await write('#new [name=note1]', ''); await again(); check('and it opens again', await axis(), true);
for (const _ of [1, 2]) await day(1);  // another day instead, twice: no difference
check('not mixed with the other day', await ev(`document.querySelector('#new [name=t5]').checked`), false);
check('last 处方 filled in, bottle and fluid too', await ev(`[...document.querySelectorAll('#newiv tr:has(.tick:checked)')].map(r => r.dataset.id + (r.dataset.bottle || '') + r.querySelector('output').textContent + r.hidden).sort().join()`), '12.25false,215false,311false,41false');
if (process.env.SHOT5) (await import('fs')).writeFileSync(process.env.SHOT5, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64'));
await ev(`document.querySelector('#new form').requestSubmit()`); await sleep(900);
check('and saved the same', await ev(`document.querySelector('.visit > table').innerText.replace(/\\s+/g,' ')`), '项目 剂量 溶媒 溶媒量 金额 利巴韦林 1g 默认 默认 ¥1.00 头孢 0.75g × 3 = 2.25g 5%葡萄糖 250ml ¥1.00 ↳ 地塞米松 5g ↑ 同瓶 ¥1.00 ↳ 维生素C 1g ↑ 同瓶 ¥1.00');
// 联合用药: dragged together there, together when the combo is ticked in a 病史
await open('/combos');
await ev(`document.getElementById('newcombo').showModal()`);
for (const i of [1, 2, 3]) await ev(`${row(i)}.hidden = false`);
await ev(`${row(1)}.querySelector('.tick').click()`); await drag(2, 1); await drag(3, 1);
await ev(`${row(3)}.querySelector('.qty').value = 1`);
check('combo: dragged into one bottle', [await st(1), await st(2), await st(3)], [[true, '3', null], [true, '5', '1'], [true, '1', '1']]);
await ev(`${row(1)}.querySelector('.samebottle button').click()`); check('combo: first drug 移出, the rest together', [(await st(1))[2], (await st(2))[2] || (await st(3))[2]].map(x => !!x), [false, true]);
await drag(1, 2); check('combo: and back', await ev(`document.querySelectorAll('#newcombo tr.bottle').length`), 3);
await ev(`(()=>{const f=document.querySelector('#newcombo form'); f.elements.name.value='瓶'; const h=f.querySelector('#cnewiv tr.bottle:not(.member)'); const [fl,ml]=h.querySelectorAll('select'); fl.value='1'; ml.value='250'})()`); await photo('combo.png'); await ev(`document.querySelector('#newcombo form').requestSubmit()`); await sleep(700);
await open('/p?id=1'); await ev(`document.getElementById('new').showModal(); document.querySelector('#new tr.combo .tick').click()`);
check('combo ticked in a 病史: one bottle, amounts filled in', await ev(`[...document.querySelectorAll('#newiv tr.bottle')].map(r => r.dataset.id + ':' + r.querySelector('output').textContent).sort().join()`), '1:2.25,2:5,3:1');
const poured = () => ev(`[...document.querySelectorAll('#newiv tr.bottle:not(.member) select')].map(s => s.value).join()`); check('and its fluid', await poured(), '1,250'); await photo('combo2.png');
check('one first drug', await ev(`document.querySelectorAll('#newiv tr.bottle:not(.member)').length`), 1);
if (process.env.SHOT) {  // a picture, to look at
  const {writeFileSync} = await import('fs'); await ev(`document.querySelector('#newiv').closest('.picker').scrollIntoView()`); writeFileSync(process.env.SHOT, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64')); }
await ev(`document.querySelector('#new tr.combo .tick').click()`); check('unticked: all gone', await ev(`document.querySelectorAll('#newiv tr.bottle, #newiv tr:not(.combo) .tick:checked').length`), 0);
} else if (part === 'drugs') {  // ➕未找到需要的药物？添加, the 同瓶 bar, 移出
const order = () => ev(`[...document.querySelectorAll('#newiv tr')].filter(r=>r.querySelector('.tick').checked).map(r=>r.dataset.id+(r.dataset.bottle?'>'+r.dataset.bottle:'')+(r.classList.contains('bottle')?'*':'')).join(' ')`);
const fl = i => ev(`${row(i)}.querySelector('[name=f${i}]').value+'/'+${row(i)}.querySelector('[name=m${i}]').value`);
const out = i => ev(`${row(i)}.querySelector('.samebottle button').click()`);
const search = async (tb, q) => { await ev(`(()=>{const i=document.querySelector('[data-tbody="${tb}"]'); i.value='${q}'; i.oninput()})()`); await sleep(300); };
await open('/p?id=1'); await ev(`document.getElementById('new').showModal(); document.querySelector('#new .pick').scrollIntoView()`);
check('3 buttons, none outside', await ev(`[document.querySelectorAll('#new .find .adddrug').length, document.querySelectorAll('#new .addnew').length]`), [3, 0]);
await search('newivfind', '头孢');
check('button shown though a match exists', await ev(`document.querySelector('#new .adddrug').offsetWidth>0`), true);
await ev(`document.querySelector('#new .adddrug').click()`);
check('board prefilled', await ev(`(()=>{const f=document.querySelector('#newdrug form').elements;return [f.route.value,f.name.value,document.activeElement.name]})()`), ['静脉注射','头孢','maker']);
await fill({maker: '另一厂', unit: 'g', count: 2}); check('same name, other maker', await names('newiv'), ['头孢|另一厂|true']);
await ev(`document.querySelector('#new .adddrug').click()`); await fill({name:'头孢', maker: '另一厂', unit: 'g', count: 2});
check('identical again: no duplicate', await names('newiv'), ['头孢|另一厂|true']);
await search('newivfind', '');
await ev(`document.querySelector('#newiv tr:has(.tick:checked) .tick').click(); [1,2,3,4].forEach(i=>{const r=document.querySelector('#newivfind tr[data-id="'+i+'"]'); r.hidden=false; r.querySelector('.tick').click(); r.querySelector('.qty').value ||= 1}); ${row(1)}.querySelector('[name=f1]').value='1'; ${row(1)}.querySelector('[name=m1]').value='250'`);
await ev(`openDrug(document.querySelector('#new .adddrug'),'new','静脉注射')`); await fill({name:'第五', count: 1});
const five = await ev(`[...document.querySelectorAll('#newiv tr:has(.tick:checked)')].pop().dataset.id`);
await ev(`join(${row(2)}, ${row(1)}); join(${row(3)}, ${row(1)}); join(${row(five)}, ${row(4)})`);
await ev(`document.querySelector('#newiv').closest('.picker').scrollIntoView()`);
const cols = await ev(`[1,2,3,4,${five}].map(i=>getComputedStyle(document.querySelector('#newiv tr[data-id="'+i+'"] td')).backgroundColor)`);
check('one colour per bottle', [cols[0]===cols[1]&&cols[1]===cols[2], cols[3]===cols[4], cols[0]!==cols[3]], [true,true,true]);
check('移出 on every member', await ev(`[...document.querySelectorAll('#newiv tr.bottle .samebottle button')].filter(b=>b.offsetWidth).length`), 5);
await out(1); check('first out: rest stay, fluid kept', [(await order()).includes('2* 3>2*'), await fl(2), await fl(1)], [true, '1/250', '1/250']);
await out(3); check('last pair split: no bar', [(await order()).split(' ').filter(x=>/^[123]/.test(x)).sort(), await fl(2)], [['1','2','3'], '1/250']);
await ev(`join(${row(1)}, ${row(2)}); join(${row(3)}, ${row(2)})`); await out(1); check('middle out: rest together', (await order()).includes('2* 3>2* 1'), true);
await ev(`${row(2)}.querySelector('.tick').click()`); check('first unticked: fluid stays', await fl(3), '1/250');
await ev(`${row(4)}.querySelector('[name=f4]').value='2'; document.querySelector('#new form').requestSubmit()`); await sleep(900);
await open('/p?id=1&v=1&edit=1');
check('reopened: bar shown', await ev(`document.querySelectorAll('#editiv tr.bottle').length`), 2);
await ev(`openDrug(document.querySelector('#edit .adddrug'),'edit','静脉注射')`); await fill({name:'跨窗口', count: 1});
await ev(`document.getElementById('new').showModal()`);
check('other dialog: hidden and unticked first', await ev(`(()=>{const r=[...document.querySelectorAll('#newivfind tr')].find(r=>r.querySelector('.dname')?.dataset.name==='跨窗口');return [r.hidden,r.querySelector('.tick').checked,r.querySelector('.qty').required,r.querySelector('.qty').value]})()`), [true,false,false,'']);
await search('newivfind', '跨窗口'); check('and found there', await names('newivfind'), ['跨窗口||false']);
await open('/combos'); await ev(`document.getElementById('newcombo').showModal(); document.querySelector('#newcombo .adddrug').click()`); await fill({name:'组合药', count: 1});
check('combo form: added, with a fluid to choose', [await names('cnewiv'), await ev(`[...document.querySelectorAll('#cnewiv tr')].find(r => r.querySelector('.dname')?.dataset.name === '组合药').querySelectorAll('select').length`)], [['组合药||true'], 2]);
await open('/settings?tab=drugs'); await ev(`document.getElementById('newcombo').showModal(); document.querySelector('#newcombo .adddrug').click(); document.getElementById('newdrug').close()`); await sleep(100);
await ev(`window.stay=1; document.getElementById('newdrug').showModal()`); await fill({route:'口服', name:'首页药'}); await sleep(500);
check('home page board still an ordinary form', await ev(`window.stay ?? null`), null);
// chosen from a search: the box is empty again, and has the cursor unless an amount is still to be filled in
await open('/p?id=1'); await ev(`document.getElementById('new').showModal()`);
const click = sel => ev(`document.querySelector('${sel}').click()`), box = (t = 'newivfind') => ev(`[document.querySelector('[data-tbody=${t}]').value, document.activeElement.dataset.tbody || document.activeElement.name]`);
const showing = () => ev(`[...document.querySelectorAll('#newiv tr')].filter(r => !r.hidden).map(r => r.dataset.id).join()`);
await ev(`document.querySelector('[data-tbody=newivfind]').focus()`); await search('newivfind', '利巴'); await click('#newivfind tr[data-id="4"] .tick');
check('ticked: cleared, ready for the next', [await box(), await showing()], [['', 'newivfind'], '4']);
await search('newivfind', '维生素'); await click('#newivfind tr[data-id="3"] .tick'); check('no default amount: cursor there', [await box(), (await showing()).split(',').sort().join()], [['', 'n3'], '3,4']);
await search('newivfind', '地塞'); await click('#newivfind tr[data-id="2"] .dname'); await ev(`(q => { q.focus(); q.value = 7; q.dispatchEvent(new Event('input', {bubbles: true})) })(document.querySelector('#newiv [name=n2]'))`);
check('a click on its name adds it; amount typed: cursor stays', await box(), ['', 'n2']);
await search('newivfind', '头孢'); await click('#newiv tr[data-id="4"] .tick'); check('unticked: search stays', (await box())[0], '头孢');
await open('/'); await search('prows', '测试'); await ev(`addEventListener('click', e => e.preventDefault()); document.querySelector('#prows tr:not([hidden]) a.row').click()`); check('home page: patient opened, cleared', (await box('prows'))[0], '');
await open('/'); const shown = () => ev(`[...document.querySelectorAll('.pages > *')].map(e => getComputedStyle(e).visibility).join()`);
await ev(`document.querySelector('[title="下一页"]').click()`); check('> shows the next page', await shown(), 'hidden,visible');
await ev(`document.querySelector('.data [name=weeks]').onchange()`); await sleep(700); check('and changing 周 stays on it', await shown(), 'hidden,visible');
await ev(`document.querySelector('[title="上一页"]').click()`); check('< goes back', await shown(), 'visible,hidden');
} else if (part === 'keys') {  // everything by keyboard
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, note3: '五'})})`);
// search boxes by keyboard: Enter = the best match, ↑ ↓ = another
const down = () => key('ArrowDown', 40), up = () => key('ArrowUp', 38), typeIn = async (sel, x) => { await focus(sel); await cmd('Input.insertText', {text: x}); };
await ev(`(async () => { const post = o => fetch('/settings', {method: 'POST', body: new URLSearchParams(o)}); for (const name of ['心血管', '呼吸']) await post({kind: 'disease_class', name}); for (const name of ['高血压', '高血脂', '哮喘', '痛风']) await post({kind: 'disease', name}); })()`);
const leaf = n => `[...document.querySelectorAll('.tree li form')].find(f => f.textContent.includes('${n}'))`, shownTree = () => ev(`[...document.querySelectorAll('.tree[open]')].map(d => d.querySelector('summary').innerText.trim() + ':' + [...d.querySelectorAll('li form')].map(f => f.firstElementChild.nextElementSibling.nextSibling.textContent.trim())).join('|')`);
await open('/settings?tab=conditions'); check('设置: classes closed', await shownTree(), '');
for (const [n, c] of [['高血压', '心血管'], ['高血脂', '心血管'], ['哮喘', '呼吸']]) { await ev(`(f => { const s = f.elements.class; s.value = [...s.options].find(o => o.text === '${c}').value; s.dispatchEvent(new Event('change', {bubbles: true})); })(${leaf(n)})`); await sleep(700); }
check('moved to its class, which is open', await shownTree(), '呼吸 1:哮喘');
await ev(`document.querySelector('.tree summary').click()`); check('a click opens a class', await shownTree(), '心血管 2:高血压,高血脂|呼吸 1:哮喘'); await photo('tree.png');
const list = () => ev(`[...document.querySelectorAll('#diseaserows tr')].filter(r => r.offsetHeight).map(r => (r.matches('.at') ? '>' : '') + r.innerText.trim()).join()`), have = () => ev(`[...document.querySelector('.conds ol').children].map(x => (x.matches('li') ? x.firstChild.textContent : x.innerText).trim()).join()`);
await open('/p?id=1'); check('list closed', await list(), ''); await focus('[data-tbody=diseaserows]'); check('opened: everything by class', await list(), '心血管,高血压,高血脂,呼吸,哮喘,未分类,痛风'); await photo('classes.png');
await enter(); check('Enter with nothing typed: nothing', [await have(), await at()], ['未填写,无', '/p?id=1']);
await typeIn('[data-tbody=diseaserows]', 'gxy'); await enter(); await sleep(900);
const care = () => ev(`(d => d && [d.querySelector('h2').textContent, document.activeElement.name])(document.querySelector('dialog[open]'))`);
check('its window: 目前治疗', await care(), ['高血压', 'therapy']); await cmd('Input.insertText', {text: '氨氯地平 5mg'}); await photo('care.png'); await enter(); await sleep(1000);
check('saved, in the list', await ev(`document.querySelector('.conds li .care').innerText`), '氨氯地平 5mg');
check('typed + Enter at once: added, cursor back in the box', [await have(), await ev(`document.activeElement.dataset.tbody`), await ev(`document.activeElement.value`)], ['高血压', 'diseaserows', '']);
await down(); await down(); await up(); await down(); check('↓ skips the headings', await list(), '心血管,高血脂,呼吸,>哮喘,未分类,痛风'); await enter(); await sleep(900); await shut(); check('window closed unfilled: cursor back in the box', [await ev(`document.querySelector('.conds li .care').innerText`), await on()], ['＋ 目前治疗', 'diseaserows']); check('and Enter takes it', await have(), '哮喘,高血压');
await key('Escape', 27); check('Esc closes the list', await list(), '');
await open('/p?id=1&v=1&edit=1'); await typeIn('[data-tbody=editivfind]', '头孢'); await enter(); await sleep(400); check('drug: ticked, box empty and ready', [await ev(`${row(1)}.querySelector('.tick').checked`), await on(), await ev('document.activeElement.value')], [true, 'editivfind', '']);
await ev(`document.querySelector('[data-tbody=editivfind]').value = '头孢'; document.querySelector('[data-tbody=editivfind]').oninput()`); await enter(); await sleep(400); check('again: a second line of it', await names('editiv'), ['头孢||true', '头孢||true']); await ev(`${row(1000001)}.querySelector('.tick').click()`);
await focus('#edit [name=site]'); await ev(`document.activeElement.value = ''`); await cmd('Input.insertText', {text: '呼'}); await enter(); check('疾病定位: the first that fits', await ev(`document.querySelector('#edit [name=site]').value`), '呼吸系统');
await ev(`document.querySelector('#edit [name=site]').value = ''; ${row(1)}.querySelector('.tick').click()`); await shut();
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`); await typeIn('[data-tbody=neworalfind]', '全新药片剂'); await enter(); await sleep(400);
check('nothing found + Enter: the new drug board, name filled in', [await isOpen('newdrug'), await ev(`document.querySelector('#newdrug [name=name]').value`), await on()], [true, '全新药片剂', 'maker']);
for (let i = 0; i < 6; i++) await enter(); check('Enter through its boxes', await on(), 'note'); await enter(); await sleep(500);
check('and Enter adds it, ticked', [await isOpen('newdrug'), await names('neworal')], [false, ['全新药片剂||true']]);
await ev(`window.confirm = () => true`); await shut(); await open('/p?id=1'); await ev(`document.querySelector('[title="新增病史"]').click()`); check('＋: on the first type', await ev(`document.activeElement.textContent`), '药物史');
await key('ArrowDown', 40); await enter(); check('↓ Enter: 过往病史', await ev(`document.activeElement.form?.getAttribute('id')`), 'hist1');
await open('/drugs'); await ev(`document.getElementById('newdrug').showModal()`); check('a window opens on its first box, not on ✕', await on(), 'route');
await open('/'); await typeIn('[data-tbody=prows]', '欧阳锋'); await enter(); await sleep(1100); check('home page, no such patient: a new one, name filled in', [(await at()).startsWith('/p?name='), await ev(`document.querySelector('[name=name]').value`)], [true, '欧阳锋']);
await open('/'); await typeIn('[data-tbody=prows]', 'cs'); await enter(); await sleep(1100); check('home page: Enter opens the patient', await at(), '/p?id=1');
await open('/settings?tab=conditions'); await ev(`document.querySelector('.tree summary').click(); (b => { b.focus(); b.value = '回车病'; })(document.querySelector('.tree [name=name]'))`); await enter(); await sleep(700);
check('设置: Enter adds, ready for the next', [await ev(`document.body.innerText.includes('回车病')`), await on()], [true, 'name']);
} else if (part === 'autosave') {
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`);
await ev(`(()=>{const i=document.querySelector('[data-tbody=newivfind]'); i.value='tou'; i.oninput()})()`); await sleep(2500); await shut();
check('new, only searched: nothing made', [await visits(), await isOpen('new')], ['', false]);
await ev(`document.querySelector('.newbtn').click()`); await sleep(200);
const high = k => ev(`document.querySelector('#new [name=note${k}]').offsetHeight`), type = x => cmd('Input.insertText', {text: x}), thin = await high(0);
await ev(`document.querySelector('#new .vitals').scrollIntoView({block: 'center'})`); await photo('vitals.png');
check('vitals fit in the window', await ev(`(f => f.querySelector('.vitals > :last-child').getBoundingClientRect().right <= f.getBoundingClientRect().right + 1)(document.querySelector('#new form'))`), true);
check('four thin boxes, the first ready to type in', [thin < 40, await high(1) === thin, await high(2) === thin, await high(3) === thin, await ev('document.activeElement.name')], [true, true, true, true, 'note0']);
await type('咳嗽'); check('one line: still thin', await high(0), thin);
await type('，伴发热、咽痛、流涕、乏力'.repeat(6)); check('grows when full', [await high(0) > thin * 2, await high(1), await ev(`(b => b.scrollHeight <= b.clientHeight)(document.activeElement)`)], [true, thin, true]);
if (process.env.SHOT3) { const {writeFileSync} = await import('fs'); writeFileSync(process.env.SHOT3, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64')); }
await ev(`document.activeElement.select()`); await cmd('Input.dispatchKeyEvent', {type: 'keyDown', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8}); await sleep(50); check('and shrinks again', await high(0), thin);
await write('#new [name=note3]', '一'); await sleep(2800);
check('new: made while writing', [await visits(), await said('#new')], ['一', '✓ 已自动保存']);
await write('#new [name=note3]', '二'); await shut();
check('⊗ saves the rest, still one', [await visits(), await at()], ['二', '/p?id=1&v=1']);
await ev(`document.querySelector('.box > a').click()`); await sleep(900); check('a click opens it for editing', await isOpen('edit'), true);
await write('#edit [name=note3]', '三'); await ev(`document.querySelector('#edit .x').click()`); await sleep(900);
check('✕ saves', [await visits(), await at()], ['三', '/p?id=1&v=1']);
await open('/p?id=1&v=1&edit=1'); await ev(`(b => { b.focus(); b.select(); })(document.querySelector('#edit [name=note3]'))`); await cmd('Input.insertText', {text: '五'});
await enter({modifiers: 8}); check('Shift+Enter: a new line', [await isOpen('edit'), await ev(`document.querySelector('#edit [name=note3]').value`)], [true, '五\n']);
await focus('#edit [name=note0]'); await ev(`for (const o of [{isComposing: true}, {keyCode: 229}, {repeat: true}]) document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true, ...o}))`);
check('Enter picking a Chinese word, or held down: stays', await on(), 'note0');
const path = []; for (let i = 0; i < 12; i++) { await enter(); path.push(await on()); }
check('Enter: box after box', path.join(), 'note1,note2,note3,temp,spo2,pulse,glucose,bp_sys,bp_dia,editivfind,editoralfind,editextfind');
await enter(); check('the last one: window open, no new line anywhere', [await on(), await isOpen('edit'), await ev(`document.querySelector('#edit [name=note0]').value`)], ['editopfind', true, '']);
await esc(); await ev(`document.activeElement.blur()`); await esc(); await esc(); check('Esc does not close it', await isOpen('edit'), true); await focus('[data-tbody=editopfind]');
await ev(`document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true, repeat: true}))`); await sleep(500); check('nor Enter held down', await isOpen('edit'), true);
await enter(); await sleep(900); check('Enter once more: saved and closed', [await visits(), await ev(`!!document.querySelector('dialog[open]')`), await at()], ['五', false, '/p?id=1&v=1']);
await enter(); await sleep(700); check('and once more: the home page', await at(), '/');
await open('/p?id=1&v=1&edit=1');
await ev(`${row(1)}.hidden = false; ${row(1)}.querySelector('.tick').focus()`); await enter(); await sleep(900); check('from a tick box: the window closes', [await visits(), await isOpen('edit')], ['五', false]);
for (const [what, go] of [['nowhere', () => ev(`document.activeElement.blur()`)], ['on a list', () => ev(`${row(1)}.querySelector('.tick').click(); document.querySelector('#edit [name=f1]').focus()`)], ['on a button just clicked', async () => { await ev(`(t => t.checked || t.click())(${row(1)}.querySelector('.tick')); document.querySelector('#edit .added [title=上移]').scrollIntoView({block: 'center'})`); const p = await ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('#edit .added [title=上移]').getBoundingClientRect())`); await mouse('mousePressed', p); await mouse('mouseReleased', p, 0); }]]) {
  await open('/p?id=1&v=1&edit=1'); await ev(`${row(1)}.hidden = false`); await go(); await enter(); await sleep(900); check('Enter, ' + what + ': closed', await ev(`!!document.querySelector('dialog[open]')`), false);
}
await open('/p?id=1&v=1&edit=1'); await focus('#edit [name=bp_dia]'); await key('Tab', 9); await key('Tab', 9); await focus('#edit .adddrug'); await enter(); await sleep(300); check('is pressed', [await isOpen('newdrug'), await isOpen('edit')], [true, true]);
await ev(`document.activeElement.blur()`); await enter(); await sleep(500); check('another window on top: neither closes', [await isOpen('newdrug'), await isOpen('edit')], [true, true]);
await shut(); if (await ev(`!!document.querySelector('dialog[open]')`)) await shut();
const enter2 = async () => { await sleep(320); for (const _ of [1, 2]) for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : undefined}); };
await open('/p?id=1&v=1&edit=1'); await write('#edit [name=note3]', '双'); await focus('#edit [name=note1]'); await enter2(); await enter(); await sleep(1000); check('Enter twice: saved, on the patient page, a third does nothing', [await visits(), await at(), await ev(`!!document.querySelector('dialog[open]')`)], ['双头孢', '/p?id=1&v=1', false]);
await open('/p?id=1&v=1&edit=1'); const had = await ev(`document.querySelectorAll('#editiv tr').length`); await focus('[data-tbody=editivfind]'); await cmd('Input.insertText', {text: '地塞'}); await enter2(); await sleep(1200); check('from a search: the drug is in', [await ev(`!!document.querySelector('dialog[open]')`), await ev(`document.querySelectorAll('.ivcard li').length`)], [false, had + 1]);
await open('/p?id=1&v=1&edit=1'); await write('#edit [name=note3]', '五'); await shut();
await open('/drug?id=1'); await focus('[name=name]'); await enter(); await enter(); check('drug page', [await on(), await at()], ['dose', '/drug?id=1']);
await focus('[name=note]'); await enter(); check('its last box: a new line', await ev(`document.activeElement.value`), '\n'); await ev(`document.activeElement.value = ''`);
await open('/p?id=1&v=1&edit=1'); await focus('#edit [name=temp]'); const table = k => ev(`[...document.querySelectorAll('dialog[open] .vitals > div')][${k}].querySelector('tbody').innerText.replace(/\\d\\d:\\d\\d/g, 'T').replaceAll('✕', '').replace(/\\s+/g, ' ').trim()`);
for (const t of ['38.5', '37.2']) { await focus('#edit [name=temp]'); await cmd('Input.insertText', {text: t}); await enter(); await sleep(400); }
check('体温: Enter saves one, twice', [await table(0), await on(), await ev(`document.querySelector('#edit [name=temp]').value`), await said('#edit')], ['T 38.5°C T 37.2°C', 'spo2', '', '✓ 已自动保存']);
await cmd('Input.insertText', {text: '98'}); await enter(); check('血氧: on to 脉搏 first', [await on(), await table(1)], ['pulse', '']); await cmd('Input.insertText', {text: '72'}); await enter(); check('one line for both', await table(1), 'T 98% 72次/分');
await focus('#edit [name=bp_sys]'); await cmd('Input.insertText', {text: '120'}); await enter(); await enter(); check('half a 血压: stays', [await on(), await table(3)], ['bp_dia', '']);
await cmd('Input.insertText', {text: '80'}); await enter(); check('and whole', [await on(), await table(3)], ['editivfind', 'T 120mmHg 80mmHg']);
await ev(`document.querySelector('#edit .readings button').click()`); await ev(`document.querySelector('#edit .vitals').scrollIntoView({block: 'center'})`); await photo('readings.png'); await shut();
const onPage = () => ev(`[...document.querySelectorAll('.visit .readings')].map(x => x.tBodies[0].innerText.replace(/\\d\\d:\\d\\d/g, 'T').replaceAll('✕', '').replace(/\\s+/g, ' ').trim())`);
check('✕ takes one out; shown in the 病史', await onPage(), ['T 37.2°C', 'T 98% 72次/分', '', 'T 120mmHg 80mmHg']); await photo('readings2.png');
// changed right there, without the window
await focus('.visit [name=glucose]'); await cmd('Input.insertText', {text: '5.6'}); await enter(); await sleep(400); check('on the page: Enter saves', [await onPage(), await said('.visit'), await on()], [['T 37.2°C', 'T 98% 72次/分', 'T 5.6mmol/L', 'T 120mmHg 80mmHg'], '✓ 已自动保存', 'bp_sys']);
await ev(`document.querySelector('.visit .readings button').click()`); await sleep(2500); await open('/p?id=1&v=1'); check('and ✕; there after loading again', await onPage(), ['', 'T 98% 72次/分', 'T 5.6mmol/L', 'T 120mmHg 80mmHg']);
await focus('.visit [name=temp]'); await cmd('Input.insertText', {text: '385'}); await enter(); check('a typo: stays, not saved', [await on(), (await onPage())[0]], ['temp', '']); await write('.visit [name=temp]', '');
} else if (part === 'dates') {  // 日期, and leaving with something not saved
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, note3: '五'})})`);
const date = () => ev(`document.querySelector('#new .when').value`);
await open('/p?id=1'); await ev(`document.querySelector('#new .when').value = document.querySelector('#new .when').defaultValue = '2000-01-01 00:00'; document.querySelector('#new form').saved = fields(document.querySelector('#new form')).toString(); document.querySelector('.newbtn').click()`);
check('日期: the current minute', Math.abs(new Date(await date()) - Date.now()) < 120000, true);
const shown = await date(); await ev(`document.querySelector('#new .when').focus()`); await key('Backspace', 8); check('any key clears it', await date(), '');
await ev(`document.querySelector('#new [name=note0]').focus()`); check('left empty: back', await date(), shown);
if (process.env.SHOT6) (await import('fs')).writeFileSync(process.env.SHOT6, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64'));
await sleep(2300); check('and nothing made', await visits(), '五');
await ev(`document.querySelector('#new .when').focus()`); for (const c of '2020-1-2 ') await cmd('Input.insertText', {text: c}); check('typed over it', await date(), '2020-1-2 ');
await sleep(2300); check('not saved while typing', await visits(), '五'); await cmd('Input.insertText', {text: '8:30'}); await write('#new [name=note3]', '旧'); await shut();
check('a record in the past, first on the timeline', [await visits(), await ev(`document.querySelector('.card h3:last-of-type') && document.body.innerText.includes('病史 2020-01-02 08:30')`)], ['旧|五', true]);
await ev(`window.confirm = () => true; document.querySelector('.box .del button').click()`); await sleep(900);
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`); await sleep(200);
const cal = await ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('#new [title="选择日期"]').getBoundingClientRect())`);
await mouse('mousePressed', cal); await mouse('mouseReleased', cal, 0); await sleep(500); await photo('calendar.png');
await esc(); check('Esc closes the calendar only', await isOpen('new'), true); await esc(); check('the window stays', await isOpen('new'), true); await focus('[data-tbody=newopfind]'); await enter(); await sleep(500); check('Enter in its last box, nothing written: closed', [await isOpen('new'), await on() ?? null], [false, null]);
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); document.querySelector('#new .when').value = '2020/1/2 8:30'; HTMLInputElement.prototype.showPicker = function () { window.picked = this.value; }; document.querySelector('#new [title="选择日期"]').click()`);
check('📅 opens at the day in the box, takes no room', await ev(`[picked, document.querySelector('#new .day').offsetWidth]`), ['2020-01-02', 0]);
await ev(`(d => { d.value = '2019-03-05'; d.dispatchEvent(new Event('input')); })(document.querySelector('#new .day'))`);
check('a day picked: the time stays', [await date(), await ev(`document.querySelector('#new .when').checkValidity()`)], ['2019-03-05 8:30', true]);
await ev(`document.querySelector('#new .when').value = document.querySelector('#new .when').defaultValue`);
await open('/p?id=1&v=1&edit=1'); await write('#edit [name=note3]', '四'); await open('/drugs'); check('another page opened: saved', await visits(), '四');
await open('/p?id=1&v=1&edit=1'); await ev(`window.confirm = () => (window.asked = (window.asked || 0) + 1, false); ${row(3)}.hidden = false; ${row(3)}.querySelector('.tick').click()`);
await shut(); check('ticked without an amount: asks, stays open', [await ev('window.asked'), await isOpen('edit'), await said('#edit')], [1, true, '自动保存']);
await ev(`window.confirm = () => true`); await shut(); check('given up: closed, not saved', [await visits(), await at()], ['四', '/p?id=1&v=1']);
await open('/p?id=1&v=1&edit=1'); await ev(`${row(1)}.querySelector('.tick').click()`); await ev(`document.querySelector('#edit form').requestSubmit()`); await sleep(900);
const shot = async f => { if (process.env.SHOT4) (await import('fs')).writeFileSync(process.env.SHOT4 + f, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64')); };
await shot('doctor.png'); await ev(`document.querySelector('[action="/send_iv"] [name=skin]').click()`); await sleep(900);
await open('/nurse'); const look = () => ev(`(c => [getComputedStyle(c).backgroundColor, c.querySelector('p').innerText])(document.querySelector('.wait'))`);
check('皮试 first: red', await look(), ['rgb(220, 38, 38)', '皮试｜头孢']); await shot('red.png');
await ev(`window.confirm = () => false; document.querySelector('.wait').click()`); await sleep(500); check('asked first', (await look())[0], 'rgb(220, 38, 38)'); await ev(`window.confirm = () => true; document.querySelector('.wait').click()`); await sleep(900); check('皮试 passed: orange', await look(), ['rgb(253, 186, 116)', '头孢 0.75g × 3 = 2.25g']); await shot('orange.png');
await open('/p?id=1&v=1&edit=1'); await ev(`${row(1)}.querySelector('.qty').value = 9`); await sleep(2800);
const nurse = () => ev(`fetch('/nurse').then(r => r.text()).then(t => /× (\\d+) =/.exec(t)[1])`);
check('sent to the nurse: not while typing', await nurse(), '3'); await shut(); check('but on closing', await nurse(), '9');
} else if (part === 'history') {  // 其他病史, 修改信息, the drug page
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, note3: '五'})})`);
const texts = () => ev(`[...document.querySelectorAll('.conds form[id^=hist]:not([hidden]) textarea')].map(t => t.value).join('|')`), stored = () => ev(`fetch('/p?id=1').then(r => r.text()).then(t => [...new DOMParser().parseFromString(t, 'text/html').querySelectorAll('form[id^=hist]:not([hidden]) textarea')].map(t => t.value).join('|'))`);
await open('/p?id=1'); await ev(`document.querySelector('[title="新增病史"]').click(); document.querySelectorAll('#histnew .big')[2].click()`);
check('＋, 家族史: its box, ready to type in', [await isOpen('histnew'), await ev(`document.activeElement.form.getAttribute('id')`)], [false, 'hist2']);
const lines = '父亲高血压，母亲糖尿病，'.repeat(12), tall = () => ev(`(b => [b.offsetHeight, b.scrollHeight <= b.clientHeight])(document.querySelector('#hist2 textarea'))`), [low] = await tall();
await cmd('Input.insertText', {text: lines}); const [now, fits] = await tall(); check('grows with the text', [now > low * 1.5, fits], [true, true]);
await esc(); check('Esc saves, page stays', [await stored(), await at(), await said('#hist2')], [lines, '/p?id=1', '✓ 已自动保存']);
await open('/p?id=1'); const again = await tall(); check('opened again: all of it shown', [await texts(), again[0] === now, again[1]], [lines, true, true]);
await ev(`document.querySelector('#hist2 textarea').focus()`); await cmd('Input.insertText', {text: '无'}); await ev(`document.activeElement.blur(); document.querySelector('.box > a').click()`); await sleep(900);
check('typed, then a click elsewhere: saved and shown', [(await texts()).includes('无'), (await stored()).includes('无')], [true, true]);
await open('/p?id=1'); if (process.env.SHOT2) { const {writeFileSync} = await import('fs'); writeFileSync(process.env.SHOT2, Buffer.from((await cmd('Page.captureScreenshot')).result.data, 'base64')); }
await ev(`document.querySelector('#hist2 textarea').select()`); await cmd('Input.dispatchKeyEvent', {type: 'keyDown', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8}); await esc(); check('emptied: removed', await stored(), '');
await open('/p?id=1&info=1'); await write('[name=phone]', '138'); await ev(`document.querySelector('a.back').click()`); await sleep(900);
check('修改信息: 返回 saves', [await at(), await ev(`document.body.innerText.includes('电话：138')`)], ['/p?id=1', true]);
await open('/drug?id=3'); await write('[name=maker]', '某厂'); await esc(); await open('/drug?id=3'); check('drug page: Esc saves', await ev(`document.querySelector('[name=maker]').value`), '某厂');
await ev(`document.querySelector('[name=name]').value = ''`); await ev(`window.confirm = () => false`); await esc(); check('emptied name: said, not saved', await said('form'), '还没保存：有内容没填好');
await ev(`window.confirm = () => true; document.querySelector('[formaction="/drug/delete"]').click()`); await sleep(900); check('删除 still deletes', await ev(`fetch('/drugs').then(r => r.text()).then(t => t.includes('维生素C'))`), false);
} else if (part === 'dose') {  // 单位剂量 × 单位数 = 总量
const v = (c, i=1) => ev(`${row(i)}.querySelector('.${c}').value`);
const type = (c, x) => ev(`(()=>{const e=${row(1)}.querySelector('.${c}'); e.value='${x}'; e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
const vals = async () => [await v('qty'), await v('per'), await ev(`${row(1)}.querySelector('output').textContent`), await ev(`${row(1)}.querySelector('.tick').checked`)];
await open('/p?id=1');
await ev(`document.getElementById('new').showModal(); [1,2,3,4].forEach(i=>{const r=document.querySelector('#newivfind tr[data-id="'+i+'"]'); r.hidden=false; if(i<4) r.querySelector('.tick').click()}); ${row(3)}.querySelector('.qty').value=1; join(${row(2)},${row(1)})`);
check('prefilled', await vals(), ['3','0.75','2.25',true]);
await type('per','0.5'); check('a drug without 单位剂量 has both boxes', await ev(`[...${row(2)}.querySelectorAll('.dose input')].map(x => x.value).join() + '=' + ${row(2)}.querySelector('output').textContent`), '1,5=5');
check('per edited', await vals(), ['3','0.5','1.5',true]);
await type('qty','4'); check('count edited', await vals(), ['4','0.5','2',true]);
await type('per',''); check('per cleared: still ticked, total empty', await vals(), ['4','','—',true]);
check('and cannot be saved', await ev(`document.querySelector('#new form').checkValidity()`), false);
await type('per','0'); check('per 0 refused', await ev(`document.querySelector('#new form').checkValidity()`), false);
await type('per','0.6'); check('retyped', await vals(), ['4','0.6','2.4',true]);
await type('per','0.5');
await type('qty','2'); check('counted again', await vals(), ['2','0.5','1',true]);
const edit = async (o) => { await ev(`editDrug(${row(1)}.querySelector('.dname'))`); await ev(`(()=>{const d=document.querySelector('.editdrug'); for (const [k,x] of Object.entries(${JSON.stringify(o)})) d.querySelector('[name='+k+']').value=x; d.querySelector('.x').click()})()`); await sleep(400); };
await ev(`editDrug(${row(1)}.querySelector('.dname'))`);
const pack = sel => ev(`document.querySelector('${sel} .pack').textContent`), put = (sel, x) => ev(`(e => { e.value = '${x}'; e.dispatchEvent(new Event('input', {bubbles: true})) })(document.querySelector('${sel}'))`);
const line = sel => ev(`(b => b.map(i => i.name).join() + (Math.max(...b.map(i => i.offsetTop)) - Math.min(...b.map(i => i.offsetTop)) < 3 && b.every(i => i.offsetWidth > 60)))([...document.querySelectorAll('${sel} .amounts input')])`);
check('popup: 单位剂量(单位) × 默认单位数 in one line', await line('.editdrug'), 'dose,unit,counttrue'); await photo('popup.png');
check('popup: the price and what it is for', [await pack('.editdrug'), await ev(`document.querySelector('.editdrug [name=price]').value`)], ['0.75g × 3', '1']);
await put('.editdrug [name=count]', 4); check('follows 默认单位数', await pack('.editdrug'), '0.75g × 4'); await put('.editdrug [name=count]', 3); await ev(`document.querySelector('.editdrug .x').click()`); await sleep(100);  // closed, and gone
await edit({price: 24}); check('price saved', await ev(`fetch('/drugs').then(r => r.text()).then(t => t.includes('¥24.00 / 0.75g × 3'))`), true);
await put('#newdrug [name=unit]', 'mg'); await put('#newdrug [name=dose]', 250); await put('#newdrug [name=count]', 24); check('新增药品: likewise', await pack('#newdrug'), '250mg × 24');
await edit({count: 5}); check('drug default count changed: own per kept', await vals(), ['2','0.5','1',true]);
check('still one bottle', await ev(`document.querySelectorAll('#newiv tr.bottle').length`), 2);
await edit({dose: 0.8}); check('drug default per changed: used here', await vals(), ['2','0.8','1.6',true]);
await ev(`document.querySelector('#new .pick').scrollIntoView()`);
await ev(`openDrug(document.querySelector('#new .adddrug'),'new','静脉注射')`); await fill({name:'头孢曲松钠注射液', maker: '华北制药股份有限公司', unit:'mg', dose: 0.25, count: 10});

check('no sideways scroll', await ev(`(()=>{const s=document.querySelector('#newiv').closest('.added'); return s.scrollWidth<=s.clientWidth})()`), true);
await type('per','0.5'); await ev(`document.querySelector('#new form').requestSubmit()`); await sleep(900);

check('saved with its own 单位剂量 and 厂商', await ev(`document.querySelector('.visit > table').innerText.includes('0.5g × 2 = 1g') && document.querySelector('.visit > table').innerText.includes('华北制药')`), true);
const units = f => ev(`[...new Set([...document.querySelectorAll('${f} .pack')].map(u => u.textContent))].join()`);
const unit = (f, x) => ev(`(()=>{const u=document.querySelector('${f} [name=unit]'); u.value='${x}'; u.dispatchEvent(new Event('input'))})()`);
await open('/drug?id=1'); check('edit page: one line', await line('form'), 'dose,unit,counttrue'); await photo('page.png');
check('edit page: the drug\'s unit', await units('form'), '0.8g × 5');
await unit('form', '支'); check('follows 单位 as typed', await units('form'), '0.8支 × 5');
await unit('form', ''); check('no unit', await units('form'), '0.8单位 × 5');
await open('/drugs'); await ev(`document.getElementById('newdrug').showModal()`); check('新增药品: one line', await line('#newdrug'), 'dose,unit,counttrue'); await photo('new.png'); await unit('#newdrug', 'mg'); check('新增药品 too', await units('#newdrug'), '1mg');
await ev(`document.querySelector('#newdrug form').reset()`); await sleep(50); check('and back when emptied', await units('#newdrug'), '1单位');
} else if (part === 'order') {  // ▲ ▼, and Enter out of the other windows and pages
const seen = tb => ev(`[...document.querySelectorAll('#${tb} tr:has(.tick:checked)')].map(r => r.dataset.id + (r.dataset.bottle ? '>' + r.dataset.bottle : '')).join()`);
const go = (i, up) => ev(`${row(i)}.querySelector('.move [title=${up ? '上移' : '下移'}]').click()`), pickAll = ids => ev(`for (const i of [${ids}]) { const r = document.querySelector('dialog[open] tr[data-id="' + i + '"]'); r.hidden = false; r.querySelector('.tick').click(); r.querySelector('.qty').value ||= 1; }`);
const find = async (tb, q) => { await ev(`(i => { i.value = '${q}'; i.oninput(); })(document.querySelector('[data-tbody=${tb}find]'))`); await sleep(300); };
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`); check('▲ ▼ only on ticked drugs', await ev(`getComputedStyle(${row(1)}.querySelector('.move')).display`), 'none');
for (const [q, i] of [['利巴', 4], ['头孢', 1], ['维生素', 3], ['地塞', 2]]) { await find('newiv', q); await ev(`${row(i)}.querySelector('.tick').click(); ${row(i)}.querySelector('.qty').value ||= 1`); }
check('in the order they were added', await seen('newiv'), '4,1,3,2'); await go(4, true); check('▲ at the top: nothing', await seen('newiv'), '4,1,3,2');
await go(2, true); await go(4, false); check('up, down', await seen('newiv'), '1,4,2,3'); check('cursor stays on the button', await ev(`document.activeElement.title`), '下移');
await find('newiv', '维生素'); check('searching changes nothing', await seen('newiv'), '1,4,2,3');
await ev(`${row(3)}.querySelector('.tick').click()`); await find('newiv', '维生素'); const rowsNow = () => ev(`[...document.querySelectorAll('#newiv tr')].filter(r => !r.hidden).map(r => r.dataset.id).join()`); check('unticked: gone from the added ones, found again', [await rowsNow(), await ev(`!document.querySelector('#newivfind tr[data-id="3"]').hidden`)], ['1,4,2', true]); await photo('found.png');
await ev(`${row(3)}.querySelector('.tick').click(); (q => { q.focus(); q.value = 1; typed(q); })(${row(3)}.querySelector('.qty'))`); check('taken: the last of them, the cursor still in its amount', [await rowsNow(), await on(), await ev(`document.querySelector('[data-tbody=newivfind]').value`)], ['1,4,2,3', 'n3', '']);
await ev(`(q => { q.value = 12; typed(q); })(${row(1)}.querySelector('.qty')); (q => { q.value = 3; typed(q); })(${row(1)}.querySelector('.qty'))`); check('an amount changed: no move', await rowsNow(), '1,4,2,3'); await find('newiv', '');
await ev(`join(${row(2)}, ${row(4)}); join(${row(3)}, ${row(4)}); ${row(4)}.querySelector('[name=f4]').value = '1'`); await go(4, true); check('a bottle moves as one', await seen('newiv'), '4,2>4,3>4,1');
await go(3, true); await go(3, true); check('to the top of its bottle: the first drug, with the fluid', [await seen('newiv'), await ev(`${row(3)}.querySelector('[name=f3]').value`)], ['3,4>3,2>3,1', '1']); await go(1, false); check('▼ at the end: nothing', await seen('newiv'), '3,4>3,2>3,1');
await photo('order.png'); check('fluids offered', await ev(`[...${row(1)}.querySelector('[name=f1]').options].filter(o => !o.hidden).map(o => o.text).join()`), '默认,0.9%氯化钠,5%葡萄糖,5%葡萄糖氯化钠');
await shut(); const table = () => ev(`[...document.querySelectorAll('.visit > table tr td:first-child')].map(x => x.innerText.trim()).join()`); check('saved in that order', await table(), '维生素C,↳ 利巴韦林,↳ 地塞米松,头孢');
await open('/p?id=1&v=1&edit=1'); check('and opened again in it', await seen('editiv'), '3,4>3,2>3,1'); await go(1, true); await sleep(2800); check('only the order changed: saved by itself', await ev(`document.querySelector('#edit .saved').textContent`), '✓ 已自动保存'); await shut(); check('and shown', await table(), '头孢,维生素C,↳ 利巴韦林,↳ 地塞米松');
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); document.querySelector('.reuse button').click(); document.querySelector('.reuse .box').click()`); check('使用上次相同处方: the same order', await seen('newiv'), '1,3,4>3,2>3');
await open('/combos'); await ev(`document.getElementById('newcombo').showModal()`); await ev(`document.querySelector('#newcombo [name=name]').value = '序'`); await focus('[data-tbody=cnewextfind]'); await enter(); await sleep(400); check('联合用药 without a drug: not sent', [await isOpen('newcombo'), await at()], [true, '/combos']);
await pickAll([2, 1, 3]); await go(3, true); await go(3, true); await esc(); check('Esc: open', await isOpen('newcombo'), true); await focus('[data-tbody=cnewextfind]'); await enter(); await sleep(800);
check('Enter in its last box adds it, in order', await ev(`document.querySelector('tr:has(a.row) small').innerText`), '维生素C、地塞米松、头孢');
await ev(`document.querySelector('a.row').click()`); await sleep(700); check('its page', await seen(await ev(`document.querySelector('.added tbody').id`)), '3,2,1'); await ev(`[...document.querySelectorAll('tr:has(.tick:checked) .move [title=下移]')][0].click()`); await sleep(2500);
await ev(`document.activeElement.blur()`); await enter(); await sleep(900); check('Enter: up to the list, saved', [await at(), await ev(`document.querySelector('tr:has(a.row) small').innerText`)], ['/combos', '地塞米松、维生素C、头孢']);
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); document.querySelector('#new tr.combo .tick').click()`); check('ticked in a 病史: that order', await seen('newiv').then(x => x.replace(/^c\d+,/, '')), '2,3,1');
await ev(`editDrug(${row(1)}.querySelector('.dname'))`); await ev(`document.querySelector('.editdrug [name=price]').focus()`); await esc(); check('修改药品: Esc no', await ev(`!!document.querySelector('.editdrug')`), true); await enter(); await sleep(300); check('Enter in its last box: closed, the 病史 is not', [await ev(`!!document.querySelector('.editdrug')`), await isOpen('new')], [false, true]);
// the bottles in the 病史, dragged with the mouse
await open('/p?id=1&v=1&edit=1'); await shut(); const cards = () => ev(`[...document.querySelectorAll('.ivcard')].map(c => c.dataset.id + ':' + c.querySelector('text').textContent + ':' + c.querySelectorAll('li').length).join()`);
check('a card per bottle', await cards(), '1:默认:1,3:5%葡萄糖:3'); await ev(`document.querySelector('.ivcards').scrollIntoView({block: 'center'})`); await photo('bottles.png');
const mid = i => ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('.ivcard[data-id="${i}"]').getBoundingClientRect())`), from = await mid(3), to = await mid(1);
data = null; await mouse('mouseMoved', from, 0); await mouse('mousePressed', from); for (let k = 1; k <= 4; k++) { await mouse('mouseMoved', [from[0] - k * 4, from[1] + k * 2]); await sleep(25); }
check('a card can be dragged', !!data, true); for (const type of ['dragEnter', 'dragOver', 'drop']) await cmd('Input.dispatchDragEvent', {type, x: to[0], y: to[1], data}); await mouse('mouseReleased', to, 0); await sleep(1000);
check('dropped on another: swapped, no window open', [await cards(), await at(), await ev(`!!document.querySelector('dialog[open]')`)], ['3:5%葡萄糖:3,1:默认:1', '/p?id=1&v=1', false]);
await open('/p?id=1&v=1&edit=1'); check('修改病史 has the new order', await seen('editiv'), '3,4>3,2>3,1'); await shut();
await ev(`document.querySelector('[action="/send_iv"] button').click()`); await sleep(700); await open('/nurse'); check('nurse: text, in that order', [await ev(`document.querySelector('.wait p').innerText.split('\\n').map(x => x.slice(0, 2)).join()`), await ev(`document.querySelectorAll('.ivcard').length`)], ['5%,头孢', 0]);
await open('/p?id=1&v=1'); await ev(`document.querySelector('.visit .vitals').scrollIntoView({block: 'center'})`); await photo('view.png');
check('the devices in the 病史 too', await ev(`[...document.querySelectorAll('.visit .vitals svg')].filter(x => x.getBoundingClientRect().height > 30).length`), 4);
// 联合用药 edited from the 病史, 另存为新; a drug likewise. The combo made above: 序
await open('/p?id=1&v=1&edit=1'); await write('#edit [name=note3]', '先存'); await ev(`(r => { r.hidden = false; r.querySelector('a').click(); })(document.querySelector('#edit tr.combo'))`); await sleep(1000);
check('编辑: the 联合用药, from the 病史', [(await at()).replace(/id=\d+/, 'id='), await ev(`document.querySelector('a.back').innerText`)], ['/combo?id=&p=1&v=1&edit=1', '← 病史']); await photo('combopage.png');
await ev(`window.alert = x => window.told = x; document.querySelector('[name=new]').click()`); check('the same name: told to change it', [await ev('window.told'), (await at()).startsWith('/combo')], ['请先改名字，再另存为新的', true]);
await ev(`document.querySelector('[name=name]').value = '序2'; document.querySelector('tr:has(.tick:checked) .qty').value = 7`); await sleep(2500); await ev(`document.querySelector('[name=new]').click()`); await sleep(1000);
check('另存为新: back in the 病史, which was saved', [await at(), await isOpen('edit'), await ev(`document.querySelector('#edit [name=note3]').value`)], ['/p?id=1&v=1&edit=1', true, '先存']);
check('both there, the old one as it was', await ev(`[...document.querySelectorAll('#edit tr.combo')].map(r => r.querySelector('b').innerText + JSON.parse(r.querySelector('.tick').dataset.fill)[0][1]).sort().join()`), '序27,序5');
await ev(`editDrug(${row(1)}.querySelector('.dname')); document.querySelector('.editdrug [name=price]').value = 8; document.querySelector('.asnew').click()`); await sleep(200);
check('修改药品, 另存: the board, filled in', await ev(`(f => [f.name.value, f.route.value, f.dose.value, f.unit.value, f.count.value, f.price.value, document.activeElement.name].join())(document.querySelector('#newdrug form').elements)`), '头孢,静脉注射,0.75,g,3,8,name');
await fill({name: '青霉素钠', dose: 1, unit: '160万', count: 4}); check('160万 × 4 = 640万', await ev(`(r => r.querySelector('.dose').innerText.replace(/\\s+/g, ' ') + r.querySelector('output').textContent)([...document.querySelectorAll('#editiv tr')].find(r => r.querySelector('.dname')?.dataset.name === '青霉素钠'))`).then(x => x.includes('（160万）') && x.endsWith('640')), true);
await ev(`(r => { r.querySelector('.qty').value = 3; typed(r.querySelector('.qty')); r.scrollIntoView({block: 'center'}); })([...document.querySelectorAll('#editiv tr')].find(r => r.querySelector('.dname')?.dataset.name === '青霉素钠'))`); check('and as typed', await ev(`[...document.querySelectorAll('#editiv tr')].find(r => r.querySelector('.dname')?.dataset.name === '青霉素钠').querySelector('output').textContent`), '480'); await photo('penicillin.png');
check('头孢 as it was', await ev(`${row(1)}.querySelector('.dname').dataset.price`), '1'); await shut();
await open('/drug?id=1'); await write('[name=name]', '头孢二'); await sleep(2500); await ev(`document.querySelector('[name=new]').click()`); await sleep(900);
await ev('history.back()'); await sleep(1200); check('Back: the old one, as stored', [await at(), await ev(`document.querySelector('[name=name]').value`)], ['/drug?id=1', '头孢']); await open('/drugs');
check('药品, 另存为新药品', [await at(), await ev(`[...document.querySelectorAll('a.row')].map(a => a.innerText).filter(x => x.startsWith('头孢')).sort().join()`)], ['/drugs', '头孢,头孢二']);
await ev(`fetch('/settings', {method: 'POST', body: new URLSearchParams({kind: 'allergy', name: '青霉素'})})`); await open('/p?id=1'); const warned = () => ev(`[document.querySelector('.allergy').innerText.includes('⚠️'), getComputedStyle(document.querySelector('.allergy')).borderTopColor === 'rgb(220, 38, 38)']`);
check('no allergy: no alarm', await warned(), [false, false]); await ev(`document.querySelector('.allergy [name=c]').click()`); await sleep(900); check('药物过敏: red, with a warning sign', await warned(), [true, true]); await ev('document.activeElement.blur()'); await photo('allergy.png');
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, created: '2021-1-2', t1: 'on', n1: 1, f1: 0, m1: 100, t2: 'on', n2: 1, f2: 1, m2: 250, t3: 'on', n3: 1, f3: 4, m3: 500, t4: 'on', n4: 1, m4: 50})}).then(r => window.made = r.url)`); await open((await ev('made')).replace(/^https?:..[^/]+/, ''));
check('bottles as big as their volume', await ev(`(h => [h[2] / h[0], h[2] / h[1], h[2] / h[3]].map(x => +x.toFixed(2)))([...document.querySelectorAll('.liquid')].map(x => x.getBoundingClientRect().height))`), [5, 2, 10]);
check('the text inside its bottle', await ev(`[...document.querySelectorAll('.ivcard svg')].every(s => { const b = s.querySelectorAll('rect')[1].getBoundingClientRect(); return [...s.querySelectorAll('text')].every(t => { const r = t.getBoundingClientRect(); return !r.width || r.left >= b.left && r.right <= b.right && r.top >= b.top && r.bottom <= b.bottom; }); })`), true);
await ev(`document.querySelector('.ivcards').scrollIntoView({block: 'center'})`); await photo('volumes.png'); await open('/?page=3'); await photo('ages.png');
} else if (part === 'twice') {  // the same drug in two bottles, and the bottles' cards changed on the spot
const search = async q => { await focus('[data-tbody=newivfind]'); await cmd('Input.insertText', {text: q}); for (let i = 0; i < 20 && !await ev(`!!document.querySelector('[data-tbody=newivfind]').at`); i++) await sleep(100); };
const lines = tb => ev(`[...document.querySelectorAll('#${tb} tr')].map(r => r.dataset.id + (r.dataset.bottle ? '>' + r.dataset.bottle : '') + '=' + r.querySelector('.qty')?.value).join()`);
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`);
check('no human model; four boxes 2 x 2', await ev(`(b => [document.querySelectorAll('.body').length, b[0].top === b[1].top, b[2].top === b[3].top, b[0].left === b[2].left, b[2].top > b[0].top])([...document.querySelectorAll('#new .notes textarea')].map(x => x.getBoundingClientRect()))`), [0, true, true, true, true]);
check('each picker a whole row, search left of what is added', await ev(`[...document.querySelectorAll('#new .picker')].map(p => p.offsetWidth === document.querySelector('#new .pick').offsetWidth && p.children[0].getBoundingClientRect().right <= p.children[1].getBoundingClientRect().left).join()`), 'true,true,true,true');
const list = () => ev(`document.querySelector('#newivfind').closest('.scroll').offsetHeight > 0`); check('no list before typing', await list(), false);
await search('头孢'); check('list while typing', await list(), true); await enter(); await sleep(300); check('closed again', await list(), false);
for (const q of ['利巴', '地塞', '地塞']) { await search(q); await enter(); await sleep(300); }
check('地塞米松 twice', await lines('newiv'), '1=3,4=1,2=5,1000002=5');
await drag(2, 1); await drag(1000002, 4); check('one in each bottle', await lines('newiv'), '1=3,2>1=5,4=1,1000002>4=5');
await search('地塞'); await photo('twice.png'); await ev(`document.querySelector('[data-tbody=newivfind]').value = ''; filter(document.querySelector('[data-tbody=newivfind]'))`);
await shut(); const cards = () => ev(`[...document.querySelectorAll('.ivcard')].map(c => c.querySelector('text').textContent + ':' + [...c.querySelectorAll('li')].map(l => l.firstChild.textContent.trim() + l.querySelector('[name^=n]').value).join('+')).join()`);
check('saved: two bottles, both with it, both charged', [await cards(), await ev(`[...document.querySelectorAll('.visit table tr')].filter(r => r.innerText.includes('地塞米松') && r.innerText.includes('¥1.00')).length`)], ['默认:头孢3+地塞米松5,默认:利巴韦林1+地塞米松5', 2]);
await open('/p?id=1&v=1&edit=1'); check('opened again', await lines('editiv'), '1=3,2>1=5,4=1,1000002>4=5'); await ev(`${row(2)}.querySelector('.tick').click()`); check('one out, the other stays', await lines('editiv'), '1=3,4=1,1000002>4=5');
await ev(`${row(2)}.querySelector('.tick').click(); join(${row(2)}, ${row(1)})`); await shut(); await open('/p?id=1&v=1');
const set = async (name, x) => { await ev(`(b => { b.focus(); b.value = '${x}'; b.dispatchEvent(new Event('change', {bubbles: true})); })(document.querySelector('.ivcard [name=${name}]'))`); await sleep(700); };
await set('f1', 1); await set('m1', 250); await set('n1000002', 2); check('fluid and amount changed on the card, the other bottle as it was', [await cards(), await ev(`document.querySelector('.ivcard [name=m1]').value`), await on()], ['5%葡萄糖:头孢3+地塞米松5,默认:利巴韦林1+地塞米松2', '250', 'n1000002']);
await set('d1', 0.5); check('单位剂量', await ev(`document.querySelector('.ivcard li .dose').innerText.replace(/\\s+/g, ' ')`), 'g × = 1.5g'); await set('n1', ''); check('emptied: as it was', await ev(`document.querySelector('.ivcard [name=n1]').value`), '3');
await ev(`document.querySelectorAll('.ivcard > button')[1].click()`); check('＋ 加药', [await isOpen('addto'), await ev(`document.querySelector('#addto h2').textContent`)], [true, '加入第 2 瓶']); await cmd('Input.insertText', {text: '头孢'}); await photo('addto.png'); await enter(); await sleep(1200);
check('added to that bottle', await cards(), '5%葡萄糖:头孢3+地塞米松5,默认:利巴韦林1+地塞米松2+头孢3');
await ev(`window.confirm = () => true; document.querySelector('.ivcard li button').click()`); await sleep(900); check('the first drug out: its bottle keeps the fluid', await cards(), '5%葡萄糖:地塞米松5,默认:利巴韦林1+地塞米松2+头孢3');
await ev(`document.querySelector('.ivcards').scrollIntoView({block: 'center'})`); await photo('cards.png');
// a 联合用药 with a drug that is there already: its own line, which goes with it
await ev(`fetch('/combo', {method: 'POST', body: new URLSearchParams({name: '定价', mode: 'custom', price: 50, t4: 'on', n4: 1, t2: 'on', n2: 9, b2: 4})})`); await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click()`);
await search('地塞'); await enter(); await sleep(300); await ev(`document.querySelector('#newivfind tr.combo .tick').click()`); check('联合用药 beside the same drug', (await lines('newiv')).replace(/c\d+=undefined,?/, ''), '2=5,4=1,1000002>4=9');
await shut(); check('only its own are covered', await ev(`[...document.querySelectorAll('.visit table tr')].filter(r => r.cells[0].innerText.includes('地塞米松') && r.cells[1]).map(r => r.innerText.includes('含于') + r.cells[1]?.innerText).sort().join()`), 'false5g,true9g');
await ev(`document.querySelector('.box.sel > a').click()`); await sleep(900); await ev(`document.querySelector('#editiv tr.combo .tick').click()`); check('taken out: the one by hand stays', await lines('editiv'), '2=5');
// one drug not filled in: all the rest is saved
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, t1: 'on', n1: 3, d1: 0.75, t2: 'on', n2: 5, note3: '前'})}).then(r => window.made = r.url)`); const page = (await ev('made')).replace(/^https?:..[^/]+/, '');
await open(page + '&edit=1'); await ev(`window.confirm = x => { window.asked = x; return true; }; document.querySelector('#editivfind tr[data-drug="3"] .tick').click(); ${row(1)}.querySelector('.qty').value = ''; ${row(2)}.querySelector('.qty').value = 7; document.querySelector('#edit [name=note3]').value = '后'; document.querySelector('#edit [name=temp]').value = 385; document.querySelector('#edit [name=pulse]').value = 80; join(${row(2)}, ${row(3)}); ${row(3)}.querySelector('[name=f3]').value = 1; document.activeElement.blur()`);
await sleep(2800); check('said', await said('#edit'), '✓ 已自动保存，没填好的不算：体温计、头孢、维生素C'); await shut();
check('asked by name', await ev(`document.querySelector('.visit') && !document.querySelector('dialog[open]')`), true);
check('the new one left out, its bottle and fluid kept; the saved one as it was; the rest changed', [await cards(), await ev(`document.querySelector('.visit .dx-text').innerText`), await ev(`document.querySelector('.visit .vitals').innerText.includes('80次/分') && !document.querySelector('.visit .vitals').innerText.includes('385')`)], ['默认:头孢3,5%葡萄糖:地塞米松7', '诊断：后', true]);
await open(page + '&edit=1'); await ev(`window.confirm = x => { window.asked = x; return false; }; ${row(2)}.querySelector('.qty').value = ''`); await shut(); check('取消: back to it, told which', [await isOpen('edit'), await ev('asked.slice(0, 9)'), await ev(`document.activeElement.name`)], [true, '没填好：地塞米松。', 'n2']);
} else if (part === 'forms') {
// 默认: an amount left open
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); ${row(3)}.querySelector('.tick').click(); ${row(3)}.querySelector('.open').click()`);
const open3 = () => ev(`(r => [r.querySelector('.tick').checked, r.querySelector('.qty').value, r.querySelector('.qty').required, r.querySelector('.open input').checked])(${row(3)})`);
check('默认: ticked, no amount needed', await open3(), [true, '', false, true]); await photo('open.png');
await ev(`(q => { q.value = 2; typed(q); })(${row(3)}.querySelector('.qty'))`); check('an amount typed: no longer 默认', await open3(), [true, '2', true, false]);
await ev(`${row(3)}.querySelector('.open').click()`); await ev(`${row(1)}.hidden = false; ${row(1)}.querySelector('.tick').click(); ${row(1)}.querySelector('.open').click()`); await shut();
check('saved so, also with a 默认单位数', await ev(`[...document.querySelectorAll('.ivcard li')].map(x => x.innerText.replace(/\\s+/g, ' ')).sort().join()`), '头孢 ✕ g × 默认量,维生素C ✕ g × 默认量');
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); document.querySelector('.reuse button').click(); [...document.querySelectorAll('.reuse .box')].pop().click()`); check('使用上次相同处方: 默认 too', await open3(), [true, '', false, true]);
await ev(`${row(3)}.querySelector('.tick').click()`); check('unticked: gone', (await open3()).slice(0, 2).concat((await open3())[3]), [false, '', false]);
// 新病人, by keyboard only
await open('/p'); check('新病人: on the name', await on(), 'name'); await cmd('Input.insertText', {text: '新来的'}); const steps = []; for (let i = 0; i < 9; i++) { await enter(); steps.push(await on()); }
check('box after box', steps.join(), 'age,dob,height,weight,address,origin,job,employer,phone'); await enter(); await sleep(900); check('and to the page of the new patient', [(await at()).startsWith('/p?id='), await ev(`document.querySelector('h2').innerText.includes('新来的')`)], [true, true]);
await open('/p?name=' + encodeURIComponent('欧阳锋')); check('name known: on the age', await on(), 'age'); await ev(`document.querySelector('[name=sex]').focus()`); await enter(); check('from 性别 on', await on(), 'age');
await ev(`document.activeElement.blur()`); await enter(); await sleep(900); check('cursor nowhere: made, not back home', (await at()).startsWith('/p?id='), true);
// 籍贯: a search box that keeps what is typed; BMI
await ev(`fetch('/patient', {method: 'POST', body: new URLSearchParams({name: '赵', origin: '济南市历城区港沟镇神武村3号'})})`); await open('/p');
const origin = () => ev(`[document.querySelector('[name=origin]').value, [...document.querySelectorAll('#originrows tr')].filter(r => r.offsetHeight).length]`), type = async text => { await cmd('Input.insertText', {text}); await sleep(300); };
await focus('[name=origin]'); await sleep(300); check('all places, before typing', await origin(), ['', 1]); await type('ganggou'); await photo('person.png'); await enter(); check('pinyin, Enter: chosen, list closed', [await origin(), await on()], [['济南市历城区港沟镇神武村', 0], 'origin']);
await type('9号'); await enter(); check('the number after it, on to the next', [(await origin())[0], await on()], ['济南市历城区港沟镇神武村9号', 'job']);
await write('[name=origin]', ''); await focus('[name=origin]'); await type('港沟'); await enter(); check('Chinese stays as typed', [(await origin())[0], await on()], ['港沟', 'job']);
await write('[name=origin]', ''); await focus('[name=origin]'); await type('港沟'); await press('ArrowDown', 40, 0); await enter(); check('↓ chooses', (await origin())[0], '济南市历城区港沟镇神武村');
await write('[name=origin]', ''); await focus('[name=origin]'); await type('london'); await enter(); check('nothing found: on', [(await origin())[0], await on()], ['london', 'job']);
await write('[name=origin]', ''); await focus('[name=origin]'); await type('港沟'); const spot = await ev(`(r => [r.x + 20, r.y + r.height / 2])(document.querySelector('#originrows tr:not([hidden])').getBoundingClientRect())`); await mouse('mousePressed', spot); await mouse('mouseReleased', spot, 0); await sleep(100); check('clicked', [await origin(), await on()], [['济南市历城区港沟镇神武村', 0], 'origin']);
const bmi = (h, w, age = '') => ev(`(f => { f.height.value = '${h}'; f.weight.value = '${w}'; f.age.value = '${age}'; showBmi(f.height.form); return document.querySelector('.bmi output').textContent; })(document.querySelector('.person').elements)`);
check('BMI', [await bmi(170, 65), await bmi(170, 69.36), await bmi(170, 50), await bmi(170, ''), await bmi(120, 22, 7)], ['22.5 ✅', '24.0 🔺 偏高', '17.3 🔻 偏低', '', '15.3 未满18岁，不按成人标准']); await photo('person2.png');
// Enter twice quickly on the 新病人 page: made, once, from any box; not without a name
const quick = async () => { await sleep(320); for (const _ of [1, 2]) for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\\r' : undefined}); await sleep(1200); };
const made = name => ev(`fetch('/').then(r => r.text()).then(t => t.split('>${name}</a>').length - 1)`);
await open('/p'); await focus('[name=weight]'); await quick(); check('no name: stays', await at(), '/p');
await open('/p'); await cmd('Input.insertText', {text: '孙快'}); await quick(); check('from the first box', [(await at()).startsWith('/p?id='), await made('孙快')], [true, 1]);
await open('/p'); await write('[name=name]', '孙末'); await focus('[name=phone]'); await quick(); check('from the last, which Enter alone sends: once', [(await at()).startsWith('/p?id='), await made('孙末')], [true, 1]);
await open('/p'); await write('[name=name]', '孙选'); await focus('[name=origin]'); await cmd('Input.insertText', {text: 'ganggou'}); await quick(); check('a place chosen by the first Enter is in', await ev(`document.body.innerText.includes('籍贯：济南市历城区港沟镇神武村')`), true);
await open('/drugs'); await enter(); await sleep(700); check('药品: Enter goes to 药房', await at(), '/settings?tab=drugs'); await enter(); await sleep(700); check('and home', await at(), '/');
await open('/settings?tab=misc'); await focus('[name=address]'); await enter(); await sleep(400); check('not from a box', await at(), '/settings?tab=misc');
} else if (part === 'nav') {  // between a patient's 病史, and between patients
await ev(`fetch('/patient', {method: 'POST', body: new URLSearchParams({name: '李四'})}).then(() => fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, note3: '一'})})).then(() => fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, note3: '二'})}))`);
// ⌘ ↑ ↓: the patient's other 病史; ⌥ ← →: the other patients
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, created: '2020-1-2', note3: '旧'})}).then(r => window.made = r.url)`); await open('/p?id=2'); await open('/p?id=1');
const newest = await ev(`document.querySelector('.box.sel > a').getAttribute('href').replace('&edit=1', '')`), oldUrl = await ev(`document.querySelector('.box > a').getAttribute('href').replace('&edit=1', '')`), count = await ev(`document.querySelectorAll('.hist .box').length`);
const upKey = () => press('ArrowUp', 38), downKey = () => press('ArrowDown', 40);
for (let i = 1; i < count; i++) await upKey(); check('⌘↑: back to the oldest', [await at(), count > 1], [oldUrl, true]); await upKey(); check('no older: stays', await at(), oldUrl);
await open(oldUrl + '&edit=1'); await focus('#edit [name=note0]'); await cmd('Input.insertText', {text: '补'}); for (let i = 1; i < count; i++) await downKey(); check('⌘↓ in the window: the newest, in its window', [await at(), await isOpen('edit')], [newest + '&edit=1', true]);
await upKey(); for (let i = 2; i < count; i++) await upKey(); check('and what was typed is saved', await ev(`document.querySelector('#edit [name=note0]').value`), '补');
await press('ArrowRight', 39, 1); const second = await at(); check('⌥→: the other patient', second.startsWith('/p?id=2'), true); await press('ArrowLeft', 37, 1); check('⌥←: back, as it was', [await at(), await isOpen('edit')], [oldUrl + '&edit=1', true]); await shut();
} else if (part === 'tabs') {  // two patients open at once, the shortcuts, a sent IV changed
const left = () => press('ArrowLeft', 37), right = () => press('ArrowRight', 39);
const strip = () => ev(`[...document.querySelectorAll('body > .tabs span')].map(x => x.firstChild.textContent + (x.className && '*')).join()`);
const tab = async name => { const p = await ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])([...(document.querySelector('dialog[open]') || document.body).querySelectorAll('.tabs button')].find(b => b.textContent === '${name}').getBoundingClientRect())`); await mouse('mousePressed', p); await mouse('mouseReleased', p, 0); await sleep(1100); };
const state = () => ev(`(d => [d?.id, d?.scrollTop, document.activeElement.name, document.activeElement.selectionStart, document.activeElement.value])(document.querySelector('dialog[open]'))`);
await ev(`fetch('/patient', {method: 'POST', body: new URLSearchParams({name: '李四', sex: '男', age: 50, weight: 60.5})}).then(() => fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 2, t5: 'on', n5: 2})}))`);
await open('/'); check('first page: today, not paid', await ev(`document.querySelector('.unpaid').innerText.replace(/\\s+/g, ' ').trim()`), '1 李四 男 50岁 等待治疗'); await photo('today.png');
const turned = () => ev(`[[...document.querySelectorAll('.pages > *')].map(x => +!x.hidden).join(''), ...[...document.querySelectorAll('.totals button')].map(b => b.disabled)]`); check('nobody paid yet', await ev(`document.querySelectorAll('.paid .ticket').length`), 0);
// data: what is under the mouse, in a small window beside it
const over = async sel => { const p = await ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('${sel}').getBoundingClientRect())`); await mouse('mouseMoved', p, 0); await sleep(100); return ev(`(t => t && !t.hidden ? [t.textContent, t.getBoundingClientRect().right <= innerWidth] : null)(document.getElementById('tip'))`); };
await open('/?page=2'); check('a slice', await over('.pie [data-tip]'), ['其他：100.0%（1 次）', true]); await photo('tip.png'); const week = await over('.weekly g:last-of-type'); check('a week', [week[0].endsWith('新病人 1，老病人 0，总共 1'), week[1]], [true, true]);
await open('/?page=2'); check('an age', await over('.people g[data-tip]'), ['50–54 岁：100.0%（1 人）', true]); await photo('tip2.png'); check('beside it: gone', await over('.totals'), null); await open('/');
check('< off on the first', await turned(), ['10', true, false]); await ev(`document.querySelector('[title=下一页]').click()`); check('second, the last', await turned(), ['01', false, true]);
await open('/'); await ev(`document.querySelector('.ticket').click()`); await sleep(900); check('a number clicked: a tab', [await strip(), await ev(`document.querySelector('[data-patient]').innerText.includes('60.5kg')`)], ['李四*', true]);
// typing for one, the other pays, back to the first
await cmd('Emulation.setDeviceMetricsOverride', {width: 1300, height: 700, deviceScaleFactor: 1, mobile: false}); await open('/p?id=1'); check('both', await strip(), '李四,测试*'); await ev(`document.querySelector('.newbtn').click()`); await sleep(200);
await focus('#new [name=note1]'); await cmd('Input.insertText', {text: '咳嗽三天'}); await ev(`document.activeElement.setSelectionRange(2, 2); ${row(3)}.hidden = false; ${row(3)}.querySelector('.tick').click(); ${row(3)}.querySelector('.qty').value = 1; document.querySelector('#new [name=note1]').focus(); document.querySelector('#new').scrollTop = 120`);
const was = await state(); await photo('tabs.png'); await tab('李四'); check('the other patient', [await at(), await strip()], ['/p?id=2&v=1', '李四*,测试']);
await ev(`document.querySelector('[action="/pay"] button').click()`); await sleep(900); check('paid', await ev(`document.body.innerText.includes('已结账')`), true);
await tab('测试'); check('back where one was: window, scroll, cursor', await state(), ['edit', ...was.slice(1)]); check('the scroll was real', was[1] > 50, true);
check('and the drug', await st(3), [true, '1', null]);
// 李四 paid: the tab closes; looked up again in the search beside the tabs, it stays, and so does what is open here
await mouse('mouseMoved', [700, 600], 0); await ev(`rank()`); check('paid: the tab closed', await strip(), '测试*');
check('who it is, in the window too', await ev(`document.querySelector('#edit .about').innerText.replace(/\\s+/g, ' ').includes('药物过敏： 未填写')`), true);
await focus('#edit .jump input'); await cmd('Input.insertText', {text: 'ls'}); await sleep(500); await photo('jump.png'); await enter(); await sleep(1100); check('searched: a tab', [await at(), await strip()], ['/p?id=2', '测试,李四*']);
await tab('测试'); await mouse('mouseMoved', [700, 600], 0); await ev(`rank()`); check('it stays; back in the window', [await strip(), await isOpen('edit')], ['测试*,李四', true]); await focus('#edit [name=note1]'); await ev(`document.activeElement.setSelectionRange(2, 2); document.querySelector('#edit').scrollTop = ${was[1]}`);
// the shortcuts, from inside a text box
await left(); check('⌘←: one layer up, the patient', [await at(), await isOpen('new')], ['/p?id=1&v=2', false]); await left(); check('⌘←: main page', [await at(), await ev(`['.paid', '.unpaid'].map(x => document.querySelector(x).innerText.replace(/\\s+/g, ' ').trim())`)], ['/', ['1 李四 男 50岁 已完成', '2 测试 等待治疗']]); await left(); check('there: stays', await at(), '/');
await right(); check('⌘→: down to the patient', [await at(), await ev(`!!document.querySelector('dialog[open]')`)], ['/p?id=1&v=2', false]); await right(); check('⌘→: back, as it was', await state(), ['edit', ...was.slice(1)]); await right(); check('there: only the cursor', [await isOpen('edit'), (await state())[4]], [true, '咳嗽三天']);
// what can't be saved: asked. Answered with 取消, everything stays
await ev(`window.confirm = x => { window.asked = x; return false; }; ${row(3)}.querySelector('.qty').value = ''`); await left(); check('a missing amount: asked', [await ev(`window.asked?.slice(0, 9)`), await isOpen('edit')], ['没填好：维生素C。', true]);
await ev(`${row(3)}.querySelector('.qty').value = 2`); await left(); check('filled in: goes', await at(), '/p?id=1&v=2'); await right(); check('saved', await st(3), [true, '2', null]);
await ev(`document.querySelector('#edit .adddrug').click(); window.confirm = x => { window.asked = 1; return false; }`); await ev(`document.querySelector('#newdrug [name=name]').value = '半个'`); await left(); check('a new drug half typed: asked', [await ev(`window.asked`), await isOpen('newdrug')], [1, true]);
await ev(`document.querySelector('#newdrug').close()`); await shut();
await open('/p?id=2'); await ev(`document.querySelector('.newbtn').click()`); await sleep(200); await left(); check('up from an empty one', await isOpen('new'), false); await right(); check('an empty new 病史 opens again, none made', [await isOpen('new'), await ev(`document.querySelectorAll('.hist .tl .box').length`)], [true, 1]); await shut();
// closing tabs, deleting a patient
await open('/p?id=2'); await ev(`[...document.querySelectorAll('.tabs button')].find(b => b.textContent === '测试').nextSibling.click()`); await sleep(300); check('✕ on another', [await strip(), await at()], ['李四*', '/p?id=2']);
await ev(`window.confirm = () => true; document.querySelector('[action="/patient/delete"] button').click()`); await sleep(900); check('deleted: no tab, no way back', [await strip(), await at()], ['', '/']); await right(); check('stays', await at(), '/');
} else if (part === 'nurse') {  // the nurse's phone; 设置
const left = () => press('ArrowLeft', 37), right = () => press('ArrowRight', 39);
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, t3: 'on', n3: 2})})`);
// a sent IV changed from the main page, and the nurse's message
await ev(`fetch('/settings', {method: 'POST', body: new URLSearchParams({kind: 'disease', name: '2型糖尿病'})}).then(() => fetch('/patient', {method: 'POST', body: new URLSearchParams({id: 1, name: '测试', sex: '女', age: 34})}))`);
await open('/p?id=1'); await ev(`fetch('/disease', {method: 'POST', body: new URLSearchParams({id: 1, kind: 'disease', c: document.querySelector('.conds [name=c]').value})})`);
await open('/p?id=1'); await ev(`document.querySelector('[action="/send_iv"] button').click()`); await sleep(700); await left();
const station = x => ev(`(d => ${x})(document.querySelector('iframe').contentDocument)`); await sleep(500); check('main page: the IV too', await station(`d.querySelector('.wait').innerText.includes('维生素C 2g')`), true); await photo('home.png');
await station(`d.querySelector('.wait button').click()`); await sleep(1000); check('编辑: its window', [await at(), await isOpen('edit')], ['/p?id=1&v=1&edit=1', true]);
await ev(`${row(3)}.querySelector('.qty').value = 3; ${row(3)}.querySelector('[name=f3]').value = 0; document.querySelector('#edit [name=intensive]').click(); ${row(1)}.querySelector('.tick').click()`); await left(); await left();
check('重 on the main page too', await station(`d.querySelector('.wait .mark').innerText`), '重'); await photo('home2.png'); await station(`(d.body.tabIndex = -1, d.body.focus())`); await focus('iframe'); await right(); check('⌘→ in the 护士站 frame', (await at()).startsWith('/p'), true);
await cmd('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 1, mobile: true}); await open('/nurse'); await photo('nurse.png');
check('nurse: who', await ev(`document.querySelector('.wait').innerText.split('\\n')[0]`), '测试 女 34岁 重 糖 已等0分钟'); check('nurse: told what', await ev(`document.querySelector('.toast').innerText.replace(/（\\d\\d:\\d\\d）/, '').split('\\n').join('|')`), '医生修改了 测试 的处方|改了药品：加 头孢 0.75g × 3 = 2.25g；维生素C 2g → 3g|改了溶媒：维生素C 默认 → 0.9%氯化钠|点击关闭');
check('no tabs there', await ev(`document.querySelectorAll('.tabs').length`), 0); await ev(`document.querySelector('.toast').click()`); await sleep(700); check('tapped: gone, still waiting', [await ev(`document.querySelectorAll('.toast').length`), await ev(`document.querySelectorAll('.wait').length`)], [0, 1]);
// a card tapped: done, in 历史; tapped there: the 病史. 撤回 on it is no tap on the card
const tapOn = async sel => { const [x, y] = await ev(`(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('${sel}').getBoundingClientRect())`); await cmd('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y}]}); await cmd('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []}); await sleep(900); };
await cmd('Emulation.setTouchEmulationEnabled', {enabled: true}); const waits = () => ev(`document.querySelectorAll('.wait').length`);
await tapOn('.wait p'); check('a tap: set up', [await at(), await waits()], ['/nurse', 0]);
await open('/nurse/history'); await photo('history.png'); await tapOn('.tap button'); check('撤回: back in the queue', [await at(), await waits()], ['/nurse', 1]); await tapOn('.wait');
await open('/nurse/history'); await tapOn('.tap p'); check('in 历史: the 病史', [(await at()).split('?')[0], await ev(`document.querySelectorAll('.axis .box').length > 0`), await ev(`fetch(location.href).then(r => r.headers.get('Cache-Control'))`)], ['/nurse/patient', true, 'no-store']); await photo('records.png');
// 查询病人
await open('/nurse'); await tapOn('.panels a:last-child'); check('the other tab', await at(), '/nurse/search'); await focus('[name=q]'); await cmd('Input.insertText', {text: 'cs'}); await sleep(600); await photo('nursesearch.png');
check('found by pinyin', await ev(`[...document.querySelectorAll('#found .tap b')].map(x => x.innerText).join()`), '测试'); await tapOn('#found .tap'); check('their 病史', [await at(), await ev(`document.querySelectorAll('.axis .iv').length > 0`)], ['/nurse/patient?id=1&q=cs', true]); await photo('record.png');
await tapOn('.back'); check('back to what was found', [await at(), await ev(`document.querySelectorAll('#found .tap').length`)], ['/nurse/search?q=cs', 1]);
await cmd('Emulation.setTouchEmulationEnabled', {enabled: false});
await cmd('Emulation.setDeviceMetricsOverride', {width: 1300, height: 1000, deviceScaleFactor: 1, mobile: false});
// 设置: colours, 快捷键
await open('/settings?tab=drugs'); await photo('store.png'); await ev(`(c => { c.value = '#7c3aed'; c.dispatchEvent(new Event('change', {bubbles: true})); })(document.querySelector('[name=c0]'))`); await sleep(500); await open('/p?id=1'); check('a colour picked: on the bottle', await ev(`[...document.querySelectorAll('.fluidbar')].map(x => getComputedStyle(x).fill).join(' ')`), 'rgb(124, 58, 237) rgb(156, 163, 175)'); await ev(`document.querySelector('.ivcards').scrollIntoView({block: 'center'})`); await photo('colors.png');
await open('/settings?tab=misc'); check('shown', await ev(`[...document.querySelectorAll('.keybox')].map(x => x.value).join()`), '⌘ ←,⌘ →,⌘ ↑,⌘ ↓,连按两次 Enter,⌥ ←,⌥ →'); await focus('.keybox'); await press('ArrowRight', 39); check('taken', await ev(`document.querySelector('.said').textContent`), '另一个快捷键已经用了 ⌘ →');
await press('KeyJ', 74, 0); check('needs ⌘ ⌃ ⌥', await ev(`document.querySelector('.said').textContent.slice(0, 4)`), 'J 不行'); await photo('settings.png');
await press('KeyJ', 74, 1); check('new one', await ev(`document.querySelector('.keybox').value`), '⌥ J'); await open('/drugs'); await left(); check('the old one: no more', await at(), '/drugs'); await press('KeyJ', 74, 1); check('the new one', await at(), '/settings?tab=drugs');
await open('/settings?tab=misc'); await ev(`document.querySelector('[name=reset]').click()`); await sleep(700); check('恢复默认', await ev(`document.querySelector('.keybox').value`), '⌘ ←');
const saveKey = () => ev(`document.querySelector('[data-key=save]').value`), quick = async () => { for (const _ of [1, 2]) for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\\r' : undefined}); await sleep(1000); };
await focus('[data-key=save]'); await press('KeyS', 83, 1); check('创建: another key', await saveKey(), '⌥ S');
await open('/p?name=' + encodeURIComponent('钱七')); await sleep(300); await quick(); check('Enter twice: no more', await at(), '/p?name=' + encodeURIComponent('钱七')); await press('KeyS', 83, 1); check('the new key: made', (await at()).startsWith('/p?id='), true);
await open('/settings?tab=misc'); await focus('[data-key=save]'); await quick(); check('Enter twice, in the box: that again', await saveKey(), '连按两次 Enter');
} else if (part === 'windows') {  // 药房's searches in a low window; Enter twice closes any window
const enter2 = async () => { await sleep(320); for (const _ of [1, 2]) for (const type of ['keyDown', 'keyUp']) await cmd('Input.dispatchKeyEvent', {type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : undefined}); await sleep(900); };
const some = () => ev(`!!document.querySelector('dialog[open]')`), show = id => ev(`document.getElementById('${id}').showModal()`);
await ev(`fetch('/combo', {method: 'POST', body: new URLSearchParams({name: '炎1', mode: 'sum', t1: 'on', n1: 1})})`);
await cmd('Emulation.setDeviceMetricsOverride', {width: 1280, height: 650, deviceScaleFactor: 1, mobile: false}); await open('/settings?tab=drugs');
for (const [kind, tb, q] of [['drugs', 'drows', '头孢'], ['combos', 'crows', '炎']]) {
  const list = () => ev(`(r => { const {top, bottom, height} = r.closest('.scroll').getBoundingClientRect(), a = r.querySelector('tr:not([hidden]) a')?.getBoundingClientRect(); return [height > 30 && top >= 0 && bottom <= innerHeight, !!a && !!document.elementFromPoint(a.x + 5, a.y + 5)?.closest('#${tb}')]; })(document.getElementById('${tb}'))`);
  await focus(`[data-kind=${kind}]`); await cmd('Input.insertText', {text: q}); await sleep(400); check(kind + ': the list is in view', await list(), [true, true]); await photo(kind + '.png');
  await ev(`(i => { i.value = ''; i.oninput(); })(document.querySelector('[data-kind=${kind}]'))`); await sleep(300); check('emptied: gone', await list(), [false, false]);
}
await cmd('Emulation.setDeviceMetricsOverride', {width: 1300, height: 1000, deviceScaleFactor: 1, mobile: false});
await ev(`window.asked = 0; window.confirm = () => (asked++, false)`);
for (const id of ['newdrug', 'newcombo']) { await show(id); await enter2(); check(id + ', empty: closed', [await some(), await ev('asked')], [false, 0]); }
await show('newdrug'); await write('#newdrug [name=name]', '半'); await focus('#newdrug [name=name]'); await enter2(); check('half filled in: asked, stays', [await some(), await ev('asked')], [true, 1]);
await ev(`window.confirm = () => true`); await enter2(); check('and given up', [await some(), await at()], [false, '/settings?tab=drugs']);
await open('/settings?tab=drugs'); await show('newdrug'); await write('#newdrug [name=name]', '新药'); await write('#newdrug [name=route]', '口服'); await focus('#newdrug [name=name]'); await enter2(); check('filled in: added', [await some(), await ev(`[...drows.rows].filter(r => r.innerText.includes('新药') || r.textContent.includes('新药')).length`)], [false, 1]);
await open('/combos'); await show('newcombo'); await write('#newcombo [name=name]', '炎2'); await ev(`(r => { r.hidden = false; r.querySelector('.tick').click(); })(${row(1)})`); await focus('[data-tbody=cnewextfind]'); await enter2();
check('its last box: added once', await ev(`[...document.querySelectorAll('a.row')].filter(a => a.innerText === '炎2').length`), 1);
await open('/p?id=1'); await ev(`document.querySelector('.newbtn').click(); editDrug(${row(1)}.querySelector('.dname'))`); await ev(`document.querySelector('.editdrug [name=price]').focus()`); await enter2(); check('修改药品: closed, the 病史 under it is not', [await ev(`!!document.querySelector('.editdrug')`), await isOpen('new')], [false, true]);
await ev(`${row(1)}.hidden = false; editDrug(${row(1)}.querySelector('.dname')); document.querySelector('.editdrug [name=price]').value = 9; document.querySelector('.editdrug [name=dose]').focus()`); await enter2(); check('from its first box: saved', [await ev(`!!document.querySelector('.editdrug')`), await isOpen('new'), await ev(`${row(1)}.querySelector('.dname').dataset.price`)], [false, true, '9']); await shut();
await ev(`fetch('/visit', {method: 'POST', body: new URLSearchParams({id: 1, t1: 'on', n1: 1})})`); await open('/p?id=1'); await ev(`document.querySelector('.ivcard > button').click()`); await enter2(); check('＋ 加药', await some(), false);
await show('histnew'); await enter2(); check('其他病史: the first Enter chose, no new line', [await some(), await ev('document.activeElement.value')], [false, '']);
await ev(`fetch('/settings', {method: 'POST', body: new URLSearchParams({kind: 'disease', name: '高血压'})})`); await open('/p?id=1'); await ev(`document.querySelector('.conds [name=c]').click()`); await sleep(900); check('目前治疗: open', await some(), true);
await cmd('Input.insertText', {text: '氨氯地平'}); await enter2(); check('saved and closed', [await some(), await ev(`document.querySelector('.care').innerText`)], [false, '氨氯地平']);
}
ws.close();
process.exit(bad ? 1 : 0);
