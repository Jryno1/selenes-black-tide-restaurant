# -*- coding: utf-8 -*-
"""
复核组长 12-05 的「餐厅商店 + 炼金工坊」演示参数对 52 周经营的影响。

经营模型 = ../map-design/大地图模拟.py 的 run_econ（196 万基准就是它跑的），这里复制一份再加：
  · W1 保底（不足 154 补到 154）开关
  · 商店买肉 / 调料（不耗行动力、每周限购），W1 可否周中先买商店 1 级
  · 商店 2 级「市井行情单」：需求预测区间缩窄
  · 商店 3 级「精英稀有材料」15,000￥、每周 1 件
  · 炼金工坊拆两档（6 万 + 2 精英材料 / 14 万 + 3 Boss 道具，建设度 +8 / +12）
  · 材料账：精英稀有材料 / Boss 特殊道具 的产出与消耗

组长消息里没写的数（肉价、调料价、限购量、行情单价、工坊行动力……）全部是参数，用 ASSUME_* 或扫描标出，
等 Mizuki-77/方案-商店与炼金工坊.md 推上来后换成她的原数重跑。

用法：
  python 商店工坊复核模拟.py                 用仓库当前的 game.py
  python 商店工坊复核模拟.py --game 路径     换一版 game.py（比如 196 万基准用的 f07da61 版）
  python 商店工坊复核模拟.py --runs 300 --seeds 150
"""
import importlib.util
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[1:]


def _arg(name, default):
    return type(default)(ARGS[ARGS.index(name) + 1]) if name in ARGS else default


GAME_OVERRIDE = _arg("--game", "")
RUNS = _arg("--runs", 300)
SEEDS = _arg("--seeds", 150)

# 换 game.py：肉鸽模拟.py 写死了路径，这里在加载时把它重定向
if GAME_OVERRIDE:
    _orig_spec = importlib.util.spec_from_file_location

    def _spec(name, path, *a, **k):
        if str(path).endswith(os.path.join("角色1", "game.py")):
            path = os.path.abspath(GAME_OVERRIDE)
        return _orig_spec(name, path, *a, **k)
    importlib.util.spec_from_file_location = _spec

_p = os.path.join(HERE, "..", "map-design", "大地图模拟.py")
_s = importlib.util.spec_from_file_location("bigmap", _p)
M = importlib.util.module_from_spec(_s)
_s.loader.exec_module(M)
if GAME_OVERRIDE:
    importlib.util.spec_from_file_location = _orig_spec

Q0, STOVE_CAP, K, S0 = M.Q, M.STOVE_CAP, M.K, M.S0
PRICE = 150                    # 成品菜 A 单价：沿用 run_econ 的 150（W1 清单写的是 100，见报告）

# ------------------------------------------------------------------ 组长消息里有的数
SHOP_LV_PRICE = (10000, 25000, 60000)    # 已在 Q 里
RARE_PRICE, RARE_WEEKLY = 15000, 1       # 商店 3 级：精英稀有材料 15,000￥，周限 1 件
WS1 = ("工坊1", "炼金", 60000)            # +2 精英稀有材料，建设度 +8
WS2 = ("工坊2", "炼金", 140000)           # +3 Boss 特殊道具，建设度 +12
WS_MATS = {"工坊1": (2, 0), "工坊2": (0, 3)}
WS_PTS = {"工坊1": 8, "工坊2": 12}

# ------------------------------------------------------------------ 消息里没有的数（假设）
ASSUME_WS_AP = 1                         # 工坊每档行动力（原来整座 2 点，拆两档各 1）
ASSUME_VEG_PRICE = 60                    # 商店蔬菜单价（消息没给；只影响 B 节花费）
ASSUME_KITCHEN_MATS = {"厨房3级": (2, 0), "厨房4级": (0, 4)}   # 系统-升级.md 的 ×2 / ×4，按「中阶=精英、顶级=Boss」分层


def pools(runs, st_list):
    """每档体力 × 三种路线风格的一局结果：(带回肉, 调料, 层数, 精英材料, Boss 道具, 冒险肉, 是否倒下)"""
    out = {}
    with M.quiet():
        for st in st_list:
            for pol in ("绕路", "均衡", "贪婪"):
                rs = M.batch(pol, runs, stamina=st)
                rows = []
                for r in rs:
                    keep = r["meat"] / r["at_risk"] if r["at_risk"] else (0.0 if r["cause"] == "倒下" else 1.0)
                    rows.append((r["meat"], r["spice"], r["layers"], r["elites"] * keep, 2 * r["boss_won"] * keep,
                                 r["at_risk"], r["cause"] == "倒下"))
                out[f"{st}_{pol}"] = rows
    return out


def draw(rng, P, st_list, lvl, need):
    names = [f"{st_list[lvl]}_{x}" for x in ("绕路", "均衡", "贪婪")]
    for name in names:
        if statistics.mean(x[0] for x in P[name]) >= need or name == names[-1]:
            return rng.choice(P[name])


def build_Q(split_ws):
    if not split_ws:
        return list(Q0)
    q = [x for x in Q0 if x[0] != "炼金工坊"]
    i = [x[0] for x in q].index("商店2") + 1          # 「前移到中期」：工坊 1 级放在中档商店 2 级之后
    q.insert(i, (*WS1, ASSUME_WS_AP))
    j = [x[0] for x in q].index("灶台2") + 1          # 工坊 2 级放在灶台 2 档之后（中期末）
    q.insert(j, (*WS2, ASSUME_WS_AP))
    return q


def pts(name):
    return WS_PTS.get(name) or M.pts(name)


def run(rng, P, guarantee=False, shop=None, w1_mid=False, sheet=None, split_ws=False, gate=False, buy_rare=False,
        st_list=None, stam_prices=None):
    """shop = dict(meat=单价, meat_lim=周限, spice=单价, spice_lim=周限) 或 None（商店只花钱不卖东西，同基准）
       sheet = 预测区间缩到原来的几成（0.75 / 0.25），从商店 2 级起每天用；None 不用"""
    st_list = st_list or M.ST
    stam_prices = M.STAM_PRICE if stam_prices is None else stam_prices
    Q = build_Q(split_ws)
    owned, fam = set(), {"菜园": 0, "地窖": 0, "商店": 0, "座位": 0, "灶台": 0, "厨房": 0, "炼金": 0, "防御": 0}
    cash, rep = 3000.0, 30.0
    st_meat, st_veg, st_sp = 0.0, 150.0, 0.0
    seats, build = 30, 0
    warned, last_fail, scandal = False, False, 0
    months, m_rev, m_start = [], 0.0, 30.0
    slv = 0
    rare = special = 0.0
    got_rare = got_special = 0.0
    log = dict(meat_bought=0.0, spice_bought=0.0, shop_spend=0.0, rare_bought=0, w1_short=0, w1_rep=0.0,
               short_days=0, ws_week=[None, None], scandal_weeks=0, deaths=0, death_meat=0.0, orders=0, orders_missed=0,
               miss_spice=0, sheet_days=0, veg_bought=0.0, w1_lack=0, w1_shop_day=None, w1_cash=[])
    for w in range(52):
        slots = 300 + 50 * fam["菜园"]
        cap_store = 500 + 100 * fam["地窖"]
        want = 1.1 * (seats * rep / 100 * 2.5 * 7 + (52.5 if w >= 3 else 0)) - st_meat
        r = draw(rng, P, st_list, slv, want)
        drop, sp_drop = r[0], r[1]
        if guarantee and w == 0:
            drop = max(drop, 154)
        rare += r[3]; special += r[4]; got_rare += r[3]; got_special += r[4]
        if r[6]:
            log["deaths"] += 1; log["death_meat"] += r[5]
        st_meat = min(cap_store, st_meat + drop)
        st_sp += sp_drop
        if w > 0:
            st_veg = min(cap_store, st_veg + slots)
        kit_cap = STOVE_CAP[min(1 + fam["灶台"], 5) - 1] * (1 + 0.2 * fam["厨房"])
        wage = 2000 + 6000 * fam["灶台"]
        rev, mult = 0.0, (0.7 if scandal > 0 else 1.0)
        if scandal > 0:
            log["scandal_weeks"] += 1
        meat_left = shop["meat_lim"] if shop else 0
        sp_left = shop["spice_lim"] if shop else 0
        veg_left = shop.get("veg_lim", 0) if shop else 0
        for d in range(7):
            # W1 周中买商店 1 级（假设：营业日结束后就能买，花 1 点行动力，钱够 1 万）
            if shop and w1_mid and w == 0 and fam["商店"] == 0 and cash + rev >= SHOP_LV_PRICE[0]:
                cash -= SHOP_LV_PRICE[0]; owned.add("商店1"); fam["商店"] = 1; build += M.pts("商店1")
                log["shop_spend"] += SHOP_LV_PRICE[0]; log["w1_shop_day"] = d + 1
            guests = seats * rep / 100 * mult
            ratio = rng.uniform(2, 3)
            dem = int(guests * ratio)
            if w == 0:
                log["w1_cash"].append(cash + rev)
            if sheet and fam["商店"] >= 2:
                wd = sheet
                log["sheet_days"] += 1
                lo = max(2.0, min(3.0 - wd, ratio - rng.uniform(0, wd)))
                exp = int(guests * (lo + wd / 2))
            else:
                exp = int(guests * 2.5)
            n_ord = rng.choice((1, 2)) if w >= 4 else 0
            kit_min, done = kit_cap * 30, 0
            for _ in range(n_ord):
                log["orders"] += 1
                if shop and fam["商店"] >= 1 and st_sp < 5 and sp_left > 0:
                    b = min(sp_left, 5 - st_sp)
                    st_sp += b; sp_left -= b; cash -= b * shop["spice"]
                    log["spice_bought"] += b; log["shop_spend"] += b * shop["spice"]
                if st_meat >= 5 and st_veg >= 5 and st_sp >= 5 and kit_min >= 250:
                    st_meat -= 5; st_veg -= 5; st_sp -= 5; kit_min -= 250; done += 1
                else:
                    log["orders_missed"] += 1
                    if st_sp < 5 and st_meat >= 5 and st_veg >= 5 and kit_min >= 250:
                        log["miss_spice"] += 1
            plan0 = int(min(exp, kit_min // 30))
            if shop and fam["商店"] >= 1 and st_veg < plan0 and veg_left > 0:
                b = min(veg_left, plan0 - st_veg)
                st_veg += b; veg_left -= b; cash -= b * shop["veg"]
                log["veg_bought"] += b; log["shop_spend"] += b * shop["veg"]
            plan = int(min(plan0, st_veg))
            if shop and fam["商店"] >= 1 and st_meat < plan and meat_left > 0:
                b = min(meat_left, plan - st_meat)
                st_meat += b; meat_left -= b; cash -= b * shop["meat"]
                log["meat_bought"] += b; log["shop_spend"] += b * shop["meat"]
            make = int(min(plan, st_meat))
            if make < min(exp, kit_min // 30):
                log["short_days"] += 1
                if w == 0:
                    log["w1_short"] += 1
                    log["w1_lack"] += min(exp, kit_min // 30) - make
            st_meat -= make; st_veg -= make
            served = min(make, dem)
            s = 1.0 if dem == 0 else served / dem
            rev += served * PRICE + done * 1000
            dr = K * (s - S0) + 0.15 * done
            if make > 0 and rng.random() < 0.05:
                dr -= 0.3
            rep = max(0.0, min(100.0, rep + dr))
        if w == 0:
            log["w1_rep"] = rep
        scandal = max(0, scandal - 1)
        cash += rev - wage
        m_rev += rev
        ap = 13
        load = 1.5 * 250 / 30 if w + 2 >= 4 else 0.0
        if slv < len(stam_prices) and cash - stam_prices[slv] >= wage and ap >= 1:
            cash -= stam_prices[slv]; ap -= 1; slv += 1
        # 商店 3 级买精英稀有材料：只在下一件要材料的东西缺精英材料时买
        if buy_rare and gate and fam["商店"] >= 3:
            nxt = next((x for x in Q if x[0] not in owned and (x[0] in WS_MATS or x[0] in ASSUME_KITCHEN_MATS)), None)
            if nxt:
                need_r = (WS_MATS.get(nxt[0]) or ASSUME_KITCHEN_MATS.get(nxt[0]))[0]
                if rare < need_r and cash - RARE_PRICE >= wage + nxt[2] * 0.5:
                    cash -= RARE_PRICE; rare += 1; log["rare_bought"] += 1; log["shop_spend"] += RARE_PRICE
        QQ = [x for x in Q if x[0] == "灶台1"] + [x for x in Q if x[0] != "灶台1"]
        for name, f, p, a in QQ:
            if name in owned or a > ap:
                continue
            fi = [x for x in Q if x[1] == f]
            if any(x[0] not in owned for x in fi[:fi.index((name, f, p, a))]):
                continue
            mats = WS_MATS.get(name) or ASSUME_KITCHEN_MATS.get(name)
            if gate and mats and (rare < mats[0] or special < mats[1]):
                continue
            if f == "灶台":
                need = STOVE_CAP[min(1 + fam["灶台"], 5) - 1] * (1 + 0.2 * fam["厨房"]) - load + 6000 / 7 / PRICE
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
            if gate and mats:
                rare -= mats[0]; special -= mats[1]
            owned.add(name); fam[f] += 1; build += pts(name)
            if name in ("工坊1", "工坊2", "炼金工坊"):
                log["ws_week"][0 if name != "工坊2" else 1] = w + 1
            if f == "座位":
                seats = 40 if name == "桌子" else seats + 40
        if (w + 1) % 4 == 0:
            m = (w + 1) // 4 - 1
            gain = rep - m_start
            tgt = 2 if m == 0 else (8 if m <= 6 else None)
            rt = M.REV_T[m] if m < len(M.REV_T) else None
            ok_r = tgt is None or gain >= tgt
            ok_b = build >= 5 * (m + 1)
            ok_v = rt is None or m_rev >= rt
            ok = ok_r and ok_b and ok_v
            gap = (tgt - gain) if tgt is not None else 0
            row = dict(rep=rep, rev=m_rev, ok_r=ok_r, ok=ok, pen=0)
            if not ok:
                if not warned:
                    warned = True
                else:
                    rep = max(0.0, rep - 5); row["pen"] = 1
                    if last_fail or gap >= 4:
                        scandal = 1; row["pen"] = 2
            last_fail = not ok
            m_start = rep
            months.append(row)
            m_rev = 0.0
    log.update(got_rare=got_rare, got_special=got_special, owned=owned)
    return months, log


def mc(P, **kw):
    return [run(random.Random(i), P, **kw) for i in range(SEEDS)]


def summ(R):
    mean = statistics.mean
    Ms = [m for m, _ in R]
    Ls = [l for _, l in R]
    return dict(
        ok=mean(sum(r["ok"] for r in m) for m in Ms),
        okr=mean(sum(r["ok_r"] for r in m[:7]) for m in Ms),
        rep7=mean(m[6]["rep"] for m in Ms), rep13=mean(m[12]["rep"] for m in Ms),
        inc=mean(sum(r["rev"] for r in m) for m in Ms) / 1e4,
        w1s=mean(l["w1_short"] for l in Ls), w1rep=mean(l["w1_rep"] for l in Ls),
        short=mean(l["short_days"] for l in Ls),
        mb=mean(l["meat_bought"] for l in Ls), sb=mean(l["spice_bought"] for l in Ls),
        spend=mean(l["shop_spend"] for l in Ls) / 1e4, rb=mean(l["rare_bought"] for l in Ls),
        gr=mean(l["got_rare"] for l in Ls), gs=mean(l["got_special"] for l in Ls),
        miss=mean(l["orders_missed"] / max(1, l["orders"]) for l in Ls),
        miss_sp=mean(l["miss_spice"] / max(1, l["orders"]) for l in Ls),
        sheet_days=mean(l["sheet_days"] for l in Ls), w1lack=mean(l["w1_lack"] for l in Ls),
        vb=mean(l["veg_bought"] for l in Ls),
        w1day=_med([l["w1_shop_day"] for l in Ls]),
        w1cash=[mean(l["w1_cash"][d] for l in Ls) for d in range(7)],
        scandal=mean(l["scandal_weeks"] for l in Ls),
        ws1=_med([l["ws_week"][0] for l in Ls]), ws2=_med([l["ws_week"][1] for l in Ls]),
        k3=sum("厨房3级" in l["owned"] for l in Ls) / len(Ls), k4=sum("厨房4级" in l["owned"] for l in Ls) / len(Ls),
        deaths=mean(l["deaths"] for l in Ls), dmeat=mean(l["death_meat"] for l in Ls),
    )


def _med(xs):
    v = [x for x in xs if x]
    return f"{statistics.median(v):.0f}" if len(v) > len(xs) / 2 else "—"


def md(rows, head):
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")
    print()


def main():
    print(f"> game.py：{GAME_OVERRIDE or '仓库当前版（Shadorange/character/角色1/game.py）'}；每格路线 {RUNS} 局、经营 {SEEDS} 个种子\n")
    P = pools(RUNS, M.ST)

    print("## A. 一局带回（体力 × 路线风格）：肉、精英材料、Boss 道具、倒下率\n")
    rows = []
    for st in M.ST:
        for pol in ("绕路", "均衡", "贪婪"):
            X = P[f"{st}_{pol}"]
            rows.append((st, pol, f"{statistics.mean(x[0] for x in X):.0f}", f"{sum(x[0] >= 154 for x in X) / len(X):.0%}",
                         f"{statistics.mean(x[3] for x in X):.2f}", f"{statistics.mean(x[4] for x in X):.2f}",
                         f"{sum(x[6] for x in X) / len(X):.0%}",
                         f"{statistics.mean([x[5] for x in X if x[6]] or [0]):.0f}"))
    md(rows, ["体力", "路线", "平均带回肉", "≥154 的局", "精英材料/局", "Boss 道具/局", "倒下率", "倒下那局本来背着的肉"])

    print("## B. W1 第 7 天：保底 × 商店（周限 40 肉）\n")
    rows = []
    SC = [("无保底、无商店", {}), ("有保底（现行规则）、无商店", dict(guarantee=True))]
    VEG = dict(veg=ASSUME_VEG_PRICE, veg_lim=40)
    SC += [("有保底 + 商店 1 级 W1 周中可买，只买蔬菜 A", dict(guarantee=True, w1_mid=True, shop=dict(meat=0, meat_lim=0, spice=0, spice_lim=0, **VEG))),
           ("有保底 + 商店 1 级只能周末买，只买蔬菜 A", dict(guarantee=True, shop=dict(meat=0, meat_lim=0, spice=0, spice_lim=0, **VEG)))]
    for mp in (180, 300):
        SC += [(f"有保底 + 商店 1 级 W1 周中可买（肉 {mp}）", dict(guarantee=True, w1_mid=True, shop=dict(meat=mp, meat_lim=40, spice=0, spice_lim=0))),
               (f"无保底 + 商店 1 级 W1 周中可买（肉 {mp}）", dict(w1_mid=True, shop=dict(meat=mp, meat_lim=40, spice=0, spice_lim=0))),
               (f"无保底 + 商店只能周末买（肉 {mp}）", dict(shop=dict(meat=mp, meat_lim=40, spice=0, spice_lim=0)))]
    for lab, kw in SC:
        s = summ(mc(P, **kw))
        rows.append((lab, f"{s['w1s']:.2f}", f"{s['w1lack']:.1f}", s["w1day"] if kw.get("w1_mid") else "—", f"{s['w1rep']:.1f}",
                     f"{s['mb']:.0f} / {s['vb']:.0f} / {s['spend']:.1f}" if kw.get("shop") else "—", f"{s['inc']:.0f}", f"{s['inc'] - s['spend']:.0f}", f"{s['ok']:.1f}"))
    md(rows, ["情形", "W1 断粮天数", "W1 少做的份数", "第几天买得起商店 1 级（中位）", "W1 末风评", "52 周买肉 / 买菜 / 商店花费(万)",
              "52 周收入(万)", "收入 − 商店花费(万)", "三项全过/13"])
    s = summ(mc(P, guarantee=True))
    print("W1 每天营业结束时手上的钱（有保底、平均）：" + " / ".join(f"{x:.0f}" for x in s["w1cash"]) + "\n")

    print("## C. 商店买肉：会不会替代肉鸽（有保底；肉价 × 周限扫描）\n")
    base = summ(mc(P, guarantee=True))
    rows = [("基准（商店只花钱不卖货）", "—", "—", f"{base['short']:.1f}", "0", f"{base['inc']:.0f}", f"{base['inc']:.0f}", f"{base['ok']:.1f}", f"{base['rep13']:.0f}")]
    for mp in (150, 180, 225, 300):
        for lim in (20, 40, 9999):
            s = summ(mc(P, guarantee=True, shop=dict(meat=mp, meat_lim=lim, spice=0, spice_lim=0)))
            rows.append((f"肉 {mp}￥" + ("（= 菜 A 价，对照）" if mp == PRICE else ""), "不限" if lim > 999 else lim,
                         f"{s['mb'] / 52:.1f}", f"{s['short']:.1f}", f"{s['spend']:.1f}", f"{s['inc']:.0f}", f"{s['inc'] - s['spend']:.0f}", f"{s['ok']:.1f}", f"{s['rep13']:.0f}"))
    md(rows, ["肉价", "周限", "平均每周买肉", "52 周断粮天数", "商店花费(万)", "52 周收入(万)", "收入 − 商店花费(万)", "三项全过/13", "第13月末风评"])

    print("## D. 前期调料缺口：特殊需求（W5 起每天 1~2 单，每单 5 肉 5 菜 5 调料，赏 1000￥ + 0.15 风评）\n")
    rows = [("不买调料", "—", f"{base['miss']:.0%}", f"{base['miss_sp']:.0%}", "0", f"{base['inc']:.0f}", f"{base['ok']:.1f}")]
    for sp in (60, 100, 200, 400):
        for lim in (10, 9999):
            s = summ(mc(P, guarantee=True, shop=dict(meat=225, meat_lim=0, spice=sp, spice_lim=lim)))
            rows.append((f"调料 {sp}￥", "不限" if lim > 999 else lim, f"{s['miss']:.0%}", f"{s['miss_sp']:.0%}", f"{s['sb'] / 52:.1f}", f"{s['inc']:.0f}", f"{s['ok']:.1f}"))
    md(rows, ["调料价", "周限", "特殊需求没做成的比例", "其中只缺调料", "平均每周买调料", "52 周收入(万)", "三项全过/13"])

    print("## E. 商店 2 级「市井行情单」：需求预测区间缩窄（每天都用，先按免费算毛收益）\n")
    rows = [("不用", f"{base['inc']:.0f}", f"{base['rep7']:.0f}", f"{base['rep13']:.0f}", f"{base['ok']:.1f}", "0", "—")]
    for wd, lab in ((0.75, "区间缩到 75%"), (0.25, "区间缩掉 75%（剩 25%）")):
        s = summ(mc(P, guarantee=True, sheet=wd))
        rows.append((lab, f"{s['inc']:.0f}", f"{s['rep7']:.0f}", f"{s['rep13']:.0f}", f"{s['ok']:.1f}",
                     f"{s['sheet_days']:.0f}", f"{(s['inc'] - base['inc']) * 1e4 / max(1, s['sheet_days']):.0f}"))
    md(rows, ["行情单", "52 周收入(万)", "第7月末风评", "第13月末风评", "三项全过/13", "用了几天", "每天多赚(￥，≈保本价)"])

    print("## F. 炼金工坊拆档 + 材料门槛 + 商店 3 级卖精英材料\n")
    rows = []
    SC = [("基准：工坊整座 20 万，不看材料", dict(guarantee=True)),
          ("拆两档（6 万 / 14 万），不看材料", dict(guarantee=True, split_ws=True)),
          ("拆两档 + 材料门槛（工坊 2 精英 / 3 Boss；厨房 3/4 级 2 精英 / 4 Boss）", dict(guarantee=True, split_ws=True, gate=True)),
          ("同上 + 商店 3 级买精英材料（15,000￥/周 1 件）", dict(guarantee=True, split_ws=True, gate=True, buy_rare=True))]
    for lab, kw in SC:
        s = summ(mc(P, **kw))
        rows.append((lab, f"{s['gr']:.1f} / {s['gs']:.1f}", f"{s['rb']:.1f}", f"{s['ws1']} / {s['ws2']}", f"{s['k3']:.0%} / {s['k4']:.0%}",
                     f"{s['inc']:.0f}", f"{s['ok']:.1f}"))
    md(rows, ["情形", "52 周拿到 精英材料 / Boss 道具", "商店买精英材料(件)", "工坊 1/2 级第几周（中位）", "买到厨房 3 / 4 级", "52 周收入(万)", "三项全过/13"])

    print("## H. 合起来：整套方案对年收入基准的影响（行情单先按免费、工坊不看材料）\n")
    FULL = dict(meat=225, meat_lim=40, spice=200, spice_lim=10, veg=ASSUME_VEG_PRICE, veg_lim=40)
    rows = []
    for lab, kw in (("基准（无保底，196 / 134 万那一行）", {}),
                    ("基准 + W1 保底", dict(guarantee=True)),
                    ("整套：保底 + 商店（肉 225/周 40、菜 60/周 40、调料 200/周 10，W1 周中可买）+ 行情单 75% + 工坊拆档",
                     dict(guarantee=True, w1_mid=True, shop=FULL, sheet=0.75, split_ws=True)),
                    ("同上 + 材料门槛 + 商店买精英材料", dict(guarantee=True, w1_mid=True, shop=FULL, sheet=0.75, split_ws=True, gate=True, buy_rare=True))):
        s = summ(mc(P, **kw))
        rows.append((lab, f"{s['inc']:.0f}", f"{s['inc'] - s['spend']:.0f}", f"{s['ok']:.1f}", f"{s['rep7']:.0f}", f"{s['rep13']:.0f}", f"{s['w1s']:.2f}"))
    md(rows, ["情形", "52 周收入(万)", "收入 − 商店花费(万)", "三项全过/13", "第7月末风评", "第13月末风评", "W1 断粮天数"])

    print("## G. 配方价值的粗估（只算经营侧能量化的）\n")
    s = summ(mc(P, guarantee=True))
    print(f"- 52 周里平均倒下 {s['deaths']:.1f} 次，倒下那几局背着的肉合计约 {s['dmeat']:.0f}："
          f"「倒下保肉脱身符」一张平均值 ≈ {s['dmeat'] / max(s['deaths'], 1e-9):.0f} 肉")
    print(f"- 52 周里平均有 {s['scandal']:.2f} 周处在丑闻（来客 ×0.7）：「澄风香」消一次丑闻 ≈ 挽回一周 30% 来客\n")


if __name__ == "__main__":
    main()
