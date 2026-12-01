# -*- coding: utf-8 -*-
"""
平衡模拟：用一套简单策略自动打 N 局，看一般能爬到第几层。
只用来调数值，不参与游戏本体。

    python sim.py            默认 300 局
    python sim.py 1000       跑 1000 局
    python sim.py 300 100    300 局，体力 100
"""

import contextlib
import importlib.util
import io
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_game():
    spec = importlib.util.spec_from_file_location("game", os.path.join(HERE, "game.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


g = load_game()


def incoming_damage(it, strength):
    """这次意图大概会打多少血（含 multi 组合意图）。"""
    k = it[0]
    if k == "multi":
        return sum(incoming_damage(x, strength) for x in it[1])
    if k == "atk":
        return (it[1] + strength) * it[2]
    if k == "drain":
        return it[1] + strength
    return 0


def make_policy(rng):
    """简单策略：角色1 先算挨打再决定防/攻；角色2 先检索、再凑元素共鸣、最后灌伤害。"""

    def policy(player, enemies):
        row = g._CTX.get("node_row")
        if row:                                  # 岔路
            if g._CTX.get("route") == "fight":   # 能打精英/Boss 就打
                for i, t in enumerate(row):
                    if t in g.SPECIAL_NODES:
                        return str(i + 1)
                for i, t in enumerate(row):
                    if t == g.NODE_BATTLE:
                        return str(i + 1)
                return "1"
            for i, t in enumerate(row):          # 安全路线：绕开精英/Boss
                if t not in g.SPECIAL_NODES:
                    return str(i + 1)
            return "1"
        if enemies is None:                      # 选卡：随机拿一张
            return rng.choice(["1", "2", "3"])
        hand = player.hand
        if not hand:
            return "e"
        if not any(g.card_cost(player, c) <= player.stamina for c in hand):
            return "e"

        def affordable(name):
            return g.card_cost(player, name) <= player.stamina

        def pick(name):
            for i, c in enumerate(hand):
                if c == name and affordable(c):
                    return str(i + 1)
            return None

        def cheapest():
            i = min(range(len(hand)), key=lambda k: g.card_cost(player, hand[k]))
            return str(i + 1)

        if player.char == 2:
            balls = [c for c in hand if c in g.BALLS]
            piles = player.draw_pile + player.discard
            incoming = 0
            for e in enemies:
                it = e["intents"][e["i"] % len(e["intents"])]
                incoming += incoming_damage(it, e["strength"])
            # 保命：血低了先回，要挨打先架盾
            if player.hp <= player.max_hp * 0.6 and "汲取" in hand:
                return pick("汲取")
            if incoming > player.block + 3:
                for name in ("冰甲", "土墙"):
                    if name in hand:
                        return pick(name)
            # 检索优先：先把手里的牌变多
            if "元素风暴" in hand and sum(1 for c in piles if c in g.BALLS) >= 3:
                return pick("元素风暴")
            if "歌咏" in hand and player.discard:
                return pick("歌咏")
            if "聚气" in hand and len(hand) >= 3:
                return pick("聚气")
            # 成对的球先打，白拿一张合成牌
            for pair, _ in g.COMBOS:
                both = sorted(set(balls) & set(pair))
                if len(both) >= 2:
                    return pick(both[0])
            if "元素打击" in hand and len(balls) >= 3:
                return pick("元素打击")
            for name in ("火龙卷", "蓝火球", "冰暴", "杖击", "土球", "火球", "冰球", "风球"):
                if name in hand:
                    return pick(name)
            for c in hand:
                if g.CARDS[c]["kind"] == "攻击":
                    return pick(c)
            return cheapest()

        if player.char == 3:
            # 能力先挂上，再按「单卡期望值」从高到低打
            for name in ("金骰", "大吉", "水银之蛇", "贫疫"):
                if name in hand:
                    return pick(name)
            for name in ("大乐透", "上上签", "孤注一掷", "命运之轮", "败者咆哮",
                         "旋转骰子", "强运之踢", "水银打击", "飞盘", "厄运"):
                if name in hand:
                    return pick(name)
            for name in ("干扰", "暴涨", "操纵", "转运"):
                if name in hand:
                    return pick(name)
            for c in hand:
                if g.CARDS[c]["kind"] == "攻击":
                    return pick(c)
            return cheapest()

        # 角色 1：算下回合要挨多少打，扛不住就先防
        incoming = 0
        for e in enemies:
            it = e["intents"][e["i"] % len(e["intents"])]
            incoming += incoming_damage(it, e["strength"])
        if incoming > player.block + 3:
            for i, c in enumerate(hand):
                if (any(op[0] == "block" for op in g.CARDS[c]["ops"])
                        and g.card_cost(player, c) <= player.stamina):
                    return str(i + 1)
        for i, c in enumerate(hand):
            if g.CARDS[c]["kind"] != "攻击":
                continue
            if c == "元素打击" and sum(1 for x in hand if x in g.BALLS) < 3:
                continue
            if g.card_cost(player, c) > player.stamina:
                continue
            return str(i + 1)
        return cheapest()

    return policy


def pct(vals, p):
    """线性插值分位数，v 已排序。"""
    if not vals:
        return 0
    k = (len(vals) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def run(n=300, stamina=None, char=1, quiet=False):
    if stamina:
        g.RUN_STAMINA = stamina
    route = g._CTX.setdefault("route", "safe")
    depths, causes, stamina_left, hp_left, decks = [], [], [], [], []
    kinds = (g.NODE_BATTLE, g.NODE_ELITE, g.NODE_BOSS, g.NODE_EVENT, g.NODE_SHOP)
    node_cnt = {k: [] for k in kinds}
    for i in range(n):
        rng = random.Random(1000 + i)
        random.seed(1000 + i)
        p = g.Player(char)
        pol = make_policy(rng)

        def safe_policy(pl, enemies, _pol=pol):
            # pick() 找不到能打的牌时返回 None，兜底成「结束回合 / 随机拿一张」
            r = _pol(pl, enemies)
            if r is not None:
                return r
            return "1" if enemies is None else "e"

        seen = {k: 0 for k in kinds}

        def count_policy(pl, enemies, _p=safe_policy, _seen=seen):
            row = g._CTX.get("node_row")
            r = _p(pl, enemies)
            if row and isinstance(r, str) and r.isdigit():
                idx = int(r) - 1
                if 0 <= idx < len(row):
                    _seen[row[idx]] += 1
            return r

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = g.run_run(p, count_policy)
        depths.append(r["cleared"])
        causes.append(r["cause"])
        stamina_left.append(r["stamina"])
        hp_left.append(max(0, p.hp))
        decks.append(len(p.deck))
        for k in kinds:
            node_cnt[k].append(seen[k])

    depths.sort()
    line = f"角色 {char} · 体力 {g.RUN_STAMINA} · {n} 局 · 路线 {'能打就打' if route == 'fight' else '绕开精英/Boss'}"
    print(line)
    print(f"  平均层数    {sum(depths) / n:.1f} 层")
    print(f"  中位数      {st.median(depths):.0f} 层")
    print(f"  最远 / 最近 {max(depths)} 层 / {min(depths)} 层")
    print(f"  分位 25/75  {pct(depths, .25):.0f} / {pct(depths, .75):.0f} 层")
    causes_cnt = {c: causes.count(c) for c in set(causes)}
    print("  结束原因    " + "、".join(f"{k} {v / n:.0%}" for k, v in causes_cnt.items()))
    print(f"  平均剩体力  {sum(stamina_left) / n:.1f}")
    print(f"  平均剩生命  {sum(hp_left) / n:.1f}")
    print(f"  平均卡组    {sum(decks) / n:.1f} 张")
    avg = {k: sum(v) / n for k, v in node_cnt.items()}
    fights = avg[g.NODE_BATTLE] + avg[g.NODE_ELITE] + avg[g.NODE_BOSS]
    per = (sum(depths) / n) / fights if fights else 0
    print(f"  平均打怪    {fights:.1f} 场（战斗 {avg[g.NODE_BATTLE]:.1f}、"
          f"精英 {avg[g.NODE_ELITE]:.1f}、Boss {avg[g.NODE_BOSS]:.1f}）")
    print(f"  平均其他    事件 {avg[g.NODE_EVENT]:.1f} 个、商店 {avg[g.NODE_SHOP]:.1f} 个")
    print(f"  每打一次怪  走 {per:.1f} 层")
    if not quiet:
        # 层数分布，一列 5 层
        hist = {}
        for d in depths:
            hist[d // 5 * 5] = hist.get(d // 5 * 5, 0) + 1
        print("  层数分布（每格 5 层）")
        for k in sorted(hist):
            bar = "█" * max(1, round(hist[k] / n * 60))
            print(f"    {k:>3}-{k + 4:<3} {hist[k]:>4} 局 {bar}")
    return depths


if __name__ == "__main__":
    argv = list(sys.argv[1:])
    char = 1
    if "--char" in argv:
        i = argv.index("--char")
        try:
            char = int(argv[i + 1])
        except (IndexError, ValueError):
            pass
        del argv[i:i + 2]
    if "--route" in argv:
        i = argv.index("--route")
        try:
            g._CTX["route"] = argv[i + 1]
        except IndexError:
            pass
        del argv[i:i + 2]
    total = int(argv[0]) if argv and argv[0].isdigit() else 300
    stan = int(argv[1]) if len(argv) > 1 and argv[1].isdigit() else None
    if stan:
        run(total, stan, char)
    else:
        for s in (100, 80, 60):
            run(total, s, char)
            print()
