"""Checks the fuzzy matcher:  python3 -m tests.test_search"""
from emr.search import lev, score

assert lev("kitten", "sitting") == 3
assert score("王芳", "王芳") == 0                  # Chinese prefix
assert score("wangf", "王芳") == 0                 # pinyin prefix
assert score("wf", "王芳") == 0                    # pinyin initials
assert score("fang", "王芳") == 1                  # pinyin inside
assert score("王方", "王芳") == 0                  # wrong character, same sound
assert score("wnagfang", "王芳") == 4              # two typos
assert score("tbqs", "头孢曲松钠") == 0
assert score("toubao", "头孢曲松钠") == 0
assert score("1381234", "张伟", "13812345678") == 0  # phone
assert score("zhang", "王芳") is None
print("ok")
