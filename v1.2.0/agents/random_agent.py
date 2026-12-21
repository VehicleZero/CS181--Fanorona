"""随机智能体: 在所有合法完整回合动作中均匀随机选择。

注意: 这里是"均匀随机",不会偏向吃子更多的方向
(参考实现 random_agent 在两种吃法之间会挑吃得更多的,做随机基线前需修正
—— 讨论文档明确指出,本实现已避免该偏差)。
"""
from __future__ import annotations

from fanorona.board import State
from fanorona.game import Game
from fanorona.rules import Action
from . import BaseAgent


class RandomAgent(BaseAgent):
    name = "random"

    def choose_action(self, game: Game, state: State) -> Action:
        actions = game.actions(state)
        return self.rng.choice(actions)
