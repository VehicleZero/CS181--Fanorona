"""统一评估协议: 固定测试种子、交换先后手、固定交互预算与指标汇总。

目的: 让"不同算法 / 不同规则 / 三种迁移模式"的实验**可复现、可比较**。

协议要点(对应 proposal 的实验设计):
1. 固定测试种子 —— 由 base_seed 派生一列确定性种子, 同一批测试局面在所有
   对比中复用; 训练/评估应使用不同的 base_seed, 保证评估集独立。
2. 交换先后手 —— 每局轮流执白/执黑, 消除先手优势(默认对半)。
3. 固定预算 —— 搜索深度、模拟次数、训练步数等由 AgentOptions 统一指定并
   写入记录, 保证"同等算力"对比(见 parse_agent_options)。
4. 独立测试局面 —— 可选传入 start_states(held-out 局面), 在这些局面上而不是
   仅在标准初始局面上评估, 观测泛化能力。
5. 指标汇总 —— 胜率/平局率 + 先/后手胜率 + 平均回合/用时/吃子/最长连吃,
   并附带规则变体, 便于归档与画图。

本模块是"评估侧"的唯一入口; 具体对局循环复用 experiments/tournament.py。
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from fanorona.config import DEFAULT_COLS, DEFAULT_ROWS, RULE_VARIANTS

# 默认测试集基准种子(固定值, 保证不同人跑出同一批测试局)
DEFAULT_BASE_SEED: int = 20260101


def _coerce(value: str):
    """把字符串字面量转成 int / float / bool, 失败则原样返回字符串。"""
    low = value.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def parse_agent_options(texts: list[str] | None) -> dict:
    """把 ["depth=3", "c=1.4", "opponent=greedy"] 解析为字典。

    值自动识别 int / float / bool(true|false), 其余按字符串处理。
    供 CLI 的 --p1-opt / --p2-opt 使用, 也可在代码中直接调用。
    """
    opts: dict = {}
    for t in texts or []:
        t = (t or "").strip()
        if not t:
            continue
        if "=" not in t:
            raise ValueError(f"智能体参数需形如 key=value, 收到 '{t}'")
        key, value = t.split("=", 1)
        opts[key.strip()] = _coerce(value.strip())
    return opts


def format_agent_options(opts: dict | None) -> str:
    """把参数字典格式化为可读字符串(用于文件名/日志), 如 depth3_c1.4。"""
    if not opts:
        return "default"
    return "_".join(f"{k}{v}" for k, v in sorted(opts.items()))


@dataclass(frozen=True)
class EvaluationSpec:
    """一次评估的完整配置(可复现)。

    rules      : 规则变体名(G0 / G1 / G2 / G2_forced);
    n_games    : 对局数(建议为偶数, 便于交换先后手对半);
    base_seed  : 测试集基准种子 —— 换一个值即换一批独立测试局;
    swap_colors: 是否交换先后手(True 时建议 n_games 为偶数)。
    """
    rules: str = "G0"
    n_games: int = 100
    cols: int = DEFAULT_COLS
    rows: int = DEFAULT_ROWS
    base_seed: int = DEFAULT_BASE_SEED
    swap_colors: bool = True
    verbose: bool = False

    def rule_config(self):
        return RULE_VARIANTS[self.rules]


def eval_seeds(spec: EvaluationSpec) -> list[int]:
    """派生本评估协议的确定性种子列表(与 tournament 内部生成方式一致)。"""
    rng = random.Random(spec.base_seed)
    return [rng.randrange(1, 2 ** 31) for _ in range(spec.n_games)]


def run_evaluation(agent_1: str, agent_2: str,
                   spec: EvaluationSpec | None = None, *,
                   options_1: dict | None = None, options_2: dict | None = None,
                   factory_1=None, factory_2=None,
                   start_states: list | None = None) -> tuple[list[dict], dict]:
    """按统一协议评估 agent_1 vs agent_2, 返回 (逐局记录, 汇总指标)。

    factory_1 / factory_2: 也可传入 factory(seed)->agent 以评估未注册的策略
    (例如迁移实验中"学习得到"的策略对象)。
    """
    from .tournament import run_tournament, summarize

    spec = spec or EvaluationSpec()
    records = run_tournament(
        agent_1, agent_2, spec.n_games, rules=spec.rules,
        swap_colors=spec.swap_colors, cols=spec.cols, rows=spec.rows,
        seed=spec.base_seed, verbose=spec.verbose,
        options_1=options_1, options_2=options_2,
        factory_1=factory_1, factory_2=factory_2, start_states=start_states,
    )
    return records, summarize(records)
