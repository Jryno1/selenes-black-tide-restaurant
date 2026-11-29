# -*- coding: utf-8 -*-
"""
月目标验证（对应 docs/10-design/验证需求.md，2026-11-29）：52 周，按『系统-月目标.md』逐月考核。

新规则（照文档）：
  [v3 11-30] 掉落按层数递增（肉 1~7 层 25/层、8~14 层 35、15+ 层 45；调料 8 / 11 / 14）；月目标改成「当月涨幅」（W1 +2，之后 +8，到风评 80 为止）；
             收入目标 = 理论 × 0.7（6.8 / 8.4 / 8.1 / 8.0 / 8.0 / 8.0 万）；菜园每位每周 1 个蔬菜 A，500 位封顶（蔬菜需求 = 座位×风评×0.175）。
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
REV_T = [68000, 84000, 81000, 80000, 80000, 80000]
CHEAP = {"菜园", "地窖", "商店"}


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


def run(rng, meat=180, spice=56, price=100, new_wage=6000, orders=(1, 2), seek=False,
        w1_goal=2, rep_goal=8, build_goal=5, rev_scale=1.0, order_meat=5, perfect=False, stove_first=False, penalty=True, p_clear=1.0, seats_route=True, veg_gate=True):
    owned, fam = set(), {"菜园": 0, "地窖": 0, "商店": 0, "座位": 0, "灶台": 0, "厨房": 0, "炼金": 0, "防御": 0}
    cash, rep = 3000.0, 30.0
    st_meat, st_veg, st_sp = 0.0, 150.0, 0.0
    seats, build = 30, 0
    strikes, warned, last_fail, scandal = 0, False, False, 0
    months, buys, lim = [], [], dict(meat=0, veg=0, kit=0, dem=0, spice=0)
    m_rev = 0.0
    m_start = 30.0
    depths = []
    for w in range(52):
        slots = 300 + 50 * fam["菜园"]
        cap_store = 500 + 100 * fam["地窖"]
        if isinstance(meat, tuple):          # ("auto", 最深层数)：玩家按下周需求挑层数
            want = 1.1 * (seats * rep / 100 * 2.5 * 7 + (52.5 if w >= 3 else 0)) - st_meat
            dep = next((d for d in range(5, meat[1] + 1) if meat_d(d) >= want), meat[1])
            if rng.random() > p_clear:
                drop, sp_drop = 0, 0
            else:
                drop, sp_drop = meat_d(dep), spice_d(dep)
            depths.append(dep)
        else:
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
            if f == "灶台":
                need = STOVE_CAP[min(1 + fam['灶台'], 5) - 1] * (1 + 0.2 * fam['厨房']) - load + 6000 / 7 / price
                if seats * rep / 100 * 2.5 < need:
                    continue
            if f == "座位" and not seats_route:
                continue
            if f == "座位" and veg_gate and (40 if name == "桌子" else seats + 40) * max(rep, 35) * 0.175 > slots * 0.95:
                continue    # 菜园产能跟不上新座位 × 风评（蔬菜需求 = 座位 × 风评 × 0.175），先不买座位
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
            gain = rep - m_start
            tgt = w1_goal if m == 0 else (rep_goal if m <= 6 else None)   # 当月要涨多少
            rt = REV_T[m] * rev_scale if m < len(REV_T) else None
            ok_r = tgt is None or gain >= tgt
            ok_b = build >= build_goal * (m + 1)
            ok_v = rt is None or m_rev >= rt
            ok = ok_r and ok_b and ok_v
            gap = (tgt - gain) if tgt is not None else 0
            row = dict(m=m + 1, rep=rep, gain=gain, tgt=tgt, build=build, rev=m_rev, rt=rt, ok_r=ok_r, ok_b=ok_b, ok_v=ok_v, ok=ok, cash=cash, pen=0)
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
            m_start = rep
            row['depth'] = statistics.mean(depths[-4:]) if depths else 0
            months.append(row)
            m_rev = 0.0
    return months, buys, lim


def mc(seeds, **kw):
    R = [run(random.Random(i), **kw) for i in range(seeds)]
    return [r[0] for r in R], [r[1] for r in R], [r[2] for r in R]


def table(M):
    rows = []
    f = lambda v: "—" if v is None else f"{v:.0%}"
    for m in range(13):
        c = [x[m] for x in M]
        n = len(c)
        pr = sum(x["ok_r"] for x in c) / n if c[0]["tgt"] is not None else None
        pb = sum(x["ok_b"] for x in c) / n
        pv = sum(x["ok_v"] for x in c) / n if c[0]["rt"] else None
        pa = sum(x["ok"] for x in c) / n
        rows.append((m + 1, f(pr), f(pb), f(pv), f(pa),
                     f"{statistics.mean(x['gain'] for x in c):+.1f}" + (f"/+{c[0]['tgt']}" if c[0]["tgt"] is not None else ""),
                     f"{statistics.mean(x['rep'] for x in c):.0f}",
                     f"{statistics.mean(x['depth'] for x in c):.1f}",
                     f"{statistics.mean(x['build'] for x in c):.0f}/{5*(m+1)}",
                     f"{statistics.mean(x['rev'] for x in c)/1e4:.1f}" + (f"/{c[0]['rt']/1e4:.1f}" if c[0]["rt"] else ""),
                     f(sum(x["pen"] > 0 for x in c) / n)))
    md(rows, ["月", "风评达标", "建设度达标", "收入达标", "三项全过", "月涨幅/目标", "月末风评", "平均打几层", "建设度/目标", "月收入/目标(万)", "被罚"])


def summary(M):
    n = len(M)
    return (f"{statistics.mean(sum(r['ok_r'] for r in x[:7]) for x in M):.1f}/7",
            f"{statistics.mean(sum(r['ok_b'] for r in x) for x in M):.1f}/13",
            f"{statistics.mean(sum(r['ok_v'] for r in x[:6]) for x in M):.1f}/6",
            f"{statistics.mean(sum(r['ok'] for r in x) for x in M):.1f}/13",
            f"{statistics.mean(sum(r['pen'] > 0 for r in x) for x in M):.1f}",
            f"{statistics.mean(x[6]['rep'] for x in M):.0f}",
            f"{statistics.mean(sum(r['rev'] for r in x) for x in M)/1e4:.0f}",
            f"{statistics.mean(x[-1]['cash'] for x in M)/1e4:.1f}",
            f"{statistics.mean(x[-1]['build'] for x in M):.0f}")


SUM_HEAD = ["情形", "风评达标月数(前7)", "建设度达标月数", "收入达标月数(前6)", "三项全过月数", "被罚月数", "第7月末风评", "52周收入(万)", "第52周现金(万)", "建设度终值"]


def main():
    seeds = 200
    if "--seeds" in sys.argv:
        seeds = int(sys.argv[sys.argv.index("--seeds") + 1])
    base = dict(price=150, stove_first=True, meat=("auto", 14))

    print("## 0. 掉落表（照 W1数值清单.md 11-29 改版）\n")
    md([(d, meat_d(d), spice_d(d)) for d in (5, 7, 9, 10, 12, 14, 15, 18)], ["打到第几层", "带回肉", "带回调料"])
    print("每周肉需求 = 座位 × 风评 × 0.175（普通菜）+ 52.5（特殊单菜 B，1.5 个/天 × 5 份 × 7）；蔬菜需求同样是 座位 × 风评 × 0.175。\n")
    rows = []
    for seats in (30, 40, 80):
        rows.append((seats, *(f"{seats*r*0.175:.0f}" for r in (32, 40, 48, 56, 64, 72, 80)), f"{meat_d(10)}" if False else ""))
    md([r[:-1] for r in rows], ["座位", "风评32", "40", "48", "56", "64", "72", "80"])
    print("对照：打 10 层 285 肉、12 层 420 肉（文档 §六 的数）。30 座风评 80 要 420 肉 + 52.5，12 层刚好不够；40 座要 560 + 52.5，需要 14 层（~567）以上。\n")

    print("## 1. 第 1 个月（W1，无特殊单）实际涨幅，对照目标 +2\n")
    rows = []
    for name, kw in (("按预计需求备菜", {}), ("完美备菜", dict(perfect=True))):
        M, _, _ = mc(seeds, **base, **kw)
        gains = [x[0]["gain"] for x in M]
        rows.append((name, f"{statistics.mean(gains):+.2f}", f"{statistics.median(gains):+.2f}",
                     *(f"{sum(g >= t for g in gains)/len(gains):.0%}" for t in (1, 2, 3, 4))))
    md(rows, ["备菜方式", "W1 涨幅均值", "中位数", "≥+1", "≥+2", "≥+3", "≥+4"])

    print("## 2. 主情形逐月：掉落递增、玩家按需求挑层数（最深 14 层）、均价 150￥、灶台先行\n")
    M, B, lim = mc(seeds, **base)
    table(M)
    print("每月达标明细见上。13 个月里：" + " / ".join(f"{k}{v}" for k, v in zip(["风评", "建设度", "收入", "全过", "被罚", "第7月风评", "收入万", "现金万", "建设度终值"], summary(M))) + "。\n")
    tot = {k: statistics.mean(l[k] for l in lim) for k in lim[0]}
    ss = sum(tot.values()) - tot["spice"]
    print("每天卡在哪（52×7 天）：" + " ".join(f"{k}{tot[k]/ss:.0%}" for k in ("meat", "veg", "kit", "dem")) + f"；调料不够接单 {tot['spice']:.0f} 次。\n")

    print("## 3. 横向对比（其余同主情形）\n")
    rows = []
    for lab, kw in (("主情形（最深 14 层，均价 150）", {}), ("均价 100￥", dict(price=100)), ("均价 200￥", dict(price=200)),
                    ("最深只到 7 层（旧 180 肉）", dict(meat=("auto", 7))), ("最深 10 层", dict(meat=("auto", 10))), ("最深 12 层", dict(meat=("auto", 12))),
                    ("最深 20 层", dict(meat=("auto", 20))),
                    ("主情形 + 完美备菜", dict(perfect=True)),
                    ("主情形 + 打不过的概率 10%（倒了全丢）", dict(p_clear=0.9)), ("主情形 + 打不过的概率 20%", dict(p_clear=0.8)),
                    ("只留 30 座（不买桌子/楼层）", dict(seats_route=False)),
                    ("盲买座位（不看菜园产能，按厨房门槛买）", dict(veg_gate=False)),
                    ("灶台照文档顺序（不先行）", dict(stove_first=False))):
        M, _, _ = mc(seeds, **{**base, **kw})
        rows.append((lab, *summary(M)))
    md(rows, SUM_HEAD)

    print("## 4. 风评月目标敏感性（主情形）\n")
    rows = []
    for lab, kw in (("W1 +2，之后 +8（文档）", {}), ("W1 +2，之后 +6", dict(rep_goal=6)), ("W1 +2，之后 +7", dict(rep_goal=7)), ("W1 +2，之后 +10", dict(rep_goal=10)), ("W1 +3，之后 +8", dict(w1_goal=3))):
        M, _, _ = mc(seeds, **{**base, **kw})
        rows.append((lab, *summary(M)))
    md(rows, SUM_HEAD)

    print("## 5. 收入余量敏感性（主情形；理论值 ×k，文档 = 0.7）\n")
    rows = []
    for k in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
        M, _, _ = mc(seeds, **base, rev_scale=k / 0.7)
        rows.append((f"×{k:.1f}（余量 {1-k:.0%}）", *summary(M)))
    md(rows, SUM_HEAD)

    print("## 6. 建设度每月要求敏感性（主情形）\n")
    rows = []
    for g in (3, 4, 5, 6, 7):
        M, _, _ = mc(seeds, **base, build_goal=g)
        rows.append((f"+{g}/月", *summary(M)))
    md(rows, SUM_HEAD)

    print("## 7. 去掉惩罚后每月风评净涨幅（主情形；看目标本身够不够得着）\n")
    rows = []
    for lab, kw in (("按预计备菜", {}), ("完美备菜", dict(perfect=True))):
        M, _, _ = mc(seeds, **base, penalty=False, **kw)
        r = [statistics.mean(x[m]["gain"] for x in M) for m in range(7)]
        ok = [sum(x[m]["gain"] >= (2 if m == 0 else 8) for x in M) / len(M) for m in range(7)]
        rows.append((lab, *(f"{v:+.1f}（{o:.0%}）" for v, o in zip(r, ok))))
    md(rows, ["备菜", "第1月", "第2月", "第3月", "第4月", "第5月", "第6月", "第7月"])
    print("括号里是该月涨幅达到目标（W1 +2，其后 +8）的占比。\n")

    print("## 8. 收入目标该定多少（主情形，均价 150￥；对照文档 ×0.7 的 6.8 / 8.4 / 8.1 / 8.0 / 8.0 / 8.0 万）\n")
    M, _, _ = mc(seeds, **base)
    rows = []
    for m in range(8):
        v = sorted(x[m]["rev"] for x in M)
        q = lambda a: v[int(a * (len(v) - 1))]
        rows.append((m + 1, f"{statistics.mean(v)/1e4:.1f}", f"{q(0.1)/1e4:.1f}", f"{q(0.5)/1e4:.1f}", f"{0.7*statistics.mean(v)/1e4:.1f}", f"{0.7*q(0.1)/1e4:.1f}",
                     (f"{REV_T[m]/1e4:.1f}" if m < 6 else "—")))
    md(rows, ["月", "月收入均值(万)", "最差 10% 的局", "中位数", "均值×0.7", "最差10%×0.7", "文档目标"])
    print("均价 100￥ 时同一张表：\n")
    M, _, _ = mc(seeds, **{**base, "price": 100})
    rows = []
    for m in range(8):
        v = sorted(x[m]["rev"] for x in M)
        rows.append((m + 1, f"{statistics.mean(v)/1e4:.1f}", f"{v[int(0.1*(len(v)-1))]/1e4:.1f}", f"{0.7*statistics.mean(v)/1e4:.1f}"))
    md(rows, ["月", "月收入均值(万)", "最差 10% 的局", "均值×0.7"])


if __name__ == "__main__":
    main()
