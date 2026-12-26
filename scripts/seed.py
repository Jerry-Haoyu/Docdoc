"""Make a dummy database:  python3 -m scripts.seed (deletes and rebuilds test.db; run the app on it with EMR_DB=test.db)"""
import datetime as dt, os, random

if os.path.exists("test.db"):
    os.remove("test.db")
os.environ["EMR_DB"] = "test.db"
from emr.db import FLUIDS, area, db  # creates test.db with the app's schema

random.seed(1)
now = dt.datetime.now().replace(microsecond=0)
DRUGS = [  # name, maker, unit, route (0 口服, 1 静脉注射, 2 外用), price per unit
    ("头孢曲松钠", "石药集团", "g", 1, 12.5),
    ("阿奇霉素注射液", "辉瑞", "g", 1, 28.0),
    ("左氧氟沙星注射液", "扬子江药业", "g", 1, 18.0),
    ("维生素C注射液", "华北制药", "g", 1, 2.0),
    ("地塞米松注射液", "天津金耀", "mg", 1, 0.8),
    ("利巴韦林注射液", "齐鲁制药", "g", 1, 6.0),
    ("氨溴索注射液", "勃林格殷格翰", "mg", 1, 0.5),
    ("布洛芬缓释胶囊", "中美史克", "粒", 0, 1.2),
    ("阿莫西林胶囊", "联邦制药", "粒", 0, 0.6),
    ("连花清瘟胶囊", "以岭药业", "粒", 0, 0.9),
    ("复方甘草片", "北京双鹤", "片", 0, 0.1),
    ("奥美拉唑肠溶胶囊", "阿斯利康", "粒", 0, 1.5),
    ("硝苯地平控释片", "拜耳", "片", 0, 3.2),
    ("阿司匹林肠溶片", "拜耳", "片", 0, 0.5),
    ("莫匹罗星软膏", "中美史克", "支", 2, 15.0),
    ("红霉素软膏", "白敬宇", "支", 2, 3.5),
    ("碘伏消毒液", "利尔康", "瓶", 2, 8.0),
]
COMBOS = {  # 联合用药: name -> [(drug, qty)]; IV fluid is chosen when prescribing
    "炎1": [("头孢曲松钠", 2), ("地塞米松注射液", 5)],
    "炎2": [("左氧氟沙星注射液", 1), ("维生素C注射液", 2)],
    "感冒1": [("利巴韦林注射液", 1), ("连花清瘟胶囊", 24), ("布洛芬缓释胶囊", 12)],
    "咳1": [("氨溴索注射液", 30), ("复方甘草片", 28)],
}
DISEASES = ["2型糖尿病", "高血压", "冠心病", "慢性阻塞性肺病", "哮喘", "慢性肾病", "高脂血症", "痛风"]
SURGERIES = ["清创缝合", "脓肿切开引流", "拔甲术", "体表肿物切除", "外科换药", "包皮环切"]
DOSE = {"g": [1, 2], "mg": [5, 10, 30], "粒": [12, 24], "片": [14, 28], "支": [1, 2], "瓶": [1]}
DIAGNOSES = [  # 诊断, 疾病定位; repeats = more common
    ("上呼吸道感染，发热38.6°C，咽痛", "呼吸系统"), ("急性支气管炎，咳嗽，肺部听诊清", "呼吸系统"),
    ("上呼吸道感染，好转，继续治疗", "呼吸系统"), ("过敏性鼻炎", "呼吸系统"),
    ("急性胃肠炎，腹泻，轻度脱水", "消化系统"), ("食物中毒，呕吐", "消化系统"),
    ("手部割伤，清创缝合", "皮肤"), ("湿疹", "皮肤"), ("体表肿物", "皮肤"),
    ("尿路感染", "泌尿与生殖"), ("高血压复诊，血压偏高", "循环系统"),
    ("2型糖尿病复诊", "内分泌"), ("偏头痛", "神经系统"), ("头痛乏力", "其他")]
ORIGINS = ["山东省济南市历城区港沟镇神武村", "河北省保定市易县", "河南省新乡市", "四川省成都市", "江苏省镇江市丹徒区"]
JOBS = [("教师", "实验小学"), ("司机", "公交公司"), ("农民", None), ("退休", None), ("会计", "建筑公司")]
ADDRESSES = ["通州区宋庄镇小堡村", "朝阳区建国路", "海淀区中关村大街", "东城区王府井", "西城区金融街", "丰台区方庄", "通州区新华大街"]
SURNAMES, GIVEN = "王李张刘陈杨黄赵吴周徐孙马朱胡郭何林罗高", ["伟", "芳", "娜", "敏", "静", "强", "磊", "洋", "艳", "勇",
                                                            "军", "杰", "娟", "涛", "明", "超", "秀英", "丽", "霞", "平"]
IV_IDS = [i + 1 for i, d in enumerate(DRUGS) if d[3] == 1]
OTHER_IDS = [i + 1 for i, d in enumerate(DRUGS) if d[3] != 1]


def fmt(t):
    return t.strftime("%Y-%m-%d %H:%M:%S")


def add_visit(pid, created, st):  # st: 0 等待治疗, 1 等待注射, 2 治疗中, 3 已完成
    stamps = [fmt(created + dt.timedelta(minutes=m)) if st >= k else None for k, m in ((1, 10), (2, 25), (3, 35))]
    note, site = random.choice(DIAGNOSES)
    vid = db.execute("""INSERT INTO visit(patient_id, created, site, note, iv_sent, iv_done, paid, pay_method)
                        VALUES(?,?,?,?,?,?,?,?)""", (pid, fmt(created), site, note, *stamps,
                                                       random.randint(0, 1) if st == 3 else None)).lastrowid
    for d in random.sample(IV_IDS, random.randint(1, 2)) + random.sample(OTHER_IDS, random.randint(0, 2)):
        _, _, unit, route, price = DRUGS[d - 1]
        fluid = route == 1 and random.random() < 0.7  # else 默认: the nurse decides
        db.execute("INSERT INTO rx(visit_id, drug_id, qty, price, fluid, fluid_ml) VALUES(?,?,?,?,?,?)",
                   (vid, d, random.choice(DOSE[unit]), price, random.randrange(len(FLUIDS)) if fluid else None,
                    random.choice([250, 500]) if fluid else None))
    if random.random() < 0.15:  # sometimes a small surgery too
        db.execute("INSERT INTO op(visit_id, choice_id, price) VALUES(?,?,?)",
                   (vid, random.choice(surgery_ids), random.choice([50, 80, 150, 300])))


with db:
    db.executemany("INSERT INTO drug(name, maker, unit, route, price) VALUES(?,?,?,?,?)", DRUGS)
    drug_ids = {name: i + 1 for i, (name, *_) in enumerate(DRUGS)}
    for name, lines in COMBOS.items():
        cid = db.execute("INSERT INTO combo(name) VALUES(?)", (name,)).lastrowid
        db.executemany("INSERT INTO combo_drug(combo_id, drug_id, line, qty) VALUES(?,?,?,?)", [(cid, drug_ids[d], drug_ids[d], q) for d, q in lines])
    disease_ids = [db.execute("INSERT INTO choice(kind, name) VALUES('disease', ?)", (n,)).lastrowid for n in DISEASES]
    surgery_ids = [db.execute("INSERT INTO choice(kind, name) VALUES('surgery', ?)", (n,)).lastrowid for n in SURGERIES]
    pids = []
    for _ in range(40):
        name = random.choice(SURNAMES) + random.choice(GIVEN) + random.choice(["", random.choice(GIVEN)])
        dob = dt.date(random.randint(1945, 2015), random.randint(1, 12), random.randint(1, 28))
        pid = db.execute("INSERT INTO patient(name, sex, dob, phone, address) VALUES(?,?,?,?,?)",
                         (name, random.choice("男女"), str(dob), f"138{random.randint(0, 99999999):08d}",
                          random.choice(ADDRESSES) + f"{random.randint(1, 200)}号")).lastrowid
        address, = db.execute("SELECT address FROM patient WHERE id=?", (pid,)).fetchone()
        origin = random.choice(ORIGINS)
        db.execute("UPDATE patient SET origin=?, area=?, origin_area=?, height=?, weight=?, job=?, employer=? WHERE id=?",
                   (origin, area(address), area(origin), random.randint(150, 185), random.randint(45, 90), *random.choice(JOBS), pid))
        db.executemany("INSERT INTO patient_disease(patient_id, choice_id) VALUES(?,?)", [(pid, c) for c in random.sample(disease_ids, random.choice([0, 0, 1, 2]))])
        pids.append(pid)
    for pid in pids:  # past visits over the last 8 weeks, more of them recently; all finished and paid
        ago = 1 + int(54 * random.random() ** 1.5)
        for _ in range(random.choice([1, 1, 2, 2, 3, 4])):
            add_visit(pid, dt.datetime.combine(now.date() - dt.timedelta(ago), dt.time(random.randint(8, 16), random.randint(0, 59))), 3)
            ago -= random.randint(3, 14)
            if ago < 1:
                break
    for pid, st in zip(random.sample(pids, 9), [0, 0, 1, 1, 1, 2, 2, 3, 3]):  # today's patients, in every state
        add_visit(pid, now - dt.timedelta(minutes=random.randint(40, 180)), st)
print("test.db ready")
