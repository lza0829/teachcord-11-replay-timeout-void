"""真双线程开回放对撞：两线程同刻开回放，须失败闭（恰一成一拒）。

用法：python3 scripts/超时回放对撞.py
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

根 = Path(__file__).resolve().parents[1]
os.environ["数据目录"] = tempfile.mkdtemp(prefix="超废对撞-")
sys.path.insert(0, str(根 / "backend"))

from app.db import 连接
from app.modules import 教索栈


def 主() -> int:
    c = 连接()
    教索栈.初始化(c)
    教索栈.清场归零(c)
    教索栈.灌一撮录点(c, 3)
    c.close()

    果 = []
    闸 = threading.Barrier(2)

    def 撞():
        cc = 连接()
        try:
            闸.wait()  # 同刻放行，真对撞
            果.append(教索栈.开回放(cc))
        finally:
            cc.close()

    线程 = [threading.Thread(target=撞) for _ in range(2)]
    for t in 线程:
        t.start()
    for t in 线程:
        t.join()

    成 = [r for r in 果 if r.get("ok")]
    拒 = [r for r in 果 if not r.get("ok")]
    c = 连接()
    在放 = c.execute("SELECT COUNT(*) FROM 回放轨 WHERE 态='放'").fetchone()[0]
    证 = c.execute("SELECT COUNT(*) FROM 超时作废簿").fetchone()[0]
    c.close()

    print(f"对撞结果：成={len(成)} 拒={len(拒)} 在放轨={在放} 超废证={证}")
    print(f"拒因：{[r.get('错码') for r in 拒]}")
    assert len(成) == 1 and len(拒) == 1, "对撞须恰一成一拒（失败闭）"
    assert 拒[0]["错码"] == "回放已在放", "后到者须以 回放已在放 红回"
    assert 在放 == 1 and 证 == 0, "恰一轨在放，不得出证"
    print("PASS 超时回放对撞：失败闭，恰一轨在放")
    return 0


if __name__ == "__main__":
    sys.exit(主())
