"""Fanorona 迂棋项目入口(在项目根目录运行)。

用法示例:
  python main.py play --p1 human --p2 random           # 终端界面: 人类 vs 随机
  python main.py play --p1 random --p2 greedy --rules G1  # 终端自动对局
  python main.py play --p1 minimax --p1-opt depth=2 --p2 alphabeta --p2-opt depth=2
  python main.py gui  --p1 human --p2 greedy            # pygame 图形界面(需 pygame)
  python main.py gui  --p1 random --p2 greedy           # GUI 自动播放
  python main.py experiment --p1 random --p2 greedy --n 200 --rules G0 --plot
  python main.py experiment --p1 minimax --p1-opt depth=2 --p2 mcts --p2-opt n_iterations=200
  python main.py selftest                               # 规则自检
"""
from __future__ import annotations

import argparse
import os
import runpy
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from fanorona import RULE_VARIANTS, display
from fanorona.config import DEFAULT_COLS, DEFAULT_ROWS
from fanorona.game import Game, result_text
from agents import available_agents, make_agent
from experiments.protocol import parse_agent_options

_AGENT_CHOICES = available_agents()


def _game(args) -> Game:
    return Game(cols=args.cols, rows=args.rows, rules=RULE_VARIANTS[args.rules])


def _cmd_play(args) -> None:
    game = _game(args)
    p1 = make_agent(args.p1, seed=args.seed, **parse_agent_options(args.p1_opt))
    p2 = make_agent(args.p2, seed=args.seed, **parse_agent_options(args.p2_opt))
    result = game.play(p1, p2, seed=args.seed, verbose=True)
    print()
    print(result_text(result, name_white=args.p1, name_black=args.p2))


def _cmd_gui(args) -> None:
    from fanorona.gui import GuiApp, GuiHuman, PYGAME_OK
    if not PYGAME_OK:
        raise SystemExit(
            "未安装 pygame。\n"
            "  安装: pip install pygame\n"
            "  或改用文本界面: python main.py play --p1 human --p2 random")
    game = _game(args)
    opt1 = parse_agent_options(args.p1_opt)
    opt2 = parse_agent_options(args.p2_opt)

    def mk(name, opt):
        return GuiHuman() if name == "human" else make_agent(name, seed=args.seed, **opt)

    app = GuiApp(game, mk(args.p1, opt1), mk(args.p2, opt2), delay=args.delay)
    try:
        app.run()
    except SystemExit:
        pass
    finally:
        import pygame
        pygame.quit()


def _cmd_experiment(args) -> None:
    from experiments.tournament import (RESULTS_DIR, print_summary,
                                        run_tournament, save_csv, summarize)
    records = run_tournament(args.p1, args.p2, args.n, rules=args.rules,
                             swap_colors=not args.no_swap, cols=args.cols,
                             rows=args.rows, seed=args.seed, verbose=args.verbose,
                             options_1=parse_agent_options(args.p1_opt),
                             options_2=parse_agent_options(args.p2_opt))
    os.makedirs(RESULTS_DIR, exist_ok=True)
    csv_path = args.csv or os.path.join(
        RESULTS_DIR, f"{args.p1}_vs_{args.p2}_{args.rules}.csv")
    save_csv(records, csv_path)
    print(f"对局明细已保存: {csv_path}")
    print_summary(summarize(records))
    if args.plot:
        from experiments.plot import plot_win_rates
        png = plot_win_rates(records)
        if png:
            print(f"图表已保存: {png}")


def _cmd_selftest(args) -> None:
    runpy.run_path(os.path.join(PROJECT_ROOT, "tests", "test_rules.py"),
                   run_name="__main__")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="main.py", description="Fanorona 迂棋项目")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, cmd in (("play", _cmd_play), ("gui", _cmd_gui)):
        p = sub.add_parser(name, help=f"{name} 模式")
        p.add_argument("--p1", default="human" if name != "gui" else "random",
                       choices=_AGENT_CHOICES)
        p.add_argument("--p2", default="random", choices=_AGENT_CHOICES)
        p.add_argument("--rules", default="G0", choices=sorted(RULE_VARIANTS))
        p.add_argument("--cols", type=int, default=DEFAULT_COLS)
        p.add_argument("--rows", type=int, default=DEFAULT_ROWS)
        p.add_argument("--seed", type=int, default=None)
        p.add_argument("--p1-opt", action="append", default=None,
                       help="agent_1 参数, 形如 depth=3(可重复)")
        p.add_argument("--p2-opt", action="append", default=None,
                       help="agent_2 参数, 形如 depth=3(可重复)")
        if name == "gui":
            p.add_argument("--delay", type=float, default=0.6,
                           help="AI 回合之间的延迟(秒)")
        p.set_defaults(func=cmd)

    p = sub.add_parser("experiment", help="批量对局实验")
    p.add_argument("--p1", default="random", choices=_AGENT_CHOICES)
    p.add_argument("--p2", default="greedy", choices=_AGENT_CHOICES)
    p.add_argument("--n", type=int, default=200)
    p.add_argument("--rules", default="G0", choices=sorted(RULE_VARIANTS))
    p.add_argument("--cols", type=int, default=DEFAULT_COLS)
    p.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--no-swap", action="store_true", help="不交换先后手")
    p.add_argument("--p1-opt", action="append", default=None,
                   help="agent_1 参数, 形如 depth=3(可重复)")
    p.add_argument("--p2-opt", action="append", default=None,
                   help="agent_2 参数, 形如 depth=3(可重复)")
    p.add_argument("--csv", default=None)
    p.add_argument("--plot", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(func=_cmd_experiment)

    p = sub.add_parser("selftest", help="规则自检")
    p.set_defaults(func=_cmd_selftest)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
