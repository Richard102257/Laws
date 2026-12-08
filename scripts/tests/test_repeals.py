import tempfile
from pathlib import Path

from lawref.cli.repeals import Index, process
from lawref.db import Database, Law, Relationship
from lawref.db.models import FOREVER

DECISION = """# 某市人民政府关于废止部分规章的决定

2024年3月1日 公布

<!-- INFO END -->

经研究，决定：

一、废止《甲市市容和环境卫生管理办法》；
二、废止《乙市物业管理规定》。

本决定自2024年3月15日起施行。
"""

SIMPLER = """# 丙市绿化条例

2024年5月1日 公布

<!-- INFO END -->

第一条 为了绿化本市，制定本条例。
第二条 本条例自2024年6月1日起施行。2000年1月1日公布的《丙市园林绿化管理办法》同时废止。
"""


def make_db(tmp: Path, name: str, publish: str) -> tuple[Database, Law]:
    db = Database(tmp / "db.sqlite3")
    from lawref.db.models import Category

    category = Category.create(name="测试", folder="地方法规/测试")
    law = Law.create(name=name, publish=publish, level="地方性法规", category_id=category.id)
    return db, law


def test_report_only_does_not_write():
    tmp = Path(tempfile.mkdtemp())
    db, law = make_db(tmp, "甲市市容和环境卫生管理办法", "2010-01-01")
    index = Index([tmp / "db.sqlite3"])
    rows = process(index, "公告.md", DECISION, apply_=False)
    assert rows[0]["status"] == "需更新"
    assert Law.select().where(Law.name == "甲市市容和环境卫生管理办法").get().valid_to == FOREVER


def test_apply_sets_valid_to():
    tmp = Path(tempfile.mkdtemp())
    _, _law = make_db(tmp, "甲市市容和环境卫生管理办法", "2010-01-01")
    index = Index([tmp / "db.sqlite3"])
    process(index, "公告.md", DECISION, apply_=True)
    assert Law.select().where(Law.name == "甲市市容和环境卫生管理办法").get().valid_to == "2024-03-15"


def test_inline_abolished_clause():
    tmp = Path(tempfile.mkdtemp())
    make_db(tmp, "丙市园林绿化管理办法", "2000-01-01")
    index = Index([tmp / "db.sqlite3"])
    rows = process(index, "丙市绿化条例.md", SIMPLER)
    assert [r["name"] for r in rows] == ["丙市园林绿化管理办法"]
