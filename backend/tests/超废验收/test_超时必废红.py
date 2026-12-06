"""超时必废红：过窗在放轨必作废出证；邻轨票禁串；世代表可导可对拍。"""
import time

from app.db import 连接
from app.modules import 教索栈, 回放超时作废


def test_超时必废红(replay_timeout_ok):
    轨号 = replay_timeout_ok["轨号"]
    time.sleep(0.35)  # 等过窗
    c = 连接()
    r = 回放超时作废.扫描超时作废(c)  # 超时钩子注入
    assert r["ok"] and [x["轨号"] for x in r["废轨"]] == [轨号]
    # 超时钩子可重复注入：再扫为空，不重复出证
    r2 = 回放超时作废.扫描超时作废(c)
    assert r2["ok"] and r2["废轨"] == []
    轨 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨号,)).fetchone()
    assert 轨["态"] == "废"
    # 作废证可核：臂号、轨号、超时世代、证号（前缀 超废-）
    证 = 回放超时作废.读作废证(c, 轨号)
    assert 证 is not None
    assert 证["证号"].startswith("超废-")
    assert 证["臂号"] == "臂甲"
    assert 证["轨号"] == 轨号
    assert 证["超时世代"] >= 1
    # 超废号与轨号同屏；超时灯亮，禁止超时画放成
    g = 教索栈.情概况(c)
    assert g["超时灯"] == "亮"
    assert g["最新轨号"] == 轨号 and g["最新证号"] == 证["证号"]
    assert g["最新轨态"] == "废" and g["最新轨态"] != "成"
    # 教索核列臂号、作废证有无、轨态、超时世代
    k = 教索栈.教索核(c)
    assert k["臂号"] == "臂甲" and k["作废证"] == "有"
    assert k["轨态"] == "废" and k["超时世代"] == 证["超时世代"]
    # 废轨再放红
    bad = 回放超时作废.续放(c)
    assert bad["ok"] is False
    c.close()


def test_邻轨超时票禁串(replay_timeout_ok):
    轨1 = replay_timeout_ok["轨号"]
    time.sleep(0.35)  # 轨1过窗
    c = 连接()
    r2 = 教索栈.开回放(c)  # 同窗先废轨1，再开邻轨2
    assert r2["ok"] and r2["轨号"] != 轨1
    轨2 = r2["轨号"]
    # 轨1持证，轨2（邻轨）无证：超时票禁串
    证1 = 回放超时作废.读作废证(c, 轨1)
    assert 证1 is not None and 证1["轨号"] == 轨1
    assert 回放超时作废.读作废证(c, 轨2) is None
    态1 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨1,)).fetchone()["态"]
    态2 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨2,)).fetchone()["态"]
    assert 态1 == "废" and 态2 == "放"
    # 邻轨窗内续放成，轨1的证不被串用
    ok = 回放超时作废.续放(c)
    assert ok["ok"] and ok["轨号"] == 轨2
    证1再 = 回放超时作废.读作废证(c, 轨1)
    assert 证1再["证号"] == 证1["证号"] and 证1再["超时世代"] == 证1["超时世代"]
    assert 回放超时作废.读作废证(c, 轨2) is None
    c.close()


def test_导出世代表(replay_timeout_ok):
    轨1 = replay_timeout_ok["轨号"]
    time.sleep(0.35)
    c = 连接()
    回放超时作废.扫描超时作废(c)
    r2 = 教索栈.开回放(c)  # 邻轨2（短窗仍在）
    assert r2["ok"]
    time.sleep(0.35)
    回放超时作废.扫描超时作废(c)
    表 = 回放超时作废.世代表(c)
    assert len(表) == 2
    世代列 = [r["超时世代"] for r in 表]
    assert 世代列 == sorted(世代列) and len(set(世代列)) == 2
    for r in 表:
        assert r["证号"] == f"超废-{r['轨号']}-{r['超时世代']}"
        assert r["证号"].startswith("超废")
        assert r["臂号"] == "臂甲"
    # 超时必废样张按轨号过滤对拍
    样 = [r for r in 表 if r["轨号"] == 轨1]
    assert len(样) == 1 and 样[0]["超时世代"] == 1
    # 作废证物化只许一条：轨侧不钉世代不落证号；书签世代列禁止同名
    轨列 = {r[1] for r in c.execute("PRAGMA table_info(回放轨)").fetchall()}
    assert "超时世代" not in 轨列 and "证号" not in 轨列
    证列 = {r[1] for r in c.execute("PRAGMA table_info(超时作废簿)").fetchall()}
    assert "进度序" not in 证列
    c.close()
