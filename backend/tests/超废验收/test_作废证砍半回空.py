"""作废证砍半回空：半写作废证拉起后，证读回空、禁假放成、钩子补废。"""
from app.db import 连接
from app.modules import 教索栈, 回放超时作废


def test_作废证砍半回空(replay_timeout_torn):
    轨号 = replay_timeout_torn
    c = 连接()
    # 半写整体回滚：轨仍在放（过期），簿侧砍半回空
    轨 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨号,)).fetchone()
    assert 轨["态"] == "放"
    assert 回放超时作废.读作废证(c, 轨号) is None
    # 拉起后禁假放成：续放不得绿，只能红（同窗补废）
    r = 回放超时作废.续放(c)
    assert r["ok"] is False and r["错码"] == "回放超时未废"
    # 补废后证可核，轨态钉废，世代起一
    证 = 回放超时作废.读作废证(c, 轨号)
    assert 证 is not None and 证["证号"] == f"超废-{轨号}-1"
    轨 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨号,)).fetchone()
    assert 轨["态"] == "废" and 轨["态"] != "成"
    k = 教索栈.教索核(c)
    assert k["作废证"] == "有" and k["轨态"] == "废"
    c.close()
