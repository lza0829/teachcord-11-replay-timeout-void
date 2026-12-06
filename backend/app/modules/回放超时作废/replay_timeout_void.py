"""回放超时作废：超时必废在途回放，作废证可核，无证假绿即错。

设计钉死：
- 作废证物化只许一条：独立「超时作废簿」按轨号持证（证号前缀 超废-）。
  回放轨侧只写轨态（放/成/废），不钉作废世代、不落证号；混写当场红
  （教索核以 漏证/悬空证 检出，核对位未齐）。
- 超时世代出自专用序号表「超废世代序」，书签（进度序）世代字段禁止
  复用进超废证，两列禁止同名。
- 超时扫描与轨态同窗：扫描、作废、补证在同一 BEGIN IMMEDIATE 事务内，
  失败整体回滚（失败闭），半张证不得可见（砍半回空）。
- 真双线程开回放对撞：BEGIN IMMEDIATE 串行写者，后到者见在放轨即拒，
  恰一成一拒，失败闭。
- 邻轨超时票禁串：证按轨号持证，扫废只落过期轨，不串邻轨。
- 回放轨主写；录点链、急停栓、围栏区只读旁听。
- 错码「回放超时未废」：续放撞上过期在放轨，同窗补废后红回。
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any

DDL = """
CREATE TABLE IF NOT EXISTS 超时作废簿 (
  证号 TEXT PRIMARY KEY,
  轨号 TEXT NOT NULL UNIQUE,
  臂号 TEXT NOT NULL,
  超时世代 INTEGER NOT NULL UNIQUE,
  废时 REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS 超废参数 (
  键 TEXT PRIMARY KEY,
  值 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 超废世代序 (
  名 TEXT PRIMARY KEY,
  值 INTEGER NOT NULL
);
"""

默认窗秒 = 30.0


def 初始化(c) -> None:
    """建簿/参数/世代序三表；老库回放轨补 截止时、臂号 两列（不补世代列）。"""
    列 = {r[1] for r in c.execute("PRAGMA table_info(回放轨)").fetchall()}
    if 列 and "截止时" not in 列:
        c.execute("ALTER TABLE 回放轨 ADD COLUMN 截止时 REAL NOT NULL DEFAULT 0")
    if 列 and "臂号" not in 列:
        c.execute("ALTER TABLE 回放轨 ADD COLUMN 臂号 TEXT NOT NULL DEFAULT '臂甲'")
    c.executescript(DDL)
    c.execute(
        "INSERT OR IGNORE INTO 超废参数(键,值) VALUES('回放超时窗秒',?)",
        (str(默认窗秒),),
    )
    c.execute("INSERT OR IGNORE INTO 超废世代序(名,值) VALUES('超时',0)")


def 清场(c) -> None:
    """随清场归零：废证清空、世代序归零；超时窗为操作员配置，保留。"""
    c.execute("DELETE FROM 超时作废簿")
    c.execute("INSERT OR REPLACE INTO 超废世代序(名,值) VALUES('超时',0)")


def _now() -> float:
    return time.time()


@contextmanager
def 写事务(c):
    """同窗写事务：BEGIN IMMEDIATE 串行写者，异常整体回滚（失败闭）。

    仅供入口函数（开回放/续放/扫描/注入/核补）使用；被 教索栈 内嵌
    调用的 初始化/清场 不得再开，交由调用方统一提交。
    """
    c.rollback()  # 清掉调用方遗留的隐式事务（正常为无操作）
    旧 = c.isolation_level
    c.isolation_level = None
    try:
        c.execute("BEGIN IMMEDIATE")
        yield
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise
    finally:
        c.isolation_level = 旧


def 当前窗秒(c) -> float:
    c.execute(
        "INSERT OR IGNORE INTO 超废参数(键,值) VALUES('回放超时窗秒',?)",
        (str(默认窗秒),),
    )
    return float(c.execute("SELECT 值 FROM 超废参数 WHERE 键='回放超时窗秒'").fetchone()[0])


def 注入短超时(c, 秒: float = 0.2) -> dict:
    """注入短超时窗（可重复注入），供 seed/点验触发超时。"""
    秒 = max(0.05, min(float(秒), 120.0))
    with 写事务(c):
        c.execute(
            "INSERT OR REPLACE INTO 超废参数(键,值) VALUES('回放超时窗秒',?)",
            (str(秒),),
        )
    return {"ok": True, "超时窗秒": 秒}


def _下一世代(c) -> int:
    """超时世代只出自专用序号，禁止复用书签（进度序）世代。"""
    c.execute("INSERT OR IGNORE INTO 超废世代序(名,值) VALUES('超时',0)")
    c.execute("UPDATE 超废世代序 SET 值=值+1 WHERE 名='超时'")
    return int(c.execute("SELECT 值 FROM 超废世代序 WHERE 名='超时'").fetchone()[0])


def _作废锁内(c, 轨号: str, 臂号: str, 此刻: float) -> dict:
    """同窗作废一轨：轨态钉废 + 簿侧持证（前缀 超废-），一轨只许一证。"""
    世代 = _下一世代(c)
    证号 = f"超废-{轨号}-{世代}"
    改 = c.execute("UPDATE 回放轨 SET 态='废' WHERE 轨号=? AND 态='放'", (轨号,))
    if 改.rowcount != 1:
        raise RuntimeError(f"作废竞争:{轨号}")
    c.execute(
        "INSERT INTO 超时作废簿(证号,轨号,臂号,超时世代,废时) VALUES(?,?,?,?,?)",
        (证号, 轨号, 臂号, 世代, 此刻),
    )
    c.execute(
        "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
        (f"账-废-{轨号}", 轨号, "超时作废", 此刻),
    )
    return {"轨号": 轨号, "证号": 证号, "超时世代": 世代}


def _扫描锁内(c, 此刻: float) -> list[dict]:
    """同窗扫描：只废过期在放轨，邻轨不串；可重复注入（幂等）。"""
    行 = c.execute(
        "SELECT 轨号,臂号 FROM 回放轨 WHERE 态='放' AND 截止时<? ORDER BY rowid",
        (此刻,),
    ).fetchall()
    return [_作废锁内(c, r["轨号"], r["臂号"], 此刻) for r in 行]


def 扫描超时作废(c, 此刻: float | None = None) -> dict:
    """超时钩子：扫描作废过期在放轨，可重复注入，二次为空。"""
    with 写事务(c):
        废 = _扫描锁内(c, 此刻 if 此刻 is not None else _now())
    return {"ok": True, "废轨": 废}


def 开回放(c) -> dict:
    """开回放：同窗先扫废已超时轨，再开新轨；对撞/在放即拒（失败闭）。"""
    with 写事务(c):
        此刻 = _now()
        _扫描锁内(c, 此刻)
        栓 = c.execute("SELECT 态 FROM 急停栓 WHERE 栓号='栓甲'").fetchone()
        if 栓 and 栓["态"] == "扳":
            return {"ok": False, "错码": "急停已扳"}
        点 = c.execute(
            "SELECT COUNT(*) FROM 录点链 WHERE 臂号='臂甲' AND 态='活'"
        ).fetchone()[0]
        if 点 == 0:
            return {"ok": False, "错码": "无活录点"}
        栏 = c.execute("SELECT 态 FROM 围栏区 WHERE 区号='区甲'").fetchone()
        if 栏 and 栏["态"] != "开":
            return {"ok": False, "错码": "围栏已封"}
        if c.execute("SELECT 1 FROM 回放轨 WHERE 态='放'").fetchone():
            return {"ok": False, "错码": "回放已在放"}
        窗 = 当前窗秒(c)
        序 = c.execute("SELECT COUNT(*) FROM 回放轨").fetchone()[0] + 1
        轨号 = f"轨-{int(此刻 * 1000)}-{序}"
        c.execute(
            "INSERT INTO 回放轨(轨号,链号,进度序,态,截止时,臂号) VALUES(?,?,?,?,?,?)",
            (轨号, "链甲", 点, "放", 此刻 + 窗, "臂甲"),
        )
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-开-{轨号}", 轨号, "开", 此刻),
        )
        return {
            "ok": True,
            "轨号": 轨号,
            "进度序": 点,
            "超时窗秒": 窗,
            "截止时": 此刻 + 窗,
        }


def 续放(c) -> dict:
    """续放：窗内放成（绿）；撞上过期在放轨则同窗补废，红回 回放超时未废。"""
    with 写事务(c):
        此刻 = _now()
        轨 = c.execute(
            "SELECT * FROM 回放轨 WHERE 态='放' ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if 轨 is None:
            return {"ok": False, "错码": "无在放轨"}
        if 轨["截止时"] < 此刻:
            废 = _作废锁内(c, 轨["轨号"], 轨["臂号"], 此刻)
            return {"ok": False, "错码": "回放超时未废", **废}
        c.execute("UPDATE 回放轨 SET 态='成' WHERE 轨号=? AND 态='放'", (轨["轨号"],))
        c.execute(
            "INSERT INTO 回放账(账号,轨号,结果,时) VALUES(?,?,?,?)",
            (f"账-成-{轨['轨号']}", 轨["轨号"], "放成", 此刻),
        )
        return {"ok": True, "轨号": 轨["轨号"], "进度序": 轨["进度序"], "态": "成"}


def 读作废证(c, 轨号: str) -> dict[str, Any] | None:
    """按轨号读作废证；无证回空（半写撕开时不得见半张证）。"""
    r = c.execute("SELECT * FROM 超时作废簿 WHERE 轨号=?", (轨号,)).fetchone()
    return dict(r) if r else None


def 世代表(c) -> list[dict[str, Any]]:
    """导出超废世代表：按超时世代升序，证号与轨号同屏可对拍。"""
    rows = c.execute("SELECT * FROM 超时作废簿 ORDER BY 超时世代").fetchall()
    return [dict(r) for r in rows]


def 情概况补(c) -> dict:
    """情概况超废补块：同窗先扫再读，超时灯只由真废轨点亮。"""
    with 写事务(c):
        _扫描锁内(c, _now())
        最新轨 = c.execute("SELECT * FROM 回放轨 ORDER BY rowid DESC LIMIT 1").fetchone()
        证 = None
        if 最新轨 is not None:
            证 = c.execute(
                "SELECT 证号 FROM 超时作废簿 WHERE 轨号=?", (最新轨["轨号"],)
            ).fetchone()
        return {
            "超时灯": "亮" if (最新轨 is not None and 最新轨["态"] == "废") else "灭",
            "超废证": c.execute("SELECT COUNT(*) FROM 超时作废簿").fetchone()[0],
            "超时窗秒": 当前窗秒(c),
            "最新轨号": 最新轨["轨号"] if 最新轨 else "",
            "最新轨态": 最新轨["态"] if 最新轨 else "无",
            "最新证号": 证["证号"] if 证 else "",
        }


def 教索核补(c) -> dict:
    """教索核超废补块：同窗扫描后核 臂号/轨态/作废证有无/超时世代。

    混写当场红：废轨漏证、证悬空（证所指轨非废）都计入，核对位须未齐。
    """
    with 写事务(c):
        此刻 = _now()
        _扫描锁内(c, 此刻)
        最新轨 = c.execute("SELECT * FROM 回放轨 ORDER BY rowid DESC LIMIT 1").fetchone()
        证 = None
        if 最新轨 is not None:
            证 = c.execute(
                "SELECT * FROM 超时作废簿 WHERE 轨号=?", (最新轨["轨号"],)
            ).fetchone()
        漏证 = c.execute(
            "SELECT COUNT(*) FROM 回放轨 t WHERE t.态='废' "
            "AND NOT EXISTS (SELECT 1 FROM 超时作废簿 z WHERE z.轨号=t.轨号)"
        ).fetchone()[0]
        悬空证 = c.execute(
            "SELECT COUNT(*) FROM 超时作废簿 z "
            "WHERE NOT EXISTS (SELECT 1 FROM 回放轨 t WHERE t.轨号=z.轨号 AND t.态='废')"
        ).fetchone()[0]
        超时未废 = c.execute(
            "SELECT COUNT(*) FROM 回放轨 WHERE 态='放' AND 截止时<?", (此刻,)
        ).fetchone()[0]
        return {
            "臂号": 最新轨["臂号"] if 最新轨 else "臂甲",
            "轨态": 最新轨["态"] if 最新轨 else "无",
            "作废证": "有" if 证 else "无",
            "证号": 证["证号"] if 证 else "",
            "超时世代": 证["超时世代"] if 证 else 0,
            "超时灯": "亮" if (最新轨 is not None and 最新轨["态"] == "废") else "灭",
            "漏证": 漏证,
            "悬空证": 悬空证,
            "超时未废": 超时未废,
        }
