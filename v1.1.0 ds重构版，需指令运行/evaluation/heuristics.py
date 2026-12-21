"""局面特征与评价函数接口(供 Greedy 与后续 Minimax / Q-Learning 使用)。

对应 proposal 中定义的四种局面特征(H1~H4):
- material          棋子数量差(己方 - 对方);
- mobility          行动能力(己方合法动作数 - 对方合法动作数);
- capture_potential 我方一个完整回合的最大吃子潜力;
- vulnerability     对方一个完整回合能吃掉我方棋子的最大潜力(安全风险)。

evaluate() 用权重线性组合这些特征;后续阶段可以在这里替换/增加特征
(例如神经网络打分),而不必改动搜索算法 —— 这是为 RL 预留的接口之一。
"""
from __future__ import annotations

from fanorona.board import State
from fanorona.config import OPPONENT, WHITE
from fanorona.game import Game
from fanorona.rules import legal_actions


def material(state: State, player: int) -> int:
    """棋子数量差: 己方 - 对方。"""
    w, b = state.board.counts()
    mine = w if player == WHITE else b
    theirs = b if player == WHITE else w
    return mine - theirs


def mobility(game: Game, state: State, player: int | None = None) -> int:
    """player 方在新回合中的合法动作数(动作 = 完整回合)。

    注意: 计算与 state.to_move 无关,直接以该方开始新回合生成,
    避免把对方尚未完成的连吃限制带入(讨论文档中的提醒)。
    """
    player = state.to_move if player is None else player
    return len(legal_actions(state.board, player, game.rules))


def mobility_advantage(game: Game, state: State, player: int) -> int:
    """行动能力差: 己方动作数 - 对方动作数。"""
    return mobility(game, state, player) - mobility(game, state, OPPONENT[player])


def capture_potential(game: Game, state: State, player: int) -> int:
    """player 方一个完整回合最多能吃掉的棋子数。"""
    return max((a.n_captured for a in legal_actions(state.board, player, game.rules)),
               default=0)


def vulnerability(game: Game, state: State, player: int) -> int:
    """我方风险: 对方一个完整回合能吃掉的棋子数上限。"""
    return capture_potential(game, state, OPPONENT[player])


# H1~H4 的默认权重(后续实验阶段会调优,也可由 Q-Learning 学习)
DEFAULT_WEIGHTS: dict[str, float] = {
    "material": 1.0,            # H1: 只保留子力
    "mobility": 0.1,            # H2: +行动能力
    "capture_potential": 0.5,   # H3: +吃子潜力
    "vulnerability": -0.5,      # H4: +安全风险
}


def evaluate(game: Game, state: State, player: int,
             weights: dict[str, float] | None = None) -> float:
    """加权线性评价(越大对 player 越有利)。weights=None 时用 DEFAULT_WEIGHTS。"""
    w = DEFAULT_WEIGHTS if weights is None else weights
    return (
        w.get("material", 0.0) * material(state, player)
        + w.get("mobility", 0.0) * mobility_advantage(game, state, player)
        + w.get("capture_potential", 0.0) * capture_potential(game, state, player)
        + w.get("vulnerability", 0.0) * vulnerability(game, state, player)
    )
