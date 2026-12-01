# -*- coding: utf-8 -*-
"""
用现有 大地图模拟.py（不改它、不改橙子的 game.py），粗略估计橙子 11-30 文档里新增、
但 game.py 还没推上来的两条规则对推演的影响：
  A. 问号事件改版：事件.md 里问号基本不给肉（只有角色 1 专属「猛兽尸体」给 30 肉）、不给调料。
     近似：问号 1/7 概率（7 条事件均匀抽，只算角色 1）给 30 肉（不乘深度系数），其余空手，调料 0。
  B. 圈数加强：系统-肉鸽地图.md 写「第 2 圈起血量 +35%/圈」。引擎只有全局生命倍率，
     所以用「全程 ×1.35」当偏悲观上界（真实只有第 2 圈起才加）。
没有模拟：商店用金币买体力、事件给体力、+2 力量/圈（引擎没有对应入口）。
用法：python 核对-橙子新增规则敏感性.py [局数，默认 200]
"""
import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("bigmap", os.path.join(HERE, "大地图模拟.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 200
_orig_loot = m.loot
def _new_loot(rng, t, L):
    if t == "?":
        return (30, 0, 0) if rng.random() < 1 / 7 else (0, 0, 0)
    return _orig_loot(rng, t, L)
def scen(q, hp):
    m.loot = _new_loot if q else _orig_loot
    out = {}
    for st in (130, 160, 200, 250):
        for pol in ("绕路", "均衡"):
            s = m.summ(m.batch(pol, runs, stamina=st, hp_mult=hp))
            out[(st, pol)] = s
    return out
S = {"现推演": scen(False, 1.0), "A 问号改版": scen(True, 1.0), "B 生命×1.35": scen(False, 1.35), "A+B": scen(True, 1.35)}
print(f"## 橙子新增规则敏感性（角色 1、机器人「稳」、每格 {runs} 局、房间消耗 3）\n")
names = list(S)
print("| 体力 | 路线 | " + " | ".join(f"{n} 肉 / 层" for n in names) + " |")
print("|" + "---|" * (2 + len(names)))
for st in (130, 160, 200, 250):
    for pol in ("绕路", "均衡"):
        print(f"| {st} | {pol} | " + " | ".join(f"{S[n][(st,pol)]['meat']:.0f} / {S[n][(st,pol)]['layers']:.1f}" for n in names) + " |")
print("\n倒下率对照（现推演 → 生命×1.35）")
for st in (130, 160, 200, 250):
    for pol in ("绕路", "均衡"):
        a, b = S["现推演"][(st, pol)], S["B 生命×1.35"][(st, pol)]
        print(f"- 体力 {st} {pol}：{a['dead']:.0%} → {b['dead']:.0%}；肉≥154：{a['ge154']:.0%} → {b['ge154']:.0%}")
