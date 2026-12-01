# -*- coding: utf-8 -*-
"""
战力曲线：用橙子 11-29 版 game.py（不改它）粗算
  1. 怪物强度曲线：各类怪的总生命、被打败时对玩家造成的伤害压力；第 2 圈起生命 +35%/圈（橙子 11-30 文档）
  2. 玩家战力随奖励牌数 k 的增长：k 张奖励牌（机器人按固定优先级挑）的卡组，打每类怪要花多少体力、掉多少血
「战力」在这里取一个可测的口径：**每点体力能打掉多少怪物生命**（输出效率）。
体力是肉鸽里最紧的资源，所以用它。生命值本身没有成长（原型没有回血 / 生命上限成长）。
用法：python 战力曲线.py [每格局数，默认 120]
"""
import importlib.util, os, random, io, contextlib, statistics as st, sys
HERE = os.path.dirname(os.path.abspath(__file__))
NUM = os.path.normpath(os.path.join(HERE, "..", "numeric-sim"))
spec = importlib.util.spec_from_file_location("rs", os.path.join(NUM, "肉鸽模拟.py"))
sim = importlib.util.module_from_spec(spec); spec.loader.exec_module(sim)
g = sim.game
N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
WAVES = [("敌怪1", "弱怪1"), ("敌怪2", "弱怪2"), ("敌怪3", "弱怪3"), ("三小只", "三小只"), ("强怪", "强怪"), ("精英", "精英"), ("大树精", "Boss")]

def build(k, rng):
    p = g.Player(1)
    pool = [c for c in g.REWARD_POOL if g.CARDS[c].get("owner", 1) == 1]
    for i in range(k):
        picks = g.pick_reward_cards(pool, 3, min(i, 6), boss=False)
        best = min(picks, key=lambda c: sim.REWARD_RANK.index(c) if c in sim.REWARD_RANK else 99)
        p.deck.append(best)
    return p

def fight(wave, k, seed, hp=50, hp_mult=1.0):
    random.seed(seed)
    sim._state["hp"] = hp_mult
    g.RUN_STAMINA = 999
    p = build(k, random.Random(seed))
    p.stamina = 999; p.hp = p.max_hp = hp
    en = g.make_enemies(wave)
    tot = sum(e["hp"] for e in en)
    pol = sim.make_policy("稳")
    def safe(pl, e, _p=pol):
        r = _p(pl, e)
        return r if r is not None else ("e" if e is not None else "1")
    with contextlib.redirect_stdout(io.StringIO()):
        res = g.battle(p, en, wave, safe)
    return dict(tot=tot, used=999 - p.stamina, lost=50 - max(0, p.hp) if hp == 50 else hp - max(0, p.hp), win=(res not in ("dead",)))

# ---------- 1. 怪物强度曲线
print("## 1. 怪物强度（game.py 11-29 版，第 1 圈）\n")
print("| 节点 | 总生命 | 用「起手卡组」打掉要花的体力 | 掉血（50 血，无限体力） | 赢率 |")
print("|---|---|---|---|---|")
base = {}
for w, name in WAVES:
    rs = [fight(w, 0, s, hp=999) for s in range(N)]   # 生命开到 999 只为量体力
    rs2 = [fight(w, 0, s) for s in range(N)]
    tot = st.mean(r["tot"] for r in rs)
    used = st.mean(r["used"] for r in rs)
    base[name] = (tot, used)
    print(f"| {name} | {tot:.0f} | {used:.1f}（{tot/used:.1f} 血/体）| {st.mean(r['lost'] for r in rs2):.1f} | {sum(r['win'] for r in rs2)/N:.0%} |")

# ---------- 2. 玩家战力随奖励牌数增长
print("\n## 2. 玩家战力随奖励牌数 k 增长（输出效率 = 怪物总生命 ÷ 花掉的体力，血量开到 999 只量体力）\n")
ks = [0, 3, 6, 9, 12, 18]
print("| 节点 | " + " | ".join(f"k={k}" for k in ks) + " |")
print("|---|" + "---|" * len(ks))
eff = {}
for w, name in WAVES:
    row = []
    for k in ks:
        rs = [fight(w, k, s, hp=999) for s in range(N)]
        e = st.mean(r["tot"] for r in rs) / st.mean(r["used"] for r in rs)
        eff[(name, k)] = e
        row.append(f"{e:.1f}")
    print(f"| {name} | " + " | ".join(row) + " |")
print("\n（单位：怪物血 / 每点体力。k=0 是起手卡组 10 张左右，每多一场战斗机器人挑 1 张奖励牌。）")
print("\n## 3. 相对 k=0 的倍数（各节点取平均）\n")
print("| k | 输出效率倍数 |")
print("|---|---|")
for k in ks:
    m = st.mean(eff[(n, k)] / eff[(n, 0)] for _, n in WAVES)
    print(f"| {k} | ×{m:.2f} |")

# ---------- 4. 按橙子 12-01 确认的圈数加强：一圈 7 层，第 c 圈怪物生命 ×1.35^(c-1)、力量 +2(c-1)
_orig_make = g.make_enemies
_circ = {"c": 1}
def _make(wave):
    en = _orig_make(wave)
    for e in en:
        e["strength"] = e.get("strength", 0) + 2 * (_circ["c"] - 1)
    return en
g.make_enemies = _make
print("\n## 4. 各圈同一套卡组打一场要多少体力 / 掉多少血（圈 = 7 层，第 2 圈从第 8 层起；生命 ×1.35/圈、力量 +2/圈）\n")
print("| 圈 | 怪物生命 | 卡组 | 强怪体力 | 强怪掉血 | 精英体力 | 精英掉血 | Boss 体力 | Boss 赢率（50 血） | Boss 掉血 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for c in (1, 2, 3, 4, 5):
    _circ["c"] = c
    mult = 1.35 ** (c - 1)
    for k in (6, 12, 18):
        sa = [fight("强怪", k, s, hp=999, hp_mult=mult) for s in range(N)]
        sb = [fight("强怪", k, s, hp=50, hp_mult=mult) for s in range(N)]
        ea = [fight("精英", k, s, hp=999, hp_mult=mult) for s in range(N)]
        eb = [fight("精英", k, s, hp=50, hp_mult=mult) for s in range(N)]
        ba = [fight("大树精", k, s, hp=999, hp_mult=mult) for s in range(N)]
        bb = [fight("大树精", k, s, hp=50, hp_mult=mult) for s in range(N)]
        print(f"| {c} | ×{mult:.2f} | k={k} | {st.mean(r['used'] for r in sa):.1f} | {st.mean(r['lost'] for r in sb):.1f} | "
              f"{st.mean(r['used'] for r in ea):.1f} | {st.mean(r['lost'] for r in eb):.1f} | "
              f"{st.mean(r['used'] for r in ba):.1f} | {sum(r['win'] for r in bb)/N:.0%} | {st.mean(r['lost'] for r in bb):.1f} |")
_circ["c"] = 1
sim._state["hp"] = 1.0
