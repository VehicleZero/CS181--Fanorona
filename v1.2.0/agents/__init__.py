"""智能体模块: 基类、人类玩家与注册表。

如何新增一个智能体(Minimax / Alpha-Beta / MCTS / RL 等):
1. 新建 agents/xxx_agent.py,继承 BaseAgent,实现 choose_action(game, state);
2. 在下方 AGENT_FACTORIES 中注册名称与工厂函数;
3. 即可在 main.py、tournament.py、rl 环境中直接按名字调用。

规则无关化契约(所有智能体必须遵守):
- 合法动作一律通过 game.actions(state) 获取,状态转移一律通过
  game.result(state, action)(或 game.step(action))完成;它们内部使用
  game.rules,因此对四种规则变体(G0/G1/G2/G2_forced)自动生效。
- 禁止在智能体内部硬编码某个 RuleConfig(例如写死 legal_actions(board, player, G0)),
  否则规则切换后会出现"对局与搜索规则不一致"的隐患。
- 需要局面评估时用 evaluation.evaluate(game, state, player)(已接入 game.rules)。
"""
from __future__ import annotations

import abc
import importlib
import random

from fanorona import display
from fanorona.board import State
from fanorona.config import RuleConfig
from fanorona.game import Game
from fanorona.rules import Action


class BaseAgent(abc.ABC):
    """所有智能体的基类。

    choose_action(game, state) 返回一个完整回合 Action;
    可选实现 reset(game, seed) 在每局开始前重置内部状态(随机种子等)。

    子类应从 game 读取规则与动作(game.actions / game.result / game.rules),
    不要硬编码规则变体,从而在任意 RuleConfig 下都正确。
    """
    name = "base"

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)
        self.seed = seed
        self.rules: RuleConfig | None = None  # 在 reset 中记录本局使用的规则变体

    def reset(self, game: Game, seed: int | None = None) -> None:
        """每局开始前由 Game.play 调用;记录本局规则并按 seed 重置随机数。"""
        self.rules = game.rules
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
    "minimax": lambda **kw: _make("search_agents", "MinimaxAgent", **kw),
    "alphabeta": lambda **kw: _make("search_agents", "AlphaBetaAgent", **kw),
    "mcts": lambda **kw: _make("search_agents", "MCTSAgent", **kw),
    "human": lambda **kw: HumanAgent(**kw),
    # 后续在这里注册: "qlearning" / ...
}


def make_agent(name: str, **kwargs) -> BaseAgent:
    """按注册名构造智能体。"""
    if name not in AGENT_FACTORIES:
        raise KeyError(f"未知智能体 '{name}',可选: {sorted(AGENT_FACTORIES)}")
    return AGENT_FACTORIES[name](**kwargs)


def available_agents() -> list[str]:
    return sorted(AGENT_FACTORIES)
