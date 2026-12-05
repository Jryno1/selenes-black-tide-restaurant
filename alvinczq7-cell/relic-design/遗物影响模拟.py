# 经营遗物对 52 周经济的影响（最坏情况：W1 起一直供奉 / 带着）。用法：python 遗物影响模拟.py [每档路线局数，默认 300]
# 套用 ../map-design/大地图模拟.py 的经营模型，只替换掉落 / 收入 / 风评 / 暴毙 / 产能几行。
# 注意：196 万基准对应 PR 10 时（12f1b81）的 Shadorange/character/角色1/game.py；用 12-01 晚推的新版会得到不同基准。
import sys, inspect, random, statistics, importlib.util, textwrap, time
HERE = __import__('os').path.dirname(__import__('os').path.abspath(__file__))
P = __import__('os').path.join(HERE, '..', 'map-design', '大地图模拟.py')
spec = importlib.util.spec_from_file_location("bigmap", P); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
src = inspect.getsource(M.run_econ)
src = src.replace("drop, sp_drop, dep = supply.draw(rng, want, slv)",
                  "drop, sp_drop, dep = supply.draw(rng, want, slv)\n        drop = drop * MEAT_MULT + MEAT_ADD; sp_drop = sp_drop + SPICE_ADD")
src = src.replace("rev += served * price + done * 1000", "rev += (served * price + done * (1000 + ORDER_ADD)) * REV_MULT")
src = src.replace("cash += rev - wage", "rev += CASH_ADD if w > 0 else 0\n        cash += rev - wage")
src = src.replace("dr = K * (s - S0) + 0.15 * done", "dr = K * (s - S0) * (SHORT_MULT if s < S0 else 1.0) + 0.15 * done + REP_ADD")
src = src.replace("rng.random() < 0.05", "rng.random() < DEATH_P")
src = src.replace("kit_cap = STOVE_CAP[min(1 + fam[\"灶台\"], 5) - 1] * (1 + 0.2 * fam[\"厨房\"])", "kit_cap = STOVE_CAP[min(1 + fam[\"灶台\"], 5) - 1] * (1 + 0.2 * fam[\"厨房\"]) * KIT_MULT")
src = src.replace("st_veg = min(cap_store, st_veg + slots)", "st_veg = min(cap_store, st_veg + slots * VEG_MULT)")
assert src.count("VEG_MULT") and src.count("MEAT_MULT") and src.count("REV_MULT") and src.count("KIT_MULT") and src.count("DEATH_P") and src.count("CASH_ADD")
G = M.__dict__
D = dict(MEAT_MULT=1.0, MEAT_ADD=0, SPICE_ADD=0, ORDER_ADD=0, REV_MULT=1.0, CASH_ADD=0, REP_ADD=0.0, SHORT_MULT=1.0, DEATH_P=0.05, KIT_MULT=1.0, VEG_MULT=1.0)
G.update(D); exec(textwrap.dedent(src), G)
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 300
t = time.time(); store = {}
with M.quiet():
    for st in M.ST:
        for pol in ("绕路", "均衡", "贪婪"):
            store[f"{st}_{pol}"] = M.pools_from(M.batch(pol, runs, stamina=st))
print("pools", round(time.time()-t), "s", file=sys.stderr)
def go(label, ekw=None, **kw):
    G.update(D); G.update(kw)
    R = M.econ_mc(150, M.Supply("dyn", None, store, st=M.ST), stam_prices=M.STAM_PRICE, **(ekw or {}))
    s = M.econ_sum(R)
    print(f"| {label} | {s[1]} | {s[3]} | {s[5]} |", flush=True)
print("| 情形 | 三项全过 | 第7月末风评 | 52周收入(万) |\n|---|---|---|---|")
go("基准（不摆遗物）")
# —— 单个（v2 数值）
go("盐罐 肉+5%", MEAT_MULT=1.05)
go("发芽的种子 菜+10%", VEG_MULT=1.1)
go("读心茶叶 v3：缺货扣风评 ×2/3", SHORT_MULT=2/3)
go("（对照）旧读心茶叶上限：完全知道需求，功能已归商店 2 级", ekw=dict(perfect=True))
go("订单夹 +100", ORDER_ADD=100)
go("驱邪铃铛 5→3%", DEATH_P=0.03)
go("旧围裙（上限：产能+5%）", KIT_MULT=1.05)
go("旧账本 每周+1000", CASH_ADD=1000)
go("老招牌碎片 +0.01/天", REP_ADD=0.01)
go("金色餐铃 +2%", REV_MULT=1.02)
go("月光请柬 每天2单", ekw=dict(orders=(2,)))
go("战斗栏：剥皮小刀 每局+10肉", MEAT_ADD=10)
# —— 叠加
go("3个：请柬+订单夹+餐铃", ekw=dict(orders=(2,)), ORDER_ADD=100, REV_MULT=1.02)
go("3个：盐罐+订单夹+围裙", MEAT_MULT=1.05, ORDER_ADD=100, KIT_MULT=1.05)
go("3个：读心茶叶 v3+订单夹+餐铃", SHORT_MULT=2/3, ORDER_ADD=100, REV_MULT=1.02)
go("10个全摆", ekw=dict(orders=(2,)), SHORT_MULT=2/3, MEAT_MULT=1.05, CASH_ADD=1000, VEG_MULT=1.1, ORDER_ADD=100, DEATH_P=0.03, KIT_MULT=1.05, REP_ADD=0.01, REV_MULT=1.02)
