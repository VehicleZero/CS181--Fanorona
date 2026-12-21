"""迂棋规则:吃子判定、完整回合动作生成(连吃 DFS)、终局判定。

关键设计(与 proposal 及讨论文档一致):
- 一个 Action = 一个完整回合 = 一枚棋子的一次或多次移动(连吃序列)。
  这样 Minimax / Alpha-Beta / MCTS 可以把一次 Action 当作博弈树的一层,
  避免把"连吃中间步"误当成对手的决策(讨论文档第八节的建议)。
- 吃子判定:
    * 逼近吃子(approach): 移向敌方棋子方向,落在敌子连线前一个空点,
      吃掉该方向上一整串连续敌子;
    * 撤离吃子(withdrawal): 背向敌方棋子移动,吃掉身后一整串连续敌子;
    * 两种吃法同时成立时,是两种不同的动作,必须选择其中一种。
- 连吃限制: 必须同一枚棋子;不能回到本回合已停留过的位置;
  连续两步不能沿相同方向;连吃过程中只能继续吃子,不能插入普通移动。
- 参考实现 Game.make_move 的直线吃子最多只处理 3 枚,
  这里改为沿方向循环处理(讨论文档指出的问题,已修正)。
"""
from __future__ import annotations

from dataclasses import dataclass

from .board import Board, Pos, State
from .config import EMPTY, OPPONENT, G0, RuleConfig, WHITE

CAPTURE_KINDS = ("approach", "withdrawal")
KIND_CN = {"approach": "逼近", "withdrawal": "撤离", "paika": "普通"}


@dataclass(frozen=True, slots=True)
class Step:
    """单步移动: 从 start 走到 end;kind ∈ {paika, approach, withdrawal}。

    captured: 本步被吃掉的对方棋子位置(元组)。
    """
    start: Pos
    end: Pos
    kind: str
    captured: tuple[Pos, ...] = ()


@dataclass(frozen=True, slots=True)
class Action:
    """一个完整回合的动作 = 若干 Step。

    普通移动只有一步;吃子动作是连吃序列(长度 ≥ 1)。
    frozen 使其可哈希,可直接作为搜索节点的键。
    """
    steps: tuple[Step, ...]

    def __post_init__(self) -> None:
        if not self.steps:
            raise ValueError("Action 至少包含一步")

    @property
    def piece(self) -> Pos:
        """执行本回合动作的棋子(初始位置)。"""
        return self.steps[0].start

    @property
    def last_pos(self) -> Pos:
        """本回合动作结束后棋子的位置。"""
        return self.steps[-1].end

    @property
    def n_captured(self) -> int:
        """本回合总共吃掉的棋子数。"""
        return sum(len(s.captured) for s in self.steps)

    @property
    def is_capture(self) -> bool:
        return self.steps[0].kind in CAPTURE_KINDS

    def __str__(self) -> str:
        from .display import pos_name
        parts = []
        for s in self.steps:
            a, b = pos_name(s.start), pos_name(s.end)
            if s.kind == "paika":
                parts.append(f"{a}→{b}")
            else:
                parts.append(f"{a}→{b}({KIND_CN[s.kind]}×{len(s.captured)})")
        return "; ".join(parts)


# ---------------- 吃子判定 ----------------
def _enemy_run(board: Board, pos: Pos, d: Pos, player: int) -> list[Pos]:
    """从 pos+d 起沿方向 d 收集连续敌子(遇空点/边界/己方棋子停止)。"""
    run: list[Pos] = []
    c, r = pos[0] + d[0], pos[1] + d[1]
    while board.in_bounds(c, r) and board.get(c, r) == OPPONENT[player]:
        run.append((c, r))
        c += d[0]
        r += d[1]
    return run


def captures_for(board: Board, pos: Pos, d: Pos, player: int) -> list[tuple[str, tuple[Pos, ...]]]:
    """pos 处己方棋子沿方向 d 移动一步时可选的吃子方式。

    返回 [(kind, captured_positions), ...],最多两种(approach / withdrawal)。
    移动目标点必须为空点。
    """
    out: list[tuple[str, tuple[Pos, ...]]] = []
    target = Board.adjacent(pos, d)
    if not board.in_bounds(*target) or board.get(*target) != EMPTY:
        return out
    # 趋近吃子: 落点前方(pos + 2d 起)有连续敌子
    ahead = _enemy_run(board, target, d, player)
    if ahead:
        out.append(("approach", tuple(ahead)))
    # 撤离吃子: 起点身后(pos - d 起)有连续敌子
    behind = _enemy_run(board, pos, Board.neg(d), player)
    if behind:
        out.append(("withdrawal", tuple(behind)))
    return out


def apply_step(board: Board, player: int, step: Step) -> Board:
    """执行单步移动与吃子,返回新棋盘(原棋盘不变)。"""
    b = board.replace(*step.start, EMPTY)
    b = b.replace(*step.end, player)
    if step.captured:
        b = b.remove(step.captured)
    return b


# ---------------- 完整回合动作生成 ----------------
def legal_actions(board: Board, player: int, rules: RuleConfig = G0) -> list[Action]:
    """生成当前玩家一个完整回合的全部合法动作(含所有连吃序列)。

    强制吃子(mandatory_capture=True)时: 只要存在吃子动作,就只返回吃子动作。
    G2(mandatory_capture=False)时: 吃子动作与普通移动(paika)一起返回。
    """
    capture_heads: list[tuple[Step, Board]] = []  # 每种可吃子的第一步走法
    paika_steps: list[Step] = []

    for piece in board.pieces(player):
        for d in board.moves_from(piece):
            target = Board.adjacent(piece, d)
            if board.get(*target) != EMPTY:
                continue
            options = captures_for(board, piece, d, player)
            if options:
                for kind, caps in options:
                    step = Step(piece, target, kind, caps)
                    capture_heads.append((step, apply_step(board, player, step)))
            else:
                paika_steps.append(Step(piece, target, "paika"))

    actions: list[Action] = []
    if capture_heads and rules.mandatory_capture:
        # 强制首吃: 只允许吃子动作
        _expand_combos(player, rules, capture_heads, actions)
        return actions

    if not rules.mandatory_capture:
        # G2: 取消强制吃子 —— 吃子与普通移动都合法
        _expand_combos(player, rules, capture_heads, actions)
        actions.extend(Action((s,)) for s in paika_steps)
        return actions

    # 没有吃子机会: 只有普通移动
    return [Action((s,)) for s in paika_steps]


def _expand_combos(player: int, rules: RuleConfig,
                   capture_heads: list[tuple[Step, Board]],
                   actions: list[Action]) -> None:
    """把每种"第一步吃子"按连吃策略展开为完整回合动作,追加到 actions。"""
    if rules.combo_policy == "none":
        # G1: 禁止连吃,每个动作恰一次吃子
        for step, _ in capture_heads:
            actions.append(Action((step,)))
        return
    for step, new_board in capture_heads:
        visited = {step.start, step.end}
        _combo_dfs(new_board, player, rules, step, step.end, visited, [], actions)


def _combo_dfs(board: Board, player: int, rules: RuleConfig, first_step: Step,
               pos: Pos, visited: set[Pos], tail: list[Step],
               actions: list[Action]) -> None:
    """从第一次吃子后的局面出发,DFS 枚举所有连吃序列。

    combo_policy == "optional": 每个节点都记录一个"到此为止"的完整动作(可主动停止);
    combo_policy == "forced"  : 只有无法继续吃子时才记录(必须吃到底)。
    """
    if rules.combo_policy == "optional":
        actions.append(Action((first_step,) + tuple(tail)))

    if tail:
        s = tail[-1]
        last_d = (s.end[0] - s.start[0], s.end[1] - s.start[1])
    else:
        last_d = (first_step.end[0] - first_step.start[0],
                  first_step.end[1] - first_step.start[1])

    found = False
    for d in board.moves_from(pos):
        if d == last_d:
            continue  # 不能连续两步沿相同方向吃子
        target = Board.adjacent(pos, d)
        if target in visited:
            continue  # 不能回到本回合已停留过的位置
        if board.get(*target) != EMPTY:
            continue
        for kind, caps in captures_for(board, pos, d, player):
            step = Step(pos, target, kind, caps)
            new_board = apply_step(board, player, step)
            _combo_dfs(new_board, player, rules, first_step, target,
                       visited | {target}, tail + [step], actions)
            found = True

    if rules.combo_policy == "forced" and not found:
        actions.append(Action((first_step,) + tuple(tail)))


# ---------------- 终局判定 ----------------
def is_terminal(board: Board, player: int, rules: RuleConfig = G0) -> bool:
    """"硬"终局: 当前行棋方无子,或无任何合法动作。

    重复局面、残局和棋模式等"软"平局在 game.Game 的对局循环中处理。
    """
    w, b = board.counts()
    own = w if player == WHITE else b
    if own == 0:
        return True
    return not legal_actions(board, player, rules)


def winner(board: Board, player: int, rules: RuleConfig = G0) -> int | None:
    """若为硬终局,返回赢家(当前方无子或无路可走 → 对方胜);否则 None。"""
    if not is_terminal(board, player, rules):
        return None
    return OPPONENT[player]


def endgame_pattern_draw(board: Board, player: int) -> bool:
    """经典残局和棋模式: 一方剩 2 子且占据中心,另一方剩 1 子,
    且该子与前者非中心子关于中心对称 —— 此时无法取胜,判和(参考实现移植)。"""
    w, b = board.counts()
    if w + b != 3:
        return False
    center = (board.cols // 2, board.rows // 2)
    mine = board.pieces(player)
    theirs = board.pieces(OPPONENT[player])
    for holder, other in ((mine, theirs), (theirs, mine)):
        if len(holder) == 2 and len(other) == 1 and center in holder:
            non_center = next(p for p in holder if p != center)
            opp = other[0]
            mirror_mine = (non_center[0] - center[0], non_center[1] - center[1])
            mirror_opp = (center[0] - opp[0], center[1] - opp[1])
            if mirror_mine == mirror_opp:
                return True
    return False
