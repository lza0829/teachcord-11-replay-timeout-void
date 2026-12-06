"""超废验收夹具：replay_timeout_ok / replay_timeout_torn。"""
import sys
import time
from pathlib import Path

import pytest

后端根 = Path(__file__).resolve().parents[2]
if str(后端根) not in sys.path:
    sys.path.insert(0, str(后端根))

from app.db import 连接, 库路径
from app.modules import 教索栈, 回放超时作废


@pytest.fixture
def 净库():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    c.close()
    yield
    if 库路径.exists():
        库路径.unlink()


@pytest.fixture
def replay_timeout_ok(净库):
    """短超时窗的在放回放：可等过窗作废，也可窗内续放。"""
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    回放超时作废.注入短超时(c, 0.2)
    r = 教索栈.开回放(c)
    assert r["ok"]
    出 = {"轨号": r["轨号"], "截止时": r["截止时"]}
    c.close()
    return 出


@pytest.fixture
def replay_timeout_torn(净库):
    """半写作废证：证落库前进程被杀，事务整体回滚——轨仍在放、簿无证。"""
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    回放超时作废.注入短超时(c, 0.2)
    r = 教索栈.开回放(c)
    轨号 = r["轨号"]
    time.sleep(0.35)  # 等过窗
    # 模拟杀进程：作废写一半硬退，未提交即整体回滚
    撕 = 连接()
    撕.isolation_level = None
    撕.execute("BEGIN IMMEDIATE")
    撕.execute("UPDATE 回放轨 SET 态='废' WHERE 轨号=?", (轨号,))
    撕.execute(
        "INSERT INTO 超时作废簿(证号,轨号,臂号,超时世代,废时) VALUES(?,?,?,?,?)",
        (f"超废-{轨号}-1", 轨号, "臂甲", 1, time.time()),
    )
    撕.execute("ROLLBACK")  # 掉电：半张证不得留下
    撕.close()
    c.close()
    return 轨号
