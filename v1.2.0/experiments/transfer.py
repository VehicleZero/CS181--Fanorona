"""三种迁移模式的实验脚手架(与 proposal 的迁移研究主线对应)。

把在"源规则"下学到的策略迁移到"目标规则", 比较三种模式在新规则下的
适应速度(学习曲线)与最终强度(统一评估协议下的胜率):

- DIRECT   直接迁移: 沿用源策略/特征权重, 在目标规则下**不再训练**, 只评估;
- FINETUNE 继续学习: 保留源特征权重作为初值, 在目标规则环境中继续交互学习;
- SCRATCH  从零训练: 丢弃源权重, 在目标规则下从零开始训练。

关键约束(与 agents 的规则无关化契约一致):
- 训练环境与最终评估必须使用**同一个**目标 RuleConfig, 否则会得到
  "训练/测试规则不一致"的假结论 —— 本模块对此显式校验。
- 最终评估一律走 experiments/protocol.py 的统一协议(固定种子 + 交换先后手
  + 固定预算 + 可选独立测试局面)。

本模块只定义**协议与流水线**, 不包含具体学习算法。学习算法由队友实现,
只需满足下面的 Learner 协议即可被本流水线直接驱动:

    class MyLearner:
        def train(self, env, budget, weights=None, on_eval=None): ...
        def policy(self): ...            # 返回一个可对局的策略对象(见 agents 契约)
        def get_weights(self): ...       # 返回可迁移/可复现的特征权重字典
        # 可选: def load_weights(self, weights): ...   # DIRECT 模式载入源权重

其中 env 为 rl.env.FanoronaEnv(已按目标规则构造), budget 为交互预算
(episodes / steps, 由调用方定义), on_eval(step) 可由训练器周期调用以记录
学习曲线。
"""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Callable, Protocol

from fanorona.config import RULE_VARIANTS
from rl.env import FanoronaEnv

from .protocol import EvaluationSpec, run_evaluation

# ---------------- 三种迁移模式 ----------------
DIRECT = "DIRECT"
FINETUNE = "FINETUNE"
SCRATCH = "SCRATCH"
TRANSFER_MODES = (DIRECT, FINETUNE, SCRATCH)
TRANSFER_MODE_DESCRIPTIONS = {
    DIRECT: "直接迁移: 沿用源策略/权重, 在目标规则下不重新训练, 仅评估",
    FINETUNE: "继续学习: 以源特征权重为初值, 在目标规则环境中继续学习",
    SCRATCH: "从零训练: 丢弃源权重, 在目标规则下从零开始训练",
}


def normalize_mode(mode: str) -> str:
    """大小写不敏感地规范化迁移模式名。"""
    m = (mode or "").strip().upper()
    if m not in TRANSFER_MODES:
        raise ValueError(f"未知迁移模式 '{mode}', 可选: {list(TRANSFER_MODES)}")
    return m


# ---------------- 学习算法接口 ----------------
class Learner(Protocol):
    """学习算法需实现的最小接口(由队友实现, 本脚手架据此驱动)。"""

    def train(self, env: FanoronaEnv, budget: int,
              weights: dict | None = None,
              on_eval: Callable[[int], None] | None = None) -> None:
        ...

    def policy(self):
        """返回一个可对局的策略对象(实现 choose_action(game, state))。"""
        ...

    def get_weights(self) -> dict:
        ...


# ---------------- 学习曲线 ----------------
@dataclass
class LearningCurve:
    """训练过程的学习曲线: 每个评估点是一条 {step, **metrics} 记录。"""
    label: str = ""
    points: list[dict] = field(default_factory=list)

    def record(self, step: int, **metrics) -> None:
        self.points.append({"step": step, **metrics})

    def win_rates(self) -> list[float]:
        return [p["win_rate"] for p in self.points if "win_rate" in p]

    def steps(self) -> list[int]:
        return [p["step"] for p in self.points]

    def to_rows(self) -> list[dict]:
        return list(self.points)

    def save_csv(self, path: str) -> str:
        """写入 CSV(带表头); 无数据时也写出空表头。返回路径。"""
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if self.points:
            fields = sorted({k for p in self.points for k in p})
        else:
            fields = ["step"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(self.points)
        return path


@dataclass
class TransferResult:
    """一次迁移实验的结果。"""
    mode: str
    rules: str
    budget: int
    trained: bool
    curve: LearningCurve
    final_summary: dict
    final_weights: dict = field(default_factory=dict)

    @property
    def final_win_rate(self) -> float:
        return self.final_summary.get("win_rate", 0.0)


# ---------------- 评估回调 ----------------
def make_eval_callback(learner: Learner, spec: EvaluationSpec,
                       opponent: str = "greedy",
                       opponent_options: dict | None = None,
                       eval_games: int = 20,
                       on_record: Callable[[int, dict], None] | None = None
                       ) -> Callable[[int], dict]:
    """构造训练器可周期调用的评估回调: 用当前策略快速对局并记录胜率。

    返回 callable(step) -> 汇总指标; 同时写入 on_record(step, summary)。
    评估局数默认 20 快速取样, 正式评估请用 run_evaluation + 完整 spec。
    """
    quick = EvaluationSpec(rules=spec.rules, n_games=eval_games,
                           cols=spec.cols, rows=spec.rows,
                           base_seed=spec.base_seed, swap_colors=spec.swap_colors)

    def _cb(step: int) -> dict:
        _, summary = run_evaluation(
            f"{learner.__class__.__name__}", opponent, quick,
            factory_1=lambda seed: learner.policy(),
            options_2=opponent_options)
        if on_record is not None:
            on_record(step, summary)
        return summary

    return _cb


# ---------------- 主流水线 ----------------
def run_transfer(mode: str, learner_factory: Callable[[], Learner], *,
                 source_weights: dict | None = None,
                 target_rules: str = "G0", budget: int = 0,
                 spec: EvaluationSpec | None = None,
                 eval_opponent: str = "greedy",
                 eval_opponent_options: dict | None = None,
                 env_kwargs: dict | None = None,
                 curve_every: int = 0, curve_games: int = 20,
                 label: str = "") -> TransferResult:
    """按指定迁移模式跑一次"训练 + 评估", 返回含学习曲线的结果。

    参数:
      mode             : DIRECT / FINETUNE / SCRATCH (大小写不敏感);
      learner_factory  : 无参工厂, 返回一个新的 Learner(每模式独立构造);
      source_weights   : 源规则下学得的特征权重(FINETUNE 作初值, DIRECT 载入);
      target_rules     : 目标规则变体名 —— 训练与评估都用它;
      budget           : 交互预算; DIRECT 忽略, FINETUNE/SCRATCH 传给 train;
      spec             : 评估协议; 其 rules 必须与 target_rules 一致(显式校验);
      curve_every      : >0 时每该步数记录一个学习曲线点(由训练器调用 on_eval);
      curve_games      : 每个曲线点的快速评估局数(默认 20);
      env_kwargs       : 传给 FanoronaEnv 的额外参数(如 opponent / seed)。
    """
    m = normalize_mode(mode)
    spec = spec or EvaluationSpec(rules=target_rules)
    if spec.rules != target_rules:
        raise ValueError(
            f"训练规则与评估规则不一致: target_rules={target_rules}, spec.rules={spec.rules}")

    env = FanoronaEnv(rules=RULE_VARIANTS[target_rules], **(env_kwargs or {}))
    learner = learner_factory()
    curve = LearningCurve(label=label or m)

    if m == DIRECT:
        load = getattr(learner, "load_weights", None)
        if callable(load) and source_weights is not None:
            load(source_weights)
        trained = False
        on_eval = None
    else:
        weights = source_weights if m == FINETUNE else None
        on_eval = None
        if curve_every > 0:
            on_eval = make_eval_callback(
                learner, spec, eval_opponent, eval_opponent_options,
                eval_games=curve_games,
                on_record=lambda step, s: curve.record(step, **s))
        learner.train(env, budget, weights=weights, on_eval=on_eval)
        trained = True

    name = label or f"{m}_policy"
    _, summary = run_evaluation(
        name, eval_opponent, spec,
        factory_1=lambda seed: learner.policy(),
        options_2=eval_opponent_options)

    get_w = getattr(learner, "get_weights", None)
    final_weights = get_w() if callable(get_w) else {}

    return TransferResult(
        mode=m, rules=target_rules, budget=budget, trained=trained,
        curve=curve, final_summary=summary, final_weights=final_weights)
