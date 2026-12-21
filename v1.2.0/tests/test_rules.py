"""规则自检(纯标准库,无需 pytest)。

运行:
    python tests/test_rules.py
    或  python main.py selftest

覆盖:
- 初始布局与棋盘连线(强/弱交点)
- 逼近吃子 / 撤离吃子(单枚与整串)
- 强制吃子、G0/G1/G2 规则变体、强制连吃变体
- 连吃限制: 主动停止、不能同向连吃、不能回到已停留位置
- 终局: 吃光 / 无路可走 / 重复局面 / 残局和棋模式
- 完整对局冒烟测试(random vs greedy,吃子守恒)
- 搜索智能体(Minimax / Alpha-Beta / MCTS)冒烟
- 实验脚手架: 评估协议可复现性、智能体参数入口、三种迁移模式流水线
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents import make_agent
from fanorona.board import State, board_from_string, initial_board
from fanorona.config import (BLACK, EMPTY, G0, G1, G2, G2_FORCED, RULE_VARIANTS, WHITE)
from fanorona.game import Game
from fanorona.rules import endgame_pattern_draw, is_terminal, legal_actions, winner

_PASS = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global _PASS
    if not cond:
        raise AssertionError(f"[失败] {name} {detail}")
    _PASS += 1
    print(f"[通过] {name}")


def kinds(actions) -> set:
    return {a.steps[0].kind for a in actions}


def main() -> None:
    # ---------------- 1. 初始布局 ----------------
    b = initial_board(9, 5)
    check("初始布局: 白 22 黑 22", b.counts() == (22, 22), str(b.counts()))
    check("初始布局: 中心 (4,2) 留空", b.get(4, 2) == EMPTY)
    check("初始布局: 左上角为黑", b.get(0, 0) == BLACK)
    check("初始布局: 右下角为白", b.get(8, 4) == WHITE)

    # ---------------- 2. 棋盘连线(强/弱交点) ----------------
    strong_dirs = set(b.moves_from((0, 0)))
    check("连线: 强交点 (0,0) 有对角线", (1, 1) in strong_dirs)
    weak_dirs = set(b.moves_from((1, 0)))
    check("连线: 弱交点 (1,0) 无对角线", not any(d in weak_dirs for d in ((1, 1), (1, -1), (-1, 1), (-1, -1))))
    center_dirs = set(b.moves_from((4, 2)))
    check("连线: 中心 (4,2) 八个方向", len(center_dirs) == 8)

    # ---------------- 3. 吃子判定 ----------------
    # 逼近吃子(单枚): 白 (0,2) → (1,2),敌 (2,2)
    b1 = board_from_string(".........\n.........\nW.B.......\n.........\n.........")
    acts = legal_actions(b1, WHITE, G0)
    check("逼近吃子: 强制吃子下只有 1 个动作", len(acts) == 1, str(acts))
    a = acts[0]
    check("逼近吃子: 类型正确", a.steps[0].kind == "approach" and a.n_captured == 1)
    check("逼近吃子: 吃到 (2,2)", a.steps[0].captured == ((2, 2),))

    # 逼近吃子(整串): 敌 (2,2),(3,2) 两枚连吃
    b2 = board_from_string(".........\n.........\nW.BB......\n.........\n.........")
    a2 = legal_actions(b2, WHITE, G0)[0]
    check("逼近吃子: 整串吃 2 枚", a2.n_captured == 2 and len(a2.steps) == 1)

    # 撤离吃子: 白 (1,2) → (2,2),身后敌 (0,2)
    b3 = board_from_string(".........\n.........\nBW........\n.........\n.........")
    a3 = legal_actions(b3, WHITE, G0)[0]
    check("撤离吃子: 类型与目标", a3.steps[0].kind == "withdrawal"
          and a3.steps[0].captured == ((0, 2),))

    # 逼近与撤离同时存在 → 两种动作都必须可选(规则: 必须选择其中一种)
    b4 = board_from_string(".........\n.........\nBW.B......\n.........\n.........")
    a4 = legal_actions(b4, WHITE, G0)
    check("双向吃子: 产生两种动作", kinds(a4) == {"approach", "withdrawal"}, str(a4))

    # ---------------- 4. G0 / G1 / G2 规则变体 ----------------
    # 场景 b1: 白 (0,2) 可逼近吃 (2,2),另有 4 个普通移动点可供 paika。
    acts_g0 = legal_actions(b1, WHITE, G0)
    acts_g1 = legal_actions(b1, WHITE, G1)
    acts_g2 = legal_actions(b1, WHITE, G2)

    # G0 标准: 第一步有吃必吃 → 只返回吃子动作
    check("G0: 有吃必吃——只返回吃子动作",
          bool(acts_g0) and all(x.is_capture for x in acts_g0), str(acts_g0))
    check("G0: 本场景恰有 1 个吃子动作", len(acts_g0) == 1, str(acts_g0))

    # G1 取消连吃: 同样有吃必吃,但每回合恰好吃一次
    check("G1: 有吃必吃且恰好吃一次",
          len(acts_g1) == 1 and acts_g1[0].is_capture, str(acts_g1))

    # G2 最自由: 第一步可吃可不吃 → 吃子动作与普通移动同时存在
    g2_caps = [x for x in acts_g2 if x.is_capture]
    g2_paika = [x for x in acts_g2 if not x.is_capture]
    check("G2: 吃与不吃都合法(含吃子动作)", len(g2_caps) == 1, str(acts_g2))
    check("G2: 存在普通移动 paika", len(g2_paika) == 4, str(acts_g2))

    # ---------------- 5. 连吃(combo) ----------------
    # 白 (0,2)→(1,2) 逼近吃 (2,2),(3,2);再 (1,2)→(1,3) 逼近吃 (1,4): 转向连吃
    bc = board_from_string(
        ".........\n.........\nW.BB.....\n.........\n.B.......")
    acts_c = legal_actions(bc, WHITE, G0)
    lens = sorted(len(x.steps) for x in acts_c)
    check("G0 连吃: 可主动停止(有 1 步与 2 步两种动作)", lens == [1, 2], str(acts_c))
    two_step = next(x for x in acts_c if len(x.steps) == 2)
    check("G0 连吃: 2 步动作共吃 3 枚", two_step.n_captured == 3)
    check("G0 连吃: 同一枚棋子连续行动",
          two_step.steps[1].start == two_step.steps[0].end)

    # G0: 放弃连续吃子后本回合立即结束 → 换对方行棋
    game_g0 = Game(9, 5, G0)
    st_bc = State(bc, WHITE)
    one_step_c = next(x for x in acts_c if len(x.steps) == 1)
    check("G0: 放弃连吃后换手(放弃即换手)",
          game_g0.result(st_bc, one_step_c).to_move == BLACK)

    # G2: 选择吃子后,连吃规则与 G0 一致 → 吃子动作同样存在 1 步与 2 步
    acts_c_g2_caps = [x for x in legal_actions(bc, WHITE, G2) if x.is_capture]
    check("G2: 选择吃子后连吃规则同 G0(有 1 步与 2 步动作)",
          sorted(len(x.steps) for x in acts_c_g2_caps) == [1, 2], str(acts_c_g2_caps))

    acts_c_g1 = legal_actions(bc, WHITE, G1)
    check("G1 取消连吃: 只有单步动作", all(len(x.steps) == 1 for x in acts_c_g1))

    acts_c_forced = legal_actions(bc, WHITE, G2_FORCED)
    check("G2_forced 强制连吃: 必须吃到底",
          len(acts_c_forced) == 1 and acts_c_forced[0].n_captured == 3, str(acts_c_forced))

    # 同向连吃禁止: 撤离吃子后,若沿原方向继续吃则不允许
    # 白 (2,2)→(3,2) 撤离吃 (1,2);(5,2) 有敌子,(4,2) 为空,
    # 若无"禁止同向"限制将产生 2 步动作 → 限制生效时应只剩单步动作
    bs = board_from_string(
        ".........\n.........\n.BW..B...\n.........\n.........")
    acts_s = legal_actions(bs, WHITE, G0)
    check("连吃限制: 禁止连续同向吃子(只应剩单步动作)",
          len(acts_s) == 1 and len(acts_s[0].steps) == 1, str(acts_s))

    # ---------------- 6. 终局判定 ----------------
    b_empty = board_from_string("W..\n...\n...")
    st_black = State(b_empty, BLACK)
    check("终局: 黑方无子 → 黑负白胜",
          is_terminal(b_empty, BLACK, G0) and winner(b_empty, BLACK, G0) == WHITE)

    b_blocked = board_from_string("WBB\nBBB\nBBB")
    check("终局: 白方无路可走 → 白负黑胜",
          is_terminal(b_blocked, WHITE, G0) and winner(b_blocked, WHITE, G0) == BLACK)

    game3 = Game(3, 3)
    st_init = game3.initial_state()
    game3.reset(st_init)
    game3._history.extend([st_init, st_init])  # 同一局面出现 3 次
    check("平局: 三次重复局面", game3._repetition())

    b_pattern = board_from_string("W..\n.W.\n..B")
    check("平局: 残局和棋模式(2 子居中 vs 1 子对称)",
          endgame_pattern_draw(b_pattern, WHITE))

    # ---------------- 7. 对局冒烟测试 ----------------
    game = Game(9, 5, G0, max_plies=200)
    r = game.play(make_agent("random", seed=1), make_agent("greedy", seed=2), seed=42)
    check("对局: 正常结束且未超上限", r.plies <= 200, f"plies={r.plies}, reason={r.reason}")
    check("对局: 胜者取值合法", r.winner in (WHITE, BLACK, None))
    w_left, b_left = r.final_counts
    check("对局: 吃子守恒(总棋子不变)",
          w_left + b_left + sum(r.capture_counts) == 44,
          f"剩 {w_left}+{b_left}, 吃 {r.capture_counts}")
    if b_left == 0:
        check("对局: 黑被吃光则白胜", r.winner == WHITE)
    if w_left == 0:
        check("对局: 白被吃光则黑胜", r.winner == BLACK)

    # 规则无关化: random 与 greedy 在四种规则下都能合法对局并正常结束
    # (Game.play 遇到非法动作会抛异常,能跑完即说明动作始终由 game.rules 判定)
    for rn in ("G0", "G1", "G2", "G2_forced"):
        g = Game(9, 5, RULE_VARIANTS[rn], max_plies=150)
        rr = g.play(make_agent("random", seed=7), make_agent("greedy", seed=8), seed=7)
        check(f"规则无关化[{rn}]: 正常结束且未超上限", rr.plies <= 150,
              f"plies={rr.plies}, reason={rr.reason}")
        wl, bl = rr.final_counts
        check(f"规则无关化[{rn}]: 胜者合法且吃子守恒",
              rr.winner in (WHITE, BLACK, None)
              and wl + bl + sum(rr.capture_counts) == 44,
              f"winner={rr.winner}, 剩 {rr.final_counts}, 吃 {rr.capture_counts}")

    # 动作与状态可哈希(供搜索缓存/局面去重用)
    actions0 = game.actions(game.initial_state())
    check("对局: 初始动作可哈希", len({a: 1 for a in actions0}) == len(actions0))
    check("对局: 状态可哈希", len({game.initial_state(), game.initial_state()}) == 1)

    # ---------------- 8. 搜索智能体冒烟(Minimax / Alpha-Beta / MCTS) ----------------
    search_cases = (
        ("minimax", {"depth": 1}),
        ("alphabeta", {"depth": 1}),
        ("mcts", {"n_iterations": 10, "rollout_depth": 8}),
    )
    g8 = Game(9, 5, G0)
    st8 = g8.initial_state()
    legal8 = g8.actions(st8)
    for sname, kw in search_cases:
        ag = make_agent(sname, seed=0, **kw)
        ag.reset(g8, seed=0)
        act = ag.choose_action(g8, st8)
        check(f"搜索智能体[{sname}]: 返回合法动作", act in legal8, str(act))
        check(f"搜索智能体[{sname}]: 记录节点数与耗时",
              ag.nodes > 0 and ag.last_time >= 0, f"nodes={ag.nodes}")

    # 规则无关化: 搜索智能体在 G1 下同样给出合法动作
    g8b = Game(9, 5, G1)
    st8b = g8b.initial_state()
    legal8b = g8b.actions(st8b)
    for sname, kw in search_cases:
        ag = make_agent(sname, seed=0, **kw)
        ag.reset(g8b, seed=0)
        act = ag.choose_action(g8b, st8b)
        check(f"搜索智能体[{sname}]@G1: 返回合法动作", act in legal8b)

    # ---------------- 9. 实验脚手架(评估协议 / 参数 / 迁移三模式) ----------------
    from experiments.protocol import (EvaluationSpec, parse_agent_options,
                                      run_evaluation)
    from experiments.transfer import (DIRECT, FINETUNE, SCRATCH, LearningCurve,
                                      run_transfer)

    # 9.1 智能体参数解析(int / float / bool / str)
    opts = parse_agent_options(["depth=3", "c=1.4", "flag=true", "name=abc"])
    check("协议: 参数解析 int/float/bool/str",
          opts == {"depth": 3, "c": 1.4, "flag": True, "name": "abc"}, str(opts))

    # 9.2 评估协议可复现(相同 base_seed ⇒ 相同结果)
    spec = EvaluationSpec(rules="G1", n_games=4, base_seed=123)
    _, s1 = run_evaluation("random", "greedy", spec)
    _, s2 = run_evaluation("random", "greedy", spec)
    check("协议: 相同 base_seed 结果可复现",
          s1["wins"] == s2["wins"] and s1["draws"] == s2["draws"]
          and s1["avg_plies"] == s2["avg_plies"])
    check("协议: 汇总含先/后手胜率与预算指标",
          {"win_rate_white", "win_rate_black", "avg_duration"} <= set(s1))

    # 9.3 评估协议接受智能体参数入口
    _, s3 = run_evaluation("minimax", "random",
                           EvaluationSpec(rules="G0", n_games=2, base_seed=7),
                           options_1={"depth": 1})
    check("协议: run_evaluation 接受智能体参数", s3["n_games"] == 2 and s3["avg_plies"] > 0)

    # 9.4 学习曲线记录
    curve = LearningCurve(label="t")
    curve.record(0, win_rate=0.3)
    curve.record(10, win_rate=0.6)
    check("迁移: 学习曲线记录与取值", curve.win_rates() == [0.3, 0.6])

    # 9.5 三种迁移模式(DummyLearner 仅验证流水线, 非真实学习)
    class _DummyLearner:
        def __init__(self):
            self.train_calls = 0
            self.received = "unset"   # train 收到的初值权重
            self.loaded = "unset"     # load_weights 收到的源权重

        def train(self, env, budget, weights=None, on_eval=None):
            self.train_calls += 1
            self.received = weights
            if on_eval:
                on_eval(budget)

        def policy(self):
            return make_agent("greedy", seed=0)

        def get_weights(self):
            return {"material": 1.0}

        def load_weights(self, w):
            self.loaded = w

    box: dict = {}

    def factory():
        learner = _DummyLearner()
        box["last"] = learner
        return learner

    src = {"material": 2.0}
    tspec = EvaluationSpec(rules="G1", n_games=2, base_seed=5)

    r_direct = run_transfer(DIRECT, factory, source_weights=src,
                            target_rules="G1", budget=5, spec=tspec)
    check("迁移[DIRECT]: 不训练且载入源权重",
          r_direct.trained is False and box["last"].train_calls == 0
          and box["last"].loaded == src)

    r_ft = run_transfer(FINETUNE, factory, source_weights=src, target_rules="G1",
                        budget=5, spec=tspec, curve_every=5, curve_games=2)
    check("迁移[FINETUNE]: 以源权重为初值训练",
          r_ft.trained and box["last"].received == src)
    check("迁移[FINETUNE]: 记录学习曲线点", len(r_ft.curve.points) == 1)

    r_sc = run_transfer(SCRATCH, factory, source_weights=src,
                        target_rules="G1", budget=5, spec=tspec)
    check("迁移[SCRATCH]: 从零训练(初值 None)",
          r_sc.trained and box["last"].received is None)
    check("迁移: 三种模式均给出最终评估胜率",
          all(0.0 <= r.final_win_rate <= 1.0
              for r in (r_direct, r_ft, r_sc)))

    # 9.6 训练/评估规则不一致必须显式报错(防止假结论)
    try:
        run_transfer(FINETUNE, factory, target_rules="G0",
                     spec=EvaluationSpec(rules="G1", n_games=2))
        mismatch_ok = False
    except ValueError:
        mismatch_ok = True
    check("迁移: 训练/评估规则不一致时显式报错", mismatch_ok)

    print(f"\n全部 {_PASS} 项规则自检通过。")


if __name__ == "__main__":
    main()
