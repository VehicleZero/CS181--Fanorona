"""智能体模块: 基类、人类玩家与注册表。

如何新增一个智能体(Minimax / Alpha-Beta / MCTS / RL 等):
1. 新建 agents/xxx_agent.py,继承 BaseAgent,实现 choose_action(game, state);
2. 在下方 AGENT_FACTORIES 中注册名称与工厂函数;
3. 即可在 main.py、tournament.py、rl 环境中直接按名字调用。
"""
from __future__ import annotations

import abc
import importlib
import random

from fanorona import display
from fanorona.board import State
from fanorona.game import Game
from fanorona.rules import Action


class BaseAgent(abc.ABC):
    """所有智能体的基类。

    choose_action(game, state) 返回一个完整回合 Action;
    可选实现 reset(game, seed) 在每局开始前重置内部状态(随机种子等)。
    """
    name = "base"

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)
        self.seed = seed

    def reset(self, game: Game, seed: int | None = None) -> None:
        """每局开始前由 Game.play 调用;默认按 seed 重置随机数。"""
        if seed is not None:
            self.rng = random.Random(seed)

    @abc.abstractmethod
    def choose_action(self, game: Game, state: State) -> Action:
        """给定对局环境与状态,返回一个合法完整回合动作。"""

    def __repr__(self) -> str:
        return f"<{self.name} agent>"


class HumanAgent(BaseAgent):
    """终端人类玩家: 打印局面与动作列表,输入序号选择动作。"""
    name = "human"

    def choose_action(self, game: Game, state: State) -> Action:
        actions = game.actions(state)
        print()
        print(display.render_state(state))
        print(f"可选动作 ({len(actions)}):")
        for i, a in enumerate(actions):
            print(f"  {i:>3}: {a}")
        while True:
            raw = input("选择动作序号(输入 q 退出): ").strip()
            if raw.lower() == "q":
                raise SystemExit("玩家退出对局")
            try:
                i = int(raw)
                if 0 <= i < len(actions):
                    return actions[i]
            except ValueError:
                pass
            print("无效输入,请重新输入")


# ---------------- 注册表 ----------------
def _make(module: str, cls: str, **kwargs):
    """按模块名与类名构造智能体(避免循环导入)。"""
    mod = importlib.import_module(f".{module}", __package__)
    return getattr(mod, cls)(**kwargs)


AGENT_FACTORIES = {
    "random": lambda **kw: _make("random_agent", "RandomAgent", **kw),
    "greedy": lambda **kw: _make("greedy_agent", "GreedyAgent", **kw),
    "human": lambda **kw: HumanAgent(**kw),
    # 后续在这里注册: "minimax" / "alphabeta" / "mcts" / "qlearning" / ...
}


def make_agent(name: str, **kwargs) -> BaseAgent:
    """按注册名构造智能体。"""
    if name not in AGENT_FACTORIES:
        raise KeyError(f"未知智能体 '{name}',可选: {sorted(AGENT_FACTORIES)}")
    return AGENT_FACTORIES[name](**kwargs)


def available_agents() -> list[str]:
    return sorted(AGENT_FACTORIES)
