class_name Palette
extends RefCounted
## Endesga 64 + 5 补色主色板（ADR 0004）与 UI 语义色定义。
## 所有 UI 颜色必须取自 ALLOWED_HEX（69 色），语义色锁死不改。

const ALLOWED_HEX: PackedStringArray = [
	"ff0040", "131313", "1b1b1b", "272727", "3d3d3d", "5d5d5d", "858585", "b4b4b4",
	"ffffff", "c7cfdd", "92a1b9", "657392", "424c6e", "2a2f4e", "1a1932", "0e071b",
	"1c121c", "391f21", "5d2c28", "8a4836", "bf6f4a", "e69c69", "f6ca9f", "f9e6cf",
	"edab50", "e07438", "c64524", "8e251d", "ff5000", "ed7614", "ffa214", "ffc825",
	"ffeb57", "d3fc7e", "99e65f", "5ac54f", "33984b", "1e6f50", "134c4c", "0c2e44",
	"00396d", "0069aa", "0098dc", "00cdf9", "0cf1ff", "94fdff", "fdd2ed", "f389f5",
	"db3ffd", "7a09fa", "3003d9", "0c0293", "03193f", "3b1443", "622461", "93388f",
	"ca52c9", "c85086", "f68187", "f5555d", "ea323c", "c42430", "891e2b", "571c27",
	"314e18", "4d7722", "6da52c", "8fd039", "6f462f",
]

# 锁死语义色（ADR 0004）
const HP_HEX: String = "ea323c"
const STAMINA_HEX: String = "5ac54f"
const RARITY_COMMON_HEX: String = "c7cfdd"
const RARITY_BLUE_HEX: String = "657392"
const RARITY_PURPLE_HEX: String = "93388f"
const RARITY_ORANGE_HEX: String = "ffa214"

# UI 常用平涂中性灰 / 蓝灰与交互强调色
const BG_DEEP_HEX: String = "131313"
const BG_CANVAS_HEX: String = "1a1932"
const PANEL_BG_HEX: String = "2a2f4e"
const PANEL_NEUTRAL_HEX: String = "272727"
const CONTROL_BG_HEX: String = "424c6e"
const CONTROL_HOVER_HEX: String = "657392"
const CONTROL_DISABLED_HEX: String = "3d3d3d"
const BORDER_HEX: String = "657392"
const BORDER_MUTED_HEX: String = "5d5d5d"
const TEXT_PRIMARY_HEX: String = "ffffff"
const TEXT_SOFT_HEX: String = "c7cfdd"
const TEXT_MUTED_HEX: String = "92a1b9"
const ACCENT_GOLD_HEX: String = "ffc825"
const ACCENT_PRIMARY_HEX: String = "0069aa"
const ACCENT_PRIMARY_HOVER_HEX: String = "0098dc"
const ACCENT_PRIMARY_PRESSED_HEX: String = "00396d"
const DANGER_HEX: String = "891e2b"
const DANGER_HOVER_HEX: String = "c42430"
const DANGER_PRESSED_HEX: String = "571c27"
const CONFIRM_HEX: String = "33984b"
const CONFIRM_PRESSED_HEX: String = "1e6f50"


static func is_valid_hex(hex: String) -> bool:
	var clean: String = hex.trim_prefix("#").to_lower()
	return ALLOWED_HEX.has(clean)


static func color_from_hex(hex: String) -> Color:
	assert(is_valid_hex(hex), "颜色不在 Endesga 64 + 5 色板中: %s" % hex)
	return Color.html("#" + hex.trim_prefix("#"))


static func get_ui_named_hexes() -> Dictionary:
	return {
		"hp": HP_HEX,
		"stamina": STAMINA_HEX,
		"rarity_common": RARITY_COMMON_HEX,
		"rarity_blue": RARITY_BLUE_HEX,
		"rarity_purple": RARITY_PURPLE_HEX,
		"rarity_orange": RARITY_ORANGE_HEX,
		"bg_deep": BG_DEEP_HEX,
		"bg_canvas": BG_CANVAS_HEX,
		"panel_bg": PANEL_BG_HEX,
		"panel_neutral": PANEL_NEUTRAL_HEX,
		"control_bg": CONTROL_BG_HEX,
		"control_hover": CONTROL_HOVER_HEX,
		"control_disabled": CONTROL_DISABLED_HEX,
		"border": BORDER_HEX,
		"border_muted": BORDER_MUTED_HEX,
		"text_primary": TEXT_PRIMARY_HEX,
		"text_soft": TEXT_SOFT_HEX,
		"text_muted": TEXT_MUTED_HEX,
		"accent_gold": ACCENT_GOLD_HEX,
		"accent_primary": ACCENT_PRIMARY_HEX,
		"accent_primary_hover": ACCENT_PRIMARY_HOVER_HEX,
		"accent_primary_pressed": ACCENT_PRIMARY_PRESSED_HEX,
		"danger": DANGER_HEX,
		"danger_hover": DANGER_HOVER_HEX,
		"danger_pressed": DANGER_PRESSED_HEX,
		"confirm": CONFIRM_HEX,
		"confirm_pressed": CONFIRM_PRESSED_HEX,
	}
