"""作废证半写：杀进程于证落库前，拉起后禁假放成、砍半回空、钩子补废。

用法：python3 scripts/作废证半写.py
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

根 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(根 / "backend"))


def 撕(库目录: str) -> None:
    """子进程：开回放→等过窗→作废写一半→硬退出（模拟掉电杀进程）。"""
    os.environ["数据目录"] = 库目录
    from app.db import 连接
    from app.modules import 教索栈, 回放超时作废

    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    教索栈.灌一撮录点(c, 3)
    回放超时作废.注入短超时(c, 0.2)
    r = 教索栈.开回放(c)
    轨号 = r["轨号"]
    time.sleep(0.35)  # 等过窗
    半 = 连接()
    半.isolation_level = None
    半.execute("BEGIN IMMEDIATE")
    半.execute("UPDATE 回放轨 SET 态='废' WHERE 轨号=?", (轨号,))
    半.execute(
        "INSERT INTO 超时作废簿(证号,轨号,臂号,超时世代,废时) VALUES(?,?,?,?,?)",
        (f"超废-{轨号}-1", 轨号, "臂甲", 1, time.time()),
    )
    os._exit(1)  # 掉电：事务未提交，半张证不得留下


def 验(库目录: str) -> int:
    """拉起后点验：半写回空、禁假放成、同窗补废、再放红。"""
    os.environ["数据目录"] = 库目录
    from app.db import 连接
    from app.modules import 教索栈, 回放超时作废

    c = 连接()
    轨 = c.execute("SELECT * FROM 回放轨 ORDER BY rowid DESC LIMIT 1").fetchone()
    assert 轨 is not None, "库中须有一轨"
    轨号 = 轨["轨号"]
    assert 轨["态"] == "放", f"半写须整体回滚，轨态须仍在放，实得 {轨['态']}"
    # 砍半回空：半张证不得可见
    assert 回放超时作废.读作废证(c, 轨号) is None, "砍半须回空：半张证不得可见"
    # 拉起后禁假放成：教索核同窗扫描补废，轨态钉废、证可核
    k = 教索栈.教索核(c)
    assert k["轨态"] == "废" and k["轨态"] != "成", "拉起后禁假放成"
    assert k["作废证"] == "有" and k["超时世代"] >= 1, "拉起后须补证"
    assert k["核对位"] == "通过", "补废齐证后核对位须通过"
    证 = 回放超时作废.读作废证(c, 轨号)
    assert 证 and 证["证号"] == f"超废-{轨号}-1", "补证证号须为 超废-轨号-世代"
    # 再放红：废轨不可再放成
    r = 回放超时作废.续放(c)
    assert r["ok"] is False, "废轨再放须红"
    c.close()
    print("PASS 作废证半写：半张证回滚回空，拉起补废不画放成，再放红")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "撕":
        撕(sys.argv[2])
    库目录 = tempfile.mkdtemp(prefix="超废半写-")
    p = subprocess.run(
        [sys.executable, __file__, "撕", 库目录],
        env={**os.environ, "数据目录": 库目录},
    )
    print(f"撕口子进程退出码：{p.returncode}（硬退模拟掉电）")
    assert p.returncode != 0, "撕口子进程须硬退"
    sys.exit(验(库目录))
