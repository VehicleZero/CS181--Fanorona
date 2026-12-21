"""实验数据可视化: 胜率柱状图与吃子分布。

- 安装了 matplotlib: 输出 PNG 到 results/figures/;
- 未安装: 自动降级为终端 ASCII 柱状图,核心实验流程零第三方依赖。
"""
from __future__ import annotations

import os

from fanorona.config import DEFAULT_COLS

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGURES_DIR = os.path.join(PROJECT_ROOT, "results", "figures")


def _matplotlib():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


def ascii_bar(labels: list[str], values: list[float], width: int = 40,
              unit: str = "") -> None:
    """无 matplotlib 时的降级展示: 终端 ASCII 柱状图。"""
    print()
    print("=" * 60)
    max_v = max(values) or 1.0
    for label, v in zip(labels, values):
        n = int(round(v / max_v * width))
        print(f"  {label:<16} {'█' * n}{' ' * (width - n)} {v:>7.2f}{unit}")
    print("=" * 60)


def plot_win_rates(records: list[dict], out_dir: str = FIGURES_DIR) -> str | None:
    """按 agent_1 视角统计胜/平/负,输出柱状图;返回 PNG 路径或 None(降级)。"""
    if not records:
        return None
    a1, a2 = records[0]["agent_1"], records[0]["agent_2"]
    rule = records[0].get("rule_variant", "G0")
    board = records[0].get("board_size", f"{DEFAULT_COLS}x5")
    n = len(records)
    wins = sum(1 for r in records if r["winner"] == a1)
    draws = sum(1 for r in records if r["winner"] == "draw")
    losses = n - wins - draws
    labels = [f"{a1} 胜", "平局", f"{a2} 胜"]
    values = [wins / n * 100, draws / n * 100, losses / n * 100]

    plt = _matplotlib()
    if plt is None:
        print(f"\n[未安装 matplotlib,降级为 ASCII 图] {a1} vs {a2} ({rule}, {board}, n={n})")
        ascii_bar(labels, values, unit="%")
        return None

    os.makedirs(out_dir, exist_ok=True)
    colors = ["#2e7d32", "#9e9e9e", "#c62828"]
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(labels, values, color=colors, width=0.55)
    ax.set_ylim(0, 100)
    ax.set_ylabel("占比 (%)")
    ax.set_title(f"{a1} vs {a2}  —  {rule} 规则, {board}, n={n}")
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 1.5, f"{v:.1f}%",
                ha="center", fontsize=11)
    fig.tight_layout()
    path = os.path.join(out_dir, f"win_rate_{a1}_vs_{a2}_{rule}.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_capture_distribution(records: list[dict],
                              out_dir: str = FIGURES_DIR) -> str | None:
    """两方的总吃子数分布(直方图)。返回 PNG 路径或 None。"""
    if not records:
        return None
    a1, a2 = records[0]["agent_1"], records[0]["agent_2"]
    rule = records[0].get("rule_variant", "G0")
    c1 = [r["captures_1"] for r in records]
    c2 = [r["captures_2"] for r in records]

    plt = _matplotlib()
    if plt is None:
        print(f"\n[未安装 matplotlib,降级为 ASCII 图] 平均吃子: "
              f"{a1} {sum(c1) / len(c1):.2f} / {a2} {sum(c2) / len(c2):.2f}")
        ascii_bar([a1, a2], [sum(c1) / len(c1), sum(c2) / len(c2)])
        return None

    os.makedirs(out_dir, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.hist([c1, c2], bins=20, alpha=0.65, label=[a1, a2], color=["#2e7d32", "#c62828"])
    ax.set_xlabel("本局总吃子数")
    ax.set_ylabel("局数")
    ax.set_title(f"吃子数分布 — {rule} 规则")
    ax.legend()
    fig.tight_layout()
    path = os.path.join(out_dir, f"captures_{a1}_vs_{a2}_{rule}.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_learning_curve(curves: list[dict], out_dir: str = FIGURES_DIR,
                        filename: str = "learning_curve.png") -> str | None:
    """多策略学习曲线(横轴 step, 纵轴对基线胜率 %)。

    curves: [{"label": str, "steps": [int...], "win_rates": [float...]}, ...]
    win_rates 取值 0~1(内部乘 100)。返回 PNG 路径或 None(降级为 ASCII)。
    """
    curves = [c for c in curves if c.get("steps") and c.get("win_rates")]
    if not curves:
        return None

    plt = _matplotlib()
    if plt is None:
        print("\n[未安装 matplotlib, 降级为 ASCII 图] 学习曲线(终点胜率):")
        ascii_bar([c["label"] for c in curves],
                  [c["win_rates"][-1] * 100 for c in curves], unit="%")
        return None

    os.makedirs(out_dir, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 5))
    for c in curves:
        ax.plot(c["steps"], [v * 100 for v in c["win_rates"]], marker="o",
                label=c["label"])
    ax.set_xlabel("训练进度 (step)")
    ax.set_ylabel("对基线胜率 (%)")
    ax.set_title("迁移学习曲线对比")
    ax.set_ylim(0, 100)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    path = os.path.join(out_dir, filename)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
