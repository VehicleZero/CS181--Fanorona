"""面向强化学习的环境接口(预留: 后续阶段实现表格 Q-Learning / DQN 时直接使用)。

采用 gym 风格协议 reset / step / render,但**不依赖** gym 包,
可平滑对接 gymnasium / stable-baselines3(见 rl/README.md)。

设计要点:
- 单智能体视角(默认训练白方);step 之后环境会自动代打对手,直到轮回到
  训练方或对局结束 —— 与 proposal 中"以固定对手训练"的方案一致。
- 观察 = 4 通道二值平面(C=4, H=行, W=列,通道优先):
    plane 0: 我方棋子 | plane 1: 对方棋子 | plane 2: 空点 | plane 3: 是否我方行棋
  安装了 numpy 返回 np.float32 数组;未安装则返回嵌套 list。
- 动作空间 = 当前局面的合法"完整回合动作"列表(变长)。
  step(action) 接受 Action 对象,或该列表中的整数下标;
  legal_actions() / legal_action_mask() 提供动作合法性信息。
  变长动作空间的处理方案(固定编码、action-masking)见 rl/README.md。
- 奖励: 终局 ±1(稀疏);reward_shaping>0 时每吃一子加 reward_shaping 的
  塑形奖励(默认 0,即纯稀疏奖励)。
"""
from __future__ import annotations

import random as _random

from agents import make_agent
from fanorona.board import State
from fanorona.config import (DEFAULT_COLS, DEFAULT_ROWS, G0, MAX_PLIES,
                             OPPONENT, RuleConfig, WHITE)
from fanorona.game import Game
from fanorona.rules import Action


class FanoronaEnv:
    """单智能体(默认白方视角)的迂棋 RL 环境。"""

    def __init__(self, cols: int = DEFAULT_COLS, rows: int = DEFAULT_ROWS,
                 rules: RuleConfig = G0, opponent: str = "random",
                 opponent_kwargs: dict | None = None, player: int = WHITE,
                 reward_shaping: float = 0.0, max_plies: int = MAX_PLIES,
                 seed: int | None = None):
        self.game = Game(cols, rows, rules, max_plies=max_plies)
        self.opponent = make_agent(opponent, **(opponent_kwargs or {}))
        self.player = player
        self.reward_shaping = reward_shaping
        self.rng = _random.Random(seed)
        self.state: State | None = None

    # ---------------- gym 风格接口 ----------------
    def reset(self, state: State | None = None):
        """开始新对局(可传入自定义初始状态);返回观察。"""
        self.state = self.game.reset(state)
        # 若初始行棋方是对手(如训练黑方),先让对手行动
        while self.state.to_move != self.player:
            done, _, _ = self.game.outcome()
            if done:
                break
            a = self.opponent.choose_action(self.game, self.state)
            self.state, _, _, _ = self.game.step(a)
        return self.observe()

    def legal_actions(self) -> list[Action]:
        """当前(训练方行棋)状态的全部合法动作。"""
        assert self.state is not None and self.state.to_move == self.player
        return self.game.actions(self.state)

    def legal_action_mask(self) -> list[int]:
        """动作合法性掩码(全 1,长度为当前合法动作数)。"""
        return [1] * len(self.legal_actions())

    def step(self, action: Action | int):
        """执行一个完整回合,然后自动代打对手,直到轮回到训练方或终局。

        返回 (obs, reward, done, info);reward 从训练方视角计算。
        """
        if self.state is None:
            self.reset()
        if isinstance(action, int):
            action = self.legal_actions()[action]

        self.state, reward, done, info = self.game.step(action)
        r = float(reward)
        if self.reward_shaping:
            r += self.reward_shaping * action.n_captured

        # 对手回合(可能连续多回合,但对手每次也是完整回合)
        while not done and self.state.to_move != self.player:
            a = self.opponent.choose_action(self.game, self.state)
            self.state, opp_reward, done, info = self.game.step(a)
            if done:
                r = -float(opp_reward)
        return self.observe(), r, done, info

    def sample_action(self) -> Action:
        """随机采样一个合法动作(rollout 与探索用)。"""
        return self.rng.choice(self.legal_actions())

    # ---------------- 观察 ----------------
    def observe(self, state: State | None = None):
        """状态 → 4 通道观察(通道优先)。"""
        st = state if state is not None else self.state
        assert st is not None, "环境未初始化,请先 reset()"
        b = st.board
        planes = [[[0.0] * b.cols for _ in range(b.rows)] for _ in range(4)]
        for r in range(b.rows):
            for c in range(b.cols):
                v = b.get(c, r)
                if v == self.player:
                    planes[0][r][c] = 1.0
                elif v == OPPONENT[self.player]:
                    planes[1][r][c] = 1.0
                else:
                    planes[2][r][c] = 1.0
        mv = 1.0 if st.to_move == self.player else 0.0
        planes[3] = [[mv] * b.cols for _ in range(b.rows)]
        try:
            import numpy as np
            return np.asarray(planes, dtype=np.float32)
        except ImportError:
            return planes

    # ---------------- 可视化 ----------------
    def render(self, mode: str = "text") -> None:
        if mode == "text":
            from fanorona import display
            print(display.render_state(self.state))
        else:
            raise ValueError(f"未知渲染模式: {mode}(GUI 请使用 fanorona.gui.GuiApp)")
