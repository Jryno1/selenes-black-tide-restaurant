# -*- coding: utf-8 -*-
"""
肉鸽大地图（选路线）推演：地图生成 + 路线策略 + 真实战斗引擎 + 接入 52 周经营。

背景：橙子 11-30 指出『掉落不该按 7 层一个周期算，后面要改成大地图选路线』，组长让 Claude 设计并推演。
本脚本只做一件事：把『一层一个固定怪的直线』换成『每层 2~3 个节点、可绕精英和 Boss 的分叉图』，
再回答：掉落/体力/倒下概率怎么随路线变化，对肉 / 调料供给和前面的风评、收入结论有什么影响。

战斗：运行时读取橙子的 game.py（经 numeric-sim/肉鸽模拟.py 加载，不改她的文件）。机器人『稳』只是凑合会打，看相对关系。
经营：52 周逻辑搬自 numeric-sim 的 月目标模拟.py（PR #6，尚未合并），只把『按层数挑深度』换成『按路线策略抽样供给』。

不在文档里的东西全部是假设（见 大地图设计.md 第 7 节），这里用 ASSUME_* 标出。

用法：
  python 大地图模拟.py              全部表格
  python 大地图模拟.py --runs 200   每格局数（默认 300）
  python 大地图模拟.py --svg        只画示例地图 SVG
"""
import contextlib
import importlib.util
import io
import json
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = os.path.normpath(os.path.join(HERE, "..", "numeric-sim"))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sim = _load(os.path.join(NUM, "肉鸽模拟.py"), "rogue_sim")      # 带 game.py 引擎 + 机器人
game = sim.game
up = _load(os.path.join(NUM, "升级模拟.py"), "upgrade_sim")     # 价格表、产能、风评系数
Q, STOVE_CAP, K, S0 = up.Q, up.STOVE_CAP, up.K, up.S0

# ------------------------------------------------------------------ 已定的数（W1数值清单 §六）
# 节点基础掉落：肉 / 调料。弱怪 15/4、三小只 20/6、强怪 25/9、精英 35/13、Boss 55/16、问号 10~15 / 0~5（也可能空手）
MEAT = {"弱": 15, "三": 20, "强": 25, "精": 35, "B": 55, "?": 12.5, "商": 0}
SPICE = {"弱": 4, "三": 6, "强": 9, "精": 13, "B": 16, "?": 2.5, "商": 0}
NAME = {"弱": "弱怪", "三": "三小只", "强": "强怪", "精": "精英", "B": "Boss", "?": "问号事件", "商": "商店(待定)"}
WAVE = {"三": "三小只", "强": "强怪", "精": "精英", "B": "大树精"}
# 深度系数：层 1~7 / 8~14 / 15+，对应 11-30 清单每层肉 25 / 35 / 45、调料 8 / 11 / 14
TIER_MEAT = (1.0, 1.4, 1.8)
TIER_SPICE = (1.0, 11 / 8, 14 / 8)

# ------------------------------------------------------------------ 假设（文档没写，组长 / 橙子要确认）
ASSUME_BOSS_EVERY = 7        # Boss 层间隔：橙子 11-30 已确认每 7 层
ASSUME_Q_EMPTY = 0.2         # 问号空手概率（清单只写了『也可能是空手』）
ASSUME_COLS = 3              # 地图宽度（列数）
ASSUME_P_WIDE = 0.45         # 一层有 3 个节点的概率，否则 2 个（草图每层 2 个居多）
ASSUME_P_TWO_UP = 0.45       # 一个节点向上连 2 条线的概率
ST = [100, 130, 160, 200, 250]       # 组长 11-30：体力五档
STAM_PRICE = [30000, 60000, 120000, 200000]
ASSUME_ROOM_COST = 3         # 进房间扣的体力：组长 11-30 已定每节点 3 点（对照时可改 0 / 6）
# 各深度带的节点权重（弱 三 强 问 商 精），精英每层最多 1、商店每层最多 1
WEIGHTS = {
    1: dict(弱=36, 三=10, 强=10, 问=22, 商=5, 精=17),   # 层 1~7
    2: dict(弱=10, 三=15, 强=28, 问=20, 商=5, 精=22),   # 层 8~14
    3: dict(弱=0, 三=15, 强=38, 问=18, 商=5, 精=24),    # 层 15+
}
KEY = {"弱": "弱", "三": "三", "强": "强", "问": "?", "商": "商", "精": "精"}


def band(L):
    return 1 if L <= 7 else (2 if L <= 14 else 3)


def tier(L):
    return band(L) - 1


# ------------------------------------------------------------------ 地图


class Node:
    __slots__ = ("L", "col", "t", "ups", "downs", "safe_ok", "id")

    def __init__(self, L, col):
        self.L, self.col, self.t = L, col, None
        self.ups, self.downs, self.safe_ok, self.id = [], [], False, None


def _gen_once(rng, n_layers, boss_every):
    layers = []
    for L in range(1, n_layers + 1):
        if L == 1:
            w = 2
        elif L % boss_every == 0:
            w = 3 if rng.random() < 0.5 else 2
        else:
            w = 3 if rng.random() < ASSUME_P_WIDE else 2
        cols = sorted(rng.sample(range(ASSUME_COLS), w))
        layers.append([Node(L, c) for c in cols])
    # 连线：只连相邻列（列差 ≤1）；每个节点至少 1 上 1 下
    for a, b in zip(layers, layers[1:]):
        for n in a:
            cand = [m for m in b if abs(m.col - n.col) <= 1]
            k = 2 if (len(cand) > 1 and rng.random() < ASSUME_P_TWO_UP) else 1
            wts = [2 if m.col == n.col else 1 for m in cand]
            chosen = set()
            while len(chosen) < k:
                chosen.add(rng.choices(range(len(cand)), wts)[0])
            for i in chosen:
                n.ups.append(cand[i])
                cand[i].downs.append(n)
        for m in b:
            if not m.downs:
                cand = [n for n in a if abs(m.col - n.col) <= 1]
                n = rng.choice(cand)
                n.ups.append(m)
                m.downs.append(n)
    # 类型
    for L, layer in enumerate(layers, 1):
        elite = shop = False
        boss_layer = (L % boss_every == 0)
        if boss_layer:
            bi = rng.randrange(len(layer))
        for i, n in enumerate(layer):
            if boss_layer:
                if i == bi:
                    n.t = "B"
                    continue
                n.t = rng.choices(["?", "商", "强"], [40, 20, 40])[0]
                continue
            if L == 1:
                n.t = "弱"
                continue
            wt = dict(WEIGHTS[band(L)])
            if L == 2:
                wt = dict(弱=70, 问=30, 三=0, 强=0, 商=0, 精=0)
            if L < 3 or elite or any(d.t == "精" for d in n.downs):
                wt["精"] = 0
            if L < 3 or shop or any(d.t == "商" for d in n.downs):
                wt["商"] = 0
            if L < 4:
                wt["强"] = 0
            ks = [k for k in wt if wt[k] > 0]
            k = rng.choices(ks, [wt[x] for x in ks])[0]
            n.t = KEY[k]
            elite |= (n.t == "精")
            shop |= (n.t == "商")
    # 『可绕』：存在一条始终不碰精英 / Boss、能一路走到顶的路线
    for layer in reversed(layers):
        for n in layer:
            n.safe_ok = n.t not in ("精", "B") and (not n.ups or any(u.safe_ok for u in n.ups))
    if not any(n.safe_ok for n in layers[0]):
        return None
    return layers


def gen_map(rng, n_layers=40, boss_every=None):
    boss_every = boss_every or ASSUME_BOSS_EVERY
    for _ in range(200):
        m = _gen_once(rng, n_layers, boss_every)
        if m:
            return m
    raise RuntimeError("生成不出可绕地图")


def gen_chain(n_layers=40):
    """旧模型：一层一个固定怪的直线（game.py FLOORS 的 7 层循环）"""
    order = ["弱", "弱", "弱", "三", "强", "精", "B"]
    layers = []
    for L in range(1, n_layers + 1):
        n = Node(L, 1)
        n.t = order[(L - 1) % 7]
        layers.append([n])
    for a, b in zip(layers, layers[1:]):
        a[0].ups.append(b[0])
        b[0].downs.append(a[0])
    return layers


def map_stats(layers, upto=12):
    """路线数：全部 vs 不碰精英 / Boss；每类节点占比"""
    tot = {n: 1 for n in layers[0]}
    saf = {n: (1 if n.t not in ("精", "B") else 0) for n in layers[0]}
    for layer in layers[:upto - 1]:
        for n in layer:
            for u in n.ups:
                tot[u] = tot.get(u, 0) + tot[n]
                saf[u] = saf.get(u, 0) + (saf[n] if u.t not in ("精", "B") else 0)
    top = layers[upto - 1]
    return sum(tot[n] for n in top), sum(saf[n] for n in top)


# ------------------------------------------------------------------ 一局（真实引擎）

def loot(rng, t, L):
    """某节点的掉落 (肉, 调料, 稀有 / 特殊件数)"""
    if t == "商":
        return 0, 0, 0
    if t == "?":
        if rng.random() < ASSUME_Q_EMPTY:
            return 0, 0, 0
        return rng.uniform(10, 15) * TIER_MEAT[tier(L)], rng.uniform(0, 5) * TIER_SPICE[tier(L)], 0
    items = 2 if t == "B" else (1 if t == "精" else 0)   # 组长 11-30 选 B：精英稀有 100%、Boss 特殊道具 2 件，肉量不放大
    return MEAT[t] * TIER_MEAT[tier(L)], SPICE[t] * TIER_SPICE[tier(L)], items


# 估计的消耗（来自 numeric-sim 报告 3.1 的起手卡组实测），只用来给『均衡』策略做判断
EST_HP = {"弱": 1, "三": 4, "强": 7, "精": 12, "B": 25, "?": 0, "商": 0}

POLICIES = ["绕路", "均衡", "贪婪", "随机", "旧直线"]
HP_FLOOR = {"绕路": 0.30, "均衡": 0.35, "贪婪": 0.0, "随机": 0.0, "旧直线": 0.0}   # 低于这个血线就回店（战斗外可撤离）
RANK_SAFE = {"?": 0, "弱": 1, "三": 2, "强": 3, "商": 4}
RANK_GREEDY = {"B": 0, "精": 1, "强": 2, "三": 3, "?": 4, "弱": 5, "商": 6}


def choose(policy, opts, hpf, st, rng):
    if policy in ("随机", "旧直线"):
        return rng.choice(opts)
    if policy == "绕路":
        c = [o for o in opts if o.safe_ok] or [o for o in opts if o.t not in ("精", "B")] or opts
        return min(c, key=lambda o: (RANK_SAFE.get(o.t, 9), rng.random()))
    if policy == "贪婪":
        return min(opts, key=lambda o: (RANK_GREEDY[o.t], rng.random()))
    # 均衡：血够才碰精英，血很足才碰 Boss
    ok = []
    for o in opts:
        if o.t == "B" and not (hpf >= 0.85 and st >= 50):
            continue
        if o.t == "精" and not (hpf >= 0.6 and st >= 30):
            continue
        ok.append(o)
    if not ok:                                       # 全是不敢碰的：挑能走下去的安全点
        ok = [o for o in opts if o.safe_ok] or opts
    return min(ok, key=lambda o: (RANK_GREEDY[o.t], rng.random()))


def run_route(seed, policy, stamina=100, hp_mult=1.0, death_keep=0.0, room_cost=None, n_layers=40, p_clear=None):
    room_cost = ASSUME_ROOM_COST if room_cost is None else room_cost
    rng = random.Random(10_000 + seed)
    layers = gen_chain(n_layers) if policy == "旧直线" else gen_map(rng, n_layers)
    random.seed(seed)                                # 引擎和机器人用全局随机
    game.RUN_STAMINA = stamina
    sim._state["hp"] = hp_mult
    p = game.Player(1)
    pol = sim.make_policy("稳")
    mode = "稳"
    meat = spice = items = 0.0
    cleared = nfight = elites = boss_seen = boss_won = 0
    cause, opts, L = "走到图顶", layers[0], 0
    hp_max = p.max_hp if hasattr(p, "max_hp") else 50
    rng2 = random.Random(20_000 + seed)
    st_end_loot = 0
    while opts:
        hpf = max(0, p.hp) / hp_max
        if policy != "旧直线" and (p.stamina < 10 or hpf <= HP_FLOOR[policy]):
            cause = "回店"
            break
        node = choose(policy, opts, hpf, p.stamina, rng2)
        L = node.L
        p.stamina -= room_cost
        if node.t in ("?", "商"):
            m, s, it = loot(rng2, node.t, L)
            meat += m; spice += s; items += it
            cleared += 1
        else:
            nfight += 1
            wave = {"弱": random.choice(["敌怪1", "敌怪2", "敌怪3"])}.get(node.t) or WAVE[node.t]
            enemies = game.make_enemies(wave)
            res = game.battle(p, enemies, "x", pol)
            done = (not enemies) and p.hp > 0
            if node.t == "B":
                boss_seen += 1
            if p.hp <= 0:
                cause = "倒下"
                break
            if not done:
                cause = "体力见底"
                break
            if node.t == "B":
                boss_won += 1
            if node.t == "精":
                elites += 1
            m, s, it = loot(rng2, node.t, L)
            meat += m; spice += s; items += it
            cleared += 1
            sim.reward(p, mode)
        if p.stamina <= 0:
            cause = "体力见底"
            break
        opts = node.ups
    keep = death_keep if cause == "倒下" else 1.0
    if p_clear is not None and rng2.random() > p_clear:
        keep = death_keep
    return dict(layers=cleared, fights=nfight, meat=meat * keep, spice=spice * keep, items=items * keep,
                at_risk=meat, cause=cause, elites=elites, boss_seen=boss_seen, boss_won=boss_won,
                st=p.stamina, hp=max(0, p.hp))


@contextlib.contextmanager
def quiet():
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def batch(policy, runs, **kw):
    with quiet():
        r = [run_route(s, policy, **kw) for s in range(runs)]
    sim._state["hp"] = 1.0
    return r


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))]


def summ(res):
    n = len(res)
    meat = [r["meat"] for r in res]
    return dict(layers=statistics.mean(r["layers"] for r in res), meat=statistics.mean(meat), spice=statistics.mean(r["spice"] for r in res),
                p10=pct(meat, .1), p50=pct(meat, .5), p90=pct(meat, .9),
                dead=sum(r["cause"] == "倒下" for r in res) / n,
                stam=sum(r["cause"] == "体力见底" for r in res) / n,
                home=sum(r["cause"] == "回店" for r in res) / n,
                elites=statistics.mean(r["elites"] for r in res),
                boss_seen=sum(r["boss_seen"] > 0 for r in res) / n, boss_won=sum(r["boss_won"] > 0 for r in res) / n,
                items=statistics.mean(r["items"] for r in res),
                ge154=sum(m >= 154 for m in meat) / n, ge210=sum(m >= 210 for m in meat) / n, ge280=sum(m >= 280 for m in meat) / n,
                dep_meat=statistics.mean(r["at_risk"] for r in res))


def md(rows, head):
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")
    print()


# ------------------------------------------------------------------ 经营（搬自 月目标模拟.py，供给改成抽样）

PTS = {"桌子": 5, "新楼层": 10, "灶台": 10, "菜园": 3, "地窖": 2, "商店": 3, "厨房3级": 15, "厨房4级": 15}
REP_T = [33, 41, 49, 57, 65, 73, 80]
REV_T = [68000, 84000, 81000, 80000, 80000, 80000]


def meat_d(d):
    return 25 * min(d, 7) + 35 * max(0, min(d, 14) - 7) + 45 * max(0, d - 14)


def spice_d(d):
    return 8 * min(d, 7) + 11 * max(0, min(d, 14) - 7) + 14 * max(0, d - 14)


def pts(name):
    if name.startswith("新楼层"):
        return PTS["新楼层"]
    if name.startswith("灶台"):
        return PTS["灶台"]
    for k in ("菜园", "地窖", "商店"):
        if name.startswith(k):
            return PTS[k]
    return PTS.get(name, 0)


class Supply:
    """每周供给来源。kind: ('old', 最深层) = PR #6 的『按层数挑深度、必定打到』；
       ('pool', 池名)   = 从路线模拟的结果里抽一局；
       ('adaptive', [池名...]) = 玩家按下周需求，挑最稳的路线风格（够用就绕路，不够再贪）"""

    def __init__(self, kind, arg, pools=None):
        self.kind, self.arg, self.pools = kind, arg, pools

    def draw(self, rng, need, lvl=0):
        if self.kind == "old":
            dep = next((d for d in range(5, self.arg + 1) if meat_d(d) >= need), self.arg)
            return meat_d(dep), spice_d(dep), dep
        if self.kind == "pool":
            r = rng.choice(self.pools[self.arg])
            return r[0], r[1], r[2]
        if self.kind == "dyn":                      # 体力档随升级变；按需求挑最稳的路线风格
            names = [f"{ST[lvl]}_{x}" for x in ("绕路", "均衡", "贪婪")]
            for name in names:
                P = self.pools[name]
                if statistics.mean(x[0] for x in P) >= need or name == names[-1]:
                    r = rng.choice(P)
                    return r[0], r[1], r[2]
        for name in self.arg:                       # adaptive：按保守顺序挑第一个『均值够用』的风格
            P = self.pools[name]
            if statistics.mean(x[0] for x in P) >= need or name == self.arg[-1]:
                r = rng.choice(P)
                return r[0], r[1], r[2]


def run_econ(rng, supply, stam_prices=None, slv0=0, price=150, new_wage=6000, orders=(1, 2), w1_goal=2, rep_goal=8, build_goal=5, perfect=False):
    owned, fam = set(), {"菜园": 0, "地窖": 0, "商店": 0, "座位": 0, "灶台": 0, "厨房": 0, "炼金": 0, "防御": 0}
    cash, rep = 3000.0, 30.0
    st_meat, st_veg, st_sp = 0.0, 150.0, 0.0
    seats, build = 30, 0
    warned, last_fail, scandal = False, False, 0
    months, m_rev, m_start, depths = [], 0.0, 30.0, []
    short = 0
    slv, slv_week = slv0, []
    for w in range(52):
        slots = 300 + 50 * fam["菜园"]
        cap_store = 500 + 100 * fam["地窖"]
        want = 1.1 * (seats * rep / 100 * 2.5 * 7 + (52.5 if w >= 3 else 0)) - st_meat
        drop, sp_drop, dep = supply.draw(rng, want, slv)
        depths.append(dep)
        st_meat = min(cap_store, st_meat + drop)
        st_sp += sp_drop
        if w > 0:
            st_veg = min(cap_store, st_veg + slots)
        kit_cap = STOVE_CAP[min(1 + fam["灶台"], 5) - 1] * (1 + 0.2 * fam["厨房"])
        wage = 2000 + new_wage * fam["灶台"]
        rev, mult = 0.0, (0.7 if scandal > 0 else 1.0)
        for d in range(7):
            guests = seats * rep / 100 * mult
            dem = int(guests * rng.uniform(2, 3))
            exp = dem if perfect else int(guests * 2.5)
            n_ord = rng.choice(orders) if (w >= 4 and orders) else 0
            kit_min, done = kit_cap * 30, 0
            for _ in range(n_ord):
                if st_meat >= 5 and st_veg >= 5 and st_sp >= 5 and kit_min >= 250:
                    st_meat -= 5; st_veg -= 5; st_sp -= 5; kit_min -= 250; done += 1
            make = int(min(exp, kit_min // 30, st_meat, st_veg))
            st_meat -= make; st_veg -= make
            served = min(make, dem)
            s = 1.0 if dem == 0 else served / dem
            rev += served * price + done * 1000
            dr = K * (s - S0) + 0.15 * done
            if make > 0 and rng.random() < 0.05:
                dr -= 0.3
            rep = max(0.0, min(100.0, rep + dr))
        scandal = max(0, scandal - 1)
        cash += rev - wage
        m_rev += rev
        ap = 13
        load = 1.5 * 250 / 30 if (orders and w + 2 >= 4) else 0.0
        if stam_prices and slv < 4 and cash - stam_prices[slv] >= wage and ap >= 1:   # 假设：雇员等级升体力 1 点行动力，有钱就买
            cash -= stam_prices[slv]; ap -= 1; slv += 1; slv_week.append(w + 1)
        QQ = [x for x in Q if x[0] == "灶台1"] + [x for x in Q if x[0] != "灶台1"]
        for name, f, p, a in QQ:
            if name in owned or a > ap:
                continue
            fi = [x for x in Q if x[1] == f]
            if any(x[0] not in owned for x in fi[:fi.index((name, f, p, a))]):
                continue
            if f == "灶台":
                need = STOVE_CAP[min(1 + fam["灶台"], 5) - 1] * (1 + 0.2 * fam["厨房"]) - load + 6000 / 7 / price
                if seats * rep / 100 * 2.5 < need:
                    continue
            if f == "座位" and (40 if name == "桌子" else seats + 40) * max(rep, 35) * 0.175 > slots * 0.95:
                continue
            if f == "座位" and name != "桌子":
                cp = STOVE_CAP[min(1 + fam["灶台"], 5) - 1] * (1 + 0.2 * fam["厨房"]) - load
                nxt = next((x[2] for x in Q if x[1] == "灶台" and x[0] not in owned), 0)
                if seats * rep / 100 * 2.5 < 0.9 * cp or cash < p + nxt + wage:
                    continue
            if cash - p < wage:
                break
            cash -= p; ap -= a
            owned.add(name); fam[f] += 1; build += pts(name)
            if f == "座位":
                seats = 40 if name == "桌子" else seats + 40
        if (w + 1) % 4 == 0:
            m = (w + 1) // 4 - 1
            gain = rep - m_start
            tgt = w1_goal if m == 0 else (rep_goal if m <= 6 else None)
            rt = REV_T[m] if m < len(REV_T) else None
            ok_r = tgt is None or gain >= tgt
            ok_b = build >= build_goal * (m + 1)
            ok_v = rt is None or m_rev >= rt
            ok = ok_r and ok_b and ok_v
            gap = (tgt - gain) if tgt is not None else 0
            row = dict(m=m + 1, rep=rep, gain=gain, tgt=tgt, build=build, rev=m_rev, ok_r=ok_r, ok_b=ok_b, ok_v=ok_v, ok=ok, cash=cash, pen=0,
                       depth=statistics.mean(depths[-4:]), slv=slv, slw=list(slv_week))
            if not ok:
                if not warned:
                    warned = True
                else:
                    rep = max(0.0, rep - 5)
                    row["pen"] = 1
                    if last_fail or gap >= 4:
                        scandal = 1
                        row["pen"] = 2
            last_fail = not ok
            m_start = rep
            months.append(row)
            m_rev = 0.0
    return months


def econ_mc(seeds, supply, **kw):
    return [run_econ(random.Random(i), supply, **kw) for i in range(seeds)]


def econ_sum(M):
    return (f"{statistics.mean(sum(r['ok_r'] for r in x[:7]) for x in M):.1f}/7",
            f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13",
            f"{statistics.mean(sum(r['pen'] > 0 for r in x) for x in M):.1f}",
            f"{statistics.mean(x[6]['rep'] for x in M):.0f}",
            f"{statistics.mean(x[12]['rep'] for x in M):.0f}",
            f"{statistics.mean(sum(r['rev'] for r in x) for x in M) / 1e4:.0f}")


ECON_HEAD = ["供给来源", "风评月涨幅达标(前7个月)", "三项全过月数", "被罚月数", "第7月末风评", "第13月末风评", "52周收入(万)"]


def pools_from(res):
    return [(r["meat"], r["spice"], r["layers"]) for r in res]


# ------------------------------------------------------------------ SVG 示例地图

COL = {"弱": "#7a8b99", "三": "#8f7aa8", "强": "#c47a3d", "精": "#c0392b", "B": "#6b1d1d", "?": "#2e86ab", "商": "#d4a72c"}
LAB = {"弱": "弱", "三": "三", "强": "强", "精": "精", "B": "B", "?": "?", "商": "商"}


def svg_map(layers, path, upto=14, path_nodes=None, title=""):
    W, H = 460, 70 * upto + 120
    x = lambda c: 90 + c * 140
    y = lambda L: H - 70 - L * 70
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="WenQuanYi Zen Hei, Noto Sans CJK SC, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#1c1b22"/>']
    if title:
        s.append(f'<text x="{W/2}" y="26" fill="#e8e6ef" font-size="15" text-anchor="middle">{title}</text>')
    s.append(f'<circle cx="{x(1)}" cy="{H-40}" r="17" fill="none" stroke="#b9a3ff" stroke-width="2"/>')
    s.append(f'<text x="{x(1)}" y="{H-36}" fill="#b9a3ff" font-size="13" text-anchor="middle">☆</text>')
    s.append(f'<text x="{x(1)+28}" y="{H-36}" fill="#b9a3ff" font-size="12">魔法阵（出发点）</text>')
    for n in layers[0]:
        s.append(f'<line x1="{x(1)}" y1="{H-40-17}" x2="{x(n.col)}" y2="{y(1)+16}" stroke="#555266" stroke-width="2"/>')
    on = set(id(n) for n in (path_nodes or []))
    for layer in layers[:upto]:
        for n in layer:
            for u in n.ups:
                if u.L <= upto:
                    hot = id(n) in on and id(u) in on
                    s.append(f'<line x1="{x(n.col)}" y1="{y(n.L)-16}" x2="{x(u.col)}" y2="{y(u.L)+16}" stroke="{"#ffd166" if hot else "#555266"}" stroke-width="{4 if hot else 2}"/>')
    for layer in layers[:upto]:
        for n in layer:
            hot = id(n) in on
            s.append(f'<circle cx="{x(n.col)}" cy="{y(n.L)}" r="{20 if n.t=="B" else 16}" fill="{COL[n.t]}" stroke="{"#ffd166" if hot else "#1c1b22"}" stroke-width="{4 if hot else 2}"/>')
            s.append(f'<text x="{x(n.col)}" y="{y(n.L)+5}" fill="#fff" font-size="14" text-anchor="middle" font-weight="bold">{LAB[n.t]}</text>')
        if layer[0].L % 7 == 0:
            s.append(f'<line x1="20" y1="{y(layer[0].L)+34}" x2="{W-20}" y2="{y(layer[0].L)+34}" stroke="#3a3748" stroke-dasharray="4 4"/>')
        s.append(f'<text x="14" y="{y(layer[0].L)+5}" fill="#8a879a" font-size="11">{layer[0].L}</text>')
    lx = 300
    for i, k in enumerate(["弱", "三", "强", "精", "B", "?", "商"]):
        s.append(f'<circle cx="{lx}" cy="{H-230+i*22}" r="7" fill="{COL[k]}"/><text x="{lx+14}" y="{H-226+i*22}" fill="#cfcce0" font-size="12">{NAME[k]}</text>')
    s.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(s))


def trace_path(layers, policy, seed):
    rng = random.Random(77 + seed)
    opts, out = layers[0], []
    while opts:
        hpf = 0.9
        n = choose(policy, opts, hpf, 90, rng)
        out.append(n)
        opts = n.ups
    return out


# ------------------------------------------------------------------ 主流程

def main():
    runs = 300
    if "--runs" in sys.argv:
        runs = int(sys.argv[sys.argv.index("--runs") + 1])
    if "--svg" in sys.argv:
        m = gen_map(random.Random(3), 21)
        svg_map(m, os.path.join(HERE, "示例地图.svg"), upto=14, path_nodes=trace_path(m, "绕路", 1), title="示例地图（黄线=绕路型走法，前 14 层）")
        return

    print("## 0. 地图结构统计（5000 张图，40 层）\n")
    cnt = {k: 0 for k in MEAT}
    nn = nl = 0
    boss_side = []
    p12 = []
    for i in range(2000):
        m = gen_map(random.Random(i), 40)
        for layer in m:
            nl += 1
            for n in layer:
                cnt[n.t] += 1
                nn += 1
        tot, saf = map_stats(m, 12)
        p12.append((tot, saf))
        boss_side.append(sum(1 for n in m[6] if n.t != "B"))
    md([(NAME[k], f"{cnt[k] / nn:.1%}") for k in ("弱", "三", "强", "问" if False else "?", "商", "精", "B")], ["节点类型", "占全部节点"])
    print(f"平均每层 {nn / nl:.2f} 个节点；Boss 层（第 7 层）平均有 {statistics.mean(boss_side):.2f} 个非 Boss 节点可绕。")
    print(f"到第 12 层共有路线 {statistics.mean(t for t, _ in p12):.0f} 条（中位 {statistics.median(t for t, _ in p12):.0f}），其中完全不碰精英 / Boss 的 {statistics.mean(s for _, s in p12):.0f} 条（中位 {statistics.median(s for _, s in p12):.0f}）。\n")

    print("## 1. 路线风格 × 整局体力（怪物生命 ×1.0 = 当前 game.py；倒下全丢；进房间扣 3 点体力，组长 11-30 已定）\n")
    rows, store = [], {}
    for st in ST:
        for pol in POLICIES:
            r = batch(pol, runs, stamina=st)
            store[(st, pol)] = r
            s = summ(r)
            rows.append((st, pol, f"{s['layers']:.1f}", f"{s['meat']:.0f}", f"{s['p10']:.0f}~{s['p50']:.0f}~{s['p90']:.0f}", f"{s['spice']:.0f}",
                         f"{s['dead']:.0%}", f"{s['stam']:.0%}", f"{s['home']:.0%}", f"{s['boss_seen']:.0%}/{s['boss_won']:.0%}", f"{s['elites']:.1f}",
                         f"{s['ge154']:.0%}", f"{s['ge210']:.0%}", f"{s['ge280']:.0%}", f"{s['items']:.2f}"))
    md(rows, ["体力", "路线", "平均走几层", "带回肉均值", "肉 P10~P50~P90", "调料均值", "倒下", "体力见底", "主动回店", "碰到 / 打赢 Boss",
              "打赢精英数", "肉≥154", "肉≥210", "肉≥280", "特殊/稀有件"])
    print("『旧直线』= 一层一个固定怪的 7 层循环（弱 弱 弱 三 强 精 B），同一引擎、同样的深度系数，只是不能选路。\n")

    print("## 2. 怪物生命 ×0.7（numeric-sim 的调参建议）下，体力 100\n")
    rows = []
    for pol in POLICIES:
        s = summ(batch(pol, runs, stamina=100, hp_mult=0.7))
        rows.append((pol, f"{s['layers']:.1f}", f"{s['meat']:.0f}", f"{s['p10']:.0f}~{s['p50']:.0f}~{s['p90']:.0f}", f"{s['dead']:.0%}", f"{s['boss_won']:.0%}", f"{s['ge154']:.0%}", f"{s['ge210']:.0%}"))
    md(rows, ["路线", "平均走几层", "带回肉均值", "肉 P10~P50~P90", "倒下", "打赢 Boss", "肉≥154", "肉≥210"])

    print("## 3. 倒下后带回多少（体力 100，生命 ×1.0）\n")
    rows = []
    for keep in (0.0, 0.5, 1.0):
        row = [f"{keep:.0%}"]
        for pol in ("绕路", "均衡", "贪婪"):
            s = summ(batch(pol, runs, stamina=100, death_keep=keep))
            row.append(f"{s['meat']:.0f}（倒下 {s['dead']:.0%}）")
        rows.append(row)
    md(rows, ["倒下带回", "绕路", "均衡", "贪婪"])

    print("## 4. 进房间扣体力（组长已定 3；对照 0 / 6）× 路线（体力 100）\n")
    rows = []
    for rc in (0, 3, 6):
        row = [rc]
        for pol in ("绕路", "均衡", "贪婪"):
            s = summ(batch(pol, runs, stamina=100, room_cost=rc))
            row.append(f"{s['layers']:.1f} 层 / {s['meat']:.0f} 肉")
        rows.append(row)
    md(rows, ["每个节点扣体力", "绕路", "均衡", "贪婪"])

    print("## 5. 每类节点的真实代价（体力 100，机器人『稳』，只统计打到的节点；起手卡组之外有奖励牌）\n")
    cost = {}
    with quiet():
        for pol in ("绕路", "均衡", "贪婪"):
            pass
    rows = []
    for t in ("弱", "三", "强", "精", "B"):
        hp, stc, win, n = [], [], [], 0
        with quiet():
            for sd in range(runs):
                random.seed(sd)
                game.RUN_STAMINA = 10 ** 6
                sim._state["hp"] = 1.0
                p = game.Player(1)
                for _ in range(6):               # 模拟已经拿到 6 张奖励牌（走了约 6 层）
                    sim.reward(p, "稳")
                wave = {"弱": random.choice(["敌怪1", "敌怪2", "敌怪3"])}.get(t) or WAVE[t]
                en = game.make_enemies(wave)
                st0, hp0 = p.stamina, p.hp
                game.battle(p, en, "x", sim.make_policy("稳"))
                win.append(p.hp > 0 and not en)
                hp.append(hp0 - max(0, p.hp))
                stc.append(st0 - p.stamina)
        rows.append((NAME[t], f"{MEAT[t]}/{SPICE[t]}", f"{statistics.mean(stc):.1f}", f"{statistics.mean(hp):.1f}", f"{sum(win) / len(win):.0%}",
                     f"{MEAT[t] / max(1, statistics.mean(stc)):.1f}", f"{MEAT[t] / max(1, statistics.mean(hp)):.1f}"))
    md(rows, ["节点", "掉肉/调料(1~7层)", "平均耗体力", "平均掉血(50 血)", "打赢率(已有 6 张奖励牌)", "每点体力换肉", "每点血换肉"])
    print("（问号 / 商店不打架，不耗体力和血，除非『进房间扣体力』上线。）\n")

    print("## 6. 接入 52 周经营：体力固定在某一档 × 供给来源（口径同 PR #6 主情形：均价 150￥、灶台先行、第 1 月 +2、之后 +8、建设度 +5/月；房间消耗 3）\n")
    seeds = 150
    pools_all = {f"{st}_{pol}": pools_from(store[(st, pol)]) for st in ST for pol in ("绕路", "均衡", "贪婪")}
    rows = []
    for lab, sup in (("【旧】7 层周期 180 肉固定", Supply("old", 7)),
                     ("【旧】PR #6：最深 14 层、必定打到、不倒", Supply("old", 14))):
        rows.append((lab, *econ_sum(econ_mc(seeds, sup))))
    for st in ST:
        for pol in ("绕路", "均衡"):
            rows.append((f"体力 {st} · 一直{pol}", *econ_sum(econ_mc(seeds, Supply("pool", f"{st}_{pol}", pools_all)))))
        rows.append((f"体力 {st} · 按需求挑", *econ_sum(econ_mc(seeds, Supply("adaptive", [f"{st}_绕路", f"{st}_均衡", f"{st}_贪婪"], pools_all)))))
    md(rows, ECON_HEAD)

    print("## 7. 体力升级（100→130→160→200→250，价 3/6/12/20 万）：边买边玩的 52 周，及价格敏感性\n")
    rows = []
    for lab, mul in (("价格 ×0（免费，上限）", 0), ("价格 ×0.5", 0.5), ("**组长定价 ×1**", 1), ("价格 ×1.5", 1.5), ("价格 ×2", 2)):
        pr = [x * mul for x in STAM_PRICE]
        M = econ_mc(seeds, Supply("dyn", None, pools_all), stam_prices=pr)
        wk = [[x for x in m[-1]["slw"]] for m in M]
        lv = statistics.mean(m[-1]["slv"] for m in M)
        when = []
        for i in range(4):
            got = [w[i] for w in wk if len(w) > i]
            when.append(f"{statistics.median(got):.0f}" if len(got) > len(wk) / 2 else "—")
        rows.append((lab, f"{lv:.1f}/4", " / ".join(when), *econ_sum(M)))
    md(rows, ["体力升级价格", "52 周末已买档数", "第几周买到（中位）1/2/3/4 档", *ECON_HEAD[1:]])
    print("改价 / 改起点的几种方案（边买边玩，同上口径）：\n")
    rows = []
    for lab, pr, s0 in (("组长：起点 100，价 3/6/12/20", STAM_PRICE, 0),
                        ("首档降到 1 万：1/6/12/20", [10000, 60000, 120000, 200000], 0),
                        ("整体降一半：1.5/3/6/10", [x / 2 for x in STAM_PRICE], 0),
                        ("起点直接给 130，之后 6/12/20（去掉 3 万档）", [0, 60000, 120000, 200000], 1),
                        ("起点给 160，之后 12/20（去掉 3、6 万档）", [0, 0, 120000, 200000], 2)):
        M = econ_mc(seeds, Supply("dyn", None, pools_all), stam_prices=pr, slv0=s0)
        wk = [m[-1]["slw"] for m in M]
        when = []
        for i in range(4 - s0):
            got = [w[i] for w in wk if len(w) > i]
            when.append(f"{statistics.median(got):.0f}" if len(got) > len(wk) / 2 else "—")
        rows.append((lab, " / ".join(when), *econ_sum(M)))
    md(rows, ["方案", "第几周买到（中位，依次每档）", *ECON_HEAD[1:]])
    print("体力升级的单档边际：固定体力档之间 52 周收入的差（第 6 节）÷ 该档价格，就是回本的粗略倍数。\n")
    rows = []
    prev = None
    for i, st in enumerate(ST):
        M = econ_mc(seeds, Supply("adaptive", [f"{st}_绕路", f"{st}_均衡", f"{st}_贪婪"], pools_all))
        rev = statistics.mean(sum(r["rev"] for r in x) for x in M)
        pw = statistics.mean(x[6]["rep"] for x in M)
        rows.append((st, f"{rev / 1e4:.0f}", "—" if prev is None else f"{(rev - prev) / 1e4:+.0f}", "—" if i == 0 else f"{STAM_PRICE[i - 1] / 1e4:.0f}", f"{pw:.0f}"))
        prev = rev
    md(rows, ["体力档", "52 周收入(万)", "比上一档多(万)", "该档价格(万)", "第 7 月末风评"])

    print("## 8. 一个例子：同一张图上三种走法（画图用，第 1~14 层）\n")
    m = gen_map(random.Random(3), 21)
    for pol in ("绕路", "均衡", "贪婪"):
        pth = trace_path(m, pol, 1)[:14]
        print(f"- {pol}：" + " → ".join(NAME[n.t] if n.t != "弱" else "弱怪" for n in pth))
    print()
    svg_map(m, os.path.join(HERE, "示例地图.svg"), upto=14, path_nodes=trace_path(m, "绕路", 1), title="示例地图（黄线=绕路型走法，前 14 层）")


if __name__ == "__main__":
    main()
