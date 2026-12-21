"""批量自动对局、CSV 记录与汇总统计。

命令行用法(在项目根目录):
    python -m experiments.tournament --p1 random --p2 greedy --n 200 --rules G0

或从代码调用:
    from experiments.tournament import run_tournament, save_csv, summarize
    rows = run_tournament("random", "greedy", 200, rules="G0", swap_colors=True)
    save_csv(rows, "results/data/random_vs_greedy_G0.csv")
    print_summary(summarize(rows))

CSV 字段(参考讨论文档对 stats.py 的扩充建议):
    rule_variant, agent_1, agent_2, agent_1_color, board_size, seed,
    winner, plies, captures_1, captures_2, max_combo_1, max_combo_2,
    duration, end_reason
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from dataclasses import asdict, dataclass

from agents import make_agent
from fanorona.config import (DEFAULT_COLS, DEFAULT_ROWS, RULE_VARIANTS, WHITE)
from fanorona.game import Game

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results", "data")


@dataclass
class MatchRecord:
    rule_variant: str
    agent_1: str
    agent_2: str
    agent_1_color: str       # agent_1 执白 / 执黑
    board_size: str
    seed: int | None
    winner: str              # agent_1 / agent_2 / draw
    plies: int
    captures_1: int
    captures_2: int
    max_combo_1: int
    max_combo_2: int
    duration: float
    end_reason: str


def run_tournament(p1: str, p2: str, n_games: int, rules: str = "G0",
                   swap_colors: bool = True, cols: int = DEFAULT_COLS,
                   rows: int = DEFAULT_ROWS, seed: int | None = None,
                   verbose: bool = False,
                   options_1: dict | None = None, options_2: dict | None = None,
                   factory_1=None, factory_2=None,
                   start_states: list | None = None) -> list[dict]:
    """p1 vs p2 共 n_games 局;swap_colors=True 时轮流交换先后手(对半)。

    - options_1 / options_2: 传给 make_agent 的额外参数(如 {"depth": 3});
    - factory_1 / factory_2: 自定义智能体工厂 factory(seed) -> agent,
      用于评估"学习得到、未注册到注册表"的策略(迁移实验);提供后优先于名字;
    - start_states: 自定义起始局面列表(循环使用),用于在"独立测试局面"上评估。
    """
    rng = random.Random(seed)
    seeds = [rng.randrange(1, 2 ** 31) for _ in range(n_games)]

    def build(factory, name, options, s):
        if factory is not None:
            return factory(s)
        return make_agent(name, seed=s, **(options or {}))

    records: list[dict] = []
    for i in range(n_games):
        white, black = (p2, p1) if (swap_colors and i % 2 == 1) else (p1, p2)
        game = Game(cols, rows, RULE_VARIANTS[rules])
        agent_w = build(factory_1 if white == p1 else factory_2, white,
                        options_1 if white == p1 else options_2, seeds[i])
        agent_b = build(factory_1 if black == p1 else factory_2, black,
                        options_1 if black == p1 else options_2, seeds[i])
        start = start_states[i % len(start_states)] if start_states else None
        result = game.play(agent_w, agent_b, seed=seeds[i], verbose=verbose,
                           start_state=start)

        winner_agent = {WHITE: white, None: "draw"}.get(result.winner)
        if result.winner is not None and result.winner != WHITE:
            winner_agent = black

        wc, bc = result.capture_counts
        wm, bm = result.max_combo
        if white == p1:
            c1, c2, m1, m2 = wc, bc, wm, bm
        else:
            c1, c2, m1, m2 = bc, wc, bm, wm

        records.append(asdict(MatchRecord(
            rule_variant=rules,
            agent_1=p1, agent_2=p2,
            agent_1_color="white" if white == p1 else "black",
            board_size=f"{cols}x{rows}",
            seed=seeds[i],
            winner=winner_agent,
            plies=result.plies,
            captures_1=c1, captures_2=c2,
            max_combo_1=m1, max_combo_2=m2,
            duration=round(result.duration, 4),
            end_reason=result.reason,
        )))
    return records


def save_csv(records: list[dict], path: str) -> str:
    """把记录写入 CSV(带表头),自动创建目录;返回路径。"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fields = list(records[0].keys())
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    return path


def summarize(records: list[dict]) -> dict:
    """汇总统计: 胜率 / 平局率 / 平均回合数 / 平均用时 / 平均吃子等。"""
    n = len(records)
    a1 = records[0]["agent_1"]
    a2 = records[0]["agent_2"]
    wins = sum(1 for r in records if r["winner"] == a1)
    losses = sum(1 for r in records if r["winner"] == a2)
    draws = n - wins - losses
    white_wins = sum(1 for r in records if r["winner"] == a1 and r["agent_1_color"] == "white")
    white_games = sum(1 for r in records if r["agent_1_color"] == "white")
    black_games = n - white_games
    black_wins = wins - white_wins
    avg = lambda key: sum(r[key] for r in records) / n
    return {
        "agent_1": a1, "agent_2": a2, "n_games": n,
        "wins": wins, "losses": losses, "draws": draws,
        "win_rate": wins / n, "draw_rate": draws / n,
        "win_rate_white": white_wins / white_games if white_games else 0.0,
        "win_rate_black": black_wins / black_games if black_games else 0.0,
        "avg_plies": avg("plies"),
        "avg_duration": avg("duration"),
        "avg_captures_1": avg("captures_1"),
        "avg_captures_2": avg("captures_2"),
        "avg_max_combo_1": avg("max_combo_1"),
        "avg_max_combo_2": avg("max_combo_2"),
    }


def print_summary(s: dict) -> None:
    a1, a2 = s["agent_1"], s["agent_2"]
    print("\n================ 对局汇总 ================")
    print(f"{a1} vs {a2}  共 {s['n_games']} 局")
    print(f"  {a1} 胜 {s['wins']} 局 ({s['win_rate']:.1%})   "
          f"执白胜率 {s['win_rate_white']:.1%}  执黑胜率 {s['win_rate_black']:.1%}")
    print(f"  {a2} 胜 {s['losses']} 局 ({s['losses'] / s['n_games']:.1%})")
    print(f"  平局 {s['draws']} 局 ({s['draw_rate']:.1%})")
    print(f"  平均回合数 {s['avg_plies']:.1f} | 平均用时 {s['avg_duration']:.3f}s")
    print(f"  平均吃子 {a1} {s['avg_captures_1']:.1f} / {a2} {s['avg_captures_2']:.1f}")
    print(f"  平均最长连吃 {a1} {s['avg_max_combo_1']:.2f} / {a2} {s['avg_max_combo_2']:.2f}")
    print("==========================================\n")


def _main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="批量自动对局实验")
    parser.add_argument("--p1", default="random")
    parser.add_argument("--p2", default="greedy")
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--rules", default="G0", choices=sorted(RULE_VARIANTS))
    parser.add_argument("--cols", type=int, default=DEFAULT_COLS)
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--no-swap", action="store_true", help="不交换先后手")
    parser.add_argument("--p1-opt", action="append", default=None,
                        help="agent_1 参数, 形如 depth=3(可重复)")
    parser.add_argument("--p2-opt", action="append", default=None,
                        help="agent_2 参数, 形如 depth=3(可重复)")
    parser.add_argument("--csv", default=None, help="输出 CSV 路径")
    parser.add_argument("--plot", action="store_true", help="生成胜率图表")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    if args.n <= 0:
        parser.error("--n 必须为正整数")

    from .protocol import parse_agent_options
    records = run_tournament(args.p1, args.p2, args.n, rules=args.rules,
                             swap_colors=not args.no_swap, cols=args.cols,
                             rows=args.rows, seed=args.seed, verbose=args.verbose,
                             options_1=parse_agent_options(args.p1_opt),
                             options_2=parse_agent_options(args.p2_opt))
    os.makedirs(RESULTS_DIR, exist_ok=True)
    csv_path = args.csv or os.path.join(
        RESULTS_DIR, f"{args.p1}_vs_{args.p2}_{args.rules}.csv")
    save_csv(records, csv_path)
    print(f"明细已保存: {csv_path}")
    print_summary(summarize(records))

    if args.plot:
        from .plot import plot_win_rates
        png = plot_win_rates(records, out_dir=os.path.join(
            PROJECT_ROOT, "results", "figures"))
        if png:
            print(f"图表已保存: {png}")


if __name__ == "__main__":
    sys.path.insert(0, PROJECT_ROOT)
    _main()
