"""全局配置:棋子编码、棋盘尺寸、规则变体(G0/G1/G2/G2_forced)与终局参数。

规则变体口径(小组最终确认,四种全部保留):
- G0  标准迂棋:     每回合第一步若能吃子则必须吃;允许主动放弃连续吃子,
                    一旦放弃本回合立即结束、换对方行棋。
- G1  取消连吃:     每回合第一步若能吃子则必须吃;每个回合至多吃子一次,
                    不允许再继续连吃。
- G2  最自由规则:   第一步可吃可不吃(存在吃子机会时也允许普通移动 paika);
                    若选择吃子,则其后的连吃规则与 G0 完全一致(可继续连吃,
                    也可随时停下)。停止后可以选择普通移动(paiku)。
- G2_forced 强制连吃: 每回合第一步若能吃子则必须吃,且必须一直吃到无法
                    继续为止(不得主动停止)。

RuleConfig 支持任意组合,新增变体只需组合这两个开关即可;
"对局 / 搜索 / RL"共用同一份 RuleConfig,避免各模块规则不一致。
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------- 棋子编码(棋盘、RL 观察、CSV 共用) ----------
EMPTY: int = 0
WHITE: int = 1
BLACK: int = 2

OPPONENT: dict[int, int] = {WHITE: BLACK, BLACK: WHITE}
PLAYER_NAMES: dict[int, str] = {WHITE: "White", BLACK: "Black"}
PLAYER_NAMES_CN: dict[int, str] = {WHITE: "白方", BLACK: "黑方"}

# ---------- 棋盘尺寸: (列数, 行数) ----------
BOARD_SIZES: dict[str, tuple[int, int]] = {
    "telo": (3, 3),   # Fanoron-Telo
    "dimy": (5, 5),   # Fanoron-Dimy
    "tsivy": (9, 5),  # 标准迂棋(默认)
}
DEFAULT_COLS, DEFAULT_ROWS = BOARD_SIZES["tsivy"]


@dataclass(frozen=True)
class RuleConfig:
    """一条规则配置(frozen 保证可哈希、可安全共享)。

    mandatory_capture: True  → 有吃必吃(存在吃子机会时禁止普通移动 paika);
                       False → 存在吃子机会时也可选择普通移动(G2 的自由度)。
    combo_policy: 连吃策略
        "optional"  允许连吃,且每步之后可主动停止(放弃即换手) —— G0 / G2;
        "none"      禁止连吃,每个回合恰好吃子一次 —— G1;
        "forced"    允许连吃,且必须一直吃到无法继续为止 —— G2_forced。
    """
    mandatory_capture: bool = True
    combo_policy: str = "optional"


G0 = RuleConfig(mandatory_capture=True, combo_policy="optional")        # 标准
G1 = RuleConfig(mandatory_capture=True, combo_policy="none")            # 取消连吃
G2 = RuleConfig(mandatory_capture=False, combo_policy="optional")       # 最自由(可 paika)
G2_FORCED = RuleConfig(mandatory_capture=True, combo_policy="forced")   # 强制连吃到底

RULE_VARIANTS: dict[str, RuleConfig] = {"G0": G0, "G1": G1, "G2": G2, "G2_forced": G2_FORCED}

# 变体名 → 中文说明(供 CLI 帮助、文档与实验记录复用,不参与逻辑)
RULE_DESCRIPTIONS: dict[str, str] = {
    "G0": "标准: 第一步有吃必吃, 可主动放弃连吃(放弃即换手)",
    "G1": "取消连吃: 第一步有吃必吃, 每回合至多吃一次",
    "G2": "最自由: 第一步可吃可不吃; 选择吃子后连吃规则同 G0",
    "G2_forced": "强制连吃: 第一步有吃必吃, 且必须吃到底",
}

# ---------- 终局 / 对局参数 ----------
MAX_PLIES: int = 300          # 回合数上限(超过判平,防止无进展对局)
REPETITION_LIMIT: int = 3     # 同一局面(棋盘 + 行棋方)重复 3 次判平
