"""fanorona 核心包: 迂棋(Fanorona)游戏环境。

包含: 棋盘与状态(board)、规则与动作生成(rules)、对局控制(game)、
文本可视化(display)、可选 GUI(gui,需 pygame)。
"""
from . import display
from .board import Board, State, board_from_string, initial_board
from .config import (BLACK, DEFAULT_COLS, DEFAULT_ROWS, EMPTY, G0, G1, G2,
                     G2_FORCED, MAX_PLIES, OPPONENT, PLAYER_NAMES, REPETITION_LIMIT,
                     RULE_DESCRIPTIONS, RULE_VARIANTS, RuleConfig, WHITE)
from .game import Game, GameResult, result_text
from .rules import (Action, Step, apply_step, captures_for, endgame_pattern_draw,
                    is_terminal, legal_actions, winner)

__all__ = [
    "display",
    "Board", "State", "initial_board", "board_from_string",
    "Action", "Step", "apply_step", "captures_for", "legal_actions",
    "is_terminal", "winner", "endgame_pattern_draw",
    "Game", "GameResult", "result_text",
    "RuleConfig", "G0", "G1", "G2", "G2_FORCED", "RULE_VARIANTS", "RULE_DESCRIPTIONS",
    "WHITE", "BLACK", "EMPTY", "OPPONENT", "PLAYER_NAMES",
    "MAX_PLIES", "REPETITION_LIMIT",
    "DEFAULT_COLS", "DEFAULT_ROWS",
]
