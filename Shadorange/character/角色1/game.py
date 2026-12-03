# -*- coding: utf-8 -*-
"""
《Selene's Black Tide Restaurant》· 肉鸽部分 文本试玩原型

用法：
    python game.py            正常开局
    python game.py --seed 42  固定随机种子

原型参数（橙子定的）：
    · 整局体力 100 点，出牌消耗，见底回店
    · 每张卡自带体力费用（1–4 点，见 COSTS 表）
    · 没有回血：打完不会自己回血，血就是一路往下掉
    · 能力牌整场战斗生效，战斗结束清空；打出后进消耗堆（本场不再出现）
    · 消耗堆每场战斗开始时重置，里面的牌全部回到抽牌堆
    · 牌库按 抽牌堆 / 手牌 / 弃牌堆 / 消耗堆 四堆运作
    · 层数无上限，敌怪分布以 7 层为一个循环
    · 卡牌分 白 / 蓝 / 金 三档稀有度，掉落概率随层数倾斜，BOSS 必出金
    · 遗物分 白 / 蓝 / 红 / 金 / 彩 五档；开局 3 个遗物栏，从收藏里挑，对局结束带出

数据来源：docs/00-overview/游戏企划书.md（角色 1 全套卡 + 地图 1 敌怪）
         docs/10-design/characters/角色2-检索展开.md、角色3-骰子.md
未实现：卡牌升级、遗物以外的掉落类型（不影响这一版的骨架验证）
"""

import json
import os
import random
import sys

# 老式 Windows 控制台可能是 GBK 代码页，▶ █ 这类符号编不出来会直接抛
# UnicodeEncodeError 把游戏打断。这里降级成 ? 而不是崩掉。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

# ---------------------------------------------------------------- 参数

RUN_STAMINA = 100        # 整局体力
CARD_COST = 1            # 所有卡牌统一 1 点
START_HP = 50            # 角色 1 初始生命
DRAW_PER_TURN = 6        # 5 张基础 + 角色能力 1 张
MAX_HAND = 10
CYCLE = 7                # 7 层一个循环，层数本身无上限
GOLD_START = 50          # 开局金币

# ---------------------------------------------------------------- 卡库

# ops 是效果指令序列，按顺序执行：
#   ("dmg", n)        单体 n 点，一次
#   ("dmg_all", n)    全体 n 点
#   ("dmg_hand", n)   n 点 × 手牌中攻击牌数（含本张）
#   ("block", n)      获得 n 点格挡
#   ("draw", n)       抽 n 张
#   ("str", n)        力量 +n（永久）
#   ("dex", n)        敏捷 +n（下次防御）
#   ("rage", n)       怒气 +n（加进下一次攻击）
#   ("thorns",)       本回合反弹被格挡的伤害
#   ("double_next",)  下一张牌打两次
#   ("weak_self",)    自身下回合攻击 -50%
#   ("slow_self",)    自身下回合防御 -25%
#   ("flat_penalty", n) 自身下回合攻击 -n
#   ("power", 名称)   获得局内能力（出局清空）

CARDS = {
    # —— 初始卡组 ——
    "打击": {"kind": "攻击", "text": "打 6", "ops": [("dmg", 6)]},
    "防御": {"kind": "技能", "text": "防 5", "ops": [("block", 5)]},
    "重击": {"kind": "攻击", "text": "打 20", "ops": [("dmg", 20)]},

    # —— 可选 · 攻击 ——
    "双重打击": {"kind": "攻击", "text": "打 5×2", "ops": [("dmg", 5), ("dmg", 5)]},
    "盾反": {"kind": "攻击", "text": "打 5 防 5", "ops": [("dmg", 5), ("block", 5)]},
    "迅捷打击": {"kind": "攻击", "text": "打 7 抽 1", "ops": [("dmg", 7), ("draw", 1)]},
    "横劈": {"kind": "攻击", "text": "全体 7", "ops": [("dmg_all", 7)]},
    "全力打击": {"kind": "攻击", "text": "打 25，自身虚弱",
                "ops": [("dmg", 25), ("weak_self",)]},
    "多重打击": {"kind": "攻击", "text": "打 6 × 手牌攻击数",
                "ops": [("dmg_hand", 6)]},

    # —— 可选 · 技能 ——
    "激怒": {"kind": "技能", "text": "怒气 +5", "ops": [("rage", 5)]},
    "凝神": {"kind": "技能", "text": "敏捷 +4", "ops": [("dex", 4)]},
    "疾速": {"kind": "技能", "text": "抽 3", "ops": [("draw", 3)]},
    "招架": {"kind": "技能", "text": "防 8 反弹", "ops": [("block", 8), ("thorns",)]},
    "闪避": {"kind": "技能", "text": "防 6 抽 2", "ops": [("block", 6), ("draw", 2)]},
    "透支": {"kind": "技能", "text": "怒气 +10，下回合打 -3",
             "ops": [("rage", 10), ("flat_penalty", 3)]},
    "双重释放": {"kind": "技能", "text": "下一张牌打两次", "ops": [("double_next",)]},
    "重甲": {"kind": "技能", "text": "防 13，下回合防 -25%",
             "ops": [("block", 13), ("slow_self",)]},
    "锻炼": {"kind": "技能", "text": "力量 +2", "ops": [("str", 2)]},

    # —— 可选 · 能力 ——
    "越战越勇": {"kind": "能力", "text": "每造成 10 伤抽 1", "ops": [("power", "越战越勇")]},
    "省力": {"kind": "能力", "text": "每第 4 张牌免费", "ops": [("power", "省力")]},
    "拉伸": {"kind": "能力", "text": "每造成 5 伤得 1 格挡", "ops": [("power", "拉伸")]},
    "刺伤": {"kind": "能力", "text": "每次伤害施加 1 层流血", "ops": [("power", "刺伤")]},

    # ================= 角色 2 · 检索展开 =================
    # —— 初始 ——
    "歌咏": {"kind": "技能", "owner": 2, "text": "弃牌堆的一张回手",
             "ops": [("pick_discard", 1)]},

    # —— 球 ——（火/冰/风在初始卡组里，不进战斗奖励池）
    "火球": {"kind": "攻击", "owner": 2, "text": "打 10，灼烧 1", "ball": True, "atk": 10,
             "no_reward": True, "ops": [("dmg", 10), ("burn", 1)]},
    "冰球": {"kind": "攻击", "owner": 2, "text": "打 4 防 4", "ball": True, "atk": 4,
             "no_reward": True, "ops": [("dmg", 4), ("block", 4)]},
    "风球": {"kind": "攻击", "owner": 2, "text": "打 6，虚弱 1", "ball": True, "atk": 6,
             "no_reward": True, "ops": [("dmg", 6), ("weak_enemy", 1)]},
    "土球": {"kind": "攻击", "owner": 2, "text": "打 10，弃牌堆加一张复制", "ball": True, "atk": 10,
             "ops": [("dmg", 10), ("copy_self",)]},

    # —— 合成（消耗）——
    "蓝火球": {"kind": "攻击", "owner": 2, "text": "打 15 防 10（消耗）", "exhaust": True,
               "ops": [("dmg", 15), ("block", 10)]},
    "火龙卷": {"kind": "攻击", "owner": 2, "text": "打 20 灼烧 5（消耗）", "exhaust": True,
               "ops": [("dmg", 20), ("burn", 5)]},
    "冰暴": {"kind": "攻击", "owner": 2, "text": "打 12 冻结（消耗）", "exhaust": True,
             "ops": [("dmg", 12), ("freeze",)]},

    # —— 其他攻击 ——
    "杖击": {"kind": "攻击", "owner": 2, "text": "打 8，从抽牌堆选 1 张",
             "ops": [("dmg", 8), ("pick_draw", 1)]},
    "元素打击": {"kind": "攻击", "owner": 2, "text": "手中 3 张球：打 6 + 三球攻击力",
                 "ops": [("elem_strike",)]},

    # —— 技能 ——
    "聚气": {"kind": "技能", "owner": 2, "text": "丢 2 张，从抽牌堆选 2 张",
             "ops": [("discard_choose", 2), ("pick_draw", 2)]},
    "散气": {"kind": "技能", "owner": 2, "text": "消耗手牌 2 张",
             "ops": [("exhaust_choose", 2)]},
    "置换": {"kind": "技能", "owner": 2, "text": "丢 1 张，抽 4", "ops": [("discard_choose", 1), ("draw", 4)]},
    "分解": {"kind": "技能", "owner": 2, "text": "蓝火球/火龙卷/冰暴 拆成两张球",
             "ops": [("decompose",)]},
    "变形": {"kind": "技能", "owner": 2, "text": "把一张球变成指定的另一种球",
             "ops": [("transform",)]},
    "元素风暴": {"kind": "技能", "owner": 2, "text": "抽牌堆与弃牌堆的球全部入手",
                 "ops": [("storm",)]},
    "冰甲": {"kind": "技能", "owner": 2, "text": "防 7；手牌中有冰球时防 14",
             "ops": [("block_ice", 7, 7)]},
    "土墙": {"kind": "技能", "owner": 2, "text": "防 13", "ops": [("block", 13)]},
    "汲取": {"kind": "技能", "owner": 2, "text": "回复 抽牌堆+手牌+弃牌堆里带「球」的卡数 ×2 生命",
             "ops": [("heal_balls", 2)]},

    # —— 能力 ——
    "魔典": {"kind": "能力", "owner": 2, "text": "回合开始随机一张球入手",
             "ops": [("power", "魔典")]},
    "注能": {"kind": "能力", "owner": 2, "text": "蓝火球/火龙卷/冰暴不再消耗",
             "ops": [("power", "注能")]},
    "烈焰": {"kind": "能力", "owner": 2, "text": "灼烧每层每回合扣 4 血",
             "ops": [("power", "烈焰")]},
    "灵魂之力": {"kind": "能力", "owner": 2, "text": "每回合扣 1 血，全体 9 伤",
                 "ops": [("power", "灵魂之力")]},
    "引导": {"kind": "能力", "owner": 2, "text": "回合开始从抽牌堆选 1 张",
             "ops": [("power", "引导")]},

    # ================= 角色 3 · 骰子 =================
    # —— 初始 ——
    "大乐透": {"kind": "攻击", "owner": 3, "no_reward": True,
               "text": "掷骰：奇数则全体 35", "ops": [("dice_lottery", 35)]},

    # —— 攻击 ——
    "强运之踢": {"kind": "攻击", "owner": 3, "text": "掷骰：奇数打 10，偶数防 6",
                 "ops": [("dice_gamble", 10, 6)]},
    "厄运": {"kind": "攻击", "owner": 3, "text": "打 12，丢 1 张手牌",
             "ops": [("dmg", 12), ("discard_choose", 1)]},
    "旋转骰子": {"kind": "攻击", "owner": 3, "text": "掷骰：伤害 = 点数×3",
                 "ops": [("dice_spin", 3)]},
    "水银打击": {"kind": "攻击", "owner": 3, "text": "打 12 抽 1",
                 "ops": [("dmg", 12), ("draw", 1)]},
    "飞盘": {"kind": "攻击", "owner": 3, "text": "打 10，弃牌堆 1 张放回抽牌堆顶",
             "ops": [("dmg", 10), ("discard_to_top",)]},
    "孤注一掷": {"kind": "攻击", "owner": 3, "text": "掷骰：为 6 则全体 你打出牌数×6",
                 "ops": [("dice_allin", 6)]},
    "上上签": {"kind": "攻击", "owner": 3, "text": "打 10（每次入手 +6）",
               "ops": [("upsign",)]},
    "败者咆哮": {"kind": "攻击", "owner": 3, "text": "全体 8 并虚弱 2",
                 "ops": [("dmg_all", 8), ("weak_all", 2)]},

    # —— 技能 ——
    "转运": {"kind": "技能", "owner": 3, "text": "指定下一次掷骰的点数",
             "ops": [("set_next_roll",)]},
    "命运之轮": {"kind": "技能", "owner": 3, "text": "防 8，抽 2，打 8",
                 "ops": [("block", 8), ("draw", 2), ("dmg", 8)]},
    "操纵": {"kind": "技能", "owner": 3, "text": "抽 3，丢 1 张手牌",
             "ops": [("draw", 3), ("discard_choose", 1)]},
    "弃子": {"kind": "技能", "owner": 3, "text": "被丢弃时：获得 12 格挡",
             "ops": [("noop",)]},
    "干扰": {"kind": "技能", "owner": 3, "text": "掷骰：奇数则全体敌人意图失效",
             "ops": [("dice_disrupt",)]},
    "欺骗": {"kind": "技能", "owner": 3, "text": "把一张手牌变成你拥有的另一张牌",
             "ops": [("swap_card",)]},
    "暴涨": {"kind": "技能", "owner": 3, "text": "怒气 +10", "ops": [("rage", 10)]},

    # —— 能力 ——
    "水银之蛇": {"kind": "能力", "owner": 3, "text": "每打出 6 张牌得一次指定骰子",
                 "ops": [("power", "水银之蛇")]},
    "贫疫": {"kind": "能力", "owner": 3, "text": "每次攻击使该敌人力量 -1",
             "ops": [("power", "贫疫")]},
    "金骰": {"kind": "能力", "owner": 3, "text": "每次掷骰对敌人造成 6 伤",
             "ops": [("power", "金骰")]},
    "大吉": {"kind": "能力", "owner": 3, "text": "每次掷骰获得 点数×2 格挡",
             "ops": [("power", "大吉")]},

    # ================= 角色 4 · 弹药 =================
    # —— 初始 ——
    "发射": {"kind": "攻击", "owner": 4, "no_reward": True, "ammo_cost": 1,
             "text": "消耗 1 弹，打 25", "ops": [("dmg", 25)]},
    "装填": {"kind": "技能", "owner": 4, "no_reward": True,
             "text": "获得 2 发弹药", "ops": [("ammo", 2)]},

    # —— 攻击 ——
    "半自动开火": {"kind": "攻击", "owner": 4, "ammo_cost": 1,
                   "text": "打 15，消耗 1 弹后补 1 弹", "ops": [("dmg", 15), ("ammo", 1)]},
    "匍匐射击": {"kind": "攻击", "owner": 4, "ammo_cost": 1,
                 "text": "防 5，打 17（耗 1 弹）", "ops": [("block", 5), ("dmg", 17)]},
    "散射": {"kind": "攻击", "owner": 4, "ammo_cost": 2,
             "text": "全体 16（耗 2 弹）", "ops": [("dmg_all", 16)]},
    "三发射击": {"kind": "攻击", "owner": 4, "ammo_cost": 3,
                 "text": "打 16×3（耗 3 弹）", "ops": [("dmg", 16), ("dmg", 16), ("dmg", 16)]},
    "全力射击": {"kind": "攻击", "owner": 4, "ammo_cost": "all",
                 "text": "消耗全部弹药，每发 15 伤", "ops": [("ammo_all_shot", 15)]},
    "交叉射击": {"kind": "攻击", "owner": 4, "ammo_cost": 1,
                 "text": "打 16 抽 2（耗 1 弹）", "ops": [("dmg", 16), ("draw", 2)]},
    "肘击": {"kind": "攻击", "owner": 4, "text": "打 12，虚弱 1", "ops": [("dmg", 12), ("weak_enemy", 1)]},
    "前刺": {"kind": "攻击", "owner": 4, "text": "打 9，下一张攻击牌 2 倍伤害",
             "ops": [("dmg", 9), ("double_next",)]},
    "手炮": {"kind": "攻击", "owner": 4, "ammo_cost": 1,
             "text": "打 16（每获得 1 弹 +4），耗 1 弹", "ops": [("handcannon", 16, 4)]},
    "击溃": {"kind": "攻击", "owner": 4, "ammo_cost": 1,
             "text": "打 16，流血 5（耗 1 弹）", "ops": [("dmg", 16), ("bleed", 5)]},

    # —— 技能 ——
    "掩体": {"kind": "技能", "owner": 4, "text": "防 10，获得 1 弹",
             "ops": [("block", 10), ("ammo", 1)]},
    "空枪": {"kind": "技能", "owner": 4, "ammo_cost": 1, "text": "防 12（耗 1 弹）",
             "ops": [("block", 12)]},
    "子弹袋": {"kind": "技能", "owner": 4, "text": "获得 3 弹，下回合再 +1 弹",
               "ops": [("ammo", 3), ("ammo_next", 1)]},
    "快速装填": {"kind": "技能", "owner": 4, "text": "获得 2 弹，抽 2",
                 "ops": [("ammo", 2), ("draw", 2)]},
    "瞄准": {"kind": "技能", "owner": 4, "text": "精准 +4", "ops": [("precision", 4)]},
    "上膛": {"kind": "技能", "owner": 4, "text": "精准 +2，抽 2，获得 1 弹",
             "ops": [("precision", 2), ("draw", 2), ("ammo", 1)]},
    "退壳": {"kind": "技能", "owner": 4, "text": "抽 2，弃牌堆 1 张放回抽牌堆顶",
             "ops": [("draw", 2), ("discard_to_top",)]},
    "要害分析": {"kind": "技能", "owner": 4, "text": "这回合对敌人造成 2 倍伤害",
                 "ops": [("dmg_double_turn",)]},
    "前滚翻": {"kind": "技能", "owner": 4, "text": "防 12", "ops": [("block", 12)]},
    "搜寻": {"kind": "技能", "owner": 4, "text": "消耗全部手牌，每张换 1 发弹药",
             "ops": [("search_ammo",)]},
    "换弹": {"kind": "技能", "owner": 4, "ammo_cost": 2, "text": "抽 5（耗 2 弹）",
             "ops": [("draw", 5)]},

    # —— 能力 ——
    "打靶": {"kind": "能力", "owner": 4, "text": "每回合开始精准 +2",
             "ops": [("power", "打靶")]},
    "武器库": {"kind": "能力", "owner": 4, "text": "每回合开始获得 1 发弹药",
               "ops": [("power", "武器库")]},
    "流弹": {"kind": "能力", "owner": 4, "text": "每消耗 1 发弹药，对随机敌人 6 伤",
             "ops": [("power", "流弹")]},
    "整装待发": {"kind": "能力", "owner": 4, "text": "每回合开始塞一张随机耗弹牌进手牌",
                 "ops": [("power", "整装待发")]},

    # ================= 事件特有卡 =================
    # 只从「湖」事件拿到，不进奖励池。
    "漩涡": {"kind": "攻击", "owner": 0, "no_reward": True,
             "text": "打 30，敌人眩晕 1 回合（意图延迟）",
             "ops": [("dmg", 30), ("stun",)]},
}

# 角色表。draw 是每回合抽几张（角色能力已算进去），deck 是初始卡组。
CHARS = {
    1: {"name": "无脑灌伤", "hp": 50, "draw": 6,
        "deck": ["打击"] * 4 + ["防御"] * 4 + ["重击"],
        "ability": "每回合多抽一张牌"},
    2: {"name": "检索展开", "hp": 40, "draw": 5,
        "deck": ["打击"] * 3 + ["防御"] * 3 + ["歌咏", "火球", "冰球", "风球"],
        "ability": "回合结束可以保留一张手牌"},
    3: {"name": "骰子", "hp": 45, "draw": 5,
        "deck": ["打击"] * 5 + ["防御"] * 5 + ["大乐透"],
        "ability": "回合开始时随机一张卡池卡加入手牌"},
    4: {"name": "弹药", "hp": 45, "draw": 5,
        "deck": ["打击"] * 4 + ["防御"] * 4 + ["发射", "装填"],
        "ability": "每场战斗开始时获得 3 发弹药"},
}

# 角色 4 的弹药：消耗弹药的卡（整装待发从这里随机塞牌）
AMMO_CARDS = [c for c, d in CARDS.items() if d.get("ammo_cost")]

# 角色 3 的骰子：点数 1-6，奇数=1/3/5。指定机会来自 转运 与 水银之蛇。
DICE_FACES = (1, 2, 3, 4, 5, 6)
CHAR3_POOL = [c for c in CARDS if CARDS[c].get("owner") == 3 and c != "大乐透"]

# 四种球，以及两两组合生成的牌（同一回合内凑齐就入手，每回合各一次）
BALLS = ("火球", "冰球", "风球", "土球")
COMBOS = [
    ({"火球", "冰球"}, "蓝火球"),
    ({"火球", "风球"}, "火龙卷"),
    ({"冰球", "风球"}, "冰暴"),
]
# 分解表：合成牌 -> 组成它的两张球
DECOMPOSE = {"蓝火球": ("冰球", "火球"), "火龙卷": ("火球", "风球"), "冰暴": ("冰球", "风球")}

STARTER_DECK = CHARS[1]["deck"]

# ---------------------------------------------------------------- 稀有度
# 橙子 2026-11-29 定：白 / 蓝 / 金 三档，越往上越稀有。
# 下面这张表就是全部卡的稀有度；没列到的（打击、防御、重击、歌咏、大乐透、合成牌）
# 都是初始牌或共鸣产物，不进掉落池。
RARITY = {
    # —— 角色 1 · 无脑灌伤 ——
    "双重打击": "白", "盾反": "白", "迅捷打击": "白", "横劈": "白",
    "全力打击": "蓝", "多重打击": "蓝",
    "激怒": "白", "凝神": "白", "疾速": "白", "闪避": "白", "透支": "白",
    "招架": "蓝", "重甲": "蓝", "锻炼": "蓝",
    "双重释放": "金",
    "越战越勇": "蓝", "省力": "金", "拉伸": "金", "刺伤": "金",
    # —— 角色 2 · 检索展开 ——
    "土球": "白", "杖击": "白", "元素打击": "蓝",
    "聚气": "白", "散气": "白", "置换": "蓝", "分解": "蓝", "变形": "蓝",
    "元素风暴": "金",
    "冰甲": "白", "土墙": "白", "汲取": "金",
    "魔典": "蓝", "注能": "金", "烈焰": "蓝", "灵魂之力": "蓝", "引导": "金",
    # —— 角色 3 · 骰子 ——
    "强运之踢": "白", "厄运": "白", "旋转骰子": "白", "水银打击": "白",
    "飞盘": "白", "操纵": "白", "弃子": "白",
    "上上签": "蓝", "败者咆哮": "蓝", "命运之轮": "蓝", "干扰": "蓝",
    "暴涨": "蓝", "金骰": "蓝",
    "孤注一掷": "金", "转运": "金", "欺骗": "金",
    "水银之蛇": "金", "贫疫": "金", "大吉": "金",
    # —— 角色 4 · 弹药 ——
    "半自动开火": "白", "匍匐射击": "白", "散射": "白", "肘击": "白", "击溃": "白",
    "三发射击": "蓝", "交叉射击": "蓝", "前刺": "蓝",
    "全力射击": "金", "手炮": "金",
    "掩体": "白", "空枪": "白",
    "子弹袋": "蓝", "快速装填": "白", "瞄准": "蓝", "退壳": "蓝", "前滚翻": "蓝", "换弹": "蓝",
    "上膛": "金", "要害分析": "金",
    "搜寻": "白",
    "打靶": "蓝", "武器库": "蓝", "流弹": "蓝", "整装待发": "金",
    # —— 事件特有 ——
    "漩涡": "金",
}
for _name, _r in RARITY.items():
    CARDS[_name]["rarity"] = _r

# ---------------------------------------------------------------- 费用
# 橙子 2026-11-29 定：每张卡自带体力费用（1–4 点），不再是统一 1 费。
COSTS = {
    # —— 角色 1 ——
    "打击": 1, "防御": 1, "重击": 4,
    "双重打击": 1, "盾反": 1, "迅捷打击": 1, "横劈": 1,
    "全力打击": 3, "多重打击": 3,
    "激怒": 1, "凝神": 2, "疾速": 1, "招架": 2, "闪避": 1, "透支": 1,
    "双重释放": 2, "重甲": 3, "锻炼": 2,
    "越战越勇": 2, "省力": 2, "拉伸": 2, "刺伤": 3,
    # —— 角色 2 ——
    "歌咏": 1, "火球": 1, "冰球": 1, "风球": 1,
    "蓝火球": 1, "火龙卷": 1, "冰暴": 1,
    "土球": 1, "杖击": 1, "元素打击": 3,
    "聚气": 1, "散气": 1, "置换": 2, "分解": 2, "变形": 1, "元素风暴": 3,
    "冰甲": 1, "土墙": 2, "汲取": 2,
    "魔典": 2, "注能": 2, "烈焰": 2, "灵魂之力": 1, "引导": 2,
    # —— 角色 3 ——
    "大乐透": 4,
    "强运之踢": 1, "厄运": 1, "旋转骰子": 1, "水银打击": 1, "飞盘": 1,
    "孤注一掷": 4, "上上签": 1, "败者咆哮": 2,
    "转运": 3, "命运之轮": 2, "操纵": 1, "弃子": 1, "干扰": 3, "欺骗": 3, "暴涨": 1,
    "水银之蛇": 4, "贫疫": 3, "金骰": 3, "大吉": 3,
    # —— 角色 4 ——
    "发射": 1, "装填": 1,
    "半自动开火": 1, "匍匐射击": 1, "散射": 1, "三发射击": 1, "交叉射击": 1, "肘击": 1,
    "击溃": 1,
    "前刺": 2, "全力射击": 3, "手炮": 3,
    "掩体": 1, "空枪": 1, "子弹袋": 2, "快速装填": 2, "瞄准": 1, "上膛": 2, "退壳": 1,
    "要害分析": 3, "前滚翻": 2, "搜寻": 2, "换弹": 2,
    "打靶": 2, "武器库": 2, "流弹": 2, "整装待发": 3,
    "漩涡": 1,
}
for _name, _c in COSTS.items():
    CARDS[_name]["cost"] = _c


def card_cost(player, name):
    """这张牌现在要花多少体力（「省力」按 25% 向下取整，1 费变免费）"""
    cost = CARDS[name].get("cost", CARD_COST)
    if player is not None and player.has_power("省力"):
        cost = int(cost * 0.75)
    return max(0, cost)


RARITY_MARK = {"白": "▢", "蓝": "◆", "金": "★"}

# 初始牌 / 共鸣产物 / 事件特有牌：永远不进掉落池
NOT_IN_POOL = ("打击", "防御", "重击", "歌咏", "大乐透",
               "火球", "冰球", "风球", "蓝火球", "火龙卷", "冰暴", "漩涡")
for _name in NOT_IN_POOL:
    if _name in CARDS:
        CARDS[_name].setdefault("rarity", "白")
        CARDS[_name]["no_reward"] = True

REWARD_POOL = [c for c in CARDS if c not in NOT_IN_POOL
               and not CARDS[c].get("no_reward")]

# 掉落稀有度：白概率随层数下降，蓝、金随层数上升（每层 +3% / +2%，各自封顶）
LOOT_WHITE_BASE, LOOT_BLUE_BASE, LOOT_GOLD_BASE = 0.80, 0.17, 0.03
LOOT_BLUE_STEP, LOOT_GOLD_STEP = 0.03, 0.02
LOOT_BLUE_CAP, LOOT_GOLD_CAP = 0.45, 0.25


def loot_odds(floor_idx):
    """第 floor_idx+1 层（从 1 起算）单张掉落的稀有度概率"""
    gold = min(LOOT_GOLD_CAP, LOOT_GOLD_BASE + LOOT_GOLD_STEP * floor_idx)
    blue = min(LOOT_BLUE_CAP, LOOT_BLUE_BASE + LOOT_BLUE_STEP * floor_idx)
    white = max(0.05, 1 - gold - blue)
    s = gold + blue + white
    return {"白": white / s, "蓝": blue / s, "金": gold / s}


def roll_rarity(floor_idx):
    odds = loot_odds(floor_idx)
    r = random.random()
    if r < odds["白"]:
        return "白"
    if r < odds["白"] + odds["蓝"]:
        return "蓝"
    return "金"


def pick_reward_cards(pool, n, floor_idx, boss=False):
    """按稀有度权重抽 n 张不重复的卡；boss=True 时整组都是金卡（不够就降级补）"""
    rest = list(pool)
    picks = []
    while len(picks) < n and rest:
        want = "金" if boss else roll_rarity(floor_idx)
        cands = [c for c in rest if CARDS[c].get("rarity") == want]
        if not cands:
            for alt in ("蓝", "白", "金"):
                cands = [c for c in rest if CARDS[c].get("rarity") == alt]
                if cands:
                    break
        pick = random.choice(cands)
        rest.remove(pick)
        picks.append(pick)
    return picks


# ---------------------------------------------------------------- 敌怪

def E(name, hp, intents, kind=None):
    return {"name": name, "hp": hp, "max_hp": hp, "block": 0, "strength": 0,
            "rage": 0, "bleed": 0, "burn": 0, "weak": 0, "frozen": False,
            "stunned": False, "i": 0, "intents": intents, "kind": kind}


# 意图格式：("atk", 伤害, 次数) / ("str", n) / ("blk", n) / ("debuff", 名称)
#          / ("drain", n) / ("rage", n) / ("entangle", n) / ("multi", [子意图...])
# 数值来自橙子 2026-11-28 的怪物表，2026-12-01 整体上调过一次（见 README 表格）。
ENEMIES = {
    # —— 弱怪 ——
    "敌怪1": lambda: E("敌怪1", 50, [("atk", 16, 1), ("str", 5), ("atk", 21, 1)]),
    "敌怪2": lambda: E("敌怪2", 55, [("multi", [("debuff", "虚弱"), ("str", 10)]), ("atk", 23, 1)]),
    "敌怪3": lambda: E("敌怪3", 45, [("multi", [("atk", 13, 1), ("blk", 5)]), ("str", 5),
                                     ("multi", [("atk", 18, 1), ("blk", 5)])]),
    # —— 强怪 ——
    "敌怪5": lambda: E("敌怪5", 63, [("atk", 23, 1), ("multi", [("blk", 6), ("str", 5)]),
                                     ("atk", 15, 2)]),
    "敌怪6": lambda: E("敌怪6", 60, [("multi", [("blk", 7), ("debuff", "脆弱"), ("debuff", "缓慢")]),
                                     ("multi", [("atk", 18, 1), ("rage", 3)]), ("atk", 8, 3)]),
    "敌怪7": lambda: E("敌怪7", 50, [("atk", 4, 4), ("multi", [("drain", 9), ("rage", 2)]),
                                     ("atk", 6, 4)]),
    # —— 精英 ——
    "精英1": lambda: E("精英1", 92, [("atk", 21, 1), ("str", 5), ("atk", 26, 1)]),
    # —— Boss ——
    "大树精": lambda: E("大树精", 280, [("entangle", 6), ("atk", 21, 1), ("str", 5), ("atk", 26, 1)]),
    # —— 三小只（20 / 35 / 15），两回合一轮 ——
    "三小只A": lambda: E("三小只·20", 20, [("atk", 11, 1), ("debuff", "缓慢")]),
    "三小只B": lambda: E("三小只·35", 35, [("str", 5), ("atk", 20, 1)]),
    "三小只C": lambda: E("三小只·15", 15, [("debuff", "缓慢"), ("atk", 12, 1)]),
}


def small_slime(hp=20, name="史莱姆·小只"):
    return E(name, hp, [("atk", 4, 1), ("multi", [("debuff", "虚弱"), ("str", 2)]),
                        ("atk", 6, 1)], kind="小只")


def medium_slime(hp=30):
    return E("史莱姆·中只", hp, [("atk", 8, 1), ("multi", [("debuff", "虚弱"), ("str", 4)]),
                                 ("atk", 12, 1)], kind="中只")


# 7 层一个循环。第 5 层强怪、第 6 层精英随机，第 7 层大树精。
FLOORS = [
    ("入口·苔径", "敌怪1"),
    ("积水走廊", "敌怪2"),
    ("碎石阶", "敌怪3"),
    ("湿洞", "三小只"),
    ("巢穴外缘", "强怪"),
    ("精英·锈铁门", "精英"),
    ("树心", "大树精"),
]

STRONG_POOL = ["敌怪5", "敌怪6", "敌怪7"]
ELITE_POOL = ["精英1", "精英2"]


def make_enemies(wave):
    if wave == "三小只":
        return [ENEMIES["三小只A"](), ENEMIES["三小只B"](), ENEMIES["三小只C"]()]
    if wave == "强怪":
        return [ENEMIES[random.choice(STRONG_POOL)]()]
    if wave == "精英":
        return make_enemies(random.choice(ELITE_POOL))
    if wave == "精英2":
        return [small_slime() for _ in range(4)]
    return [ENEMIES[wave]()]


def cleanup_enemies(enemies, log):
    """清掉死掉的敌人；中只被击败会裂成两只 10 血小只。"""
    out = []
    for e in enemies:
        if e["hp"] > 0:
            out.append(e)
        elif e.get("kind") == "中只":
            out.extend([small_slime(10, "史莱姆·小只(裂)") for _ in range(2)])
            log.append(f"  {e['name']} 被击碎，裂成两只 10 血小只")
    enemies[:] = out


def slime_merge(enemies, log):
    """玩家回合结束时：血量 ≤6 的小只和相邻小只合体成 30 血中只；
    还有残血小只的，继续融进中只，每只 +15 血。"""
    changed = True
    while changed:
        changed = False
        for i in range(len(enemies) - 1):
            a, b = enemies[i], enemies[i + 1]
            if (a.get("kind") == "小只" and b.get("kind") == "小只"
                    and (a["hp"] <= 6 or b["hp"] <= 6)):
                log.append(f"  {a['name']} 与 {b['name']} 合体 → 中只（30 血）")
                enemies[i:i + 2] = [medium_slime()]
                changed = True
                break
        if changed:
            continue
        for i, e in enumerate(enemies):
            if e.get("kind") == "小只" and e["hp"] <= 6 and e["hp"] > 0:
                med = next((x for x in enemies if x.get("kind") == "中只" and x["hp"] > 0), None)
                if med:
                    med["max_hp"] += 15
                    med["hp"] += 15
                    log.append(f"  {e['name']} 融进中只，中只 +15 血（{med['hp']}）")
                    enemies.pop(i)
                    changed = True
                    break

LOOT_TABLE = ["神秘肉类", "神秘调料", "高级升级素材", "增益道具"]

# ---------------------------------------------------------------- 工具

def hr(ch="─", n=52):
    return ch * n


def bar(cur, top, width=20):
    if top <= 0:
        return "░" * width
    fill = int(width * max(0, cur) / top)
    fill = max(0, min(width, fill))
    return "█" * fill + "░" * (width - fill)


def intent_text(it):
    k = it[0]
    if k == "atk":
        return f"打 {it[1]}" + (f"×{it[2]}" if it[2] > 1 else "")
    if k == "str":
        return f"力量 +{it[1]}"
    if k == "blk":
        return f"防 {it[1]}"
    if k == "debuff":
        return f"施加{it[1]}"
    if k == "drain":
        return f"吸血 {it[1]}"
    if k == "rage":
        return f"怒气 +{it[1]}"
    if k == "entangle":
        return f"缠绕 +{it[1]}"
    if k == "multi":
        return " + ".join(intent_text(x) for x in it[1])
    return "?"


# ---------------------------------------------------------------- 玩家

# 选择型卡牌（从牌堆挑牌、挑弃牌…）的交互钩子。
# _CTX["policy"] 非空时（模拟 / 回归测试）不弹提示，直接取前几个。
_CTX = {"policy": None}


def choose_cards(prompt, items, n, allow_skip=False):
    """从 items 里挑 n 个，返回下标列表。"""
    if not items or n <= 0:
        return []
    n = min(n, len(items))
    if _CTX["policy"] is not None:
        return list(range(n))
    print(f"\n  {prompt}")
    for i, c in enumerate(items, 1):
        print(f"    {i}. {c}")
    while True:
        raw = input("  选序号（空格分隔，q 跳过）> ").strip()
        if raw in ("q", "Q") and allow_skip:
            return []
        parts = raw.replace("，", " ").replace(",", " ").split()
        try:
            idx = [int(p) - 1 for p in parts]
        except ValueError:
            print("    ✗ 要输序号")
            continue
        if len(idx) == n and len(set(idx)) == n and all(0 <= i < len(items) for i in idx):
            return idx
        print(f"    ✗ 要选 {n} 个不重复的序号")


def add_to_hand(player, name):
    """统一的「入手」入口：上上签每次入手 +6 伤害。"""
    if len(player.hand) >= MAX_HAND:
        return False
    player.hand.append(name)
    if name == "上上签":
        player.upsign_bonus += 6
    return True


def choose_face(prompt):
    """指定骰子点数：返回 1-6，回车返回 None（不指定）。"""
    if _CTX["policy"] is not None:
        return 6
    raw = input(f"  {prompt}（1-6，回车不指定）> ").strip()
    if raw.isdigit() and 1 <= int(raw) <= 6:
        return int(raw)
    return None


def roll_die(player, enemies, log):
    """掷一颗 D6。会消耗指定机会，并触发「金骰」「大吉」。"""
    face = None
    if player.next_roll is not None:
        face = player.next_roll
        player.next_roll = None
        log.append(f"  骰子：{face}（转运指定）")
    elif player.dice_charges > 0:
        v = choose_face("水银之蛇：指定这次的点数")
        if v is not None:
            face = v
            player.dice_charges -= 1
            log.append(f"  骰子：{face}（水银之蛇指定）")
    if face is None:
        face = random.randint(1, 6)
        log.append(f"  骰子：{face}")
    player.dice_rolled += 1
    n = player.power_stacks("金骰")
    if n:
        target = next((e for e in enemies if e["hp"] > 0), None)
        if target:
            d = attack_enemy(player, target, 6 * n, log)
            log.append(f"  ✦ 金骰 ×{n}：{target['name']} 受到 {d} 点伤害")
    n = player.power_stacks("大吉")
    if n:
        before = player.block
        player.gain_block(face * 2 * n)
        log.append(f"  ✦ 大吉 ×{n}：获得 {player.block - before} 点格挡")
    return face



# ---------------------------------------------------------------- 遗物
# 橙子 2026-12-03：遗物系统。
# · 分 白 / 蓝 / 红 / 金 / 彩 五档
# · 开局自带 3 个遗物栏：从收藏里挑最多 3 个带进这一局
# · 局内捡到的遗物立刻生效、不占栏位；对局结束（不管胜败）全部存进收藏
# · 掉落：每场战斗按「这个遗物在该来源上的概率」逐个判定，一场最多掉 1 个

RELIC_SLOTS = 3
RELIC_MARK = {"白": "▢", "蓝": "◆", "红": "✦", "金": "★", "彩": "❋"}
RELIC_ORDER = list(RELIC_MARK)

# 掉落概率整体系数（2026-12-03 定：乘 0.4–0.6，取 0.5）
RELIC_DROP_SCALE = 0.5

# 名字: {稀有度, 说明, drops={来源: 概率}}
# 来源：弱怪 / 强怪 / 精英 / 精英2（史莱姆精英）/ boss
RELICS = {
    # —— 弱怪 ——
    "沾血匕首": {"rarity": "白", "drops": {"弱怪": 0.20}, "text": "力量 +2（永久）"},
    "凝固灵魂": {"rarity": "白", "drops": {"弱怪": 0.20}, "text": "回合结束时，获得等同于手牌数的格挡"},
    "盾牌": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "回合结束时获得 4 点格挡"},
    "兽爪": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "每打出一张牌，对随机敌人造成 2 点伤害"},
    "头骨": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "每打出一张攻击牌，获得 1 点格挡"},
    "铃铛": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "立刻移除卡组里的 1 张牌"},
    "皮靴": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "敏捷 +1（每次获得格挡都算）"},
    "小血瓶": {"rarity": "白", "drops": {"弱怪": 0.10}, "text": "战斗结束时回复 1 点生命"},
    "捕兽夹": {"rarity": "蓝", "drops": {"弱怪": 0.05}, "text": "神秘肉类掉落 +10%（原型：战斗后 10% 多 1 个怪物肉）"},
    # —— 强怪 ——
    "枯叶": {"rarity": "白", "drops": {"强怪": 0.20}, "text": "每 3 回合多抽 1 张牌"},
    "花蕊": {"rarity": "白", "drops": {"强怪": 0.20}, "text": "每场战斗一次：回合结束时可以保留 1 张手牌"},
    "法棍": {"rarity": "白", "drops": {"强怪": 0.10}, "text": "卡组里名字含「打击」的牌 +3 伤害"},
    "羽毛笔": {"rarity": "白", "drops": {"强怪": 0.10}, "text": "每局一次：岔路口可以重掷这一层的节点"},
    "糖果": {"rarity": "白", "drops": {"强怪": 0.10}, "text": "每次获得金币，回复 1 点生命"},
    "破布": {"rarity": "白", "drops": {"强怪": 0.10}, "text": "没打出攻击牌就结束回合时，获得 6 点格挡"},
    "存钱罐": {"rarity": "白", "drops": {"强怪": 0.10}, "text": "每次获得的金币 +5"},
    "望远镜": {"rarity": "蓝", "drops": {"强怪": 0.05}, "text": "岔路口能看见问号事件的名称"},
    "生锈的斧头": {"rarity": "蓝", "drops": {"强怪": 0.05}, "text": "一回合内对同一敌人连打 5 张攻击牌，力量 +1"},
    # —— 精英 ——
    "号角": {"rarity": "白", "drops": {"精英": 0.20}, "text": "每回合开始获得 3 点怒气"},
    "铁棍": {"rarity": "白", "drops": {"精英": 0.20}, "text": "选 2 张牌，永久 +3 格挡"},
    "泉水": {"rarity": "白", "drops": {"精英": 0.10}, "text": "力量 +1、敏捷 +1"},
    "史莱姆泥": {"rarity": "白", "drops": {"精英2": 0.10}, "text": "把卡组里 1 张牌的复制品加进卡组"},
    "锡纸": {"rarity": "蓝", "drops": {"精英": 0.05}, "text": "精英掉蓝遗物的概率 +10%"},
    "金块": {"rarity": "蓝", "drops": {"精英": 0.10}, "text": "获得 100 金币"},
    "鱼刺": {"rarity": "蓝", "drops": {"精英": 0.10}, "text": "每造成一次未被格挡的伤害，给该敌人 1 层流血"},
    "香蕉皮": {"rarity": "蓝", "drops": {"精英": 0.10}, "text": "敌人的意图有 10% 概率失效"},
    # —— Boss ——
    "琥珀": {"rarity": "红", "drops": {"boss": 0.10}, "text": "战斗结束时回复 3 点体力"},
    "气生根": {"rarity": "蓝", "drops": {"boss": 0.10}, "text": "敏捷 +2"},
    # —— 事件 ——
    "神秘知识": {"rarity": "金", "drops": {}, "text": "每回合开始力量 +4（「巨大阴影」事件给的）"},
}

COLLECTION_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "遗物收藏.json")
_COLLECTION = {"owned": {}}


def has_relic(player, name):
    return name in player.relics


def relic_text(name):
    d = RELICS[name]
    return f"{RELIC_MARK[d['rarity']]} {name}（{d['rarity']}）：{d['text']}"


def load_collection():
    """读收藏：{"owned": {名字: 件数}}；兼容旧的 {"owned": [名字, ...]} 列表格式。"""
    _COLLECTION["owned"] = {}
    if not _CTX.get("use_save", True):
        return _COLLECTION["owned"]
    try:
        with open(COLLECTION_PATH, encoding="utf-8-sig") as f:
            data = json.load(f)
        owned = data.get("owned", {})
        if isinstance(owned, list):
            for n in owned:
                if n in RELICS:
                    _COLLECTION["owned"][n] = _COLLECTION["owned"].get(n, 0) + 1
        elif isinstance(owned, dict):
            for n, c in owned.items():
                if n in RELICS and isinstance(c, int) and c > 0:
                    _COLLECTION["owned"][n] = c
    except (OSError, ValueError):
        pass
    return _COLLECTION["owned"]


def collection_count():
    return sum(_COLLECTION["owned"].values())


def save_collection(names):
    if not _CTX.get("save_relics", True):
        return
    for n in names:
        if n in RELICS:
            _COLLECTION["owned"][n] = _COLLECTION["owned"].get(n, 0) + 1
    try:
        with open(COLLECTION_PATH, "w", encoding="utf-8") as f:
            json.dump({"owned": _COLLECTION["owned"]}, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def gain_gold(player, n):
    """拿金币：存钱罐 +5，糖果回 1 血。返回实际到手数量。"""
    total = n + (5 if has_relic(player, "存钱罐") else 0)
    player.gold += total
    if n > 0 and has_relic(player, "糖果"):
        got = heal(player, 1)
        if got:
            print(f"  ✦ 糖果：生命 +{got}")
    return total


def relic_dex(player):
    """遗物给的持久敏捷：每次获得格挡现算，熔炉吃掉一件就会少。"""
    n = 1 if has_relic(player, "皮靴") else 0
    n += 1 if has_relic(player, "泉水") else 0
    n += 2 if has_relic(player, "气生根") else 0
    return n


def relic_strength(player):
    """遗物给的力量：沾血匕首 +2、泉水 +1。"""
    return (2 if has_relic(player, "沾血匕首") else 0) + \
           (1 if has_relic(player, "泉水") else 0)


def sync_relic_strength(player):
    """把遗物力量同步到 player.strength；熔炉熔掉一件会把多给的那部分减回来。"""
    target = relic_strength(player)
    diff = target - player.relic_str_total
    if diff:
        player.strength += diff
        player.relic_str_total = target
    return diff


def gain_relic(player, name):
    """拿到一个遗物：立刻生效，进 player.relics。
    已经拥有过的同名遗物不会再生效，而是进 materials（可以拿去熔炉融合）。"""
    if name not in RELICS:
        return False
    if name in player.relics:
        player.relic_extra.append(name)
        print(f"\n  ✦ 又一件 {relic_text(name)}（重复）→ 收进材料包，可以扔进熔炉")
        return True
    player.relics.append(name)
    print(f"\n  ✦ 获得遗物 {relic_text(name)}")
    if name in ("沾血匕首", "泉水"):
        d = sync_relic_strength(player)
        print(f"    力量 +{d}（永久）")
    if name in ("皮靴", "气生根"):
        print(f"    敏捷 +{relic_dex(player)}（每次获得格挡都算）")
    elif name == "金块":
        n = gain_gold(player, 100)
        print(f"    金币 +{n}（现在 {player.gold}）")
    elif name == "铃铛" and player.deck:
        idx = choose_cards("铃铛：选 1 张牌永久移除", player.deck, 1)
        for i in sorted(idx, reverse=True):
            gone = player.deck.pop(i)
            print(f"    {gone} 从卡组里消失了")
    elif name == "铁棍" and player.deck:
        idx = choose_cards("铁棍：选 2 张牌，永久 +3 格挡", player.deck, 2)
        for i in idx:
            c = player.deck[i]
            player.card_block[c] = player.card_block.get(c, 0) + 3
            print(f"    {c} 的格挡 +3（永久）")
    elif name == "史莱姆泥" and player.deck:
        idx = choose_cards("史莱姆泥：复制 1 张牌进卡组", player.deck, 1)
        if idx:
            c = player.deck[idx[0]]
            player.deck.append(c)
            print(f"    {c} 的复制品进了卡组")
    return True


POLICY_RELICS = ["沾血匕首", "皮靴", "泉水", "气生根", "号角", "凝固灵魂", "兽爪",
                 "盾牌", "小血瓶", "琥珀", "金块", "存钱罐", "糖果", "鱼刺", "法棍",
                 "铁棍", "史莱姆泥", "生锈的斧头", "香蕉皮", "枯叶", "头骨", "破布",
                 "望远镜", "羽毛笔", "花蕊", "铃铛", "锡纸", "捕兽夹", "神秘知识"]


def choose_start_relics(player, policy=None):
    """开局从收藏里挑最多 3 个带进这一局（同一种只带一件，多的只能熔炉用）。"""
    owned = list(_COLLECTION["owned"])
    if not owned:
        return
    owned.sort(key=lambda n: RELIC_ORDER.index(RELICS[n]["rarity"]))
    if _CTX["policy"] is not None:
        picks = [n for n in POLICY_RELICS if n in owned][:RELIC_SLOTS]
        for n in picks:
            gain_relic(player, n)
        if picks:
            print(f"\n  带出遗物：{'、'.join(picks)}")
        return
    print("\n" + hr("═"))
    print(f"  🎒 遗物收藏：{collection_count()} 件（{len(owned)} 种），开局可以带 {RELIC_SLOTS} 个")
    for i, n in enumerate(owned, 1):
        print(f"    {i}. {relic_text(n)}")
    print("  （输序号带上，可以带多个；直接回车 = 不带）")
    picks = []
    while len(picks) < RELIC_SLOTS:
        raw = input("  >> ").strip()
        if not raw:
            break
        if not raw.isdigit() or not (1 <= int(raw) <= len(owned)):
            print("  ✗ 输序号，或回车结束")
            continue
        n = owned[int(raw) - 1]
        if n in picks:
            print("  这个已经带了")
            continue
        picks.append(n)
        print(f"  ✔ 带上 {n}（{len(picks)}/{RELIC_SLOTS}）")
    for n in picks:
        gain_relic(player, n)


def relic_turn_start(player):
    if has_relic(player, "号角"):
        player.rage += 3
        print("  ✦ 号角：怒气 +3")
    if has_relic(player, "枯叶") and player.turn_no % 3 == 0:
        if player.draw(1):
            print("  ✦ 枯叶：多抽 1 张")


def relic_turn_end(player):
    if has_relic(player, "凝固灵魂") and player.hand:
        before = player.block
        player.gain_block(len(player.hand))
        print(f"  ✦ 凝固灵魂：获得 {player.block - before} 点格挡")
    if has_relic(player, "盾牌"):
        before = player.block
        player.gain_block(4)
        print(f"  ✦ 盾牌：获得 {player.block - before} 点格挡")
    if has_relic(player, "破布") and player.attacks_this_turn == 0:
        before = player.block
        player.gain_block(6)
        print(f"  ✦ 破布：本回合没打攻击牌，获得 {player.block - before} 点格挡")
    if has_relic(player, "花蕊") and player.hand and not player.flower_used:
        idx = choose_cards("花蕊：选一张手牌保留（回车跳过）", player.hand, 1,
                           allow_skip=True)
        if idx:
            player.flower_used = True
            player.retain_card = player.hand.pop(idx[0])
            print(f"  ✦ 花蕊：{player.retain_card} 保留")


def relic_on_card(player, name, enemies, log):
    kind = CARDS[name]["kind"]
    if has_relic(player, "兽爪"):
        alive = [e for e in enemies if e["hp"] > 0]
        if alive:
            e = random.choice(alive)
            blocked = min(e["block"], 2)
            e["block"] -= blocked
            e["hp"] -= 2 - blocked
            log.append(f"  ✦ 兽爪：{e['name']} 受到 {2 - blocked} 点伤害")
    if kind == "攻击":
        player.attacks_this_turn += 1
        if has_relic(player, "头骨"):
            player.block += 1
            log.append("  ✦ 头骨：格挡 +1")
        if has_relic(player, "生锈的斧头"):
            target = next((e for e in enemies if e["hp"] > 0), None)
            tname = target["name"] if target else None
            if tname == player.axe_target:
                player.axe_count += 1
            else:
                player.axe_target, player.axe_count = tname, 1
            if player.axe_count >= 5:
                player.strength += 1
                player.axe_count = 0
                log.append("  ✦ 生锈的斧头：连砍 5 张，力量 +1")


def relic_battle_end(player):
    if has_relic(player, "小血瓶"):
        got = heal(player, 1)
        if got:
            print(f"  ✦ 小血瓶：生命 +{got}")
    if has_relic(player, "琥珀"):
        add_stamina(player, 3)
        print("  ✦ 琥珀：体力 +3")
    if has_relic(player, "捕兽夹") and random.random() < 0.10:
        player.meat += 1
        print("  ✦ 捕兽夹：多捡到 1 个怪物肉")


def relic_drop_kind(node, names):
    if node == NODE_BOSS:
        return "boss"
    if node == NODE_ELITE:
        return "精英2" if any("史莱姆" in n for n in names) else "精英"
    if any(n.startswith(("敌怪5", "敌怪6", "敌怪7")) for n in names):
        return "强怪"
    return "弱怪"


def roll_relic_drop(player, kind):
    """一场战斗最多掉 1 件：先把所有判定成功的收起来，再随机挑一件
    （否则字典里排在前面的遗物会吃掉后面所有 5% 的稀有件）。
    概率整体乘 RELIC_DROP_SCALE；已经拥有的遗物也会再掉，重复的那件当熔炉材料。"""
    hits = []
    for name, d in RELICS.items():
        p = d["drops"].get(kind)
        if not p:
            continue
        p = p * RELIC_DROP_SCALE
        if kind == "精英" and has_relic(player, "锡纸") and d["rarity"] == "蓝":
            p = p * 1.1
        if random.random() < p:
            hits.append(name)
    return random.choice(hits) if hits else None


class Player:
    def __init__(self, char=1, deck=None):
        if isinstance(char, list):        # 兼容 Player(卡组列表) 的旧写法
            deck, char = char, 1
        info = CHARS[char]
        self.char = char
        self.max_hp = info["hp"]
        self.hp = info["hp"]
        self.draw_per_turn = info["draw"]
        self.stamina = RUN_STAMINA
        self.deck = list(deck if deck is not None else info["deck"])
        self.block = 0
        self.strength = 0
        self.dexterity = 0
        self.rage = 0
        self.weak = 0
        self.slow = 0
        self.vuln = 0
        self.flat_penalty = 0
        self._weak_next = self._slow_next = self._vuln_next = self._flat_next = 0
        self.thorns = False
        self.thorns_bank = 0
        self.double_next = False
        self.powers = {}               # 能力名 -> 层数；打出后整场战斗有效
        self.cards_played = 0
        self.dmg_counter = 0
        self.entangle = 0
        self.gold = GOLD_START         # 金币：开局 50
        self.relics = []               # 已持有、正在生效的遗物（见 RELICS 表）
        self.relic_extra = []          # 重复的遗物：不生效，只能在熔炉里当材料
        self.relic_str_total = 0       # 遗物已经加进 strength 的力量（熔炉拆件时要减回来）
        self.card_block = {}           # 铁棍：按牌名永久加格挡
        self.turn_no = 0               # 本场战斗第几回合
        self.attacks_this_turn = 0     # 本回合打出的攻击牌数（破布用）
        self.retain_card = None        # 花蕊：要保留的手牌
        self.flower_used = False       # 花蕊：每场战斗一次
        self.axe_target = None         # 生锈的斧头：连续攻击的敌人
        self.axe_count = 0
        self.quill_used = False        # 羽毛笔：每局一次重掷岔路
        self.meat = 0                  # 怪物肉（厨房原料）
        self.items = []                # 事件道具（魔力水晶等）
        self.balls_played = set()      # 本回合打出过的球（凑组合用）
        self.combo_done = set()        # 本回合已经生成过的组合牌
        # 角色 3：骰子
        self.next_roll = None          # 指定的下一次掷骰点数
        self.dice_charges = 0          # 剩余「指定点数」机会（水银之蛇给的）
        self.dice_rolled = 0           # 本局掷骰次数（统计用）
        self.upsign_bonus = 0          # 上上签：每次入手 +6
        self.battle_cards = 0          # 本场战斗打出的牌数（孤注一掷用）
        # 角色 4：弹药
        self.ammo = 0                  # 当前弹药
        self.ammo_next_turn = 0        # 子弹袋：下回合开始时补的弹药
        self.precision = 0             # 精准：每点给「消耗弹药的卡」+1 伤害
        self.ammo_gained = 0           # 本场战斗获得过的弹药总数（手炮用）
        self.dmg_double_turn = False   # 要害分析：本回合伤害 ×2
        self.draw_pile, self.hand, self.discard, self.exhaust = [], [], [], []

    # —— 牌堆 ——
    def new_battle(self):
        self.draw_pile = list(self.deck)
        random.shuffle(self.draw_pile)
        self.hand, self.discard, self.exhaust = [], [], []
        self.block = 0
        self.entangle = 0
        self.thorns = False
        self.double_next = False
        self.battle_cards = 0
        self.next_roll = None
        self.powers = {}
        # 角色 4：每场战斗开始时 2 发弹药（个人能力）
        self.ammo = 3 if self.char == 4 else 0
        self.ammo_next_turn = 0
        self.precision = 0
        self.ammo_gained = 0
        self.dmg_double_turn = False
        self.turn_no = 0
        self.attacks_this_turn = 0
        self.retain_card = None
        self.flower_used = False
        self.axe_target, self.axe_count = None, 0

    # —— 能力（可叠加，下个回合开始失效）——
    def has_power(self, name):
        return self.powers.get(name, 0) > 0

    def power_stacks(self, name):
        return self.powers.get(name, 0)

    def add_power(self, name):
        self.powers[name] = self.powers.get(name, 0) + 1
        return self.powers[name]

    def draw(self, n, log=None):
        got = 0
        for _ in range(n):
            if not self.draw_pile:
                if not self.discard:
                    break
                self.draw_pile = self.discard
                self.discard = []
                random.shuffle(self.draw_pile)
            if len(self.hand) >= MAX_HAND:
                break
            add_to_hand(self, self.draw_pile.pop())
            got += 1
        return got

    def start_turn(self, enemies=None):
        self.turn_no += 1
        # 缠绕先结算，用的是你上回合留下的格挡（所以格挡能顶掉它），然后才清格挡
        if self.entangle > 0 and self.hp > 0:
            taken, blocked = self.take_damage(self.entangle)
            print(f"  ⚠ 缠绕发作 {self.entangle} 点，你受到 {taken} 点伤害"
                  + (f"（格挡 {blocked}）" if blocked else ""))
        self.weak = self._weak_next
        self.slow = self._slow_next
        self.vuln = self._vuln_next
        self.flat_penalty = self._flat_next
        self._weak_next = self._slow_next = self._vuln_next = self._flat_next = 0
        self.block = 0
        self.thorns = False   # 招架只保本回合，敌方行动期间有效
        self.balls_played = set()
        self.combo_done = set()

        # 上回合打出的能力，在你这个回合开始时结算一次（整场战斗一直有效）
        n = self.power_stacks("魔典")
        for _ in range(n):
            if len(self.hand) < MAX_HAND:
                got = random.choice(BALLS)
                add_to_hand(self, got)
                print(f"  ✦ 魔典：{got} 入手")
        n = self.power_stacks("引导")
        for _ in range(n):
            if self.draw_pile and len(self.hand) < MAX_HAND:
                idx = choose_cards("引导：从抽牌堆选一张入手", self.draw_pile, 1)
                if idx:
                    add_to_hand(self, self.draw_pile.pop(idx[0]))
                    print("  ✦ 引导：拿了一张")
        n = self.power_stacks("灵魂之力")
        if n:
            taken, _ = self.take_damage(n)
            print(f"  ✦ 灵魂之力：自损 {n} 血（实扣 {taken}）")
            for e in (enemies or []):
                if e["hp"] > 0:
                    absorbed = min(e["block"], 9 * n)
                    e["block"] -= absorbed
                    e["hp"] -= 9 * n - absorbed
            if enemies:
                print(f"  ✦ 灵魂之力：全体 {9 * n} 伤")

        # 遗物「神秘知识」—— 每回合开始 +4 力量
        if "神秘知识" in self.relics:
            self.strength += 4
            print("  ✦ 神秘知识：力量 +4")
        relic_turn_start(self)

        self.draw(self.draw_per_turn)

        # 角色 4：回合开始的能力
        if self.char == 4:
            n = self.power_stacks("打靶")
            if n:
                self.precision += 2 * n
                print(f"  ✦ 打靶 ×{n}：精准 +{2 * n}（现 {self.precision}）")
            n = self.power_stacks("武器库")
            if n:
                self.ammo += n
                self.ammo_gained += n
                print(f"  ✦ 武器库 ×{n}：弹药 +{n}（现 {self.ammo}）")
            if self.ammo_next_turn:
                self.ammo += self.ammo_next_turn
                self.ammo_gained += self.ammo_next_turn
                print(f"  ✦ 子弹袋：弹药 +{self.ammo_next_turn}（现 {self.ammo}）")
                self.ammo_next_turn = 0
            n = self.power_stacks("整装待发")
            for _ in range(n):
                if len(self.hand) < MAX_HAND:
                    got = random.choice([c for c in AMMO_CARDS if c != "全力射击"])
                    add_to_hand(self, got)
                    print(f"  ✦ 整装待发：{got} 入手")

        # 角色 3：回合开始随机一张卡池卡入手
        if self.char == 3:
            if _CTX["policy"] is None and enemies:
                alive = "、".join(f"{e['name']}({max(0, e['hp'])})"
                                 for e in enemies if e["hp"] > 0)
                print(f"\n  当前：生命 {max(0, self.hp)}/{self.max_hp} · "
                      f"体力 {self.stamina} · 敌人 {alive}")
            pick = random.choice(CHAR3_POOL)
            if add_to_hand(self, pick):
                print(f"  ✦ 宿命：随机拿到 {pick}")

    def end_turn(self):
        relic_turn_end(self)              # 遗物：凝固灵魂 / 盾牌 / 破布 / 花蕊
        keep = []
        if self.char == 2 and self.hand:
            idx = choose_cards("回合结束：选一张手牌留下（其余弃掉）", self.hand, 1,
                               allow_skip=True)
            if idx:
                keep.append(self.hand.pop(idx[0]))
        if self.retain_card is not None:  # 花蕊保留的那张
            keep.append(self.retain_card)
            self.retain_card = None
        for c in self.hand:
            self.discard.append(c)
            if c == "弃子":
                before = self.block
                self.gain_block(12)
                print(f"  ✦ 弃子被丢弃：获得 {self.block - before} 点格挡")
        self.hand = keep
        self.dmg_double_turn = False      # 要害分析只管本回合

    # —— 数值 ——
    def gain_block(self, n):
        if self.slow > 0:
            n = int(n * 0.75)
        n += self.dexterity + relic_dex(self)
        if n > 0:
            self.block += n
            if self.dexterity > 0:
                self.dexterity = 0

    def take_damage(self, dmg):
        dmg = int(dmg)
        blocked = min(self.block, dmg)
        self.block -= blocked
        taken = dmg - blocked
        self.hp -= taken
        return taken, blocked


# ---------------------------------------------------------------- 战斗

def attack_enemy(player, enemy, base, log):
    """打一下敌人，返回实际造成的伤害"""
    dmg = base + player.strength
    if player.rage > 0:
        dmg += player.rage
        player.rage = 0
    if player.weak > 0:
        dmg //= 2
    if player.flat_penalty > 0:
        dmg = max(0, dmg - player.flat_penalty)
    if player.dmg_double_turn:            # 要害分析：本回合伤害 ×2
        dmg *= 2
    if enemy["bleed"] > 0:                 # 流血本回合内不消耗，层数一直累加
        dmg += enemy["bleed"]
    blocked = min(enemy["block"], dmg)
    enemy["block"] -= blocked
    dealt = dmg - blocked
    enemy["hp"] -= dealt
    if dealt > 0 and has_relic(player, "鱼刺"):
        enemy["bleed"] += 1
        log.append(f"  ✦ 鱼刺：{enemy['name']} 流血 +1（共 {enemy['bleed']}）")

    # 能力触发
    if dealt > 0:
        player.dmg_counter += dealt
        n = player.power_stacks("越战越勇")
        if n:
            while player.dmg_counter >= 10:
                player.dmg_counter -= 10
                player.draw(n)
                log.append(f"越战越勇 ×{n}：抽 {n} 张")
        n = player.power_stacks("拉伸")
        if n:
            player.thorns_bank += dealt
            while player.thorns_bank >= 5:
                player.thorns_bank -= 5
                player.block += n
        n = player.power_stacks("刺伤")      # 造成伤害之后再挂层，这一击吃不到
        if n:
            enemy["bleed"] += n
        n = player.power_stacks("贫疫")
        if n:
            enemy["strength"] -= n
            log.append(f"  ✦ 贫疫 ×{n}：{enemy['name']} 力量 -{n}（现 {enemy['strength']}）")
    return dealt


def goes_to_exhaust(player, name):
    """这张牌打完是否进消耗堆：能力牌一定消耗；带「消耗」的牌在有「注能」时不消耗"""
    card = CARDS[name]
    if card["kind"] == "能力":
        return True
    return bool(card.get("exhaust")) and not player.has_power("注能")


# ---------------------------------------------------------------- 角色 4 · 弹药

def use_ammo(player, n, enemies, log):
    """消耗 n 发弹药，触发「流弹」。弹药不够时只扣现有的。"""
    n = min(n, player.ammo)
    if n <= 0:
        return 0
    player.ammo -= n
    log.append(f"  消耗 {n} 发弹药（剩 {player.ammo}）")
    stacks = player.power_stacks("流弹")
    for _ in range(n * stacks):
        alive = [e for e in enemies if e["hp"] > 0]
        if not alive:
            break
        e = random.choice(alive)
        d = attack_enemy(player, e, 6, log)
        log.append(f"  ✦ 流弹：{e['name']} 受到 {d} 点伤害")
    return n


def gain_ammo(player, n, log):
    """获得 n 发弹药（手炮会记住总共获得过多少）"""
    player.ammo += n
    player.ammo_gained += n
    log.append(f"  获得 {n} 发弹药（现 {player.ammo}）")
    return n


def play_card(player, name, enemies, log):
    card = CARDS[name]
    ops = list(card["ops"])
    double = player.double_next and name != "双重释放"
    player.double_next = False
    times = 2 if double else 1
    if double:
        log.append(f"双重释放生效：{name} 打出两次")

    # 角色 4：先扣弹药（「全力射击」在 op 里扣，因为它要用弹药数算伤害）
    ammo_cost = card.get("ammo_cost")
    if isinstance(ammo_cost, int):
        use_ammo(player, ammo_cost * times, enemies, log)

    # 精准：每点给「消耗弹药的卡」+1 伤害
    prec = player.precision if ammo_cost else 0
    # 法棍：名字里含「打击」的牌 +3 伤害
    club = 3 if (has_relic(player, "法棍") and "打击" in name) else 0

    for _ in range(times):
        for op in ops:
            k = op[0]
            if k == "dmg":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    d = attack_enemy(player, target, op[1] + prec + club, log)
                    log.append(f"{target['name']} 受到 {d} 点伤害")
            elif k == "dmg_all":
                for e in list(enemies):
                    if e["hp"] > 0:
                        d = attack_enemy(player, e, op[1] + prec + club, log)
                        log.append(f"{e['name']} 受到 {d} 点伤害")
            elif k == "dmg_hand":
                n = sum(1 for c in player.hand if CARDS[c]["kind"] == "攻击") + 1
                for _ in range(n):
                    target = next((e for e in enemies if e["hp"] > 0), None)
                    if target:
                        d = attack_enemy(player, target, op[1] + prec + club, log)
                        log.append(f"{target['name']} 受到 {d} 点伤害")
            elif k == "block":
                before = player.block
                player.gain_block(op[1] + player.card_block.get(name, 0))
                log.append(f"获得 {player.block - before} 点格挡")
            elif k == "draw":
                got = player.draw(op[1])
                log.append(f"抽 {got} 张")
            elif k == "str":
                player.strength += op[1]
                log.append(f"力量 +{op[1]}")
            elif k == "dex":
                player.dexterity += op[1]
                log.append(f"敏捷 +{op[1]}")
            elif k == "rage":
                player.rage += op[1]
                log.append(f"怒气 +{op[1]}")
            elif k == "thorns":
                player.thorns = True
                log.append("本回合反弹伤害")
            elif k == "double_next":
                player.double_next = True
                log.append("下一张牌将打出两次")
            elif k == "weak_self":
                player._weak_next = 1
                log.append("自身获得虚弱（下回合攻击 -50%）")
            elif k == "slow_self":
                player._slow_next = 1
                log.append("自身获得缓慢（下回合防御 -25%）")
            elif k == "flat_penalty":
                player._flat_next = max(player._flat_next, op[1])
                log.append(f"下回合攻击 -{op[1]}")
            elif k == "stun":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    target["stunned"] = True
                    log.append(f"{target['name']} 眩晕，意图延迟一回合")
            elif k == "power":
                n = player.add_power(op[1])
                log.append(f"获得能力：{op[1]} ×{n}（整场战斗有效）")

            # —— 角色 2 ——
            elif k == "burn":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    target["burn"] += op[1]
                    log.append(f"{target['name']} 灼烧 +{op[1]}（共 {target['burn']} 层）")
            elif k == "weak_enemy":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    target["weak"] += op[1]
                    log.append(f"{target['name']} 虚弱 +{op[1]}")
            elif k == "freeze":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    target["frozen"] = True
                    log.append(f"{target['name']} 被冻结，本回合无法行动")
            elif k == "bleed":
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    target["bleed"] += op[1]
                    log.append(f"{target['name']} 流血 +{op[1]}（共 {target['bleed']}）")
            elif k == "copy_self":
                # 复制品只进本场战斗的弃牌堆：new_battle() 会从 deck 重建牌堆，
                # 所以战斗结束后复制品自动消失，不会永久进卡组。
                player.discard.append(name)
                log.append("一张复制品进入弃牌堆（只在本场战斗有效）")
            elif k == "pick_discard":
                if player.discard:
                    idx = choose_cards("从弃牌堆选牌入手", player.discard, op[1])
                    for i in sorted(idx, reverse=True):
                        player.hand.append(player.discard.pop(i))
                    log.append(f"从弃牌堆拿回 {len(idx)} 张")
                else:
                    log.append("弃牌堆是空的")
            elif k == "pick_draw":
                if player.draw_pile:
                    idx = choose_cards("从抽牌堆选牌入手", player.draw_pile, op[1])
                    for i in sorted(idx, reverse=True):
                        player.hand.append(player.draw_pile.pop(i))
                    log.append(f"从抽牌堆拿了 {len(idx)} 张")
                else:
                    log.append("抽牌堆是空的")
            elif k == "discard_choose":
                if player.hand:
                    idx = choose_cards("丢掉手牌（进弃牌堆）", player.hand, op[1])
                    for i in sorted(idx, reverse=True):
                        c = player.hand.pop(i)
                        player.discard.append(c)
                        if c == "弃子":
                            before = player.block
                            player.gain_block(12)
                            log.append(f"  ✦ 弃子被丢弃：获得 {player.block - before} 点格挡")
                    log.append(f"丢掉 {len(idx)} 张")
                else:
                    log.append("手里没牌可丢")
            elif k == "exhaust_choose":
                if player.hand:
                    idx = choose_cards("消耗手牌（进消耗堆）", player.hand, op[1])
                    for i in sorted(idx, reverse=True):
                        player.exhaust.append(player.hand.pop(i))
                    log.append(f"消耗 {len(idx)} 张")
                else:
                    log.append("手里没牌可消耗")
            elif k == "decompose":
                opts = [c for c in player.hand if c in DECOMPOSE]
                if opts:
                    idx = choose_cards("分解哪张合成牌", opts, 1)
                    old = opts[idx[0]]
                    player.hand.remove(old)
                    player.discard.append(old)
                    player.hand.extend(DECOMPOSE[old])
                    log.append(f"分解 {old} → {DECOMPOSE[old][0]} + {DECOMPOSE[old][1]}")
                else:
                    log.append("手里没有能分解的牌")
            elif k == "transform":
                opts = [c for c in player.hand if c in BALLS]
                if opts:
                    idx = choose_cards("变形哪张球", opts, 1)
                    old = opts[idx[0]]
                    ti = choose_cards("变成哪种球", list(BALLS), 1)
                    new = BALLS[ti[0]]
                    player.hand[player.hand.index(old)] = new
                    log.append(f"变形：{old} → {new}")
                else:
                    log.append("手里没有球")
            elif k == "storm":
                moved = 0
                for pile in (player.draw_pile, player.discard):
                    for i in reversed(range(len(pile))):
                        if pile[i] in BALLS:
                            player.hand.append(pile.pop(i))
                            moved += 1
                log.append(f"元素风暴：{moved} 张球入手")
            elif k == "elem_strike":
                balls = [c for c in player.hand if c in BALLS]
                balls.sort(key=lambda c: CARDS[c].get("atk", 0), reverse=True)
                pick = balls[:3]
                base = 6 + sum(CARDS[c].get("atk", 0) for c in pick) + club
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    d = attack_enemy(player, target, base, log)
                    log.append(f"元素打击（{' + '.join(pick)}）{base} → 造成 {d} 点伤害")
            elif k == "block_ice":
                has_ice = "冰球" in player.hand
                n = op[1] + (op[2] if has_ice else 0)
                player.gain_block(n)
                log.append(f"冰甲：手里{'有' if has_ice else '没有'}冰球，获得 {n} 点格挡")
            elif k == "heal_balls":
                piles = player.hand + player.draw_pile + player.discard
                balls = sum(1 for c in piles if c in BALLS)
                n = balls * op[1]
                heal(player, n)
                log.append(f"汲取：牌堆里 {balls} 张球，回复 {n} 点生命（{player.hp}/{player.max_hp}）")

            # —— 角色 3 · 骰子 ——
            elif k == "dice_lottery":
                face = roll_die(player, enemies, log)
                if face % 2 == 1:
                    log.append(f"  大乐透中奖（{face} 是奇数）：全体 {op[1]} 伤")
                    for e in list(enemies):
                        if e["hp"] > 0:
                            d = attack_enemy(player, e, op[1], log)
                            log.append(f"  {e['name']} 受到 {d} 点伤害")
                else:
                    log.append(f"  大乐透没中（{face} 是偶数）")
            elif k == "dice_gamble":
                face = roll_die(player, enemies, log)
                if face % 2 == 1:
                    target = next((e for e in enemies if e["hp"] > 0), None)
                    if target:
                        d = attack_enemy(player, target, op[1], log)
                        log.append(f"  强运之踢命中：{target['name']} 受到 {d} 点伤害")
                else:
                    before = player.block
                    player.gain_block(op[2])
                    log.append(f"  强运之踢落空，转为格挡：获得 {player.block - before} 点")
            elif k == "dice_spin":
                face = roll_die(player, enemies, log)
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    d = attack_enemy(player, target, face * op[1], log)
                    log.append(f"  旋转骰子 {face}×{op[1]}：{target['name']} 受到 {d} 点伤害")
            elif k == "dice_allin":
                face = roll_die(player, enemies, log)
                if face == op[1]:
                    n = player.battle_cards + 1     # 算上正在打出的这张
                    log.append(f"  孤注一掷命中！本场已打出 {n} 张 → 全体 {n * 6} 伤")
                    for e in list(enemies):
                        if e["hp"] > 0:
                            d = attack_enemy(player, e, n * 6, log)
                            log.append(f"  {e['name']} 受到 {d} 点伤害")
                else:
                    log.append(f"  孤注一掷落空（{face}）")
            elif k == "dice_disrupt":
                face = roll_die(player, enemies, log)
                if face % 2 == 1:
                    for e in enemies:
                        if e["hp"] > 0:
                            e["stunned"] = True
                    log.append("  干扰成功：所有敌人本回合意图失效")
                else:
                    log.append(f"  干扰没成功（{face}）")
            elif k == "set_next_roll":
                v = choose_face("指定下一次掷骰的点数")
                if v is None:
                    v = random.randint(1, 6)
                    log.append(f"  没有指定，这次随机成 {v}")
                else:
                    log.append(f"  下一次掷骰固定为 {v}")
                player.next_roll = v
            elif k == "discard_to_top":
                if player.discard:
                    idx = choose_cards("把弃牌堆的一张放到抽牌堆顶", player.discard, 1)
                    if idx:
                        c = player.discard.pop(idx[0])
                        player.draw_pile.append(c)
                        log.append(f"  {c} 放回抽牌堆顶")
                else:
                    log.append("  弃牌堆是空的")
            elif k == "upsign":
                base = 10 + player.upsign_bonus
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    d = attack_enemy(player, target, base, log)
                    log.append(f"  上上签 {base}（加成 +{player.upsign_bonus}）→ "
                               f"{target['name']} 受到 {d} 点伤害")
            elif k == "weak_all":
                for e in enemies:
                    if e["hp"] > 0:
                        e["weak"] += op[1]
                log.append(f"  全体虚弱 +{op[1]}")
            elif k == "swap_card":
                if player.hand:
                    idx = choose_cards("把哪张手牌换掉", player.hand, 1)
                    old = player.hand.pop(idx[0])
                    owned = sorted({c for c in player.deck + player.hand + [old]
                                    if c not in ("欺骗", old)})
                    if owned:
                        ti = choose_cards("变成你拥有的哪一张", owned, 1)
                        new = owned[ti[0]]
                        player.hand.append(new)
                        log.append(f"  欺骗：{old} → {new}")
                    else:
                        player.hand.append(old)
                        log.append("  没有可以变的目标")
            # —— 角色 4 · 弹药 ——
            elif k == "ammo":
                gain_ammo(player, op[1], log)
            elif k == "ammo_next":
                player.ammo_next_turn += op[1]
                log.append(f"  下回合开始时再获得 {op[1]} 发弹药")
            elif k == "precision":
                player.precision += op[1]
                log.append(f"  精准 +{op[1]}（现 {player.precision}）")
            elif k == "dmg_double_turn":
                player.dmg_double_turn = True
                log.append("  本回合对敌人造成的伤害翻倍")
            elif k == "search_ammo":
                n = len(player.hand)
                while player.hand:
                    player.exhaust.append(player.hand.pop())
                log.append(f"  把手牌全部消耗（{n} 张）")
                gain_ammo(player, n, log)
            elif k == "handcannon":
                base = op[1] + op[2] * player.ammo_gained
                target = next((e for e in enemies if e["hp"] > 0), None)
                if target:
                    d = attack_enemy(player, target, base + prec, log)
                    log.append(f"  手炮 {base}（获得过 {player.ammo_gained} 发弹药）→ "
                               f"{target['name']} 受到 {d} 点伤害")
            elif k == "ammo_all_shot":
                n = player.ammo
                if n <= 0:
                    log.append("  没有弹药")
                else:
                    use_ammo(player, n, enemies, log)
                    target = next((e for e in enemies if e["hp"] > 0), None)
                    if target:
                        base = n * op[1]
                        d = attack_enemy(player, target, base + prec, log)
                        log.append(f"  全力射击 {n} 发 ×{op[1]} → "
                                   f"{target['name']} 受到 {d} 点伤害")
            elif k == "noop":
                pass

    # 球类卡牌打出后，检查两两组合
    if name in BALLS:
        player.balls_played.add(name)
        for need, gen in COMBOS:
            if need <= player.balls_played and gen not in player.combo_done:
                player.combo_done.add(gen)
                player.hand.append(gen)
                log.append(f"元素共鸣：{gen} 加入手牌")

    player.cards_played += 1
    player.battle_cards += 1
    n = player.power_stacks("水银之蛇")
    if n and player.battle_cards % 6 == 0:
        player.dice_charges += n
        log.append(f"  ✦ 水银之蛇 ×{n}：获得 {n} 次指定骰子点数的机会")

    relic_on_card(player, name, enemies, log)


def enemy_act(player, enemy, log):
    if enemy["hp"] <= 0:
        return
    if enemy.get("stunned"):
        enemy["stunned"] = False
        log.append(f"  {enemy['name']} 的意图被打乱，本回合不行动")
        return
    if enemy.get("frozen"):
        enemy["frozen"] = False
        log.append(f"  {enemy['name']} 被冻结，跳过行动")
        return
    if has_relic(player, "香蕉皮") and random.random() < 0.10:
        log.append(f"  ✦ 香蕉皮：{enemy['name']} 的意图失效了")
        return
    it = enemy["intents"][enemy["i"] % len(enemy["intents"])]
    enemy["i"] += 1
    apply_intent(player, enemy, it, log)


def apply_intent(player, enemy, it, log):
    k = it[0]
    if k == "multi":
        for sub in it[1]:
            apply_intent(player, enemy, sub, log)
        return
    if k == "atk":
        dmg, times = it[1], it[2]
        for _ in range(times):
            d = max(0, dmg + enemy["strength"])   # 贫疫可以把它压到 0
            if enemy["weak"] > 0:
                d //= 2
                enemy["weak"] -= 1
            if enemy["rage"] > 0:
                d += enemy["rage"]
                enemy["rage"] = 0
            if player.vuln > 0:
                d = int(d * 1.5)
            taken, blocked = player.take_damage(d)
            log.append(f"  {enemy['name']} 攻击 {d}，你受到 {taken} 点伤害"
                       + (f"（格挡 {blocked}）" if blocked else ""))
            if blocked and player.thorns:
                enemy["hp"] -= blocked
                log.append(f"  招架反弹 {blocked} 点伤害")
    elif k == "str":
        enemy["strength"] += it[1]
        log.append(f"  {enemy['name']} 力量 +{it[1]}")
    elif k == "blk":
        enemy["block"] += it[1]
        log.append(f"  {enemy['name']} 获得 {it[1]} 点格挡")
    elif k == "debuff":
        if it[1] == "虚弱":
            player._weak_next = 1
        elif it[1] == "缓慢":
            player._slow_next = 1
        elif it[1] == "脆弱":
            player._vuln_next = 1
        log.append(f"  {enemy['name']} 对你施加 {it[1]}")
    elif k == "drain":
        taken, _ = player.take_damage(max(0, it[1] + enemy["strength"]))
        enemy["hp"] = min(enemy["max_hp"], enemy["hp"] + taken)
        log.append(f"  {enemy['name']} 吸取 {it[1]} 血，回复 {taken} 点生命")
    elif k == "rage":
        enemy["rage"] += it[1]
        log.append(f"  {enemy['name']} 怒气 +{it[1]}")
    elif k == "entangle":
        player.entangle += it[1]
        log.append(f"  {enemy['name']} 对你叠加缠绕，现在 {player.entangle} 层"
                   f"（每回合掉 {player.entangle} 血）")


# ---------------------------------------------------------------- 显示

def show_state(player, enemies, turn):
    print()
    print(hr())
    print(f"第 {turn} 回合 · 生命 {max(0, player.hp)}/{player.max_hp} "
          f"[{bar(max(0, player.hp), player.max_hp)}]")
    top = max(RUN_STAMINA, player.stamina)
    print(f"体力 {player.stamina}/{top} [{bar(player.stamina, top)}]"
          f" · 格挡 {player.block} · 金币 {player.gold}")
    piles = f"抽牌堆 {len(player.draw_pile)} · 弃牌堆 {len(player.discard)}"
    if player.exhaust:
        piles += f" · 消耗 {len(player.exhaust)}"
    print("  " + piles)
    st = []
    if player.strength:
        st.append(f"力量 {player.strength}")
    if player.dexterity:
        st.append(f"敏捷 {player.dexterity}")
    if player.rage:
        st.append(f"怒气 {player.rage}")
    if player.weak:
        st.append("虚弱")
    if player.slow:
        st.append("缓慢")
    if player.vuln:
        st.append("脆弱")
    if player.powers:
        st.append("能力：" + "/".join(f"{k}×{v}" if v > 1 else k
                                     for k, v in sorted(player.powers.items())))
    if player.dice_charges:
        st.append(f"指定骰子 ×{player.dice_charges}")
    if player.next_roll is not None:
        st.append(f"下次骰子 = {player.next_roll}")
    if player.upsign_bonus:
        st.append(f"上上签 +{player.upsign_bonus}")
    if player.char == 4:
        st.append(f"弹药 {player.ammo}")
        if player.precision:
            st.append(f"精准 {player.precision}")
        if player.ammo_next_turn:
            st.append(f"下回合弹药 +{player.ammo_next_turn}")
        if player.dmg_double_turn:
            st.append("本回合伤害×2")
    if player.relics or player.relic_extra:
        counts = {}
        for n in player.relics + player.relic_extra:
            counts[n] = counts.get(n, 0) + 1
        st.append("遗物：" + "/".join(
            RELIC_MARK.get(RELICS.get(n, {}).get("rarity", "白"), "·") + n + (f"×{c}" if c > 1 else "")
            for n, c in counts.items()))
    print("  " + ("　".join(st) if st else "无状态"))
    print(hr())
    for idx, e in enumerate(enemies, 1):
        it = e["intents"][e["i"] % len(e["intents"])]
        extra = []
        if e["strength"]:
            extra.append(f"力量{e['strength']}")
        if e["block"]:
            extra.append(f"格挡{e['block']}")
        if e["bleed"]:
            extra.append(f"流血{e['bleed']}")
        if e.get("burn"):
            extra.append(f"灼烧{e['burn']}")
        if e.get("weak"):
            extra.append(f"虚弱{e['weak']}")
        if e.get("frozen"):
            extra.append("冻结")
        if e.get("stunned"):
            extra.append("意图失效")
        print(f"  [{idx}] {e['name']}  {max(0, e['hp'])}/{e['max_hp']} "
              f"意图：{intent_text(it)}" + (f"  ({', '.join(extra)})" if extra else ""))
    print(hr())
    if not player.hand:
        print("  手牌已空")
    for i, c in enumerate(player.hand, 1):
        cost = card_cost(player, c)
        cs = "免费" if cost == 0 else f"{cost}体"
        mark = RARITY_MARK.get(CARDS[c].get("rarity"), "·")
        print(f"  {i}. {mark} {c}  [{CARDS[c]['kind']}·{cs}]  {CARDS[c]['text']}")
    print(hr())
    print("输入卡牌序号出牌，其他命令： e 结束回合 / i 说明 / q 退出")


# ---------------------------------------------------------------- 主流程

def burn_tick(player, enemies, log):
    """玩家回合结束时结算灼烧：每层掉 1 血（有「烈焰」每层 4×层数），层数不衰减。"""
    n = player.power_stacks("烈焰")
    for e in enemies:
        if e["hp"] <= 0 or e.get("burn", 0) <= 0:
            continue
        tick = e["burn"] * (4 * n if n else 1)
        e["hp"] -= tick
        extra = f"（烈焰 ×{n}）" if n > 1 else ""
        log.append(f"  {e['name']} 灼烧发作 {e['burn']} 层，受到 {tick} 点伤害{extra}")


def bleed_fade(enemies, log):
    """你的回合结束：流血清空（层数只在你这一个回合内叠加，2026-12-03 定）。"""
    for e in enemies:
        if e["hp"] > 0 and e.get("bleed", 0) > 0:
            log.append(f"  {e['name']} 的流血清空（{e['bleed']} 层）")
            e["bleed"] = 0


def end_player_turn(player, enemies, log):
    player.end_turn()
    burn_tick(player, enemies, log)     # 回合结束：灼烧先结算
    slime_merge(enemies, log)           # 再判史莱姆合体
    cleanup_enemies(enemies, log)
    bleed_fade(enemies, log)            # 流血清空（层数不跨回合）


def battle(player, enemies, floor_name, policy=None):
    _CTX["policy"] = policy
    player.new_battle()
    turn = 1
    log = []
    while enemies and player.hp > 0 and turn <= 100:
        player.start_turn(enemies)
        if player.hp <= 0:
            break
        if player.stamina <= 0:
            print("\n体力见底，只能回店了。")
            return "retreat"
        fails = 0
        while True:
            show_state(player, enemies, turn)
            if log:
                print()
                for l in log[-6:]:
                    print("  " + l)
                log = []
            cmd = policy(player, enemies) if policy else input("> ")
            cmd = str(cmd).strip().lower()
            if cmd == "q":
                print("\n已退出。")
                sys.exit(0)
            if cmd == "i":
                print(CARDS_HELP)
                continue
            if cmd == "e":
                end_player_turn(player, enemies, log)
                break
            if not cmd.isdigit() or not (1 <= int(cmd) <= len(player.hand)):
                print("  ✗ 没有这张牌")
                fails += 1
                if fails >= len(player.hand) + 2:
                    print("  （没有能出的牌，自动结束回合）")
                    end_player_turn(player, enemies, log)
                    break
                continue
            idx = int(cmd) - 1
            name = player.hand[idx]
            cost = card_cost(player, name)
            if player.stamina < cost:
                print("  ✗ 体力不够，只能结束回合了")
                fails += 1
                if fails >= len(player.hand) + 2:
                    print("  （没有能出的牌，自动结束回合）")
                    end_player_turn(player, enemies, log)
                    break
                continue
            if name == "元素打击" and sum(1 for c in player.hand if c in BALLS) < 3:
                print("  ✗ 手里不足 3 张球，元素打击打不出去")
                fails += 1
                if fails >= len(player.hand) + 2:
                    print("  （没有能出的牌，自动结束回合）")
                    end_player_turn(player, enemies, log)
                    break
                continue
            need = CARDS[name].get("ammo_cost")
            if need and (need == "all" or isinstance(need, int)) and player.ammo < (1 if need == "all" else need):
                print(f"  ✗ 弹药不够（这张要 {need if need != 'all' else 1} 发，现在 {player.ammo}）")
                fails += 1
                if fails >= len(player.hand) + 2:
                    print("  （没有能出的牌，自动结束回合）")
                    end_player_turn(player, enemies, log)
                    break
                continue
            fails = 0
            player.hand.pop(idx)
            player.stamina -= cost
            print(f"\n▶ 打出 {name}  (体力 -{cost})")
            play_card(player, name, enemies, log)
            if goes_to_exhaust(player, name):
                player.exhaust.append(name)
                log.append("（消耗，下一场战斗开始时回到牌堆）")
            else:
                player.discard.append(name)
            for l in log:
                print("  " + l)
            log = []
            cleanup_enemies(enemies, log)
            if not enemies:
                break
            if player.hp <= 0:
                break

        if not enemies or player.hp <= 0:
            break
        print()
        print(hr("·"))
        for e in list(enemies):
            enemy_act(player, e, log)
            if player.hp <= 0:
                break
        for l in log:
            print(l)
        log = []
        enemies[:] = [e for e in enemies if e["hp"] > 0]
        turn += 1

    if player.hp <= 0:
        return "dead"
    if enemies:
        return "retreat"          # 打满 100 回合还没结束，按撤退处理
    if player.stamina <= 0:
        return "retreat"
    print(f"\n✔ 清空「{floor_name}」")
    return "win"


def card_reward(player, policy=None, floor_idx=0, boss=False):
    pool = [c for c in REWARD_POOL if CARDS[c].get("owner", 1) == player.char]
    picks = pick_reward_cards(pool, 3, floor_idx, boss=boss)
    odds = loot_odds(floor_idx)
    print("\n" + hr("═"))
    if boss:
        print("掉落：BOSS 战利品 · 必出金卡（输入序号，回车跳过）")
    else:
        print("掉落：选择一张卡加入卡组（输入序号，回车跳过）"
              f"   本轮概率 白 {odds['白']:.0%} / 蓝 {odds['蓝']:.0%} / 金 {odds['金']:.0%}")
    for i, c in enumerate(picks, 1):
        print(f"  {i}. {RARITY_MARK[CARDS[c]['rarity']]} {c}  "
              f"[{CARDS[c]['kind']}·{CARDS[c].get('cost', CARD_COST)}体]  "
              f"{CARDS[c]['text']}")
    while True:
        s = policy(player, None) if policy else input("> ")
        s = str(s).strip()
        if s == "":
            print("  （跳过了）")
            return
        if s.isdigit() and 1 <= int(s) <= len(picks):
            player.deck.append(picks[int(s) - 1])
            print(f"  ✔ 加入 {picks[int(s) - 1]}")
            return
        print("  ✗ 输序号，或直接回车跳过")


CARDS_HELP = """
关键词：
  格挡      挡伤害，下回合开始清空
  力量      每次攻击 +1，跨回合保留
  敏捷      下一次获得格挡时 +1，用掉就没了
  怒气      加进下一次攻击，用掉就没了
  虚弱      攻击伤害 -50%
  缓慢      获得格挡 -25%
  脆弱      受到伤害 +50%
  流血      同一回合内每次受到的伤害 +层数，层数可以叠；你的回合结束时清空
            （施加层数的牌/能力/遗物都在伤害之后结算，所以这一击吃不到新挂的层）
  灼烧      你的回合结束时发作，每层掉 1 血（有「烈焰」则每层 4 血×层数），层数一直保留
  缠绕      你的回合开始时掉血，会被格挡吃掉（和敌人的攻击一样）
  能力      打出后一直生效到本场战斗结束；同一张可以叠层，层数越大效果越强；
            能力牌打出后进消耗堆，下一场战斗开始时回到牌堆（消耗堆每场战斗重置）
  冻结      该敌人这一回合不行动，触发一次后消失
  元素共鸣  同一回合打出 火球+冰球 → 蓝火球；火球+风球 → 火龙卷；冰球+风球 → 冰暴
  骰子      掷一颗 1-6 的骰子，奇数 = 1/3/5。有的牌只在奇数/偶数/6 时生效
  指定骰子  转运、水银之蛇 可以锁定下一次掷骰的点数
  弃子      这张牌从手牌进弃牌堆时（被丢、回合结束丢掉），给 12 点格挡
  稀有度    ▢ 白 / ◆ 蓝 / ★ 金；层数越高掉落的蓝、金概率越高，BOSS 战必出金卡
  费用      每张卡自带体力费用（1–4 点，写在手牌的「N体」里）；「省力」按 25% 向下取整
  金币      开局 50，事件、商店、战斗掉落都能拿到；只能在商店和部分事件里花
  岔路      每层 2–3 个节点可选；7 层一个 Block，每个 Block 必有一只精英和一只 Boss，
            但同层一定留了别的节点，所以永远能绕开（绕开就没有它们的高额金币和必出金卡）
  眩晕      该敌人这一回合不行动，意图整体延后一回合（和「冻结」的区别：冻结用完就消失）
  饰品      神秘知识：每回合开始 +4 力量，整局有效
  弹药      角色 4 的资源：每场战斗开始 2 发；消耗弹药的卡弹药不够就打不出去
  精准      每点让「消耗弹药的卡」+1 伤害，只在本场战斗有效
  遗物      ▢白 / ◆蓝 / ✦红 / ★金 / ❋彩 五档。开局 3 个栏位，从收藏里挑着带；
            局内捡到的立刻生效、不占栏位，对局结束（不管胜败）都会存进收藏
   重复遗物 已经有的遗物还会再掉；重复的那件不生效，进材料包专供熔炉
   熔炉     地图上的 🔥 节点：一次丢 2–5 件遗物进去，有概率熔出一件更高档的
            （2 件 45% / 3 件 60% / 4 件 75% / 5 件 90%；失败则材料烧成灰）
"""


# ---------------------------------------------------------------- 金币 / 数值
# 橙子 2026-11-30：开局自带 50 金币，事件、商店都用它。

def heal(player, n):
    before = player.hp
    player.hp = min(player.max_hp, player.hp + n)
    return player.hp - before


def lose_hp(player, n):
    before = player.hp
    player.hp = max(0, player.hp - n)
    return before - player.hp


def add_stamina(player, n):
    """体力有正有负；扣到 0 以下会在下一场战斗的回合开始时按「体力见底」结算。"""
    player.stamina += n
    return player.stamina


def ask(player, question, options, default=0):
    """事件里的选择。policy 模式下问策略，拿不到合法答案就用默认项。"""
    print()
    print(f"  {question}")
    for i, opt in enumerate(options, 1):
        print(f"    {i}. {opt}")
    if _CTX["policy"] is not None:
        cmd = _CTX["policy"](player, None)
        if isinstance(cmd, str) and cmd.isdigit() and 1 <= int(cmd) <= len(options):
            return int(cmd) - 1
        return default
    while True:
        s = input("  >> ").strip()
        if s.isdigit() and 1 <= int(s) <= len(options):
            return int(s) - 1
        print("  ✗ 输序号")


# ---------------------------------------------------------------- 问号事件

def ev_sprite(player, policy):
    print("  一只绿精灵出现在你眼前，它似乎正在沉睡。")
    c = ask(player, "要惊醒它吗？", ["惊醒它", "悄悄走开"])
    if c == 0:
        print("  精灵落荒而逃，你只捡到一点精灵尘，索性服了下去。")
        add_stamina(player, 12)
        got = heal(player, 5)
        print(f"  体力 +12，生命 +{got}")
    else:
        print("  你悄悄走开，在附近幸运地捡到 30 金币。")
        gain_gold(player, 30)
        print("  金币 +30")


def ev_lake(player, policy):
    print("  一个大湖挡住了去路，码头上停着一艘船。")
    c = ask(player, "要乘船吗？", ["乘船", "绕行"])
    if c == 0:
        print("  湖中腾起巨大漩涡，你拼尽全力划到了对岸。")
        add_stamina(player, -15)
        lose_hp(player, 10)
        player.deck.append("漩涡")
        print("  体力 -15，生命 -10，获得特有金卡「漩涡」")
    else:
        print("  你不敢下水，绕湖而行，从湖边的小怪身上捡了不少金币。")
        add_stamina(player, -5)
        gain_gold(player, 25)
        print("  体力 -5，金币 +25")


def ev_bbq(player, policy):
    print("  这橡林里居然有一家烧烤摊，香味勾人。")
    c = ask(player, "要来一串吗？", ["买一串（15 金）", "离开"])
    if c == 0 and player.gold >= 15:
        player.gold -= 15
        got = heal(player, 15)
        add_stamina(player, 20)
        print(f"  你买了一串。金币 -15，生命 +{got}，体力 +20")
    elif c == 0:
        print("  你摸了摸口袋，钱不够，只能离开。")
    else:
        print("  你战胜了肚子里的咕咕叫。回头看时，烧烤摊已经不见了。")


def ev_tea(player, policy):
    print("  你误入一群穿绅士服的兔子的茶会，它们强行邀你入座。")
    c = ask(player, "要加入吗？", ["加入", "离开"])
    if c == 1:
        print("  离开是不被允许的。你被按回了椅子上。")
    print("  你被迫喝了一下午红茶，味道不错，人却被折腾得精疲力竭。")
    got = heal(player, 12)
    add_stamina(player, -25)
    print(f"  生命 +{got}，体力 -25")


def ev_goddess(player, policy):
    print("  小河里浮出一位女神：你要这把金斧子，还是银斧子，还是铁斧子？")
    print("  （可你明明没掉斧子。）")
    c = ask(player, "选哪把？", ["金斧子", "银斧子", "铁斧子"])
    if c == 0:
        print("  「你撒谎！」她震怒了。你落荒而逃，还是挨了一下，但抱住了金斧子。")
        gain_gold(player, 100)
        lose_hp(player, 20)
        print("  金币 +100，生命 -20")
    elif c == 1:
        print("  「你撒谎！」你落荒而逃，她没追上来。你捡到 30 金币。")
        gain_gold(player, 30)
        print("  金币 +30")
    else:
        print("  「你是个诚实的人。」她笑了，「我可以满足你一个愿望。」")
        w = ask(player, "许什么愿？", ["移除卡组中的一张牌", "恢复 10 血"])
        if w == 0 and player.deck:
            idx = choose_cards("选一张移除（永久）", player.deck, 1)
            for i in sorted(idx, reverse=True):
                gone = player.deck.pop(i)
                print(f"  {gone} 从卡组里消失了")
        else:
            got = heal(player, 10)
            print(f"  生命 +{got}")


def ev_beast(player, policy):
    print("  林间躺着一具腐烂的猛兽尸体。")
    c = ask(player, "怎么办？", ["采集", "离开"])
    if c == 0:
        player.meat += 30
        print("  你割下上面的腐肉。获得 30 怪物肉（厨房原料）")
    else:
        gain_gold(player, 20)
        print("  你绕开尸体走了，顺手捡到 20 金币")


def ev_crystal(player, policy):
    print("  岩壁上长着一簇魔力水晶，你把它挖了下来。")
    c = ask(player, "怎么处理？", ["服下", "带走"])
    if c == 0:
        player.max_hp = max(1, player.max_hp - 5)
        player.hp = min(player.hp, player.max_hp)
        add_stamina(player, 30)
        print("  魔力在体内涌动。生命上限 -5，体力 +30")
    else:
        player.items.append("魔力水晶")
        print("  你把水晶收进包里，可以在商店兑成 50 金币")


def ev_casino(player, policy):
    print("  你误入了怪物们开设的赌场。")
    while True:
        if player.gold < 15:
            print("  你连入场费都付不起，被赶了出来。")
            return
        c = ask(player, "要来一把吗？", ["下注（30 金）", "离开（付 15 金入场费）"])
        if c == 1:
            player.gold -= 15
            print("  你付了 15 金币入场费，离开了赌场。")
            return
        if player.gold < 30:
            print("  你的钱不够下注，只好付 15 金币走人。")
            player.gold -= 15
            return
        player.gold -= 30
        side = ask(player, "猜单还是猜双？", ["单", "双"])
        face = random.randint(1, 6)          # 这把骰子不受「转运」影响
        odd = face % 2 == 1
        print(f"  骰子落下：{face} 点（{'单' if odd else '双'}）")
        if (side == 0) == odd:
            gain_gold(player, 60)
            print("  「运气不错！」你赢了 60 金币。")
        else:
            print("  「可惜。」你输了这一把。")
        again = ask(player, "要再来一把吗？", ["再来一把", "离开"])
        if again == 1:
            print("  你离开了赌场。")
            return


def ev_shadow(player, policy):
    print("  地上出现巨大的阴影，天上好像有什么东西。")
    c = ask(player, "要往天上看吗？", ["往天上看", "无视"])
    if c == 0:
        lose_hp(player, 15)
        if "神秘知识" not in player.relics:
            player.relics.append("神秘知识")
        print("  你只瞥了一眼就双目失明、晕了过去。生命 -15")
        print("  醒来后脑子里多了些东西。获得饰品「神秘知识」（每回合开始 +4 力量）")
    else:
        print("  你无视了这个奇怪的现象，继续赶路。")


# 角色 4 的专属事件位留给角色 4 做出来以后再填；通用事件四个角色都能碰。
EVENTS = [
    ("林中的精灵", (1, 2, 3, 4), ev_sprite),
    ("湖", (1, 2, 3, 4), ev_lake),
    ("神秘烧烤摊", (1, 2, 3, 4), ev_bbq),
    ("疯狂下午茶", (1, 2, 3, 4), ev_tea),
    ("女神", (1, 2, 3, 4), ev_goddess),
    ("猛兽尸体", (1,), ev_beast),
    ("魔力水晶", (2,), ev_crystal),
    ("异世界赌场", (3,), ev_casino),
    ("巨大阴影", (1, 2, 3, 4), ev_shadow),
]


def do_event(player, policy, seen, hint=None):
    pool = [e for e in EVENTS if player.char in e[1] and e[0] not in seen]
    if hint:
        picked = [e for e in pool if e[0] == hint]
        if picked:
            pool = picked
    if not pool:
        pool = [e for e in EVENTS if player.char in e[1]]
    if not pool:
        # 还没有专属事件池的角色（角色 4）：只走通用事件
        print("  ❓ 问号事件 · 静悄悄的一段路")
        print("  这里什么都没有。")
        return
    name, _, fn = random.choice(pool)
    seen.add(name)
    print("  ❓ 问号事件 · " + name)
    print(hr())
    fn(player, policy)
    print(hr("─"))
    print(f"  现在：生命 {max(0, player.hp)}/{player.max_hp} · 体力 {player.stamina}"
          f" · 金币 {player.gold}")


# ---------------------------------------------------------------- 商店
SHOP_PRICE = {"白": 30, "蓝": 55, "金": 90}


def shop(player, policy):
    char_pool = [c for c in REWARD_POOL if CARDS[c].get("owner", 1) == player.char]
    offers = pick_reward_cards(char_pool, 5, 0)
    print("  🏮 商店 · 林中摊位")
    print(hr())
    while True:
        rows = []
        for c in list(offers):
            price = SHOP_PRICE.get(CARDS[c].get("rarity"), 40)
            rows.append((f"买 {RARITY_MARK.get(CARDS[c].get('rarity'), '·')} {c}"
                         f"（{price} 金）", ("card", c, price)))
        if "魔力水晶" in player.items:
            rows.append(("卖掉魔力水晶（50 金）", ("sell", "魔力水晶", 50)))
        rows.append(("离开", ("leave", None, 0)))

        print(f"\n  金币 {player.gold}")
        pick = ask(player, "买点什么？", [label for label, _ in rows])
        kind, what, price = rows[pick][1]
        if kind == "leave":
            print("  你离开了摊位。")
            return
        if player.gold < price:
            print("  金币不够。")
        elif kind == "card":
            player.gold -= price
            player.deck.append(what)
            offers.remove(what)
            print(f"  买下了 {what}（剩余金币 {player.gold}）")
        elif kind == "sell":
            gain_gold(player, price)
            player.items.remove(what)
            print(f"  卖掉了 {what}，金币 +{price}")
        if _CTX["policy"] is not None:      # 机器人逛一次就走，避免绕不出来
            return


# ---------------------------------------------------------------- 熔炉
FUSE_POINTS = {"白": 1, "蓝": 2, "红": 3, "金": 4, "彩": 5}
# 熔炉能熔出来的东西：某一档的哪些遗物（金档目前只有「神秘知识」，彩档还没有）
FUSE_RESULTS = {t: [n for n, d in RELICS.items() if d["rarity"] == t]
                for t in RELIC_ORDER}


def fuse_materials(player):
    """所有能扔进熔炉的东西：生效中的遗物 + 材料包里的重复件，按稀有度排。"""
    key = lambda n: RELIC_ORDER.index(RELICS[n]["rarity"])
    return sorted(player.relics, key=key) + sorted(player.relic_extra, key=key)


def fuse_chance(count):
    """扔 2–5 件：45% / 60% / 75% / 90%。"""
    return min(0.90, 0.15 + 0.15 * count)


def take_relic(player, name):
    """从身上拿走一件：优先扣材料包里的重复件，没有再扣生效中的。"""
    if name in player.relic_extra:
        player.relic_extra.remove(name)
    elif name in player.relics:
        player.relics.remove(name)
    sync_relic_strength(player)


def do_fuse(player, chosen):
    """把 chosen 里的遗物熔掉，返回熔出来的新遗物名（失败返回 None）。"""
    tiers = [RELICS[n]["rarity"] for n in chosen]
    top = max(tiers, key=lambda t: RELIC_ORDER.index(t))
    idx = RELIC_ORDER.index(top)
    if idx >= len(RELIC_ORDER) - 1:
        print("  ✗ 金档已经是最高的了（彩档还没出现在这个世界里），炉火不肯吃。")
        return None
    target = RELIC_ORDER[idx + 1]
    pool = FUSE_RESULTS.get(target) or []
    if not pool:
        print(f"  ✗ 炉子想给你一件{target}，但{target}档还没有遗物。这些先留着吧。")
        return None
    chance = fuse_chance(len(chosen))
    print(f"\n  🔥 把 {len(chosen)} 件丢进炉子…… 熔成{target}档的概率 {int(chance * 100)}%")
    print(f"     {'、'.join(chosen)}")
    for n in chosen:
        take_relic(player, n)
    if random.random() < chance:
        name = random.choice(pool)
        gain_relic(player, name)
        return name
    print("  ✗ 炉火忽明忽暗，材料烧成了一撮灰。")
    return None


def furnace(player, policy=None):
    print("  🔥 熔炉 · 锈铁炉子")
    print(hr())
    while True:
        mats = fuse_materials(player)
        if len(mats) < 2:
            print("  炉子咕嘟了一声：至少得有两件遗物才能熔。")
            return
        print(f"\n  手上能烧的遗物（{len(mats)} 件）：")
        for i, n in enumerate(mats, 1):
            tag = "（材料）" if n in player.relic_extra else ""
            print(f"    {i}. {relic_text(n)}{tag}")
        print("  （生效中的遗物熔掉会真的失去效果；一次选 2–5 件，回车离开）")
        if _CTX["policy"] is not None:
            picks = sorted(range(min(2, len(mats))))
            print(f"  机器人丢了 2 件进去。")
        else:
            raw = input("  丢哪几件 >> ").strip()
            if not raw:
                return
            picks = []
            for part in raw.replace("，", " ").replace(",", " ").split():
                if part.isdigit() and 1 <= int(part) <= len(mats):
                    idx = int(part) - 1
                    if idx not in picks:
                        picks.append(idx)
            if not (2 <= len(picks) <= 5):
                print("  ✗ 一次要丢 2 到 5 件。")
                continue
        chosen = [mats[i] for i in picks]
        do_fuse(player, chosen)
        if _CTX["policy"] is not None:
            return


# ---------------------------------------------------------------- 分支地图
NODE_BATTLE, NODE_ELITE, NODE_BOSS, NODE_EVENT, NODE_SHOP, NODE_FURNACE = (
    "战斗", "精英", "Boss", "事件", "商店", "熔炉")
SPECIAL_NODES = (NODE_ELITE, NODE_BOSS)
NODE_MARK = {NODE_BATTLE: "⚔", NODE_ELITE: "☠", NODE_BOSS: "☠☠",
             NODE_EVENT: "❓", NODE_SHOP: "🏮", NODE_FURNACE: "🔥"}
WEAK_POOL = ["敌怪1", "敌怪2", "敌怪3"]


def gen_block(block_idx):
    """生成 7 层岔路。规则：
    - 每层 2–3 个节点；
    - 每 7 层里必有 1 个精英、1 个 Boss；
    - 有精英/Boss 的那层一定还有别的节点，所以永远存在一条绕开它们路。"""
    elite_floor = random.randint(1, 4)
    boss_floor = random.choice([5, 6])
    rows = []
    block_furnace = False
    for i in range(7):
        if i == elite_floor:
            row = [NODE_ELITE]
            row += [random.choice([NODE_BATTLE, NODE_BATTLE, NODE_EVENT])
                    for _ in range(random.choice([1, 1, 2]))]
            random.shuffle(row)
        elif i == boss_floor:
            row = [NODE_BOSS, random.choice([NODE_BATTLE, NODE_BATTLE, NODE_EVENT])]
            random.shuffle(row)
        else:
            n = random.choice([2, 2, 3])
            row = []
            while len(row) < n:
                t = random.choices([NODE_BATTLE, NODE_EVENT, NODE_SHOP, NODE_FURNACE],
                                   weights=[6, 3, 1, 1])[0]
                if t == NODE_SHOP and (NODE_SHOP in row or i == 0):
                    t = NODE_BATTLE      # 一层最多一个商店，第 1 层不会撞上
                if t == NODE_FURNACE and (NODE_FURNACE in row or i == 0 or block_furnace):
                    t = NODE_BATTLE      # 熔炉：一层最多一个，一个 Block 最多一个，第 1 层没有
                elif t == NODE_FURNACE:
                    block_furnace = True
                row.append(t)
            if all(t not in (NODE_BATTLE, NODE_EVENT) for t in row):
                row[0] = NODE_BATTLE
        rows.append(row)
    # 望远镜：事件名在地图生成时就抽好，进事件时沿用它，才能真的「看见」
    hints = []
    for row in rows:
        h = [None] * len(row)
        for j, t in enumerate(row):
            if t == NODE_EVENT:
                h[j] = random.choice(EVENTS)[0]
        hints.append(h)
    _CTX["hints"] = hints
    return rows


def node_label(node):
    return f"{NODE_MARK[node]} {node}"


def reroll_row(floor_idx, old_row):
    """羽毛笔：重掷这一层的节点（有精英/Boss 的那层仍保留它们）。"""
    if NODE_ELITE in old_row or NODE_BOSS in old_row:
        special = NODE_ELITE if NODE_ELITE in old_row else NODE_BOSS
        row = [special] + [random.choice([NODE_BATTLE, NODE_BATTLE, NODE_EVENT])
                           for _ in range(random.choice([1, 1, 2]))]
        random.shuffle(row)
    else:
        n = random.choice([2, 2, 3])
        row = []
        while len(row) < n:
            t = random.choices([NODE_BATTLE, NODE_EVENT, NODE_SHOP, NODE_FURNACE],
                               weights=[6, 3, 1, 1])[0]
            if t == NODE_SHOP and (NODE_SHOP in row or floor_idx == 0):
                t = NODE_BATTLE
            if t == NODE_FURNACE and (NODE_FURNACE in row or floor_idx == 0):
                t = NODE_BATTLE
            row.append(t)
        if all(t not in (NODE_BATTLE, NODE_EVENT) for t in row):
            row[0] = NODE_BATTLE
    # 事件名同步重抽
    hints = [None] * len(row)
    for j, t in enumerate(row):
        if t == NODE_EVENT:
            hints[j] = random.choice(EVENTS)[0]
    hs = _CTX.get("hints")
    if hs and floor_idx < len(hs):
        hs[floor_idx] = hints
    return row


def node_label_for(node, player, floor_idx, idx):
    label = node_label(node)
    if node == NODE_EVENT and has_relic(player, "望远镜"):
        hs = _CTX.get("hints") or []
        if floor_idx < len(hs) and idx < len(hs[floor_idx]) and hs[floor_idx][idx]:
            label += f"（{hs[floor_idx][idx]}）"
    return label


def choose_node(row, player, floor_idx=0):
    while True:
        print("  岔路口：")
        for i, t in enumerate(row, 1):
            print(f"    {i}. {node_label_for(t, player, floor_idx, i - 1)}")
        if has_relic(player, "羽毛笔") and not player.quill_used:
            print("    0. 🪶 用羽毛笔重掷这一层的节点（每局一次）")
        if _CTX["policy"] is not None:
            _CTX["node_row"] = row
            cmd = _CTX["policy"](player, None)
            _CTX["node_row"] = None
            if isinstance(cmd, str) and cmd.isdigit() and 1 <= int(cmd) <= len(row):
                return int(cmd) - 1
            return 0
        s = input("  走哪条 >> ").strip()
        if s == "0" and has_relic(player, "羽毛笔") and not player.quill_used:
            player.quill_used = True
            row[:] = reroll_row(floor_idx, row)
            print("  羽毛笔一划：这条路重新长出岔口。")
            continue
        if s.isdigit() and 1 <= int(s) <= len(row):
            return int(s) - 1
        print("  ✗ 输序号")


def scale_enemies(enemies, block_idx):
    """第 2 圈起怪物变强：血量 +35%/圈，力量 +2/圈。"""
    if block_idx <= 0:
        return enemies
    mul = 1 + 0.35 * block_idx
    for e in enemies:
        e["max_hp"] = int(round(e["max_hp"] * mul))
        e["hp"] = e["max_hp"]
        e["strength"] += 2 * block_idx
    return enemies


def make_node_enemies(node, block_idx, floor_in_block):
    if node == NODE_BOSS:
        return scale_enemies(make_enemies("大树精"), block_idx)
    if node == NODE_ELITE:
        return scale_enemies(make_enemies(random.choice(ELITE_POOL)), block_idx)
    if block_idx == 0 and floor_in_block <= 1:
        wave = random.choice(WEAK_POOL)
    else:
        wave = (random.choice(WEAK_POOL) if random.random() < 0.45
                else random.choice(STRONG_POOL))
    return scale_enemies(make_enemies(wave), block_idx)


GOLD_DROP = {NODE_BATTLE: (12, 22), NODE_ELITE: (30, 40), NODE_BOSS: 60}


def main():
    global RUN_STAMINA
    seed = None
    char = None
    if "--seed" in sys.argv:
        try:
            seed = int(sys.argv[sys.argv.index("--seed") + 1])
        except (IndexError, ValueError):
            pass
    if "--stamina" in sys.argv:
        try:
            RUN_STAMINA = int(sys.argv[sys.argv.index("--stamina") + 1])
        except (IndexError, ValueError):
            pass
    if "--char" in sys.argv:
        try:
            char = int(sys.argv[sys.argv.index("--char") + 1])
        except (IndexError, ValueError):
            pass
    random.seed(seed)

    print(hr("═"))
    print("  《Selene's Black Tide Restaurant》")
    print("  肉鸽部分 · 文本试玩原型")
    print(hr("═"))
    if char not in CHARS:
        print("  选角色：")
        for cid, info in CHARS.items():
            print(f"    {cid}. {info['name']}  生命 {info['hp']}  每回合抽 {info['draw']}")
            print(f"       能力：{info['ability']}")
        while True:
            s = input("  输入角色序号 >> ").strip()
            if s.isdigit() and int(s) in CHARS:
                char = int(s)
                break
            print("  ✗ 输角色序号")
    info = CHARS[char]
    print(f"  角色 {char}「{info['name']}」  生命 {info['hp']}  每回合抽 {info['draw']}")
    print(f"  整局体力 {RUN_STAMINA}，卡牌按各自的费用扣体力")
    print(f"  地图是岔路：每层 2–3 个节点可选，7 层一个 Block")
    print("  每个 Block 里必有一只精英和一只 Boss，但总有一条路能绕开它们")
    print(f"  开局 {GOLD_START} 金币：问号事件、商店都花/赚金币")
    print(hr("═"))

    load_collection()
    owned = _COLLECTION["owned"]
    if owned:
        print(f"  遗物收藏：{collection_count()} 件（{len(owned)} 种），开局可以带最多 {RELIC_SLOTS} 个")
    else:
        print("  遗物收藏：还没有东西。打赢弱怪就有机会捡到。")
    print(hr("═"))
    input("回车开始 >> ")

    player = Player(char)
    choose_start_relics(player)
    run_run(player)


def run_run(player, policy=None, max_floors=None):
    """跑一整局：7 层一个 Block，每层 2–3 个岔路节点。
    policy(player, enemies) -> 命令字符串；None 表示由玩家输入。"""
    _CTX["policy"] = policy
    loot = []
    cleared = 0
    cause = "回店"
    rows, block = [], -1
    seen_events = set()
    while max_floors is None or cleared < max_floors:
        this_block, i = divmod(cleared, CYCLE)
        if this_block != block:
            block = this_block
            rows = gen_block(block)
            seen_events = set()
        row = rows[i]
        print("\n" + hr("═"))
        print(f"  ▶ 第 {cleared + 1} 层（第 {block + 1} 圈）   "
              f"体力 {player.stamina}/{RUN_STAMINA}   金币 {player.gold}")
        print(hr("═"))
        pick = choose_node(row, player, i)
        node = row[pick]
        hs = _CTX.get("hints") or []
        hint = hs[i][pick] if (i < len(hs) and pick < len(hs[i])) else None

        if node in (NODE_BATTLE, NODE_ELITE, NODE_BOSS):
            enemies = make_node_enemies(node, block, i)
            enemy_names = [e["name"] for e in enemies]
            res = battle(player, enemies, node_label(node), policy)
            if res == "dead":
                print("\n" + hr("═"))
                print(f"  ✘ 倒在第 {cleared + 1} 层的「{node}」里。")
                print("  没带回任何东西（原型规则：倒了 = 全丢）。")
                if player.relics or player.relic_extra:
                    save_collection(player.relics + player.relic_extra)
                    print(f"  但遗物是收藏品，这 {len(player.relics) + len(player.relic_extra)} 件已经带出去了。")
                print(hr("═"))
                return {"win": False, "cleared": cleared, "loot": [],
                        "relics": list(player.relics),
                        "stamina": player.stamina, "cause": "生命归零"}
            if res == "retreat":
                cause = "体力见底"
                break
            relic_battle_end(player)
            drop = GOLD_DROP[node]
            gain = random.randint(*drop) if isinstance(drop, tuple) else drop
            gain = gain_gold(player, gain)
            loot.append(random.choice(LOOT_TABLE))
            if node != NODE_BATTLE:
                loot.append(random.choice(LOOT_TABLE))
            print(f"\n  💰 金币 +{gain}（现在 {player.gold}）")
            card_reward(player, policy, floor_idx=cleared, boss=(node == NODE_BOSS))
            drop_name = roll_relic_drop(player, relic_drop_kind(node, enemy_names))
            if drop_name:
                gain_relic(player, drop_name)
        elif node == NODE_EVENT:
            do_event(player, policy, seen_events, hint=hint)
        elif node == NODE_FURNACE:
            furnace(player, policy)
        else:
            shop(player, policy)

        if player.hp <= 0:          # 事件也可能把血扣没
            print("\n" + hr("═"))
            print(f"  ✘ 倒在第 {cleared + 1} 层。")
            print("  没带回任何东西（原型规则：倒了 = 全丢）。")
            if player.relics or player.relic_extra:
                save_collection(player.relics + player.relic_extra)
                print(f"  但遗物是收藏品，这 {len(player.relics) + len(player.relic_extra)} 件已经带出去了。")
            print(hr("═"))
            return {"win": False, "cleared": cleared, "loot": [],
                    "relics": list(player.relics),
                    "stamina": player.stamina, "cause": "生命归零"}
        cleared += 1

    print("\n" + hr("═"))
    print(f"  ✔ 回店结算（{cause}）")
    print(f"  推进到第 {cleared} 层（第 {block + 1} 圈）   卡组 {len(player.deck)} 张")
    print(f"  剩余体力 {player.stamina}/{RUN_STAMINA}   生命 {max(0, player.hp)}/{player.max_hp}"
          f"   金币 {player.gold}")
    if player.relics or player.relic_extra:
        print(f"  遗物：{'、'.join(player.relics)}")
        if player.relic_extra:
            print(f"  材料（重复）：{'、'.join(player.relic_extra)}")
        save_collection(player.relics + player.relic_extra)
        print(f"  已收进遗物收藏（现在 {collection_count()} 件）")
    if player.meat:
        print(f"  怪物肉：{player.meat}")
    if player.items:
        print(f"  道具：{'、'.join(player.items)}")
    print(f"  战利品：{'、'.join(loot) if loot else '空手而归'}")
    print(hr("═"))
    print("  这些东西第二天营业能用（经营部分未实现）")
    return {"win": False, "cleared": cleared, "loot": loot,
            "relics": list(player.relics),
            "stamina": player.stamina, "cause": cause}


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n已中断。")
