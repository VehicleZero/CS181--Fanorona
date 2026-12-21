"""对局控制: AIMA 风格博弈接口 + 自动对局循环 + 面向 RL 的 step 接口。

Game 提供两层接口:
1. AIMA 风格(无状态,供后续 Minimax / Alpha-Beta / MCTS 直接复用):
       initial_state() / to_move(state) / actions(state) / result(state, action)
       / terminal_test(state) / utility(state, player)
2. 有状态接口(供对局循环与 RL 环境使用):
       reset() / step(action) / outcome()

对局结束条件:
- 胜负: 一方棋子被吃完,或轮到行动的一方无任何合法动作(对方胜)。
- 平局: 同一局面重复 3 次;经典残局和棋模式;超过 max_plies 回合上限。
"""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass

from . import display
from .board import State, initial_board
from .config import (BLACK, DEFAULT_COLS, DEFAULT_ROWS, G0, MAX_PLIES, OPPONENT,
                     REPETITION_LIMIT, RuleConfig, WHITE)
from .rules import (Action, apply_step, endgame_pattern_draw, is_terminal,
                    legal_actions, winner)


@dataclass(frozen=True, slots=True)
class GameResult:
    """一场对局的完整记录(供实验统计)。"""
    winner: int | None            # WHITE / BLACK;None 表示平局
    plies: int                    # 总回合数
    capture_counts: tuple[int, int]  # (白, 黑) 总吃子数
    max_combo: tuple[int, int]       # (白, 黑) 最长连吃步数
    final_counts: tuple[int, int]    # 终局时 (白, 黑) 剩余棋子数
    duration: float               # 用时(秒)
    seed: int | None = None
    reason: str = ""              # 结束原因


class Game:
    """Fanorona 博弈环境。"""

    def __init__(self, cols: int = DEFAULT_COLS, rows: int = DEFAULT_ROWS,
                 rules: RuleConfig = G0, max_plies: int = MAX_PLIES,
                 repetition_limit: int = REPETITION_LIMIT):
        self.cols = cols
        self.rows = rows
        self.rules = rules
        self.max_plies = max_plies
        self.repetition_limit = repetition_limit
        self._state: State | None = None
        self._history: list[State] = []
        # 统计: [白, 黑] 下标 = 棋子编码 - 1
        self.captures: list[int] = [0, 0]
        self.max_combo: list[int] = [0, 0]

    # ---------------- AIMA 风格接口 ----------------
    def initial_state(self) -> State:
        return State(initial_board(self.cols, self.rows), WHITE, ply=0)

    def to_move(self, state: State) -> int:
        return state.to_move

    def actions(self, state: State) -> list[Action]:
        return legal_actions(state.board, state.to_move, self.rules)

    def result(self, state: State, action: Action) -> State:
        """执行一个完整回合(所有连吃步骤),换手,回合数 +1。"""
        board = state.board
        for step in action.steps:
            board = apply_step(board, state.to_move, step)
        return State(board, OPPONENT[state.to_move], state.ply + 1)

    def terminal_test(self, state: State) -> bool:
        """"硬"终局(一方无子或无路可走)。重复局面等软平局在 play() 中处理。"""
        return is_terminal(state.board, state.to_move, self.rules)

    def utility(self, state: State, player: int) -> float:
        """终局收益(仅在 terminal_test 为真时调用): 胜 1 / 负 -1。"""
        if not self.terminal_test(state):
            raise ValueError("utility 只能在硬终局状态调用")
        w = winner(state.board, state.to_move, self.rules)
        return 1.0 if w == player else -1.0

    # ---------------- 有状态接口 ----------------
    @property
    def state(self) -> State:
        if self._state is None:
            self.reset()
        return self._state

    def reset(self, state: State | None = None) -> State:
        """开始新对局(或从给定状态继续),清空统计与历史。"""
        self._state = state if state is not None else self.initial_state()
        self._history = [self._state]
        self.captures = [0, 0]
        self.max_combo = [0, 0]
        return self._state

    def outcome(self) -> tuple[bool, int | None, str]:
        """当前状态是否结束,返回 (是否结束, 胜者或 None=平局, 原因)。"""
        if self._state is None:
            self.reset()
        return self._check_end()

    def step(self, action: Action) -> tuple[State, float, bool, dict]:
        """执行一个完整回合。

        返回 (新状态, reward, done, info);
        reward 以"行动方"视角: 胜 1 / 负 -1 / 平 0,未结束为 0。
        """
        st = self.state
        new_state = self.result(st, action)
        p = st.to_move
        self.captures[p - 1] += action.n_captured
        self.max_combo[p - 1] = max(self.max_combo[p - 1], len(action.steps))
        self._state = new_state
        self._history.append(new_state)

        done, outcome, reason = self._check_end()
        reward = 0.0
        if done:
            if outcome is None:
                reward = 0.0
            else:
                reward = 1.0 if outcome == p else -1.0
        info = {"outcome": outcome, "reason": reason,
                "captures": tuple(self.captures),
                "max_combo": tuple(self.max_combo)}
        return new_state, reward, done, info

    def _check_end(self) -> tuple[bool, int | None, str]:
        st = self._state
        if is_terminal(st.board, st.to_move, self.rules):
            return True, OPPONENT[st.to_move], "terminal"
        if self._repetition():
            return True, None, "draw_repetition"
        if endgame_pattern_draw(st.board, st.to_move):
            return True, None, "draw_pattern"
        if st.ply >= self.max_plies:
            return True, None, "draw_max_plies"
        return False, None, ""

    def _repetition(self) -> bool:
        counts = Counter((s.board, s.to_move) for s in self._history)
        return any(v >= self.repetition_limit for v in counts.values())

    # ---------------- 对局循环 ----------------
    def play(self, agent_white, agent_black, *, seed: int | None = None,
             verbose: bool = False, callback=None,
             start_state: State | None = None) -> GameResult:
        """让两个 Agent 自动对弈一局。

        agent 只需实现 choose_action(game, state) -> Action;
        可选实现 reset(game, seed) 用于开局初始化(随机种子等)。
        callback(new_state, action): 每一步之后回调(GUI 重绘用)。
        start_state: 自定义起始局面(None = 标准初始局面);
                     供评估协议使用"独立测试局面"。
        """
        for agent in (agent_white, agent_black):
            reset = getattr(agent, "reset", None)
            if callable(reset):
                reset(self, seed=seed)

        self.reset(start_state)
        if verbose:
            print(display.render_state(self._state))
        t0 = time.perf_counter()

        while True:
            st = self.state
            done, outcome, reason = self._check_end()
            if done:
                break
            agent = agent_white if st.to_move == WHITE else agent_black
            legal = self.actions(st)
            action = agent.choose_action(self, st)
            if action not in legal:
                raise ValueError(f"{getattr(agent, 'name', agent)} 给出了非法动作: {action}")
            new_state, _reward, done, info = self.step(action)
            if callback is not None:
                callback(new_state, action)
            if verbose:
                print(display.format_move(st, action))
            if done:
                break

        dur = time.perf_counter() - t0
        outcome = info.get("outcome")
        reason = info.get("reason", "")
        return GameResult(
            winner=outcome,
            plies=self._state.ply,
            capture_counts=tuple(self.captures),
            max_combo=tuple(self.max_combo),
            final_counts=self._state.board.counts(),
            duration=dur,
            seed=seed,
            reason=reason,
        )


def result_text(result: GameResult, name_white: str = "White", name_black: str = "Black") -> str:
    """把 GameResult 转成一行中文摘要。"""
    if result.winner == WHITE:
        w = f"{name_white}(白方) 获胜"
    elif result.winner == BLACK:
        w = f"{name_black}(黑方) 获胜"
    else:
        w = "平局"
    return (f"结果: {w} | 回合数 {result.plies} | "
            f"吃子 白 {result.capture_counts[0]} : 黑 {result.capture_counts[1]} | "
            f"最长连吃 白 {result.max_combo[0]} : 黑 {result.max_combo[1]} | "
            f"剩余 白 {result.final_counts[0]} : 黑 {result.final_counts[1]} | "
            f"用时 {result.duration:.2f}s | 原因 {result.reason}")
