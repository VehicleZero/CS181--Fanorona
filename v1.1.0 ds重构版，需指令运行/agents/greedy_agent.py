"""贪心智能体: 一步最优 —— 优先吃子最多,并列时再比较行动能力与子力优势。

评价每个完整回合动作的得分(元组字典序):
    (本回合吃子数, 结果局面行动能力差, 结果局面子力差, 步数越少越好)
并列时随机打破平局(可复现)。

这正是 proposal 中研究问题的对照对象:
只追求眼前吃子收益,可能暴露己方棋子,未必保持长期优势。
"""
from __future__ import annotations

from evaluation.heuristics import material, mobility_advantage
from fanorona.board import State
from fanorona.game import Game
from fanorona.rules import Action
from . import BaseAgent


class GreedyAgent(BaseAgent):
    name = "greedy"

    def __init__(self, seed: int | None = None,
                 material_weight: float = 1.0,
                 mobility_weight: float = 0.1):
        super().__init__(seed)
        self.material_weight = material_weight
        self.mobility_weight = mobility_weight

    def score(self, game: Game, state: State, action: Action) -> tuple:
        new_state = game.result(state, action)
        return (
            action.n_captured,                                   # 1. 吃子最多
            self.mobility_weight * mobility_advantage(game, new_state, state.to_move),
            self.material_weight * material(new_state, state.to_move),
            -len(action.steps),                                  # 2. 尽快结束连吃(并列时)
        )

    def choose_action(self, game: Game, state: State) -> Action:
        actions = game.actions(state)
        scored = [(self.score(game, state, a), a) for a in actions]
        best = max(s for s, _ in scored)
        candidates = [a for s, a in scored if s == best]
        return self.rng.choice(candidates)
