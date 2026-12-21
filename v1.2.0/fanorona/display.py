"""文本可视化: 棋盘渲染与动作描述(零依赖,任何环境可用)。

棋子符号: ● 白方,○ 黑方,· 空点。
列名 a~i,行号 1~5(从左到右、从上到下)。
"""
from __future__ import annotations

from .board import Board, Pos, State
from .config import BLACK, EMPTY, PLAYER_NAMES, WHITE

COLS_LABEL = "abcdefghijklmnopqrstuvwxyz"
PIECE_CHAR = {WHITE: "●", BLACK: "○", EMPTY: "·"}


def pos_name(p: Pos) -> str:
    """(列, 行) → 人类可读坐标,如 (0, 2) → 'a3'。"""
    c, r = p
    return f"{COLS_LABEL[c]}{r + 1}"


def render_board(board: Board, *, last_action=None) -> str:
    """把棋盘渲染成多行文本;last_action 可高亮动作结束位置。"""
    lines = ["   " + " ".join(COLS_LABEL[:board.cols])]
    for r in range(board.rows):
        cells = []
        for c in range(board.cols):
            ch = PIECE_CHAR[board.get(c, r)]
            if last_action is not None and (c, r) == last_action.last_pos:
                ch = f"({ch})"
            cells.append(ch)
        lines.append(f"{r + 1}  " + " ".join(cells))
    return "\n".join(lines)


def render_state(state: State, *, last_action=None) -> str:
    """渲染一个完整状态: 回合数、行棋方、棋子数与棋盘。"""
    w, b = state.board.counts()
    header = (f"回合 {state.ply} | 行棋方: {PLAYER_NAMES[state.to_move]}"
              f"({PIECE_CHAR[state.to_move]}) | 白 {w} 子 黑 {b} 子")
    return header + "\n" + render_board(state.board, last_action=last_action)


def format_move(state: State, action) -> str:
    """一行文字描述: 第 N 回合 某方: 动作。"""
    return f"第 {state.ply + 1} 回合 {PLAYER_NAMES[state.to_move]}: {action}"
