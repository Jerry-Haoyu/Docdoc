"""Database: one SQLite file, its schema, and the fixed lists that numeric columns index into.

The real data is ~/小诊所数据/clinic.db: outside the code folder (which syncs to iCloud, bad for a live database) so that
moving or deleting the code never touches it. Dummy data instead: EMR_DB=test.db (see scripts/seed.py).
Never delete or rebuild clinic.db: a schema change must come with an ALTER TABLE for databases that already exist.
Every `with db:` block is one transaction, written to disk when it ends. Daily copies: see backup.py."""
import os, re, sqlite3
from datetime import datetime, timedelta
from pathlib import Path

# visit.site: picked from these (or typed freely); the portal pie counts anything else as 其他
SITES = [("呼吸系统", "#ef4444"), ("消化系统", "#f59e0b"), ("内分泌", "#a855f7"), ("泌尿与生殖", "#06b6d4"),
         ("皮肤", "#f472b6"), ("循环系统", "#22c55e"), ("神经系统", "#eab308"), ("其他", "#9ca3af")]
ROUTES = ["口服", "静脉注射", "外用"]  # drug.route = index here
FLUIDS = ["0.9%氯化钠", "5%葡萄糖", "10%葡萄糖", "葡萄糖氯化钠", "5%葡萄糖氯化钠"]  # rx.fluid = index here: only add at the end
OLD_FLUIDS = {2, 3}  # no longer offered; a 处方 or 联合用药 that has one keeps it
FLUID_COLORS = ["#2563eb", "#16a34a", "#ca8a04", "#0891b2", "#db2777"]  # one per FLUIDS, until 设置 says otherwise
HISTORY = ["药物史", "过往病史", "家族史", "手术史"]  # a patient's 其他病史: patient_history.kind
MARKS = {"nurse_mark": "#ea580c", "allergy_mark": "#7c3aed"}  # circles in the 护士站, for 基础疾病 and 药物过敏: their colour until 设置 says otherwise
FLUID_ML = [50, 100, 250, 500]
PAY_METHODS = ["现金", "电子"]  # visit.pay_method = index here
# vital signs, columns of vital: column, label, unit, input step, plausible range (anything outside is a typo)
VITALS = [("temp", "体温", "°C", 0.1, 30, 45), ("spo2", "血氧饱和度", "%", 1, 50, 100), ("pulse", "脉搏", "次/分", 1, 20, 250),
          ("glucose", "血糖", "mmol/L", 0.1, 1, 35), ("bp_sys", "收缩压", "mmHg", 1, 50, 300), ("bp_dia", "舒张压", "mmHg", 1, 20, 200)]
STATES = [("等待治疗", "orange"), ("等待注射", "orange"), ("治疗中", "blue"), ("已完成", "green"), ("已关闭·未结账", "gray")]
CLOSE_AFTER = 20  # minutes without an edit until an unpaid 病史 counts as closed, see state()



# ponytail: goes by the characters an address's levels end in, not by a list of real places; a wrong guess only makes an odd suggestion
AREA = re.compile(r"""[^\d]*(?:[^\d](?:省|市(?!场)|(?<!小)区|县|旗|州|街道|社区
    |[镇乡](?![市江宁])|[村庄屯寨](?![市民]))(?!\d*(?:路|街(?!道)|大街|大道|巷|胡同|桥)))""", re.X)


def area(text):  # 山东省济南市历城区港沟镇神武村12号 -> 山东省济南市历城区港沟镇神武村: an address down to its 村 / 镇, no street or number; None = no place in it
    text = re.sub(r"[^\w·]", "", text or "")
    if m := AREA.match(text):
        return m[0]
    return None if not text or re.search(r"\d|[路街巷号楼室]", text) else text  # 山东济南: as it is


DB_PATH = os.environ.get("EMR_DB") or str(Path.home() / "小诊所数据" / "clinic.db")
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(DB_PATH, check_same_thread=False)  # the server's threads use it one at a time (__main__.LOCK)
db.executescript("""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS patient(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, sex TEXT, dob TEXT, phone TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS drug(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, maker TEXT, unit TEXT NOT NULL,
    route INTEGER NOT NULL DEFAULT 0,   -- index into ROUTES; 1 = IV drip
    price REAL NOT NULL DEFAULT 0,      -- yuan for one 默认总量, 单位剂量 × 默认单位数 (e.g. a box of 0.25g × 24), see UNIT_PRICE
    cost REAL,                          -- what the clinic pays for the same amount (optional)
    note TEXT,
    deleted INTEGER NOT NULL DEFAULT 0);  -- deleted drugs are hidden but kept, so old prescriptions still name them
CREATE TABLE IF NOT EXISTS choice(      -- the lists edited on the settings page
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL,  -- 'disease' (基础疾病), 'allergy' (药物过敏), 'surgery' (简单普通外科手术),
                                                  -- 'combo_group' (联合用药分类), 'disease_class' (基础疾病分类), 'nurse_mark' (护士站提示), 'allergy_mark' (护士站过敏提示)
    name TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS patient_disease(  -- a patient's 基础疾病 and 药物过敏 (choices of kind 'disease' / 'allergy')
    patient_id INTEGER NOT NULL REFERENCES patient, choice_id INTEGER NOT NULL REFERENCES choice,
    PRIMARY KEY (patient_id, choice_id));
CREATE TABLE IF NOT EXISTS visit(       -- one 病史; its state is implied by which timestamps are set (see state())
    id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patient,
    created TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    site TEXT, cause TEXT, note TEXT,   -- 疾病定位, 疾病成因 (no longer asked or shown; old ones kept), 诊断
    iv_sent TEXT, iv_done TEXT, paid TEXT, pay_method INTEGER);
CREATE TABLE IF NOT EXISTS rx(          -- one drug in a visit; an IV line iff the drug is 静脉注射 (route 1)
    id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visit, drug_id INTEGER NOT NULL REFERENCES drug,
    qty REAL NOT NULL, price REAL NOT NULL,   -- price per unit at the time of prescribing
    fluid INTEGER, fluid_ml INTEGER);      -- IV only; NULL = 默认: the nurse decides
CREATE TABLE IF NOT EXISTS photo(       -- pictures from the doctor's phone, e.g. records from another hospital
    id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visit,
    created TEXT NOT NULL DEFAULT (datetime('now', 'localtime')), mime TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS ticket(      -- the number a patient has on a day, from 1 (portal.waiting)
    day TEXT NOT NULL, number INTEGER NOT NULL, patient_id INTEGER NOT NULL REFERENCES patient,
    PRIMARY KEY (day, number), UNIQUE (day, patient_id));
CREATE TABLE IF NOT EXISTS setting(     -- single values from the settings page, e.g. the clinic's address
    key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS combo(       -- 联合用药: a named set of drugs, prescribed with one tick (e.g. 炎1)
    id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS combo_drug(  -- one drug of a combo, with the quantity it fills in
    combo_id INTEGER NOT NULL REFERENCES combo ON DELETE CASCADE, drug_id INTEGER NOT NULL REFERENCES drug,
    qty REAL NOT NULL, line INTEGER NOT NULL, PRIMARY KEY (combo_id, line));  -- line: see LINE
CREATE TABLE IF NOT EXISTS op(          -- one surgery in a visit, priced by the doctor
    id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visit, choice_id INTEGER NOT NULL REFERENCES choice,
    price REAL NOT NULL);
CREATE TABLE IF NOT EXISTS visit_combo(  -- a 联合用药 ticked in a visit, and what it adds to the bill: copied when prescribed,
    visit_id INTEGER NOT NULL REFERENCES visit,  -- so editing or deleting the combo later changes no bill
    combo_id INTEGER NOT NULL,              -- no REFERENCES combo: deleting a combo keeps old bills
    name TEXT NOT NULL, price REAL NOT NULL,  -- 操作费 (药价合计 mode), or the 自定价, which covers its drugs (rx.covered = combo_id)
    PRIMARY KEY (visit_id, combo_id));
""")
# Columns added since the first release. CREATE TABLE IF NOT EXISTS leaves an existing table as it is, so a database made
# before gets each missing column here; old rows take the default, which means what they meant before.
for table, column, decl in [
        ("patient", "deleted", "INTEGER NOT NULL DEFAULT 0"),  # deleted patients are hidden but kept, records and all
        ("visit", "deleted", "INTEGER NOT NULL DEFAULT 0"),    # a deleted 病史 likewise: hidden everywhere, kept
        ("patient", "no_disease", "INTEGER NOT NULL DEFAULT 0"),  # 1 = 基础疾病 无 (asked: none); 0 and no entries = 未填写
        ("patient", "no_allergy", "INTEGER NOT NULL DEFAULT 0"),  # 1 = 药物过敏 无; likewise
        ("patient", "history", "TEXT"),                        # old: 其他病史 as one text, before patient_history; kept, only read once below
        # old, replaced by drug.dose / count below (only read once, to convert): 常用剂量 "1 2 5"; 规格 0.75 g per 支
        ("drug", "presets", "TEXT"), ("drug", "spec", "REAL"), ("drug", "spec_unit", "TEXT"),
        # a prescription line's own copy of its unit, frozen with the price when the visit is paid (see RX_LINE), so editing
        # the drug later doesn't change a paid 病史 (filled in below for lines from before). rx.spec / spec_unit: old, as above
        ("rx", "unit", "TEXT"), ("rx", "spec", "REAL"), ("rx", "spec_unit", "TEXT"),
        # IV: the drug whose bottle this one shares (同瓶; same fluid and ml as it); NULL = a bottle of its own
        ("combo_drug", "fluid", "INTEGER"), ("combo_drug", "fluid_ml", "INTEGER"),  # IV: as in rx; filled in when the combo is ticked
        ("rx", "bottle", "INTEGER"), ("combo_drug", "bottle", "INTEGER"),  # a combo's drugs likewise: put together when it is ticked
        # A drug's amounts: 单位剂量 (dose) = how much of its unit one 单位 holds, e.g. 0.75 (g); 默认单位数 (count) = how many
        # 单位 a prescription fills in, e.g. 3; NULL = none. A prescription line's qty is the 总量 in the unit (2.25 g), and its
        # dose the 单位剂量 it was counted in (0.75g × 3 = 2.25g), NULL = just the 总量.
        ("rx", "dose", "REAL"), ("drug", "dose", "REAL"), ("drug", "count", "REAL"),
        ("rx", "line", "INTEGER"),                             # see LINE
        ("rx", "combo", "INTEGER"),                            # the 联合用药 whose tick put this line in; NULL = by hand, or from before
        ("visit", "skin", "INTEGER"),                          # 皮试 before the IV: NULL = not asked for, 1 = to do, 2 = done
        ("visit", "edited", "TEXT"),                           # last saved change; NULL = not since it was created
        ("visit", "paid_total", "REAL"),                       # what was paid, once a paid 处方 was changed to another total; else NULL
        ("patient", "weight", "REAL"),                         # kg; NULL = 未填写
        ("patient", "origin", "TEXT"),                         # 籍贯
        # the 处方 changed while the nurse had it: when, and the IV as the nurse last knew it (JSON of nurse.bottles); see nurse.changed
        ("visit", "iv_changed", "TEXT"), ("visit", "iv_was", "TEXT"),
        ("patient_disease", "therapy", "TEXT"),                # a 基础疾病's treatment before coming here; NULL = not written down
        ("choice", "mark", "TEXT"),                            # 'nurse_mark', 'allergy_mark': the character shown to the nurse
        ("choice", "color", "TEXT"),                           # and its circle's colour, #rrggbb; NULL = the one in MARKS
        ("visit", "intensive", "INTEGER NOT NULL DEFAULT 0"),  # 1 = 重症: 重 in a red circle beside the name in the 护士站
        ("choice", "class_id", "INTEGER REFERENCES choice"),   # a 基础疾病's class, a 'disease_class' choice; NULL = 未分类
        ("combo", "group_id", "INTEGER REFERENCES choice"),    # a 'combo_group' choice; NULL = 未分类
        ("combo", "price", "REAL"),                            # 自定价; NULL = 药价合计 + fee
        ("combo", "fee", "REAL NOT NULL DEFAULT 0"),           # 操作费, added to 药价合计
        ("rx", "covered", "INTEGER NOT NULL DEFAULT 0"),       # id of the 自定价 联合用药 (visit_combo) paying for it; 0 = itself
        ("patient", "height", "REAL"),                         # cm; NULL = 未填写
        ("patient", "job", "TEXT"), ("patient", "employer", "TEXT"),  # 职业, 工作单位
        ("patient", "area", "TEXT"), ("patient", "origin_area", "TEXT"),  # area() of 住址 / 籍贯, which their boxes suggest (search.PLACES)
        *(("visit", c, "REAL") for c in ("temp", "pulse", "spo2", "bp_sys", "bp_dia", "glucose"))]:  # old: one measurement per 病史, before vital; kept, only read once below
    if column not in [r[1] for r in db.execute(f"PRAGMA table_info({table})")]:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        if source := {"area": "address", "origin_area": "origin"}.get(column):  # once, on upgrade: from the patients there are
            with db:
                db.executemany(f"UPDATE patient SET {column} = ? WHERE id = ?",
                               [(area(text), i) for i, text in db.execute(f"SELECT id, {source} FROM patient").fetchall()])
        if (table, column) == ("rx", "unit"):  # once, on upgrade: old lines keep the unit their drug has today
            with db:
                db.execute("UPDATE rx SET unit = (SELECT unit FROM drug WHERE drug.id = rx.drug_id)")
        if (table, column) == ("drug", "count"):  # once, on upgrade: 规格 (0.75 g per 支) and counts of 支 become a 单位剂量
            # in g and 总量 in g (3支 -> 0.75g × 3 = 2.25g, priced per g), so every 病史 reads and costs what it did
            spec = "(SELECT spec FROM drug d WHERE d.id = {}.drug_id AND d.spec > 0 AND d.spec_unit > '')"
            paid = "(SELECT paid FROM visit WHERE visit.id = rx.visit_id)"
            with db:
                db.execute(f"""UPDATE rx SET qty = qty * spec, dose = spec, unit = spec_unit, price = price / spec
                    WHERE spec > 0 AND spec_unit > '' AND {paid} IS NOT NULL""")  # paid: by its frozen 规格
                db.execute(f"""UPDATE rx SET qty = qty * {spec.format("rx")}, dose = {spec.format("rx")}
                    WHERE {spec.format("rx")} IS NOT NULL AND {paid} IS NULL""")  # unpaid: by its drug's
                db.execute(f"UPDATE combo_drug SET qty = qty * {spec.format('combo_drug')} WHERE {spec.format('combo_drug')} IS NOT NULL")
                db.execute("UPDATE drug SET dose = spec, unit = spec_unit, price = price / spec, cost = cost / spec WHERE spec > 0 AND spec_unit > ''")
                db.execute("UPDATE drug SET count = CAST(substr(presets, 1, instr(presets || ' ', ' ') - 1) AS REAL) WHERE presets > ''")
# A 处方 or 联合用药 can have the same drug several times (KCl in two bottles). Each has a line number: the drug's id for the first,
# + COPY for each further one, so line % COPY is the drug. It names the form's fields (t<line> ..), and bottle is a line number too.
# ponytail: works up to a million drugs
COPY = 1_000_000
LINE = "COALESCE(rx.line, rx.drug_id)"  # NULL: from before there were any
if "line" not in [r[1] for r in db.execute("PRAGMA table_info(combo_drug)")]:
    db.execute("PRAGMA foreign_keys = OFF")  # as SQLite says to for this; the rows are only copied
    with db:  # once: its primary key allowed a drug only once, which ALTER TABLE cannot change
        db.execute("BEGIN")
        db.execute("""CREATE TABLE combo_drug_new(combo_id INTEGER NOT NULL REFERENCES combo ON DELETE CASCADE, drug_id INTEGER NOT NULL REFERENCES drug,
            qty REAL NOT NULL, line INTEGER NOT NULL, fluid INTEGER, fluid_ml INTEGER, bottle INTEGER, PRIMARY KEY (combo_id, line))""")
        db.execute("""INSERT INTO combo_drug_new(combo_id, drug_id, qty, line, fluid, fluid_ml, bottle)
            SELECT combo_id, drug_id, qty, drug_id, fluid, fluid_ml, bottle FROM combo_drug ORDER BY rowid""")
        db.execute("DROP TABLE combo_drug")
        db.execute("ALTER TABLE combo_drug_new RENAME TO combo_drug")
    db.execute("PRAGMA foreign_keys = ON")
# What one unit (g, 粒) of drug d costs, as SQL: its price is for 单位剂量 × 默认单位数; one left empty counts as 1
PACK = "(COALESCE(NULLIF(d.dose, 0), 1) * COALESCE(NULLIF(d.count, 0), 1))"
UNIT_PRICE = f"(d.price / {PACK})"
# A line's qty 0 = 默认量: the amount was left open. It costs what the drug's price is for, one 默认总量, and that is then the line's price
LINE_PRICE = f"(CASE {{}} WHEN 0 THEN d.price ELSE {UNIT_PRICE} END)"  # {}: the line's qty column
if db.execute("PRAGMA user_version").fetchone()[0] < 1:
    with db:  # once: prices used to be per unit; now for 单位剂量 × 默认单位数, so every bill stays what it was
        db.execute("BEGIN")  # prices and the mark that they are done together, or neither
        db.execute(f"UPDATE drug AS d SET price = ROUND(price * {PACK}, 6), cost = ROUND(cost * {PACK}, 6)")
        db.execute("PRAGMA user_version = 1")
if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'patient_history'").fetchone():
    with db:  # once: the old single text goes to its types: under 家族史 / 手术或者外伤史 as headed there, anything else to 过往病史
        db.execute("BEGIN")  # table and texts together, or neither
        db.execute("""CREATE TABLE patient_history(patient_id INTEGER NOT NULL REFERENCES patient, kind TEXT NOT NULL, text TEXT NOT NULL,
            PRIMARY KEY (patient_id, kind))""")
        for pid, text in db.execute("SELECT id, history FROM patient WHERE history IS NOT NULL").fetchall():
            kind, parts = "过往病史", {}
            for line in text.splitlines():
                if head := re.match(r"\s*(家族史|手术或者外伤史)[：:]", line):
                    kind, line = {"家族史": "家族史"}.get(head[1], "手术史"), line[head.end():]
                parts.setdefault(kind, []).append(line)
            db.executemany("INSERT INTO patient_history VALUES(?,?,?)", [(pid, k, "\n".join(x).strip()) for k, x in parts.items() if "".join(x).strip()])
if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'vital'").fetchone():
    cols = ", ".join(c for c, *_ in VITALS)
    with db:  # once: what each 病史 had becomes a measurement at the time of the 病史
        db.execute("BEGIN")
        # one measurement: when (YYYY-MM-DD HH:MM), and what its device measured, see VITALS; NULL = not by this one
        db.execute(f"""CREATE TABLE vital(id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visit, at TEXT NOT NULL,
            {", ".join(c + " REAL" for c, *_ in VITALS)})""")
        db.execute(f"INSERT INTO vital(visit_id, at, {cols}) SELECT id, substr(created, 1, 16), {cols} FROM visit WHERE COALESCE({cols}) IS NOT NULL")
with db:  # the default 联合用药 groups, once: deleting them in 设置 only hides them, so they don't come back
    db.execute("""INSERT INTO choice(kind, name) SELECT 'combo_group', n FROM (SELECT '炎🔥' n UNION ALL SELECT '牙🦷')
        WHERE NOT EXISTS (SELECT 1 FROM choice WHERE kind = 'combo_group')""")
    db.execute("""INSERT INTO choice(kind, name, mark) SELECT 'nurse_mark', n, m FROM (SELECT '糖尿病' n, '糖' m UNION ALL SELECT '前列腺炎', '前')
        WHERE NOT EXISTS (SELECT 1 FROM choice WHERE kind = 'nurse_mark')""")


def one(sql, args):  # the row asked for; KeyError (-> 400) if there is none
    row = db.execute(sql, args).fetchone()
    if not row:
        raise KeyError(args[-1])
    return row


def change(sql, args):  # an UPDATE of a row that must be there; likewise
    if not db.execute(sql, args).rowcount:
        raise KeyError(args[-1])


def setting(key):  # "" if never set
    row = db.execute("SELECT value FROM setting WHERE key=?", (key,)).fetchone()
    return row[0] if row else ""


def fluid_color(name):  # of the bar beside an IV fluid's name, for doctor and nurse; gray: left to the nurse
    return setting(f"fluid_color_{FLUIDS.index(name)}") or FLUID_COLORS[FLUIDS.index(name)] if name in FLUIDS else "#9ca3af"


# A prescription line's price per unit, unit and 单位剂量, as SQL over rx, drug d and visit: the drug's current price and unit
# until the visit is paid (a price or unit set after prescribing counts), then the copies pay() froze in rx.
RX_LINE = f"""CASE WHEN visit.paid IS NULL THEN {LINE_PRICE.format("rx.qty")} ELSE rx.price END,
    CASE WHEN visit.paid IS NULL THEN d.unit ELSE COALESCE(rx.unit, d.unit) END, rx.dose"""


def combo_total(price, fee, drugs):  # what a 联合用药 costs: its 自定价, or its drugs' prices added up + 操作费
    return price if price is not None else (drugs or 0) + fee


def state(iv_sent, iv_done, paid, edited):
    """Index into STATES. Closing (4) is worked out here, not stored: any edit opens the 病史 again. Never while the nurse has the
    patient (1, 2). edited: the last change, or when the 病史 was made (visit.edited / created)."""
    if paid or iv_done or iv_sent:
        return 3 if paid else 2 if iv_done else 1
    return 4 if edited < str(datetime.now() - timedelta(minutes=CLOSE_AFTER)) else 0


def history_matrix(pid):
    """For ML: rows = all drugs (by id), columns = this patient's visits (oldest first); 1 = prescribed."""
    drugs = [d for d, in db.execute("SELECT id FROM drug ORDER BY id")]
    visits = [v for v, in db.execute("SELECT id FROM visit WHERE patient_id=? AND NOT deleted ORDER BY created", (pid,))]
    given = set(db.execute("SELECT drug_id, visit_id FROM rx JOIN visit ON visit.id = visit_id WHERE patient_id=? AND NOT deleted", (pid,)))
    return [[int((d, v) in given) for v in visits] for d in drugs]
