"""教索主链：示教录点 → 回放 → 急停互锁 → 围栏核证。"""
from __future__ import annotations

import hashlib
import time
from typing import Any

from app.modules import 回放超时作废


DDL = """
CREATE TABLE IF NOT EXISTS 录点链 (
  点号 TEXT PRIMARY KEY,
  臂号 TEXT NOT NULL,
  位姿摘要 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 回放轨 (
  轨号 TEXT PRIMARY KEY,
  链号 TEXT NOT NULL,
  进度序 INTEGER NOT NULL,
  态 TEXT NOT NULL,
  截止时 REAL NOT NULL DEFAULT 0,
  臂号 TEXT NOT NULL DEFAULT '臂甲'
);
CREATE TABLE IF NOT EXISTS 急停栓 (
  栓号 TEXT PRIMARY KEY,
  态 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 围栏区 (
  区号 TEXT PRIMARY KEY,
  名 TEXT NOT NULL,
  边界摘要 TEXT NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 关节态 (
  臂号 TEXT PRIMARY KEY,
  当前摘要 TEXT NOT NULL,
  更新时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 传感册 (
  传感号 TEXT PRIMARY KEY,
  臂号 TEXT NOT NULL,
  读数摘要 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 回放账 (
  账号 TEXT PRIMARY KEY,
  轨号 TEXT NOT NULL,
  结果 TEXT NOT NULL,
  时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  说明 TEXT NOT NULL,
  态 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 半截脏 (
  键 TEXT PRIMARY KEY,
  脏 INTEGER NOT NULL
);
"""


def 初始化(c) -> None:
    c.executescript(DDL)
    回放超时作废.初始化(c)
    c.commit()


def _now() -> float:
    return time.time()


def _摘要(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def 清场归零(c) -> dict:
    for t in ("录点链", "回放轨", "围栏区", "关节态", "传感册", "回放账", "半截脏"):
        c.execute(f"DELETE FROM {t}")
    c.execute("DELETE FROM 急停栓")
    c.execute("INSERT INTO 急停栓(栓号,态,时) VALUES(?,?,?)", ("栓甲", "松", _now()))
    c.execute(
        "INSERT INTO 围栏区(区号,名,边界摘要,态) VALUES(?,?,?,?)",
        ("区甲", "作业围栏", _摘要("fence-A"), "开"),
    )
    c.execute(
        "INSERT INTO 关节态(臂号,当前摘要,更新时) VALUES(?,?,?)",
        ("臂甲", _摘要("home"), _now()),
    )
    c.execute(
        "INSERT INTO 传感册(传感号,臂号,读数摘要,时) VALUES(?,?,?,?)",
        ("感甲", "臂甲", _摘要("0"), _now()),
    )
    c.execute("DELETE FROM 半截脏")
    c.execute("INSERT INTO 半截脏(键,脏) VALUES('录点',0)")
    回放超时作废.清场(c)
    c.commit()
    return {"ok": True, "急停": "松", "围栏": 1}


def 灌一撮录点(c, 条数: int = 3) -> dict:
    n = max(1, min(条数, 6))
    ts = _now()
    出 = []
    for i in range(n):
        点号 = f"点-{int(ts)}-{i}"
        摘要 = _摘要(f"pose-{i}-{ts}")
        c.execute(
            "INSERT INTO 录点链(点号,臂号,位姿摘要,序,态) VALUES(?,?,?,?,?)",
            (点号, "臂甲", 摘要, i + 1, "活"),
        )
        c.execute(
            "UPDATE 关节态 SET 当前摘要=?,更新时=? WHERE 臂号=?",
            (摘要, ts, "臂甲"),
        )
        出.append({"点号": 点号, "序": i + 1})
    c.commit()
    return {"ok": True, "行": 出}


def 开回放(c) -> dict:
    # 已挂回放超时作废模块：同窗扫废、超时窗、对撞失败闭都在模块内。
    return 回放超时作废.开回放(c)


def 扳急停(c) -> dict:
    ts = _now()
    c.execute("UPDATE 急停栓 SET 态=?,时=? WHERE 栓号='栓甲'", ("扳", ts))
    放 = c.execute("SELECT 轨号 FROM 回放轨 WHERE 态='放'").fetchall()
    for row in 放:
        c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (row["轨号"],))
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-急-{row['轨号']}-{int(ts)}", row["轨号"], "急停打断", ts),
        )
    c.commit()
    return {"ok": True, "急停": "扳", "打断轨": len(放)}


def 松急停(c) -> dict:
    c.execute("UPDATE 急停栓 SET 态=?,时=? WHERE 栓号='栓甲'", ("松", _now()))
    c.commit()
    return {"ok": True, "急停": "松"}


def 半截录点(c) -> dict:
    c.execute("UPDATE 半截脏 SET 脏=1 WHERE 键='录点'")
    c.commit()
    return {"ok": True, "半截脏": True}


def 教索核(c) -> dict:
    try:
        补 = 回放超时作废.教索核补(c)
    except Exception as e:  # 超时扫描失败闭：宁可未齐，不可假绿
        补 = {
            "臂号": "臂甲",
            "轨态": "未知",
            "作废证": "未知",
            "证号": "",
            "超时世代": 0,
            "超时灯": "亮",
            "漏证": 1,
            "悬空证": 1,
            "超时未废": 1,
            "扫描错": str(e),
        }
    活点 = c.execute("SELECT COUNT(*) FROM 录点链 WHERE 态='活'").fetchone()[0]
    放中 = c.execute("SELECT COUNT(*) FROM 回放轨 WHERE 态='放'").fetchone()[0]
    栓 = c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone()
    急停态 = 栓["态"] if 栓 else "松"
    栏 = c.execute("SELECT 态 FROM 围栏区 WHERE 区号='区甲'").fetchone()
    围栏态 = 栏["态"] if 栏 else "开"
    脏 = c.execute("SELECT 脏 FROM 半截脏 WHERE 键='录点'").fetchone()
    半截脏 = bool(脏 and 脏[0])
    急停松 = 急停态 == "松"
    围栏开 = 围栏态 == "开"
    超废齐 = 补["漏证"] == 0 and 补["悬空证"] == 0 and 补["超时未废"] == 0
    # 急停扳起时允许无放中；半截脏或超废不齐则未齐
    核对位 = "通过" if (not 半截脏 and 围栏开 and (急停松 or 放中 == 0) and 超废齐) else "未齐"
    出 = {
        "核对位": 核对位,
        "录点活": 活点,
        "回放中": 放中,
        "急停态": 急停态,
        "围栏态": 围栏态,
        "半截脏": 半截脏,
        "急停松": 急停松,
        "围栏开": 围栏开,
        **补,
    }
    if 补.get("超时未废"):
        出["错码"] = "回放超时未废"
    return 出


def 列表(c, 名: str) -> list[dict[str, Any]]:
    允许 = {
        "录点链",
        "回放轨",
        "急停栓",
        "围栏区",
        "关节态",
        "传感册",
        "回放账",
        "空桩",
        "超时作废簿",
    }
    if 名 not in 允许:
        raise ValueError(f"未知表:{名}")
    rows = c.execute(f"SELECT * FROM {名}").fetchall()
    return [dict(r) for r in rows]


def 情概况(c) -> dict:
    try:
        补 = 回放超时作废.情概况补(c)
    except Exception as e:  # 失败闭：灯亮、不画放成
        补 = {
            "超时灯": "亮",
            "超废证": -1,
            "超时窗秒": -1,
            "最新轨号": "",
            "最新轨态": "未知",
            "最新证号": "",
            "扫描错": str(e),
        }
    return {
        "录点活": c.execute("SELECT COUNT(*) FROM 录点链 WHERE 态='活'").fetchone()[0],
        "回放中": c.execute("SELECT COUNT(*) FROM 回放轨 WHERE 态='放'").fetchone()[0],
        "急停态": (c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone() or {"态": "松"})[
            "态"
        ],
        "围栏开": c.execute("SELECT COUNT(*) FROM 围栏区 WHERE 态='开'").fetchone()[0],
        "回放账": c.execute("SELECT COUNT(*) FROM 回放账").fetchone()[0],
        "空桩": c.execute("SELECT COUNT(*) FROM 空桩").fetchone()[0],
        **补,
    }
