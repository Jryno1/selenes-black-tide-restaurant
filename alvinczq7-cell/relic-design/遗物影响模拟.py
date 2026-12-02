# 经营遗物对 52 周经济的影响（最坏情况：W1 起一直带着）。用法：python 遗物影响模拟.py [每档路线局数，默认 300]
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
src = src.replace("dr = K * (s - S0) + 0.15 * done", "dr = K * (s - S0) + 0.15 * done + REP_ADD")
src = src.replace("rng.random() < 0.05", "rng.random() < DEATH_P")
src = src.replace("kit_cap = STOVE_CAP[min(1 + fam[\"灶台\"], 5) - 1] * (1 + 0.2 * fam[\"厨房\"])", "kit_cap = STOVE_CAP[min(1 + fam[\"灶台\"], 5) - 1] * (1 + 0.2 * fam[\"厨房\"]) * KIT_MULT")
assert src.count("MEAT_MULT") and src.count("REV_MULT") and src.count("KIT_MULT") and src.count("DEATH_P") and src.count("CASH_ADD")
G = M.__dict__
D = dict(MEAT_MULT=1.0, MEAT_ADD=0, SPICE_ADD=0, ORDER_ADD=0, REV_MULT=1.0, CASH_ADD=0, REP_ADD=0.0, DEATH_P=0.05, KIT_MULT=1.0)
G.update(D); exec(textwrap.dedent(src), G)
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 300
t = time.time(); store = {}
with M.quiet():
    for st in M.ST:
        for pol in ("绕路", "均衡", "贪婪"):
            store[f"{st}_{pol}"] = M.pools_from(M.batch(pol, runs, stamina=st))
print("pools", round(time.time()-t), "s", file=sys.stderr)
def go(label, **kw):
    G.update(D); G.update(kw)
    R = M.econ_mc(150, M.Supply("dyn", None, store, st=M.ST), stam_prices=M.STAM_PRICE)
    s = M.econ_sum(R)
    print(f"| {label} | {s[1]} | {s[3]} | {s[5]} |", flush=True)
print("| 情形 | 三项全过 | 第7月末风评 | 52周收入(万) |\n|---|---|---|---|")
go("基准（不带经营遗物）")
go("带回肉 +5%", MEAT_MULT=1.05)
go("带回肉 +10%", MEAT_MULT=1.10)
go("每局 +10 肉", MEAT_ADD=10)
go("每局 +20 肉", MEAT_ADD=20)
go("每局 +5 调料", SPICE_ADD=5)
go("营业收入 +3%", REV_MULT=1.03)
go("营业收入 +5%", REV_MULT=1.05)
go("特殊需求赏金 +200", ORDER_ADD=200)
go("每周 +2000￥", CASH_ADD=2000)
go("每周 +4000￥", CASH_ADD=4000)
go("风评每天 +0.01", REP_ADD=0.01)
go("风评每天 +0.02", REP_ADD=0.02)
go("暴毙 5%→3%", DEATH_P=0.03)
go("产能 +10%", KIT_MULT=1.10)
