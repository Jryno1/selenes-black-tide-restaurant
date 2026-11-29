# -*- coding: utf-8 -*-
"""
月目标验证（对应 docs/10-design/验证需求.md，2026-11-29）：52 周，按『系统-月目标.md』逐月考核。

新规则（照文档）：
  · 特殊单：第 1 个月（前 4 周）不出；第 2 个月起每天 50% 一个 / 50% 两个；每个 +0.15 风评 + 1000￥，要 5 份菜 B
  · 调料：按节点固定发，一局 56 份；肉 180（一周一局）
  · 月 = 4 周；考核：风评 ≥ 33/41/49/57/65/73/80、建设度累计 ≥ 5×月、月收入 ≥ 5.5/7/8/9.5/11/12 万
  · 惩罚：第一次不达标只警告；之后每次风评 −5；连续两次或缺口 ≥ 4 分 → 丑闻 1 周（来客 −30%）
我加的假设（文档没写，报告里逐条标）：
  · 『W1』= 第 1 个月（前 4 周），文档月目标表里 W1 末 = 第 4 周末；特殊单从第 5 周开始
  · 5 份菜 B = 5 肉 + 5 蔬菜 + 5 调料 + 250min 厨房（每份 50min）；订单的 1000￥ 当作整单收入（不再另算 5×300）
  · 特殊单优先于普通菜（玩家想要风评）；食材/调料/厨房不够就接不了，没有额外惩罚
  · 『不达标』= 三项（风评、建设度、收入）任一项没达到；收入按『毛收入』算
  · 建设度点数按文档：桌子 5、楼层 10、灶台 10、菜园 3、地窖 2、商店 3、厨房 3/4 级各 15
  · 买法沿用 PR #4 的新顺序和门槛（灶台在地窖 3 之后）；『灶台先行』版：灶台 1 排在所有项最前面（需求够就先攒钱买）
  · 其余假设同 升级模拟.py（菜园每位每周 1 个蔬菜 A、新楼层每层 +40 座、新厨师 6000/周）
用法：python 月目标模拟.py --seeds 200
"""
import importlib.util
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("up", os.path.join(HERE, "升级模拟.py"))
up = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(up)
Q, STOVE_CAP, K, S0, load, md = up.Q, up.STOVE_CAP, up.K, up.S0, up.load, up.md

PTS = {"桌子": 5, "新楼层": 10, "灶台": 10, "菜园": 3, "地窖": 2, "商店": 3, "厨房3级": 15, "厨房4级": 15}
REP_T = [33, 41, 49, 57, 65, 73, 80]
REV_T = [55000, 70000, 80000, 95000, 110000, 120000]
CHEAP = {"菜园", "地窖", "商店"}


def pts(name):
    if name.startswith("新楼层"):
        return PTS["新楼层"]
    if name.startswith("灶台"):
        return PTS["灶台"]
    for k in ("菜园", "地窖", "商店"):
        if name.startswith(k):
            return PTS[k]
    return PTS.get(name, 0)


def run(rng, meat=180, spice=56, price=100, new_wage=6000, orders=(1, 2), seek=False,
        w1_goal=3, rep_goal=8, build_goal=5, rev_scale=1.0, order_meat=5, perfect=False, stove_first=False, penalty=True):
    owned, fam = set(), {"菜园": 0, "地窖": 0, "商店": 0, "座位": 0, "灶台": 0, "厨房": 0, "炼金": 0, "防御": 0}
    cash, rep = 3000.0, 30.0
    st_meat, st_veg, st_sp = 0.0, 150.0, 0.0
    seats, build = 30, 0
    strikes, warned, last_fail, scandal = 0, False, False, 0
    months, buys, lim = [], [], dict(meat=0, veg=0, kit=0, dem=0, spice=0)
    m_rev = 0.0
    rep_goal_abs = 30.0
    for w in range(52):
        slots = 300 + 50 * fam["菜园"]
        cap_store = 500 + 100 * fam["地窖"]
        drop = 10 ** 6 if meat is None else (meat if not isinstance(meat, list) else rng.choice(meat))
        sp_drop = spice * (drop / 180 if isinstance(meat, list) else 1) if meat is not None else spice
        st_meat = min(10 ** 6 if meat is None else cap_store, st_meat + drop)
        st_sp += sp_drop
        if w > 0:
            st_veg = min(cap_store, st_veg + slots)
        stoves = 1 + fam["灶台"]
        kit_cap = STOVE_CAP[min(stoves, 5) - 1] * (1 + 0.2 * fam["厨房"])
        wage = 2000 + new_wage * fam["灶台"]
        rev = 0.0
        mult = 0.7 if scandal > 0 else 1.0
        for d in range(7):
            guests = seats * rep / 100 * mult
            dem = int(guests * rng.uniform(2, 3))
            exp = dem if perfect else int(guests * 2.5)
            n_ord = 0
            if w >= 4 and orders:
                n_ord = rng.choice(orders)
            kit_min = kit_cap * 30
            done = 0
            for _ in range(n_ord):
                if st_meat >= order_meat and st_veg >= 5 and st_sp >= 5 and kit_min >= 250:
                    st_meat -= order_meat; st_veg -= 5; st_sp -= 5; kit_min -= 250; done += 1
                else:
                    if st_sp < 5:
                        lim["spice"] += 1
            make = min(exp, kit_min // 30, st_meat, st_veg)
            if make < exp:
                mm = min(("meat", st_meat), ("veg", st_veg), ("kit", kit_min // 30), key=lambda x: x[1])[0]
                lim[mm] += 1
            else:
                lim["dem"] += 1
            make = int(make)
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
        # 买升级
        ap = 13
        load = 1.5 * 250 / 30 if (orders and w + 2 >= 4) else 0.0   # 特殊单占掉的厨房（折合菜 A 份数），下月起
        QQ = ([x for x in Q if x[0] == '灶台1'] + [x for x in Q if x[0] != '灶台1']) if stove_first else Q
        for name, f, p, a in QQ:
            if name in owned or a > ap:
                continue
            fi = [x for x in Q if x[1] == f]
            if any(x[0] not in owned for x in fi[:fi.index((name, f, p, a))]):
                continue
            behind = seek and build < build_goal * ((w + 1) // 4 + 1)
            cheap = (f in CHEAP) or name == "桌子"
            if f == "灶台":
                need = STOVE_CAP[min(1 + fam['灶台'], 5) - 1] * (1 + 0.2 * fam['厨房']) - load + 6000 / 7 / price
                if seats * rep / 100 * 2.5 < need:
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
            buys.append((w + 1, name))
            if f == "座位":
                seats = 40 if name == "桌子" else seats + 40
        # 月结
        if (w + 1) % 4 == 0:
            m = (w + 1) // 4 - 1
            if m == 0:
                tgt = 30 + w1_goal
            elif m <= 6:
                tgt = min(80, REP_T[m] - 8 + rep_goal)  # 默认 rep_goal=8 时即文档表
                tgt = max(tgt, 0)
            else:
                tgt = None
            # 目标按累计：W1 +w1_goal，之后每月 +rep_goal，封顶 80
            if m >= 1 and m <= 6:
                tgt = min(80, 30 + w1_goal + rep_goal * m)
            rt = REV_T[m] * rev_scale if m < len(REV_T) else None
            ok_r = tgt is None or rep >= tgt
            ok_b = build >= build_goal * (m + 1)
            ok_v = rt is None or m_rev >= rt
            ok = ok_r and ok_b and ok_v
            gap = (tgt - rep) if tgt else 0
            row = dict(m=m + 1, rep=rep, tgt=tgt, build=build, rev=m_rev, rt=rt, ok_r=ok_r, ok_b=ok_b, ok_v=ok_v, ok=ok, cash=cash, pen=0)
            if not ok and penalty:
                if not warned:
                    warned = True
                else:
                    rep = max(0.0, rep - 5)
                    row["pen"] = 1
                    if last_fail or gap >= 4:
                        scandal = 1
                        row["pen"] = 2
            last_fail = not ok
            months.append(row)
            m_rev = 0.0
    return months, buys, lim


def mc(seeds, **kw):
    R = [run(random.Random(i), **kw) for i in range(seeds)]
    return [r[0] for r in R], [r[1] for r in R], [r[2] for r in R]


def table(M, extra=False):
    rows = []
    for m in range(13):
        c = [x[m] for x in M]
        n = len(c)
        pr = sum(x["ok_r"] for x in c) / n if c[0]["tgt"] else None
        pb = sum(x["ok_b"] for x in c) / n
        pv = sum(x["ok_v"] for x in c) / n if c[0]["rt"] else None
        pa = sum(x["ok"] for x in c) / n
        f = lambda v: "—" if v is None else f"{v:.0%}"
        rows.append((m + 1, f(pr), f(pb), f(pv), f"{pa:.0%}",
                     f"{statistics.mean(x['rep'] for x in c):.0f}" + (f"/{c[0]['tgt']}" if c[0]["tgt"] else ""),
                     f"{statistics.mean(x['build'] for x in c):.0f}/{5*(m+1)}",
                     f"{statistics.mean(x['rev'] for x in c)/1e4:.1f}" + (f"/{c[0]['rt']/1e4:.1f}" if c[0]["rt"] else ""),
                     f"{sum(x['pen']>0 for x in c)/n:.0%}"))
    md(rows, ["月", "风评达标", "建设度达标", "收入达标", "三项全过", "月末风评/目标", "建设度/目标", "月收入/目标(万)", "被罚"])


def main():
    seeds = 200
    if "--seeds" in sys.argv:
        seeds = int(sys.argv[sys.argv.index("--seeds") + 1])
    d07 = load("肉鸽掉落分布-调参.json")
    d10 = load("肉鸽掉落分布.json")

    print("## 0. 第 1 个月（W1，无特殊单）实际涨幅，对照文档的 +4.2 / 目标 +3\n")
    print("文档：第 1 个月月产 4.2（做满 0.15×28）。下面是前 28 天风评实际涨幅（不扣罚）；『完美备菜』= 当天做多少就是当天需求：\n")
    rows = []
    for name, kw in (("肉 180 / 调料 56，按预计需求备菜", {}), ("肉 180 / 调料 56，完美备菜", dict(perfect=True)), ("肉鸽真实分布×0.7", dict(meat=d07["稳"] if d07 else 180)), ("肉鸽真实分布（现版）", dict(meat=d10["稳"] if d10 else 180))):
        M, _, _ = mc(seeds, **kw)
        gains = [x[0]["rep"] - 30 for x in M]
        rows.append((name, f"{statistics.mean(gains):+.2f}", f"{statistics.median(gains):+.2f}",
                     *(f"{sum(g >= t for g in gains)/len(gains):.0%}" for t in (2, 3, 4, 8))))
    md(rows, ["肉鸽供给", "W1 风评涨幅均值", "中位数", "≥+2 概率", "≥+3 概率", "≥+4 概率", "≥+8 概率"])

    d7 = d07["稳"] if d07 else 180
    cfgs = [("A. 文档设定（肉 180、调料 56 每周固定；特殊单菜 B 每份吃 1 肉），均价 100￥，灶台照文档顺序", dict()),
            ("B. 同 A，均价 150￥", dict(price=150)),
            ("C. 同 B，但灶台 1 先行（特殊单一出现就先买灶台）", dict(price=150, stove_first=True)),
            ("D. 同 C，且特殊单的肉不算（对照：文档 §六 的肉账只算了菜 A）", dict(price=150, stove_first=True, order_meat=0)),
            ("E. 同 D，且完美备菜（做多少 = 当天需求）= 文档月产 10.5 的理论口径", dict(price=150, stove_first=True, order_meat=0, perfect=True)),
            ("F. 同 C，均价 200￥", dict(price=200, stove_first=True)),
            ("G. 同 C，肉鸽真实分布×0.7（调料按肉比例）", dict(price=150, stove_first=True, meat=d7))]
    sec = 1
    for title, kw in cfgs:
        print(f"## {sec}. 月目标逐月：{title}\n")
        M, B, lim = mc(seeds, **kw)
        table(M)
        first = lambda pred: statistics.median([next((r["m"] for r in x if pred(r)), 14) for x in M])
        print(f"第一个没全过的月（中位）：第 {first(lambda r: not r['ok']):.0f} 月；"
              f"13 个月里全过的月数均值 {statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}；"
              f"被罚（扣分 / 丑闻）月数均值 {statistics.mean(sum(r['pen']>0 for r in x) for x in M):.1f}；"
              f"52 周总收入 {statistics.mean(sum(r['rev'] for r in x) for x in M)/1e4:.0f} 万，第 52 周现金 {statistics.mean(x[-1]['cash'] for x in M)/1e4:.1f} 万；"
              f"建设度终值 {statistics.mean(x[-1]['build'] for x in M):.0f}/134。\n")
        tot = {k: statistics.mean(l[k] for l in lim) for k in lim[0]}
        s = sum(tot.values()) - tot["spice"]
        print("每天卡在哪（52×7 天里）：" + " ".join(f"{k}{tot[k]/s:.0%}" for k in ("meat", "veg", "kit", "dem")) + f"；调料不够接单 {tot['spice']:.0f} 次/52 周。\n")
        sec += 1

    print(f"## {sec}. 肉从哪里卡住的：每周肉量 × 风评（解析）——一周需要多少肉\n")
    print("需肉/周 = 座位 × 风评 ÷ 100 × 2.5 份/人 × 7（普通菜 A，1 肉/份）；特殊单另加 1.5 个/天 × 5 肉 × 7 = 52.5/周。**肉鸽一周 180**。\n")
    rows = []
    for seats in (30, 40, 80, 120, 160):
        rows.append((seats, *(f"{seats*r/100*2.5*7:.0f}" + (" ✗" if seats*r/100*2.5*7 + 52.5 > 180 else "") for r in (33, 41, 49, 57, 65, 73, 80))))
    md(rows, ["座位", "风评33(W1)", "41", "49", "57", "65", "73", "80"])
    print("✗ = 加上特殊单的 52.5 肉后超过一周 180。反过来：180 肉/周（扣掉特殊单 52.5 后剩 127.5）在 30 座最多撑到风评约 24，40 座约 18。\n")
    sec += 1

    print(f"## {sec}. 去掉惩罚后，每月风评净涨幅（均价 150￥，灶台先行）——看 +8 本身够不够得着\n")
    print("按预计需求备菜 = 玩家按平均需求（2.5 份/人）备菜，需求随机 2~3 份/人；完美备菜 = 恰好做当天需求。文档的 10.5/月 是后者且不扣暴毙。\n")
    rows = []
    for lab, kw in (("肉不限 + 按预计备菜", dict(meat=None)), ("肉不限 + 完美备菜", dict(meat=None, perfect=True)),
                    ("肉不限 + 完美备菜 + 特殊单不占厨房（上限）", dict(meat=None, perfect=True)),
                    ("肉 180 + 按预计备菜", dict()), ("肉 180 + 完美备菜", dict(perfect=True))):
        M, _, _ = mc(seeds, price=150, stove_first=True, penalty=False, **kw)
        g = []
        for x in M:
            prev = 30.0
            for r in x[:7]:
                g.append((r["m"], r["rep"] - prev)); prev = r["rep"]
        by = lambda m: [v for mm, v in g if mm == m]
        g2 = [v for mm, v in g if mm >= 2]
        rows.append((lab, f"{statistics.mean(by(1)):+.1f}", f"{statistics.mean(by(2)):+.1f}", f"{statistics.mean(by(4)):+.1f}",
                     f"{statistics.mean(by(6)):+.1f}", f"{sum(v >= 8 for v in g2)/len(g2):.0%}", f"{sum(v >= 3 for v in by(1))/len(by(1)):.0%}"))
    md(rows[:2] + rows[3:], ["情形", "第1月涨", "第2月", "第4月", "第6月", "第2~7月里涨幅≥8 的占比", "第1月涨幅≥3 的占比"])
    sec += 1

    print(f"## {sec}. 每周肉量扫描（均价 150￥，灶台先行，特殊单吃肉）\n")
    rows = []
    for lab, mv in (("180（文档）", 180), ("250", 250), ("350", 350), ("500", 500), ("700", 700), ("不限", None)):
        M, _, _ = mc(seeds, price=150, stove_first=True, meat=mv)
        rows.append((lab, f"{statistics.mean(sum(r['ok_r'] for r in x[:7]) for x in M):.1f}/7",
                     f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13",
                     f"{statistics.mean(sum(r['pen']>0 for r in x) for x in M):.1f}",
                     f"{statistics.mean(x[6]['rep'] for x in M):.0f}/80", f"{statistics.mean(x[-1]['rep'] for x in M):.0f}",
                     f"{statistics.mean(x[-1]['build'] for x in M):.0f}"))
    md(rows, ["肉/周", "前 7 个月风评达标月数", "三项全过月数", "被罚月数", "第 7 月风评/80", "第 52 周风评", "建设度终值"])
    sec += 1

    print(f"## {sec}. 敏感性：风评目标（W1 +3 / +2；其后 +8 / +6 / +10），灶台先行 + 均价 150￥\n")
    rows = []
    for lab, kw in (("文档：+3，之后 +8", {}), ("+2，之后 +8", dict(w1_goal=2)), ("+3，之后 +6", dict(rep_goal=6)), ("+3，之后 +10", dict(rep_goal=10)), ("W1 也 +8", dict(w1_goal=8))):
        M, _, _ = mc(seeds, price=150, stove_first=True, **kw)
        rows.append((lab, f"{statistics.mean(sum(r['ok_r'] for r in x[:7]) for x in M):.1f}/7",
                     f"{sum(x[0]['ok_r'] for x in M)/len(M):.0%}", f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13",
                     f"{statistics.mean(sum(r['pen']>0 for r in x) for x in M):.1f}"))
    md(rows, ["风评目标", "前 7 个月风评达标月数", "W1 达标率", "三项全过月数", "被罚月数"])
    sec += 1

    print(f"## {sec}. 敏感性：建设度每月要求（均价 150￥，灶台先行）\n")
    rows = []
    for g in (3, 4, 5, 6):
        M, _, _ = mc(seeds, price=150, stove_first=True, build_goal=g)
        rows.append((f"+{g}/月", f"{statistics.mean(sum(r['ok_b'] for r in x) for x in M):.1f}/13",
                     f"{statistics.mean(x[-1]['build'] for x in M):.0f}", f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13"))
    md(rows, ["建设度要求", "建设度达标月数", "第 52 周建设度", "三项全过月数"])
    sec += 1

    print(f"## {sec}. 敏感性：收入目标留的余量（理论值 ×0.8 = 文档；这里把目标整体缩放，均价 150￥，灶台先行）\n")
    rows = []
    for sc in (0.7, 0.8 / 0.8, 1.2, 1.5):
        M, _, _ = mc(seeds, price=150, stove_first=True, rev_scale=sc)
        rows.append((f"目标 ×{sc:.1f}", f"{statistics.mean(sum(r['ok_v'] for r in x[:6]) for x in M):.1f}/6",
                     f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13"))
    md(rows, ["收入目标缩放", "前 6 个月收入达标月数", "三项全过月数"])


if __name__ == "__main__":
    main()
