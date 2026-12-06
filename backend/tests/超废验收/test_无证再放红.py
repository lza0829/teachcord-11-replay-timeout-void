"""无证再放红：超时未废再放即红；漏证/混写当场红，核对位未齐。"""
import time

from app.db import 连接
from app.modules import 教索栈, 回放超时作废


def test_无证再放红(replay_timeout_ok):
    轨号 = replay_timeout_ok["轨号"]
    time.sleep(0.35)  # 过窗未扫：无证在放（超时未废）
    c = 连接()
    # 无证再放须红：续放撞上过期轨，同窗补废后红回
    r = 回放超时作废.续放(c)
    assert r["ok"] is False and r["错码"] == "回放超时未废"
    assert r["轨号"] == 轨号 and r["证号"].startswith("超废-")
    # 作废证已拉起，可核
    证 = 回放超时作废.读作废证(c, 轨号)
    assert 证 is not None and 证["轨号"] == 轨号
    # 再放仍红：废轨不可再放成（禁假放成）
    r2 = 回放超时作废.续放(c)
    assert r2["ok"] is False
    轨 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨号,)).fetchone()
    assert 轨["态"] == "废" and 轨["态"] != "成"
    c.close()


def test_漏证混写当场红(replay_timeout_ok):
    轨号 = replay_timeout_ok["轨号"]
    time.sleep(0.35)
    c = 连接()
    回放超时作废.扫描超时作废(c)
    assert 回放超时作废.读作废证(c, 轨号) is not None
    # 人为撕掉簿侧证（模拟混写/漏写）：废轨无证，教索核当场红
    c.execute("DELETE FROM 超时作废簿 WHERE 轨号=?", (轨号,))
    c.commit()
    k = 教索栈.教索核(c)
    assert k["核对位"] == "未齐" and k["漏证"] >= 1
    # 悬空证同样当场红：补回证、改轨态为停（证所指轨非废）
    c.execute("UPDATE 回放轨 SET 态='废' WHERE 轨号=?", (轨号,))
    c.execute(
        "INSERT INTO 超时作废簿(证号,轨号,臂号,超时世代,废时) VALUES(?,?,?,?,?)",
        (f"超废-{轨号}-1", 轨号, "臂甲", 1, time.time()),
    )
    c.execute("UPDATE 回放轨 SET 态='停' WHERE 轨号=?", (轨号,))
    c.commit()
    k2 = 教索栈.教索核(c)
    assert k2["核对位"] == "未齐" and k2["悬空证"] >= 1
    c.close()
