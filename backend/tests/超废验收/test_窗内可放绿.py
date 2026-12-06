"""窗内可放绿：超时窗内续放须放成，不出证、灯不亮（时钟像素禁止冒充超时）。"""
from app.db import 连接
from app.modules import 教索栈, 回放超时作废


def test_窗内可放绿(净库):
    c = 连接()
    教索栈.灌一撮录点(c, 3)
    r = 教索栈.开回放(c)  # 默认窗 30 秒，远未过期
    assert r["ok"] and r["超时窗秒"] >= 30
    轨号 = r["轨号"]
    续 = 回放超时作废.续放(c)  # 窗内即续
    assert 续["ok"] and 续["轨号"] == 轨号 and 续["态"] == "成"
    轨 = c.execute("SELECT 态 FROM 回放轨 WHERE 轨号=?", (轨号,)).fetchone()
    assert 轨["态"] == "成"
    账 = c.execute(
        "SELECT 结果 FROM 回放账 WHERE 轨号=? ORDER BY rowid", (轨号,)
    ).fetchall()
    assert [a["结果"] for a in 账] == ["开", "放成"]
    # 正例无证：簿侧干净
    assert 回放超时作废.读作废证(c, 轨号) is None
    assert 回放超时作废.世代表(c) == []
    # 时钟像素禁止冒充超时：窗内在放/放成不得点亮超时灯
    g = 教索栈.情概况(c)
    assert g["超时灯"] == "灭" and g["最新轨态"] == "成"
    k = 教索栈.教索核(c)
    assert k["核对位"] == "通过"
    assert k["轨态"] == "成" and k["作废证"] == "无" and k["超时世代"] == 0
    c.close()


def test_窗内在放不点亮超时灯(replay_timeout_ok):
    # 短窗在放但未过期：灯仍灭，扫描不出证
    c = 连接()
    g = 教索栈.情概况(c)
    assert g["超时灯"] == "灭" and g["最新轨态"] == "放"
    r = 回放超时作废.扫描超时作废(c)
    assert r["废轨"] == []
    assert 回放超时作废.世代表(c) == []
    c.close()
