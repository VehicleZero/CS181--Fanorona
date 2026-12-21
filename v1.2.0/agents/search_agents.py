"""搜索类智能体: Minimax / Alpha-Beta 剪枝 / MCTS。

(参考 V1.0.0/Player.py 的 Minimax / MinimaxAlphaBeta / MonteCarloTS 改写为
 本框架的 AIMA 风格接口;并修正了参考版 minimax 取值与剪枝位置的问题。)

设计要点:
- 博弈树的一层 = 一个完整回合(一个 Action,含连吃序列),因此MAX/MIN 直接由 state.to_move 判断(不机械交替),连吃不会被打断。
- 规则无关: 合法动作 / 状态转移 / 终局都走 game.*,对四种规则变体(G0/G1/G2/G2_forced)自动生效,搜索与对局用的是同一份 game.rules。
- 截断处的局面评分用 evaluation.evaluate(game, state, player, weights):weights 可外传,便于"迁移实验"里复用/微调原有特征权重。
- 每个智能体记录本次决策的搜索节点数 self.nodes 与耗时 self.last_time,供实验统计计算效率。
"""
from __future__ import annotations

import math
import time

from evaluation.heuristics import evaluate
from fanorona.board import State
from fanorona.config import OPPONENT
from fanorona.game import Game
from fanorona.rules import Action
from . import BaseAgent

_INF = float("inf")


class SearchAgent(BaseAgent):
    """搜索类智能体基类: 统一的搜索参数与统计。

    depth       : 搜索深度(以"完整回合"为一层);越大越强也越慢。
    weights     : 传给 evaluation.evaluate 的特征权重(None 用默认权重)。
    time_limit  : 软时间上限(秒);None 表示不限。超出时尽快返回当前最优。
    nodes       : 本次决策展开 / 模拟的节点数(计算效率指标)。
    last_time   : 本次决策耗时(秒)。
    """

    def __init__(self, seed: int | None = None, depth: int = 2,
                 weights: dict[str, float] | None = None,
                 time_limit: float | None = None):
        super().__init__(seed)
        self.depth = depth
        self.weights = weights
        self.time_limit = time_limit
        self.nodes = 0
        self.last_time = 0.0

    def reset(self, game: Game, seed: int | None = None) -> None:
        super().reset(game, seed)
        self.nodes = 0
        self.last_time = 0.0

    def _eval(self, game: Game, state: State, player: int) -> float:
        """截断处局面评分(player 视角),使用可外传的特征权重。"""
        return evaluate(game, state, player, self.weights)

    @staticmethod
    def _hard_terminal(state: State) -> bool:
        """快速判断"一方被吃光"(无子即终局,省去一次合法动作生成)。"""
        w, b = state.board.counts()
        return w == 0 or b == 0


class MinimaxAgent(SearchAgent):
    """极小极大搜索(保留完整博弈树,不做剪枝),作为 Alpha-Beta 的对照基准。"""
    name = "minimax"

    def choose_action(self, game: Game, state: State) -> Action:
        self.nodes = 0
        t0 = time.perf_counter()
        player = state.to_move
        best_action, best_value = None, -_INF
        for action in game.actions(state):
            value = self._minimax(game, game.result(state, action), player, self.depth - 1)
            if value > best_value:
                best_value, best_action = value, action
            if self.time_limit is not None and time.perf_counter() - t0 > self.time_limit:
                break
        self.last_time = time.perf_counter() - t0
        return best_action

    def _minimax(self, game: Game, state: State, player: int, depth: int) -> float:
        self.nodes += 1
        if self._hard_terminal(state):
            return game.utility(state, player)
        actions = game.actions(state)
        if not actions:                                   # 无路可走 → 硬终局
            return game.utility(state, player)
        if depth <= 0:
            return self._eval(game, state, player)
        if state.to_move == player:                       # MAX: 己方行棋
            return max(self._minimax(game, game.result(state, a), player, depth - 1)
                       for a in actions)
        return min(self._minimax(game, game.result(state, a), player, depth - 1)
                   for a in actions)                      # MIN: 对手行棋


class AlphaBetaAgent(SearchAgent):
    """Minimax + Alpha-Beta 剪枝。

    与 Minimax 同深度时最优值相同,但访问节点更少(prunes 记录剪枝次数)。
    """
    name = "alphabeta"

    def __init__(self, seed: int | None = None, depth: int = 2,
                 weights: dict[str, float] | None = None,
                 time_limit: float | None = None):
        super().__init__(seed, depth, weights, time_limit)
        self.prunes = 0

    def choose_action(self, game: Game, state: State) -> Action:
        self.nodes = 0
        self.prunes = 0
        t0 = time.perf_counter()
        player = state.to_move
        best_action, best_value = None, -_INF
        alpha = -_INF
        for action in game.actions(state):
            value = self._alpha_beta(game, game.result(state, action), player,
                                     self.depth - 1, alpha, _INF)
            if value > best_value:
                best_value, best_action = value, action
            alpha = max(alpha, best_value)
            if self.time_limit is not None and time.perf_counter() - t0 > self.time_limit:
                break
        self.last_time = time.perf_counter() - t0
        return best_action

    def _alpha_beta(self, game: Game, state: State, player: int, depth: int,
                    alpha: float, beta: float) -> float:
        self.nodes += 1
        if self._hard_terminal(state):
            return game.utility(state, player)
        actions = game.actions(state)
        if not actions:
            return game.utility(state, player)
        if depth <= 0:
            return self._eval(game, state, player)

        if state.to_move == player:                      # MAX 节点
            value = -_INF
            for a in actions:
                value = max(value, self._alpha_beta(
                    game, game.result(state, a), player, depth - 1, alpha, beta))
                if value >= beta:                        # 剪枝: 父 MIN 不会再选这里
                    self.prunes += 1
                    return value
                alpha = max(alpha, value)
            return value

        value = _INF                                      # MIN 节点
        for a in actions:
            value = min(value, self._alpha_beta(
                game, game.result(state, a), player, depth - 1, alpha, beta))
            if value <= alpha:                           # 剪枝
                self.prunes += 1
                return value
            beta = min(beta, value)
        return value


class _MCTSNode:
    """MCTS 搜索树节点(直接持有不可变 State,无需可变棋盘拷贝)。"""
    __slots__ = ("state", "parent", "action", "children", "untried", "visits", "wins")

    def __init__(self, state: State, parent: "_MCTSNode | None" = None,
                 action: Action | None = None):
        self.state = state
        self.parent = parent
        self.action = action            # 从父节点走到本节点的动作
        self.children: list[_MCTSNode] = []
        self.untried: list[Action] | None = None   # 未展开动作(懒生成)
        self.visits = 0                 # 访问次数
        self.wins = 0.0                 # 以"根玩家"视角累计胜分

    def untried_actions(self, game: Game) -> list[Action]:
        if self.untried is None:
            self.untried = game.actions(self.state)
        return self.untried


class MCTSAgent(SearchAgent):
    """蒙特卡洛树搜索: UCB1 选择 + 随机模拟。

    与"局面评价型"搜索相对照: 不依赖评价函数,用随机模拟的平均收益决策。
    n_iterations: 每次决策的模拟迭代次数(计算预算)。
    rollout_depth: 单次随机模拟的最大回合数。
    c           : UCB1 探索常数。
    """
    name = "mcts"

    def __init__(self, seed: int | None = None, n_iterations: int = 300,
                 rollout_depth: int = 30, c: float = math.sqrt(2),
                 weights: dict[str, float] | None = None,
                 time_limit: float | None = None):
        super().__init__(seed, depth=0, weights=weights, time_limit=time_limit)
        self.n_iterations = n_iterations
        self.rollout_depth = rollout_depth
        self.c = c

    def choose_action(self, game: Game, state: State) -> Action:
        t0 = time.perf_counter()
        root_player = state.to_move
        root = _MCTSNode(state)
        it = 0
        while it < self.n_iterations:
            if self.time_limit is not None and time.perf_counter() - t0 > self.time_limit:
                break
            node = self._select_and_expand(game, root, root_player)
            reward = self._rollout(game, node.state, root_player)
            self._backpropagate(node, reward)
            it += 1
        self.nodes = it
        self.last_time = time.perf_counter() - t0
        if not root.children:                              # 预算过小等极端情况
            return self.rng.choice(game.actions(state))
        return max(root.children, key=lambda ch: ch.visits).action

    # -------- 选择 + 扩展 --------
    def _select_and_expand(self, game: Game, root: _MCTSNode, root_player: int) -> _MCTSNode:
        node = root
        while True:
            if self._hard_terminal(node.state):
                return node
            untried = node.untried_actions(game)           # 懒生成,节点内复用
            if not untried:
                if not node.children:                      # 无合法动作(死局)
                    return node
                node = self._best_child(node, root_player)  # 已完全展开 → 按 UCB 下降
                continue
            action = untried.pop()                          # 扩展: 取一个未尝试动作
            child = _MCTSNode(game.result(node.state, action), node, action)
            node.children.append(child)
            return child

    def _best_child(self, node: _MCTSNode, root_player: int) -> _MCTSNode:
        log_n = math.log(node.visits) if node.visits > 1 else 0.0

        def ucb(ch: _MCTSNode) -> float:
            exploit = ch.wins / ch.visits
            explore = self.c * math.sqrt(log_n / ch.visits)
            return exploit + explore

        # 己方节点选"根视角收益"最大者;对手节点选最小者(对抗性选择)
        if node.state.to_move == root_player:
            return max(node.children, key=ucb)
        return min(node.children, key=ucb)

    # -------- 模拟 --------
    def _rollout(self, game: Game, state: State, root_player: int) -> float:
        s = state
        for _ in range(self.rollout_depth):
            if self._hard_terminal(s):
                return 1.0 if OPPONENT[s.to_move] == root_player else -1.0
            actions = game.actions(s)
            if not actions:
                return 1.0 if OPPONENT[s.to_move] == root_player else -1.0
            s = game.result(s, self.rng.choice(actions))
        return 0.0                                         # 到达深度上限 → 视为平局

    # -------- 回传 --------
    @staticmethod
    def _backpropagate(node: _MCTSNode, reward: float) -> None:
        while node is not None:
            node.visits += 1
            node.wins += reward
            node = node.parent
