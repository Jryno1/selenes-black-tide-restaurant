---
title: M1 配置表字段说明
status: 草稿
updated: 2026-12-02
owner: Alvin
tags: [技术, 配置表, M1]
---

# M1 配置表字段说明（`src/data/`）

> 面向 M2 经营规则（南风）、M4/M6 肉鸽规则（azike）、M3/M5 界面（Alvin）及组长验收。
> 范围：第一个里程碑「W1 灰盒可玩」所需全部数字；所有演示参数均照抄设计文档，未写明的项填 `null` 标「未定」。
> 自动校验脚本：在仓库根目录运行 `python tools/check_data.py`（仅用 Python 标准库）。

## 通用约定

- **术语对齐**：业务概念键名严格取自 `AGENTS.md` 第 6 节；普通属性字段（如 `cook_minutes`、`price`、`max_hand`）在本表说明，不重复进术语表。
- **状态列枚举**：第 1～7 节所有表格的「状态」列仅使用四个词：`已定`（组长或设计已确认/采纳）、`提案`（文档讨论中或待拍板）、`演示`（仅来自 `game.py` 或文档示例、未经组长拍板）、`未定`（文档未写、填 `null`）；日期与新旧口径对照统一写在「说明」列。
- **实体集合格式**：实体表采用 `id -> 对象` 字典且对象内带 `id` 字段，由 `tools/check_data.py` 检验无重复 ID 且键一致。
- **单一数据源**：每天经营扣行动力只在 `demo_rules.json` 的 `kitchen.daily_action_point_cost` 存放；蔬菜收获周期只在 `ingredients.json` 的 `harvest_cycle_weeks` 存放，不在 `w1_initial.json` 重复写。
- **稀有度枚举对照（`rarity`）**：数据层不写颜色名，统一用 `common`（白 / 普通）、`uncommon`（蓝 / 稀有）、`rare`（金 / 高稀），对应 `game.py` 的「白 / 蓝 / 金」；UI 颜色映射按 ADR 0004 走。
- **`relic` 命名**：中文统一称「遗物」（`game.py` 里叫「饰品」）。本批次仅登记被「巨大阴影」事件直接引用的 `arcane_knowledge`（神秘知识），完整遗物系统放后续批次。
- **已确认删除的规则（不写入 JSON）**：① 怪物每圈血量 +35% / 力量 +2（橙子 12-01 确认删除，见 `alvinczq7-cell/map-design/推演-橙子新增规则核对.md`）；② 地牢商店卖体力 +20 / 40 金（同上，已删）。
- **`dish_c` 暂不建条目**：已在 `AGENTS.md` 术语表预留 key，但耗时、售价、配方全未定，`recipes.json` 暂不建空条目，列于第 9 节待定清单。

---

## 1. `w1_initial.json`（开局状态）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `week` | 开局周次（1） | 周 | `W1数值清单.md` 一节 | 已定 | — |
| `calendar.days_per_week` | 每周天数（7） | 天/周 | `AGENTS.md` 七节 / 企划书 | 已定 | — |
| `calendar.weeks_per_year` | 每年周数（52） | 周/年 | `AGENTS.md` 七节 | 已定 | — |
| `gold` | 开局资金（3000） | ￥ | `docs/10-design/系统-经营供给.md`「W1 初始」表（157 行） | 提案 | 刚好够第一周工资；源文档整体讨论中 |
| `reputation` | 开局餐厅风评（30） | 分 | `W1数值清单.md` 一节 | 提案 | 待拍 |
| `action_point.weekly_total` | 每周总行动力（14） | 点/周 | `AGENTS.md` 六节 / 企划书 | 已定 | — |
| `action_point.dungeon_run_cost` | 每周下地牢消耗行动力（1） | 点/次 | `AGENTS.md` 六节 | 已定 | — |
| `restaurant.floor` | 初始楼层（1） | 层 | `W1数值清单.md` 一节 | 已定 | — |
| `restaurant.table_count` | 初始桌子数（10） | 桌 | `W1数值清单.md` 一节 | 已定 | — |
| `restaurant.seats_per_table` | 每桌座位数（3） | 座/桌 | `W1数值清单.md` 一节 | 已定 | — |
| `restaurant.seat_count` | 初始总座位数（30） | 座 | `W1数值清单.md` 一节 | 已定 | `check_data.py` 校验 `seat_count = table_count × seats_per_table` |
| `kitchen.stove_slot` | 初始灶位数（1） | 个 | `W1数值清单.md` 二节 | 已定 | — |
| `kitchen.kitchen_level` | 初始厨房等级（1） | 级 | 企划书 / `W1数值清单.md` 二节 | 已定 | — |
| `kitchen.staff[].staff_multiplier` | 厨师长产能倍率（2） | 倍 | `W1数值清单.md` 二节 | 提案 | — |
| `kitchen.staff[].business_hours` | 厨师长每日工时（8） | 小时/天 | `W1数值清单.md` 二节 | 提案 | — |
| `kitchen.staff[].wage` | 厨师长周薪（2000） | ￥/周 | `W1数值清单.md` 二节 | 已定 | — |
| `garden.plot_count` | 菜园种植位总数（300） | 个 | `W1数值清单.md` 四节 | 已定 | — |
| `garden.ready_to_harvest` | 开局是否全部可立即收获（true） | 布尔 | `W1数值清单.md` 四节 | 已定 | — |
| `garden.initial_crop.veg_a/b/c` | 开局已种好蔬菜（150/100/50） | 份 | `W1数值清单.md` 四节 | 已定 | 蔬菜收获周期见 `ingredients.json` |
| `cellar.meat_pool_capacity` | 地窖肉池上限（500） | 份 | `W1数值清单.md` 五节 | 已定 | 2026-11-29 组长定 |
| `cellar.veg_pool_capacity` | 地窖菜池上限（500） | 份 | `W1数值清单.md` 五节 | 已定 | 2026-11-29 组长定 |
| `cellar.initial_stock.*` | 开局地窖初始库存（全 0） | 份 | `W1数值清单.md` 四、七节 | 已定 | — |
| `dungeon_run.character_id` | 默认角色（`char_1`） | ID | `game.py` (`53177b2`) | 演示 | — |
| `dungeon_run.stamina` | 初始整局体力（130） | 点 | `W1数值清单.md` 六节 | 已定 | 2026-12-01 修订 |
| `dungeon_run.stamina_options` | 初始体力双口径（`latest_130`: 130 / `legacy_game_py_100`: 100） | 点 | `W1数值清单.md` 六节 vs `game.py` | 已定 | 有新旧对照 |
| `dungeon_run.run_gold` | 肉鸽开局局内金币（50） | 金币 | `系统-肉鸽地图.md` / `game.py` | 已定 | 2026-11-30 橙子定 |
| `unlocked_recipes` | 开局已学会成品菜（`dish_a`/`dish_b`） | ID 列表 | `W1数值清单.md` 三节 | 演示 | — |

---

## 2. `ingredients.json`（食材与地窖池）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `cellar_pools.meat_pool.initial_capacity` | 地窖肉池容量（500） | 份 | `W1数值清单.md` 五节 | 已定 | 2026-11-29 组长定 |
| `cellar_pools.veg_pool.initial_capacity` | 地窖菜池容量（500） | 份 | `W1数值清单.md` 五节 | 已定 | 2026-11-29 组长定 |
| `ingredients.meat` | 肉（来源 `dungeon_run`，入 `meat_pool`） | — | `W1数值清单.md` 五、六节 | 已定 | — |
| `ingredients.seasoning` | 调料（来源 `dungeon_run`，`cellar_pool: null`） | — | `W1数值清单.md` 五、六节 | 未定 | 来源已定，地窖归属池未定 |
| `ingredients.special_item` | 特殊道具（来源 `dungeon_run`，`cellar_pool: null`） | — | `W1数值清单.md` 六节 | 未定 | 具体内容与地窖归属池未定 |
| `ingredients.veg_a/b/c` | 蔬菜 A/B/C（来源 `garden`，入 `veg_pool`，周期 1/1.5/2 周） | 周 | `W1数值清单.md` 四、五节 | 已定 | `harvest_cycle_weeks` 唯一存放处 |

---

## 3. `recipes.json`（成品菜）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `recipes.dish_a` | 成品菜 A（暂名「烤肉」，低档，30 min，100 ￥，肉 1 + 蔬菜 A 1） | min / ￥ / 份 | `W1数值清单.md` 三节、`系统-经营供给.md` 二节 | 演示 | 菜名与参数为演示值 |
| `recipes.dish_b` | 成品菜 B（中档，50 min，300 ￥，肉 1 + 蔬菜 B 1 + 调料 1） | min / ￥ / 份 | `W1数值清单.md` 三节、`系统-经营供给.md` 二节 | 演示 | 菜名与参数为演示值 |
| `recipes.*.contains_monster_meat` | 是否含怪物肉（用于午夜班暴毙判定） | 布尔 | `系统-经营供给.md` 四节 ③ | 已定 | — |

---

## 4. `demo_rules.json`（经营规则参数）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `kitchen.minutes_per_hour` | 小时换算分钟（60） | min/h | `系统-经营供给.md` 一节 | 已定 | — |
| `kitchen.staff_stacking_mode` | 多厨师倍率叠加方式（`additive` 加法） | 枚举 | `系统-经营供给.md` 一节 | 已定 | — |
| `kitchen.max_chefs_per_stove_slot` | 一灶一人上限（1） | 人/灶 | `系统-经营供给.md` 一节 | 已定 | — |
| `kitchen.daily_action_point_cost` | 每天经营扣行动力（`null`） | 点/天 | 文档未写 | 未定 | 唯一存放处，文档未定细则 |
| `guest_demand.guest_formula_divisor` | 来客公式除数（`seat_count × reputation ÷ 100`） | — | `W1数值清单.md` 一、九节 | 已定 | 已采纳 |
| `guest_demand.dishes_per_guest_min/max` | 每人点菜下/上限（2～3） | 道/人 | `W1数值清单.md` 一节 | 已定 | — |
| `guest_demand.dishes_per_guest_expected` | 预期均值（2.5）与 `demand_rounding: "floor"` | 道/人 | `W1数值清单.md` 一节 | 提案 | — |
| `guest_demand.shifts` | 每日两班（`day_shift` / `midnight_shift`） | 列表 | `W1数值清单.md` 一节 | 已定 | — |
| `reputation.k` / `k_options` | 风评涨速 `k`（默认 1.5；旧企划书 1.0） | — | `系统-经营供给.md` 四节、`W1数值清单.md` 九节 | 已定 | 2026-11-28 组长定；有新旧对照 |
| `reputation.s0` / `satisfaction_cap` | 及格线 `0.9` / 满足率封顶 `1.0` | 比例 | `系统-经营供给.md` 四节 ① | 已定 | — |
| `reputation.min` / `max` | 风评范围（0～100） | 分 | 企划书 / `系统-经营供给.md` | 已定 | — |
| `reputation.leftover_rule` | 剩菜处理（`waste` 仅浪费食材无收入） | 枚举 | `系统-经营供给.md` 四节 ①（待拍板 #1） | 提案 | 讨论中 |
| `special_order.start_week` | 特殊单开放周（第 2 周，W1 不出） | 周 | `系统-经营供给.md` 三节、`W1数值清单.md` 九节 | 已定 | 2026-11-29 定 |
| `special_order.daily_count_distribution` | W2 起每日数量分布（1 个 50% / 2 个 50%，上限 2） | 概率 | `系统-经营供给.md` 三节 | 已定 | 2026-11-29 定 |
| `special_order.example_recipe_id/count` | 示例单（5 份 `dish_b`） | 份 | `系统-经营供给.md` 三节 | 演示 | — |
| `special_order.reward_gold` | 特殊单金币奖励（+1000 ￥） | ￥ | `系统-经营供给.md` 三节 | 演示 | 示例单金额 |
| `special_order.reward_reputation` | 特殊单风评奖励（+0.15 风评） | 分 | `系统-经营供给.md` 三节、`W1数值清单.md` 九节 | 已定 | — |
| `special_order.match_mode` | 完成判定（当天端出即算，不逐份匹配） | 枚举 | `系统-经营供给.md` 三节 | 已定 | — |
| `guest_death.*` | 午夜班售出怪物肉菜品时 5% 触发，风评 −0.3 | 概率 / 分 | `系统-经营供给.md` 四节 ③、`W1数值清单.md` 九节 | 已定 | — |

---

## 5. `cards_char1.json`（角色 1 与卡牌）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `character.hp` / `draw_per_turn` / `max_hand` | 角色 1 生命 50、每回合抽 6、手牌上限 10 | 点 / 张 | `game.py` (`53177b2`) 39–41、214 行 | 演示 | — |
| `character.deck` | 初始 9 张牌（4 `strike` + 4 `defend` + 1 `heavy_strike`） | ID 列表 | `game.py` (`53177b2`) 215 行 | 演示 | — |
| `combat_status_rules.*` | 虚弱伤 ×0.5、缓慢防 −25%、脆弱受击 ×1.5 | 倍率 | `game.py` (`53177b2`) 754、779、1143 行 | 演示 | — |
| `power_rules.*` | 省力费用 ×0.75 向下取整、越战越勇每 10 伤抽 1、拉伸每 5 伤 1 格挡 | 倍率 / 伤害 | `game.py` (`53177b2`) 305、795、802 行 | 演示 | — |
| `reward_rarity_odds.*` | 稀有度权重（白 0.80 / 蓝 0.17+0.03/层封顶 0.45 / 金 0.03+0.02/层封顶 0.25，白保底 0.05；3 选 1；Boss 必出 `rare`） | 概率 / 张 | `game.py` (`53177b2`) 323–353、1372 行 | 演示 | — |
| `shop.*` | 每次摆 3 张卡（`common` 30 / `uncommon` 55 / `rare` 90 金）、生命 +10（30 金） | 金币 / 点 | `系统-肉鸽地图.md`、`game.py` 1645–1660 行、`推演-橙子新增规则核对.md` | 演示 | 不含已删体力 +20；最终商品与定价待拍板 |
| `cards.*` | 角色 1 全部 23 张卡（3 初始 + 19 奖励池 + 1 事件卡 `vortex`）：费用 1–4、稀有度、效果 `ops` | 体力 / 数值 | `game.py` (`53177b2`) 63–97、207–209、245–298 行 | 演示 | 指令语义见第 8.1 节 |

> 注：`game.py` 第 94 行 `省力` 文案写「每第 4 张牌免费」，而同文件第 304–306 行实际代码与企划书均为「费用 ×0.75 向下取整（1 费变 0）」，本表按实际公式记录。

---

## 6. `enemies_map1.json`（地图 1 敌人）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `slime_rules.*` | 史莱姆合体阈值 ≤6 血、合体为 `slime_medium`（30 血）、残血融入 +15 血、中只死后裂 2 只 10 血小只 | 生命 / 只 | `game.py` (`53177b2`) 400–475 行 | 演示 | — |
| `node_encounter_pools.*` | 各节点遭遇池（`weak` / `trio` / `strong` / `elite` / `boss`） | ID 列表 | `game.py` (`53177b2`) 411–435、1700 行 | 演示 | — |
| `waves.*` | 固定多怪波次：`trio_wave`（三小只 A/B/C）、`elite_2`（4×`slime_small`） | ID 列表 | `game.py` (`53177b2`) 426–433 行 | 演示 | — |
| `enemies.*` | 地图 1 全部 13 种敌怪（`enemy_1/2/3`、`trio_a/b/c`、`enemy_5/6/7`、`elite_1`、`slime_small/medium`、`boss_treant`）血量与意图循环 | 生命 / 意图 | `game.py` (`53177b2`) 376–408 行 | 演示 | 指令语义见第 8.2 节 |

> 注：橙子 12-01 已确认删除「怪物每圈血量 +35% / 力量 +2」，本表不包含每圈成长字段。

---

## 7. `dungeon.json`（地牢地图、掉落与事件）

| 字段路径 | 中文含义 | 单位 | 出处 | 状态 | 说明 |
|---|---|---|---|---|---|
| `map_cycle.layers_per_cycle` / `endless` | 每圈 7 层，无尽向上延伸 | 层 / 布尔 | `W1数值清单.md` 六节、`推演-橙子新增规则核对.md` | 已定 | 2026-12-01 定 |
| `map_cycle.min/max_nodes_per_layer` | 每层 2～3 节点、只连相邻列、必有路绕开精英与 Boss | 个 / 布尔 | `W1数值清单.md` 六节、`系统-肉鸽地图.md` | 已定 | 2026-11-30 定 |
| `map_cycle.elite_per_cycle` | 每圈固定出现 1 只精英 | 个 | `系统-肉鸽地图.md` 18 行 | 已定 | 2026-11-30 橙子定 |
| `map_cycle.elite_layer_in_cycle_range` | 精英出现层范围（圈内第 2～5 层，对应 `game.py` 索引 1～4） | 层 | `game.py` 1708 行、`系统-肉鸽地图.md` 69 行 | 演示 | 具体出现层待拍板 |
| `map_cycle.boss_layer_in_cycle` / `options` | 默认第 7 层出 Boss（`game.py` 为第 6 或 7 层随机） | 层 | `W1数值清单.md` 六节 vs `game.py` 1709 行 | 已定 | 有新旧对照（清单第 7 层 vs `game.py` 6/7 层） |
| `map_cycle.shop_min_layer_in_cycle` / `max_shops_per_layer` | 第 1 层不出商店，同层最多 1 个商店 | 层 / 个 | `系统-肉鸽地图.md`、`game.py` 1726 行 | 演示 | 来自 `game.py` 与地图原型 |
| `map_cycle.normal_node_weights` | 常规节点权重（战斗 6 : 事件 3 : 商店 1） | 权重 | `game.py` 1724–1725 行 | 演示 | — |
| `map_cycle.first_cycle_weak_only_max_layer` / `battle_weak_probability` | 第 1 圈前 2 层必弱怪，之后弱怪 45% / 强怪 55% | 层 / 概率 | `game.py` 1774–1778 行 | 演示 | — |
| `map_cycle.trio_in_branched_map` | 分叉图中三小只是否进入普通战斗池（`null`） | 布尔 | `game.py` 分叉图未放入，`W1数值清单` 掉落表有 | 未定 | — |
| `stamina_rules.room_entry_cost` / `options` | 进房间扣 3 体力（`game.py` 旧版为 0） | 点/房 | `W1数值清单.md` 六节 vs `game.py` | 已定 | 2026-11-30 定；有新旧对照 |
| `stamina_rules.retreat_allowed_on_non_combat_node` / `death_loses_loot` | 非战斗节点可撤离；生命归零掉落全丢 | 布尔 | `原型任务说明.md`、`game.py` 1862 行 | 演示 | — |
| `w1_meat_guarantee.*` | 仅第 1 周生效，带回不足 154 肉补到 154 | 周 / 肉 | `W1数值清单.md` 六节 | 已定 | 2026-12-01 定 |
| `depth_multiplier` | 深度系数：1～7 层 ×1.0、8～14 层 ×1.4、15+ 层 ×1.8 | 倍率 | `W1数值清单.md` 六节 | 提案 | 怪物每圈成长已删，是否保留待确认 |
| `loot_ratio_reference` | 掉落比例参考（肉 85% / 调料 12% / 特殊道具 3%） | 比例 | `W1数值清单.md` 六节 | 提案 | — |
| `node_loot.weak/trio/strong/boss` | 基础掉落肉 / 调料 / 特殊道具（Boss 必掉 1 `special_item`） | 份 | `W1数值清单.md` 六节 | 提案 | 节点基础值，再乘深度系数 |
| `node_loot.*.run_gold_min/max` | 节点局内金币（普通战 12～22、精英 30～40、Boss 60、事件 `null`、商店 0） | 金币 | `系统-肉鸽地图.md`、`game.py` | 演示 | 来自 `game.py` 与地图文档 |
| `node_loot.elite` | 肉 35、调料 13；30% 掉 1 件稀有（`rare_drop_item_id: null`） | 份 / 概率 | `W1数值清单.md` 六节 | 提案 | 30% 稀有是否等于 `special_item` 未定 |
| `node_loot.event` | 默认 `loot_mode: "event_table"`，保留清单旧表 `10~15 肉 / 0~5 调料 / 20% 空手`；通用金币 `null` | 份 / 概率 | `推演-橙子新增规则核对.md` vs `W1数值清单.md` 六节 | 已定 | 2026-12-01 橙子确认走 7 条事件表；有新旧对照 |
| `node_loot.shop` | 0 肉 0 调料 0 金币（不打架） | 份 | `W1数值清单.md` 六节 | 提案 | — |
| `legacy_straight_line_reference` | 旧 7 层直线对照（弱 弱 弱 三 强 精 Boss = 180 肉 / 56 调料） | 节点列表 | `W1数值清单.md` 六节「自洽检查」 | 提案 | 校验基准，用于算例核对 |
| `event_rules.*` / `event_relics.*` / `events.*` | 均匀抽、同圈不重复；7 条事件及「巨大阴影」遗物 `arcane_knowledge`（每回合 +4 力量） | 各选项数值 | `Shadorange/map/事件.md`、`game.py` (`53177b2`) 1467–1635 行 | 演示 | 6 条通用事件归属 `char_1/2/3`，猛兽尸体仅属 `char_1` |

---

## 8. 效果指令表（`cards_char1.json` / `enemies_map1.json`）

> 供 M4 肉鸽战斗实现（azike）对照；`tools/check_data.py` 会校验两张 JSON 中出现的全部指令均已登记在此表。行号均对应 `Shadorange/character/角色1/game.py`（提交 `53177b2`）。

### 8.1 卡牌效果指令（`cards_char1.json` · `ops`）

| 指令名 | 参数 | 中文意思 | `game.py` 行号 |
|---|---|---|---|
| `dmg` | `[amount: int]` | 对首个存活敌人造成基础 `amount` 点伤害（加玩家力量、消耗怒气、结算敌方流血，受虚弱 `// 2` 与 `flat_penalty` 影响，先扣敌格挡再扣血；实际掉血触发越战越勇 / 拉伸 / 刺伤） | 772–812、835–839 |
| `dmg_all` | `[amount: int]` | 对全体存活敌人各造成基础 `amount` 点伤害（每个目标独立按 `dmg` 伤害公式结算） | 840–844 |
| `dmg_hand` | `[amount: int]` | 统计当前剩余手牌中攻击牌数量并 +1（计入自身），对首个存活敌人连续发动该次数的基础 `amount` 点攻击 | 845–851 |
| `block` | `[amount: int]` | 玩家获得格挡：若处于缓慢先 `int(amount * 0.75)`，再加上当前敏捷（正敏捷生效后清零），结果 > 0 时累加至格挡 | 752–759、852–855 |
| `draw` | `[count: int]` | 抽 `count` 张牌入手（抽牌堆空时将弃牌堆洗回；手牌达到 `max_hand` 上限时停止） | 661–674、856–858 |
| `strength` | `[amount: int]` | 玩家力量 `+amount`，整场战斗持续，每点令攻击基础伤害 +1（`game.py` 内部简写为 `str`） | 774、859–861 |
| `dexterity` | `[amount: int]` | 玩家敏捷 `+amount`，一次性生效：下次获得格挡时附加并清零（`game.py` 内部简写为 `dex`） | 755–759、862–864 |
| `rage` | `[amount: int]` | 玩家怒气 `+amount`，一次性生效：下次攻击结算时附加至伤害并清零 | 775–777、865–867 |
| `power` | `[power_id: str]` | 施加整场战斗持续且可叠层的能力（`fight_stronger` 越战越勇 / `save_energy` 省力 / `stretch` 拉伸 / `pierce_bleed` 刺伤）；能力牌打出后进消耗堆 | 304–306、657–659、791–807、888–890 |
| `thorns` | 无参数 | 本回合开启招架反弹：敌方本回合攻击中被玩家格挡的点数等量反弹给该敌人，下回合开始重置 | 688、868–870、1147–1149 |
| `stun` | 无参数 | 使首个存活敌人眩晕 1 回合：跳过其下次行动且意图指针不前进（意图延迟 1 回合） | 883–887、1113–1116 |
| `weak_self` | 无参数 | 预约玩家下回合获得 1 层虚弱（下回合玩家每次攻击伤害 `// 2`） | 682、778–779、874–876 |
| `slow_self` | 无参数 | 预约玩家下回合获得 1 层缓慢（下回合玩家获得格挡先乘 `0.75` 取整） | 683、753–754、877–879 |
| `flat_penalty` | `[amount: int]` | 预约玩家下回合每次攻击伤害固定减少 `amount`（下限为 0，多次施加取较大值） | 685、780–781、880–882 |
| `double_next` | 无参数 | 令本场打出的下一张非「双重释放」卡牌执行两次全部 `ops`（仅消耗一次体力费用） | 826–832、871–873 |

### 8.2 敌人意图指令（`enemies_map1.json` · `intents`）

| 指令名 | 参数 | 中文意思 | `game.py` 行号 |
|---|---|---|---|
| `atk` | `[base_dmg: int, hits: int]` | 攻击玩家 `hits` 次；每次伤害 `max(0, base_dmg + 敌人力量)`，依次结算敌方虚弱 `// 2`（减 1 层）、敌方怒气（加伤并清零）、玩家脆弱 `int(d * 1.5)`，先扣格挡再扣血，被格挡部分若玩家有 `thorns` 则等量反弹给该敌人 | 1132–1149 |
| `block` | `[amount: int]` | 敌人自身获得 `amount` 点格挡（`game.py` 内部简写为 `blk`） | 1153–1155 |
| `strength` | `[amount: int]` | 敌人自身力量 `+amount`，整场战斗持续（`game.py` 内部简写为 `str`） | 1150–1152 |
| `debuff` | `[status: str]` | 预约玩家下回合获得 1 层负面状态：`weak`（虚弱）/ `slow`（缓慢）/ `vulnerable`（脆弱）（`game.py` 传中文名） | 682–686、1156–1163 |
| `multi` | `[sub_intents: list]` | 复合意图：同一回合按列表顺序依次执行 `sub_intents` 中的每条子意图 | 1128–1131 |
| `drain` | `[base_dmg: int]` | 吸血攻击：对玩家造成 `max(0, base_dmg + 敌人力量)` 伤害（先扣格挡，不吃脆弱与反弹），敌人回复等于玩家实扣血量 `taken` 的生命（不超过 `max_hp`） | 1164–1167 |
| `entangle` | `[stacks: int]` | 给玩家叠加 `stacks` 层缠绕；玩家每回合开始、清格挡前受到等于层数的伤害（可被上回合留下的格挡抵消），层数不自动衰减 | 678–681、1171–1174 |
| `rage` | `[amount: int]` | 敌人自身怒气 `+amount`，一次性生效：下次 `atk` 攻击时加伤并清零 | 1139–1141、1168–1170 |

---

## 9. 待定与文档差异汇总（待组长 / 橙子拍板）

1. **每天经营消耗行动力 (`demo_rules.kitchen.daily_action_point_cost`)**：文档只定每周 14 点、早晚各一行动点、其中 1 点用于肉鸽，单日扣减规则未明（填 `null`）。
2. **成品菜 C (`dish_c`)**：耗时、售价、配方全未定，`recipes.json` 暂未建条目。
3. **调料与特殊道具的地窖池归属**：文档只定地窖肉池 500、菜池 500，调料和特殊道具的存放池未定（填 `null`）。
4. **特殊道具 (`special_item`) 具体内容与用途**：未定。
5. **精英「30% 掉 1 件稀有」是否等于 Boss 必掉的 `special_item`**：文档未明，`dungeon.json` 暂分开记录且 `rare_drop_item_id: null`。
6. **商店最终商品清单与售价**：已删「体力 +20（40 金）」，剩余商品（买卡 / 买血）与正式经营应急商店的定价均待拍板。
7. **问号事件掉落与通用金币**：已按橙子 12-01 确认默认走 7 条事件表（仅猛兽尸体给 30 肉、无通用金币范围），与 `W1数值清单.md` 旧表（10～15 肉 / 0～5 调料 / 20% 空手）存在差异；具体事件金币按 7 条事件逐条写明。
8. **Boss 所在层与三小只归属**：清单写第 7 层出 Boss、`game.py` 在第 6 或 7 层随机；分叉图里 `trio`（三小只）是否进普通战斗池未定（填 `null`）。
9. **怪物不再随圈成长后，深度系数（×1.4 / ×1.8）是否保留**：橙子 12-01 已删怪物每圈 +35% 血 / +2 力量，深度系数待进一步确认。
10. **两份文档新旧口径对照（均已默认较新版并留选项）**：初始体力 `130`（12-01 定）vs `100`（`game.py`）；进房耗体力 `3`（11-30 定）vs `0`（`game.py`）；风评涨速 `k=1.5`（11-28 定）vs `1.0`（企划书旧版）。
