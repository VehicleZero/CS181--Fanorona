"""全局配置:棋子编码、棋盘尺寸、规则变体(G0/G1/G2)与终局参数。

规则变体定义(与小组 proposal 及讨论文档一致):
- G0 标准迂棋:    存在吃子机会时必须吃子(强制首吃);允许连续吃子,且可以主动停止。
- G1 取消连吃:    强制首吃,但每个回合至多进行一次吃子移动。
- G2 取消强制吃子: 即使存在吃子机会,也允许选择普通移动(paika)。
另外提供 G2_FORCED(proposal 早期版本中提到的"必须完成所有连吃"变体),
便于后续实验扩展;RuleConfig 支持任意组合。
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

    mandatory_capture: True 时,只要存在吃子动作,就必须吃子(禁止 paika)。
    combo_policy: 连吃策略
        "optional"  允许连吃,且每步之后可主动停止(标准规则 G0)
        "none"      禁止连吃,每个回合至多吃一次(G1)
        "forced"    允许连吃,且必须一直吃到无法继续为止(PPT 变体)
    """
    mandatory_capture: bool = True
    combo_policy: str = "optional"


G0 = RuleConfig(mandatory_capture=True, combo_policy="optional")
G1 = RuleConfig(mandatory_capture=True, combo_policy="none")
G2 = RuleConfig(mandatory_capture=False, combo_policy="optional")
G2_FORCED = RuleConfig(mandatory_capture=True, combo_policy="forced")

RULE_VARIANTS: dict[str, RuleConfig] = {"G0": G0, "G1": G1, "G2": G2, "G2_forced": G2_FORCED}

# ---------- 终局 / 对局参数 ----------
MAX_PLIES: int = 300          # 回合数上限(超过判平,防止无进展对局)
REPETITION_LIMIT: int = 3     # 同一局面(棋盘 + 行棋方)重复 3 次判平
