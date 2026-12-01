# -*- coding: utf-8 -*-
"""
用现有 大地图模拟.py（不改它、不改橙子的 game.py），估计橙子 11-30 文档里新增、
但 game.py 还没推上来的规则对推演的影响。橙子 12-01 群里已确认的口径：
  A. 问号事件：7 条事件均匀抽、每局 7 选 1；只有角色 1 专属「猛兽尸体」给 30 肉，没有别的给肉事件，不给调料。
     → 问号 1/7 概率给 30 肉（不乘深度系数），其余 0 肉 0 调料。
  B. 圈数加强：一圈 = 7 层，第 2 圈从第 8 层起；每圈怪物生命 ×1.35、力量 +2（第 c 圈：生命 ×1.35^(c-1)、力量 +2(c-1)）。
     史莱姆小只 / 中只的生命沿用 肉鸽模拟.py 的做法不放大（力量照加）。
  商店「体力 +20」橙子说之后会删，所以不考虑金币换体力。
用法：python 核对-橙子新增规则敏感性.py [局数，默认 200]
"""
import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("bigmap", os.path.join(HERE, "大地图模拟.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 200

_orig_loot, _orig_choose, _orig_make = m.loot, m.choose, m.game.make_enemies
_cur = {"circle": 0, "on": False}

def _new_loot(rng, t, L):
    if t == "?":
        return (30, 0, 0) if rng.random() < 1 / 7 else (0, 0, 0)
    return _orig_loot(rng, t, L)

def _choose(*a, **k):
    node = _orig_choose(*a, **k)
    c = (node.L - 1) // 7 if _cur["on"] else 0
    _cur["circle"] = c
    m.sim._state["hp"] = 1.35 ** c
    return node

def _make(wave):
    en = _orig_make(wave)
    for e in en:
        e["strength"] = e.get("strength", 0) + 2 * _cur["circle"]
    return en

m.choose = _choose
m.game.make_enemies = _make

def scen(q, circ):
    m.loot = _new_loot if q else _orig_loot
    _cur["on"] = circ
    return {(st, pol): m.summ(m.batch(pol, runs, stamina=st))
            for st in (130, 160, 200, 250) for pol in ("绕路", "均衡")}

S = {"现推演": scen(False, False), "A 问号": scen(True, False), "B 圈数加强": scen(False, True), "A+B": scen(True, True)}
print(f"## 橙子已确认规则的影响（角色 1、机器人「稳」、每格 {runs} 局、房间消耗 3）\n")
names = list(S)
print("| 体力 | 路线 | " + " | ".join(f"{n} 肉 / 层" for n in names) + " |")
print("|" + "---|" * (2 + len(names)))
for st in (130, 160, 200, 250):
    for pol in ("绕路", "均衡"):
        print(f"| {st} | {pol} | " + " | ".join(f"{S[n][(st,pol)]['meat']:.0f} / {S[n][(st,pol)]['layers']:.1f}" for n in names) + " |")
print("\n倒下率 / 肉≥154（现推演 → A+B）")
for st in (130, 160, 200, 250):
    for pol in ("绕路", "均衡"):
        a, b = S["现推演"][(st, pol)], S["A+B"][(st, pol)]
        print(f"- 体力 {st} {pol}：倒下 {a['dead']:.0%} → {b['dead']:.0%}；肉≥154 {a['ge154']:.0%} → {b['ge154']:.0%}；稀有 / 特殊件 {a['items']:.2f} → {b['items']:.2f}")
