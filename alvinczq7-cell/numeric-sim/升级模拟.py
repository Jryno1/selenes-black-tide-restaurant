# -*- coding: utf-8 -*-
"""
52 周长周期模拟：升级价格表 + 工资 + 现金流（docs/10-design/系统-升级.md v2，2026-11-29）

价格表（万￥）、效果、行动力全部照抄文档。文档没写的我用假设（报告里逐条标）：
  · 新楼层每层 +40 座，从 40 座起：40→80→120→160（文档表里写的是 80→120→160→200，少算了一层）
  · 菜园每位每周产 1 个蔬菜 A（全种 A、一周一熟）；蔬菜 A 是成品菜 A 的唯一蔬菜
  · 肉的来源：不限 / 每周固定 / 肉鸽机器人真实分布（肉鸽掉落分布*.json）
  · 商店、炼金工坊、自动防御、菜园魔法加速：只花钱，不建模它们的效果
  · 稀有材料：假设需要时都有（偏乐观）；高级项行动力按 2 点
  · 灶台 +1 含 1 名新厨师（周薪 6000），厨房 3/4 级各 +20% 产能（加法叠加）
  · 一周 14 行动力，1 点给肉鸽，13 点给升级
  · 成品菜均价 price（只有菜 A = 100￥是已知的）
用法：python 升级模拟.py --seeds 100
"""
import json
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
K, S0 = 1.5, 0.9

# 名称, 家族, 价格(￥), 行动力, 是否需要稀有材料
Q = [
    ("菜园1", "菜园", 8000, 1), ("地窖1", "地窖", 5000, 1), ("商店1", "商店", 10000, 1), ("桌子", "座位", 25000, 1),
    ("灶台1", "灶台", 50000, 2),
    ("菜园2", "菜园", 16000, 1), ("地窖2", "地窖", 10000, 1), ("商店2", "商店", 25000, 1),
    ("菜园3", "菜园", 32000, 1), ("地窖3", "地窖", 20000, 1),
    ("灶台2", "灶台", 90000, 2),
    ("新楼层1", "座位", 150000, 2),
    ("厨房3级", "厨房", 120000, 2), ("菜园4", "菜园", 64000, 1), ("地窖4", "地窖", 40000, 1), ("商店3", "商店", 60000, 1),
    ("灶台3", "灶台", 160000, 2), ("厨房4级", "厨房", 250000, 2), ("炼金工坊", "炼金", 200000, 2),
    ("新楼层2", "座位", 350000, 2), ("灶台4", "灶台", 290000, 2), ("新楼层3", "座位", 700000, 2),
    ("自动防御", "防御", 150000, 2),
]
Q_OLD = list(Q)
_new = [x for x in Q if x[0] != "灶台1"]
_i = [x[0] for x in _new].index("地窖3") + 1
Q = _new[:_i] + [x for x in Q_OLD if x[0] == "灶台1"] + _new[_i:]
TOTAL = sum(p for _, _, p, _ in Q)
STOVE_CAP = [32, 56, 80, 104, 128]


def load(name):
    p = os.path.join(HERE, name)
    return json.load(open(p)) if os.path.exists(p) else None


def run(rng, weeks=52, meat="不限", price=100, new_wage=6000, policy="顺序", gate=True, rep0=30, legacy=False, k=K, rep_bonus=0.0, cash_bonus=0.0):
    owned = set()
    fam = {"菜园": 0, "地窖": 0, "商店": 0, "座位": 0, "灶台": 0, "厨房": 0, "炼金": 0, "防御": 0}
    cash, rep = 3000.0, float(rep0)
    stock_meat, stock_veg = 0.0, 150.0
    seats = 30
    log, buys = [], []
    spent = 0
    lim = dict(meat=0, veg=0, kit=0, dem=0)
    for w in range(weeks):
        slots = 300 + 50 * fam["菜园"]
        cap_store = 500 + 100 * fam["地窖"]
        if meat == "不限":
            drop = 10 ** 6
        elif isinstance(meat, (int, float)):
            drop = meat
        else:
            drop = rng.choice(meat)
        stock_meat = min(cap_store if meat != "不限" else 10 ** 6, stock_meat + drop)
        if w > 0:
            stock_veg = min(cap_store, stock_veg + slots)
        stoves = 1 + fam["灶台"]
        kit_cap = STOVE_CAP[min(stoves, 5) - 1] * (1 + 0.2 * fam["厨房"])
        wage = 2000 + new_wage * fam["灶台"]
        rev = 0.0
        for d in range(7):
            dem = int(seats * rep / 100 * rng.uniform(2, 3))
            exp = int(seats * rep / 100 * 2.5)
            make = min(exp, kit_cap, stock_meat, stock_veg)
            if make < exp:
                m = min(("meat", stock_meat), ("veg", stock_veg), ("kit", kit_cap), key=lambda x: x[1])[0]
                lim[m] += 1
            else:
                lim["dem"] += 1
            make = int(make)
            stock_meat -= make
            stock_veg -= make
            served = min(make, dem)
            s = 1.0 if dem == 0 else served / dem
            rev += served * price
            dr = k * (s - S0) + rep_bonus
            rev += cash_bonus
            if make > 0 and rng.random() < 0.05:
                dr -= 0.3
            rep = max(0.0, min(100.0, rep + dr))
        cash += rev - wage
        # 买升级
        ap = 13
        base_q = Q_OLD if legacy else Q
        tried = base_q if policy == "顺序" else sorted(base_q, key=lambda x: x[2])
        for name, f, p, a in tried:
            if name in owned or a > ap:
                continue
            fam_items = [x for x in Q if x[1] == f]
            if f == "灶台" and gate and not legacy:
                need = STOVE_CAP[min(1 + fam['灶台'], 5) - 1] * (1 + 0.2 * fam['厨房']) + 6000 / 7 / price
                if seats * rep / 100 * 2.5 < need:
                    continue
            if any(x[0] not in owned for x in fam_items[:fam_items.index((name, f, p, a))]):
                continue       # 同类要按档买
            if f == "座位" and gate and not legacy and name != "桌子":
                n_s = 1 + fam["灶台"]
                cap = STOVE_CAP[min(n_s, 5) - 1] * (1 + 0.2 * fam["厨房"])
                nxt = next((x[2] for x in Q if x[1] == "灶台" and x[0] not in owned), 0)
                # 厨房已被当前需求吃到 90% 以上，且买得起『楼层 + 下一个灶台』才扩座位
                if seats * rep / 100 * 2.5 < 0.9 * cap or cash < p + nxt + wage:
                    continue
            if cash - p < wage:
                if policy == "顺序":
                    break
                continue
            cash -= p
            spent += p
            ap -= a
            owned.add(name)
            fam[f] += 1
            buys.append((w + 1, name))
            if f == "座位":
                seats = 40 if name == "桌子" else seats + 40
        log.append(dict(cash=cash, rev=rev, wage=wage, rep=rep, seats=seats, spent=spent, kit=kit_cap, stoves=stoves))
    return log, buys, lim


def mc(seeds, **kw):
    rs = [run(random.Random(i), **kw) for i in range(seeds)]
    L = [r[0] for r in rs]
    return L, [r[1] for r in rs], [r[2] for r in rs]


def md(rows, head):
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")
    print()


def wk(L, w, k):
    return statistics.mean(x[w][k] for x in L)


def agg(L, B=None):
    rev = statistics.mean(sum(x["rev"] for x in l) for l in L)
    wage = statistics.mean(sum(x["wage"] for x in l) for l in L)
    return rev, wage, wk(L, 51, "spent"), wk(L, 51, "cash")


def main():
    seeds = 100
    if "--seeds" in sys.argv:
        seeds = int(sys.argv[sys.argv.index("--seeds") + 1])
    d10 = load("肉鸽掉落分布.json")
    d07 = load("肉鸽掉落分布-调参.json")
    print(f"价格表总价（逐项相加，含 15 万自动防御）：{TOTAL/10000:.1f} 万（文档 283 万）。\n")

    scen = [("肉不限", "不限"), ("肉每周 300", 300)]
    if d07:
        scen.append(("肉鸽真实分布（怪物生命×0.7）", d07["稳"]))
    if d10:
        scen.append(("肉鸽真实分布（当前 game.py）", d10["稳"]))

    print("## 1. 52 周账：新顺序（灶台等需求够再买，楼层后期）+ 新厨师 6000，菜均价 100￥\n")
    rows = []
    for name, m in scen:
        L, B, lim = mc(seeds, meat=m)
        rev, wage, spent, cash = agg(L)
        lm = {k: statistics.mean(l[k] for l in lim) / (52 * 7) for k in lim[0]}
        rows.append((name, f"{rev/1e4:.0f}", f"{wage/1e4:.0f}", f"{spent/1e4:.0f}", f"{spent/TOTAL:.0%}", f"{cash/1e4:.1f}",
                     f"{statistics.mean(len(b) for b in B):.1f}/{len(Q)}", f"{wk(L,51,'rep'):.0f}",
                     f"肉{lm['meat']:.0%} 菜{lm['veg']:.0%} 厨房{lm['kit']:.0%} 需求{lm['dem']:.0%}"))
    md(rows, ["肉供给", "总收入(万)", "总工资(万)", "买了(万)", "占全表", "第52周现金(万)", "买了几项", "风评", "每天卡在哪"])

    print("## 2. 新旧顺序对比（肉不限，均价 100￥）\n")
    rows = []
    for label, kw in (("旧顺序（灶台第 7 周左右、无门槛）", dict(legacy=True)), ("新顺序（灶台等需求≥产能+工资线）", dict())):
        L, B, lim = mc(seeds, meat="不限", **kw)
        rev, wage, spent, cash = agg(L)
        rows.append((label, f"{rev/1e4:.0f}", f"{wage/1e4:.0f}", f"{spent/1e4:.0f}", f"{cash/1e4:.1f}", f"{wk(L,51,'rep'):.0f}"))
    md(rows, ["顺序", "总收入(万)", "总工资(万)", "买了(万)", "第52周现金(万)", "第52周风评"])

    print("## 3. 新厨师工资的影响（肉不限，均价 100￥，新顺序）\n")
    rows = []
    for nw in (2000, 6000):
        L, B, lim = mc(seeds, meat="不限", new_wage=nw)
        rev, wage, spent, cash = agg(L)
        rows.append((nw, f"{rev/1e4:.0f}", f"{wage/1e4:.0f}", f"{spent/1e4:.0f}", f"{cash/1e4:.1f}", f"{statistics.mean(len(b) for b in B):.1f}"))
    md(rows, ["新厨师周薪", "总收入(万)", "总工资(万)", "买了(万)", "第52周现金(万)", "买了几项"])

    print("## 4. 菜均价扫描：52 周能花多少（肉不限 / 肉鸽真实分布×0.7；可支配 = 总收入 − 总工资）\n")
    rows = []
    prices = (100, 125, 150, 175, 200, 250, 300)
    for pr in prices:
        row = [pr]
        for m in ("不限", d07["稳"] if d07 else 300):
            L, B, lim = mc(seeds, meat=m, price=pr)
            rev, wage, spent, cash = agg(L)
            row += [f"{(rev-wage)/1e4:.0f}", f"{spent/1e4:.0f}", f"{min(spent/TOTAL,1):.0%}"]
        rows.append(row)
    md(rows, ["菜均价￥", "不限：可支配(万)", "买了(万)", "占全表", "×0.7：可支配(万)", "买了(万)", "占全表"])

    print("## 5. 反推总价：想让 52 周买到 60%~80%，总价该是多少（肉不限，按『可支配』估）\n")
    rows = []
    for pr in prices:
        L, B, lim = mc(seeds, meat="不限", price=pr)
        rev, wage, spent, cash = agg(L)
        bud = (rev - wage) / 1e4
        rows.append((pr, f"{bud:.0f}", f"{bud/0.8:.0f}", f"{bud/0.7:.0f}", f"{bud/0.6:.0f}", f"{283/(bud/0.7):.1f}"))
    md(rows, ["菜均价￥", "可支配(万)", "买 80% 的总价(万)", "买 70%", "买 60%", "283 万 ÷ 70%总价"])
    print("菜均价与菜 B 占比的关系（A=100￥、B=300￥）：均价 = 100 + 200 × B 占比；150￥ ≈ 25% 的份数是 B，200￥ ≈ 50%。\n")

    print("## 6. 购买节奏（肉不限，新顺序，中位周数）\n")
    L, B, lim = mc(seeds, meat="不限")
    rows = []
    for name, *_ in Q:
        ws = [dict((n, w) for w, n in b).get(name) for b in B]
        got = [x for x in ws if x]
        rows.append((name, f"第{statistics.median(got):.0f}周" if len(got) > len(ws) / 2 else "52周内买不到", f"{len(got)/len(ws):.0%}"))
    md(rows, ["项", "中位购买周", "买到的占比"])

    print("## 7. 现金曲线（万￥）\n")
    rows = []
    for name, m in [scen[0], scen[1]] + ([scen[2]] if len(scen) > 2 else []):
        L, B, lim = mc(seeds, meat=m)
        rows.append((name,) + tuple(f"{wk(L,w,'cash')/1e4:.1f}" for w in (3, 7, 11, 19, 29, 39, 51)))
    md(rows, ["肉供给", "第4周", "第8周", "第12周", "第20周", "第30周", "第40周", "第52周"])

    print("## 8. 周收入 / 周工资（肉不限，新顺序）\n")
    L, B, lim = mc(seeds, meat="不限")
    rows = [(w + 1, f"{wk(L,w,'rev')/1e4:.1f}", f"{wk(L,w,'wage')/1e4:.1f}", f"{wk(L,w,'wage')/wk(L,w,'rev'):.0%}",
             f"{wk(L,w,'stoves'):.1f}", f"{wk(L,w,'kit'):.0f}", f"{wk(L,w,'seats'):.0f}", f"{wk(L,w,'rep'):.0f}")
            for w in (0, 3, 7, 11, 15, 19, 29, 39, 51)]
    md(rows, ["周", "周收入(万)", "周工资(万)", "工资占收入", "灶台", "产能(份/天)", "座位", "风评"])

    print("## 10. 风评涨得快一点，大件才买得到：价格 × 风评加速（肉不限，新顺序，新厨师 6000）\n")
    print("『特殊单每天 1 个』按 +0.15 风评 / 天、+1000￥ 现金溢价算（忽略食材占用）；k 是满足率系数（现在 1.5）。\n")
    rows = []
    for label, kw in (("现状（k=1.5）", {}), ("每天 1 个特殊单", dict(rep_bonus=0.15, cash_bonus=1000 / 7 * 7)),
                      ("k=2.5", dict(k=2.5)), ("k=2.5 + 每天 1 个特殊单", dict(k=2.5, rep_bonus=0.15, cash_bonus=1000))):
        for pr in (100, 150, 200):
            L, B, lim = mc(seeds // 2, meat="不限", price=pr, **kw)
            rev, wage, spent, cash = agg(L)
            first = {}
            for b in B:
                for w_, n in b:
                    if n in ("灶台1", "新楼层1"):
                        first.setdefault(n, []).append(w_)
            fm = lambda n: f"第{statistics.median(first[n]):.0f}周" if n in first and len(first[n]) > len(B) / 2 else "未买"
            rows.append((label, pr, f"{wk(L,51,'rep'):.0f}", f"{rev/1e4:.0f}", f"{spent/1e4:.0f}", f"{spent/TOTAL:.0%}",
                         f"{cash/1e4:.1f}", fm("灶台1"), fm("新楼层1")))
    md(rows, ["风评加速", "菜均价￥", "第52周风评", "总收入(万)", "买了(万)", "占全表", "第52周现金(万)", "灶台1", "新楼层1"])

    print("## 9. 灶台值不值（解析）：每多一个灶台 +24 份/天，新厨师 6000/周\n")
    rows = []
    for i, price in enumerate((50000, 90000, 160000, 290000)):
        base = STOVE_CAP[i]
        for pr in (100, 200):
            net = 24 * 7 * pr - 6000
            rows.append((f"灶台{i+1}（{base}→{STOVE_CAP[i+1]}）", pr, f"{price/1e4:.0f}", f"{base + 6000/7/pr:.0f}",
                         f"{net/1e4:.2f}", f"{price/net:.1f}"))
    md(rows, ["升级", "菜均价￥", "价格(万)", "日需求要≥(份)才不亏工资", "吃满后周净增(万)", "吃满后回本(周)"])


if __name__ == "__main__":
    main()
