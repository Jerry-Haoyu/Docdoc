# 小诊所 EMR

A small clinic record system. The doctor's Mac runs a Python web server; the nurse's phone and the doctor's phone just use a browser.

## Run

    uv venv && uv pip install --python .venv -r requirements.txt   # once: .venv with the Python in .python-version
    .venv/bin/python3 -m emr              # real data (what 小诊所.app runs)

    .venv/bin/python3 -m scripts.seed     # dummy data in test.db (deletes the old test.db, never clinic.db)
    EMR_DB=test.db .venv/bin/python3 -m emr   # run on the dummy data instead

- Doctor (Mac): http://localhost/
- Nurse (phone, same Wi-Fi): http://xiaoyiyuan.local/nurse
- Doctor's phone (photos): http://xiaoyiyuan.local/camera

On an iPhone, open the page in Safari → Share → 添加到主屏幕 to get an app icon.

**Mac app:** `sh scripts/make_app.sh` builds `小诊所.app`. Double-clicking it restarts the server with the code in this
folder and opens the browser, so it always runs the latest code. Rebuild it only if this folder moves.

**Tests:** `.venv/bin/python3 -m tests` runs them all; one alone: `.venv/bin/python3 -m tests.test_visit`

## Login

The doctor's pages ask for a username and password (the browser remembers them; the nurse's and the camera's pages ask for none:
anyone on the Wi-Fi can open 护士站, find any patient by name there and read their name, sex, age and 处方 with dates; for those in the queue or its 历史
also weight and the 护士站提示 circles. Nothing else: no 病史 text, phone or address).
Both are in `~/小诊所数据/login.txt`, next to the database: **line 1 the username, line 2 the password**. The first start makes
it, with a random password. To change them, edit the file in TextEdit and save; no restart. Forgot it? Look in the file.
With `EMR_DB=test.db` the file is `login.txt` in this folder. The Wi-Fi traffic itself is not encrypted (http).

## New machine

1. **Old Mac:** quit the server (`lsof -ti tcp:80 | xargs kill`), so the two Macs don't both answer to xiaoyiyuan.local.
2. **Code and environment**, in Terminal (if `git` is missing, macOS offers to install it; uv: https://docs.astral.sh/uv/):

       git clone <this repo> doc_doc && cd doc_doc
       uv venv && uv pip install --python .venv -r requirements.txt   # downloads Python 3.11 if missing
       sh scripts/make_app.sh                           # builds 小诊所.app for this Mac (it remembers this folder)

3. **Data:** git never has it (`*.db` is in `.gitignore`). Copy the whole `~/小诊所数据` folder from the old Mac to the
   same place (in Finder: Go → Home), while the server is stopped; or copy the newest backup and rename it `clinic.db`.
   Skip this to start with an empty clinic.
4. **First start:** double-click `小诊所.app`. If macOS asks whether python3 may accept incoming connections, choose
   Allow, or the phones cannot connect. To get the "输液已开始" pop-ups, allow notifications for Script Editor
   (System Settings → Notifications).
5. **Phones:** nothing to change. They use xiaoyiyuan.local, which now points to the new Mac.

## Windows

Same steps in PowerShell, with `.venv\Scripts\python.exe -m emr` to start (no `.app`, notifications or `make_app.sh`).
The data goes to `C:\Users\<you>\小诊所数据`. When Windows asks about python.exe and the firewall, allow **private
networks**, and make sure the clinic Wi-Fi is set to *Private* (Settings → Network → Wi-Fi → the network), or phones
can't connect. `xiaoyiyuan.local` needs Apple's Bonjour on the PC; without it, phones use the address the server prints
(`http://192.168.x.x/nurse`).

## Data

- **Real data:** `~/小诊所数据/clinic.db`: patients, records, drugs and photos, all in this one file. It is kept outside
  this code folder on purpose, because the Desktop syncs to iCloud (bad for a live database), and so that moving or
  deleting the code never touches the data. Each save is written to disk immediately.
- **Backups:** `~/小诊所数据/backups/clinic-<date>.db`, one per day (on start, then checked hourly), the last 60 kept.
  Each is a complete database: to restore, stop the server and copy one over `clinic.db`.
  `EMR_BACKUPS=/Volumes/<USB drive>/小诊所备份` puts them on another disk instead.
- **Deleted patients and 病史** are hidden, not erased: they stay in `clinic.db` (`deleted = 1` in `patient` / `visit`;
  set it back to 0 to bring one back).
- **Cloud copy:** `EMR_CLOUD=<Google Drive or 百度网盘 sync folder>` also keeps ONE `clinic.db` there, replaced by each
  day's backup, readable on any computer. Never put the live `clinic.db` (`EMR_DB`) in a sync folder.
- **Leaves the clinic:** only the clinic's own address (设置), sent to OpenStreetMap to draw its map (and to Apple
  if you click 在 Apple 地图中打开). Patients' names, addresses and records never leave this Mac.
- **Off this Mac:** the backups are on the same disk as the data. Turn on Time Machine with an external drive
  (System Settings → General → Time Machine) so a broken or lost Mac does not lose the records.

## Layout

    emr/              the server (Python)
      __main__.py     HTTP server: URL -> function tables, the xiaoyiyuan.local name
      db.py           SQLite schema, and the fixed lists that columns refer to
      search.py       fuzzy search: pinyin, initials, typos
      ui.py           page wrapper and small HTML helpers
      backup.py       daily copies of the database
      pages/          one module per screen: portal, patient, drug, combo (联合用药), nurse, settings, photo;
                      rx.py = the prescription pickers shared by the 病史 dialog and 联合用药
    assets/           sent to the browser as-is: style.css, app.js, body.svg (the human model, archived for now: see ui.BODY)
    scripts/          seed.py (dummy data), make_app.sh (the Mac app)
    tests/

## Using the keyboard

- **Enter** goes to the next box. In the last box of a window it saves and closes (or adds). **Enter twice quickly** closes any window from
  anywhere in it, saving what is in it (a 新增 window that is not filled in properly asks first). With the cursor in no text box, one Enter
  closes the 病史 window, or goes back one page if none is open. **Shift+Enter** is a new line. Esc closes no window; on an edit page it saves and goes back.
- On the 新病人 page **Enter twice quickly** creates the patient from any box (another key: 设置 → 其他 → 快捷键).
- **⌘ ←** saves and goes one layer up: 病史 window → its patient → main page. **⌘ →** goes back down the same way.
- **⌘ ↑ / ⌘ ↓**: the same patient's 病史 before / after this one. **⌥ ← / ⌥ →**: the patients in the other tabs. All can be changed in 设置, 快捷键.
- Every patient opened gets a **tab** at the top. The search beside the tabs opens another patient. Switching saves, and coming back opens the same window at the same place.
- **编辑药品** and **编辑联合用药** save when you leave them. **另存为新…** makes a new one instead and leaves the old one as it was:
  open 炎1, change it, name it 炎2.

## Contributions

[Claude Code](https://claude.com/claude-code) (Claude Opus 5.6, by Anthropic) wrote the code and tests for these, to the clinic's requests:

- the calendar for a 病史's date
- 设置 in four panels: 药房 (drugs, 联合用药, surgeries, IV fluids and speed), 疾病与过敏, 护士站, 其他 (address, shortcuts)
- 设置: 基础疾病 as a tree, each class with its diseases
- prescriptions: drugs in the doctor's own order (▲ ▼), and the IV as bottle cards to drag
- the measuring devices' pictures and readings in the 病史
- 药物过敏 in a red box with a warning sign
- working by keyboard: Enter from box to box, to finish, and back
- 总量 for units that are amounts themselves (160万 × 4 = 640万)
- 另存为新药品 / 联合用药, and editing a 联合用药 straight from a 病史
- 新病人: 身高, BMI (compared with the Chinese adult range), 职业, 工作单位; 住址 and 籍贯 each suggest the places (down to the 村 / 镇) given there before, by Chinese or pinyin
- 体重, and tabs to keep several patients open; the shortcuts one layer up and down
- drug pickers with what is found beside what is added, the same drug in several bottles, and bottle cards edited on the spot
- 目前治疗 for each 基础疾病
- several measurements of each vital sign in a 病史, each with its time (Enter saves one), in its window or right on the patient's page
- the main page's 今日病人: today's patients, numbered from 1 each day, in two rows: 已结账, and 未结账
- 未结账 and the tabs in the order patients are expected back to pay, from when the nurse started their IV (输液速度 is in 设置), all within 15 minutes of now ranking alike; a tab closes once its patient paid or the 病史 closed
- a colour for each IV fluid (设置), as a bar on the bottles and in the 护士站
- 护士站: tap a card when the IV is set up; in 历史, tap one for the patient's earlier 处方 (fetched each time, not kept on the phone)
- 护士站, 查询病人: any patient's 处方 by date, not only the IV; nothing else of their 病史
- 护士站: age, sex, weight, 重 for 重症, 护士站提示 and 过敏提示 as coloured circles (糖, 前, 青 …), the fluid first, and a message saying what changed when the doctor edits a sent IV

## Credits

`assets/body.svg` is [Human anatomy organs](https://commons.wikimedia.org/wiki/File:202403_human_anatomy_organs.svg)
by DataBase Center for Life Science (DBCLS), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Changed: parts grouped by 疾病定位, brain = 神经系统, heart enlarged, pancreas drawn in, cropped to head-to-hips.
