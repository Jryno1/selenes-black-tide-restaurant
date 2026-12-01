# -*- coding: utf-8 -*-
"""
用现有 大地图模拟.py（不改它、不改橙子的 game.py），按橙子 12-01 群里确认的口径重算：
  - 问号：7 条事件均匀抽、每局 7 选 1；只有角色 1 专属「猛兽尸体」给 30 肉，没有别的给肉事件，不给调料。
    → 问号 1/7 概率给 30 肉（不乘深度系数），其余 0 肉 0 调料。
  - 肉鸽是无尽的，没有「通关」；怪物**不随圈数变强**（文档里的 +35%/圈、+2 力量/圈橙子说会删）。
  - 商店「体力 +20」之后会删，不考虑金币换体力。
另外估「玩家战力（输出效率）涨 X 倍」能多带回多少：用怪物生命 ÷X 近似（只近似输出那一半，扛揍不变）。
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

STS, POLS = (130, 160, 200, 250), ("绕路", "均衡")

def scen(new, power=1.0):
    m.loot = _new_loot if new else _orig_loot
    return {(st, pol): m.batch(pol, runs, stamina=st, hp_mult=1 / power) for st in STS for pol in POLS}

R = {"已合并推演": scen(False), "新口径": scen(True), "新口径·战力×1.2": scen(True, 1.2), "新口径·战力×1.5": scen(True, 1.5)}
S = {k: {kk: m.summ(v) for kk, v in d.items()} for k, d in R.items()}

print(f"## 1. 带回肉（角色 1、机器人「稳」、每格 {runs} 局、房间消耗 3、倒下全丢、怪物不随圈变强）\n")
names = list(S)
print("| 体力 | 路线 | " + " | ".join(f"{n} 肉 / 层" for n in names) + " |")
print("|" + "---|" * (2 + len(names)))
for st in STS:
    for pol in POLS:
        print(f"| {st} | {pol} | " + " | ".join(f"{S[n][(st,pol)]['meat']:.0f} / {S[n][(st,pol)]['layers']:.1f}" for n in names) + " |")

print("\n## 2. 已合并推演 → 新口径：倒下率、肉≥154、稀有 / 特殊件\n")
for st in STS:
    for pol in POLS:
        a, b = S["已合并推演"][(st, pol)], S["新口径"][(st, pol)]
        print(f"- 体力 {st} {pol}：倒下 {a['dead']:.0%} → {b['dead']:.0%}；肉≥154 {a['ge154']:.0%} → {b['ge154']:.0%}；稀有 / 特殊件 {a['items']:.2f} → {b['items']:.2f}")

print("\n## 3. 新口径下一局停在第几圈（圈 = 7 层；按走完的层数算）\n")
print("| 体力 | 路线 | 平均层 | P10 / P50 / P90 层 | 第 1 圈 | 第 2 圈 | 第 3 圈 | 第 4 圈+ | 倒下 / 体力见底 / 主动回店 | 回店时剩体力 / 剩血 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for st in STS:
    for pol in POLS:
        res = R["新口径"][(st, pol)]
        Ls = sorted(r["layers"] for r in res); n = len(Ls)
        circ = [min(4, max(0, L - 1) // 7 + 1) for L in Ls]
        sh = [sum(c == k for c in circ) / n for k in (1, 2, 3, 4)]
        cz = {c: sum(r["cause"] == c for r in res) / n for c in ("倒下", "体力见底", "回店")}
        home = [r for r in res if r["cause"] == "回店"] or [{"st": 0, "hp": 0}]
        print(f"| {st} | {pol} | {sum(Ls)/n:.1f} | {m.pct(Ls,.1)} / {m.pct(Ls,.5)} / {m.pct(Ls,.9)} | "
              + " | ".join(f"{x:.0%}" for x in sh) + f" | {cz['倒下']:.0%} / {cz['体力见底']:.0%} / {cz['回店']:.0%} | "
              f"{sum(r['st'] for r in home)/len(home):.0f} / {sum(r['hp'] for r in home)/len(home):.0f} |")
