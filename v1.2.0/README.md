# Fanorona-AI 迂棋(小组 CS181 项目)

基于 proposal 与《代码借鉴内容讨论》实现的**迂棋(Fanorona)游戏环境与实验框架**。
当前版本包含:完整游戏规则(含连续吃子与四种规则变体)、文本/pygame 可视化、
搜索类智能体(Minimax / Alpha-Beta 剪枝 / MCTS)、统一实验评估协议与迁移实验
脚手架、Random / Greedy 策略,并为强化学习(Q-Learning)预留了接口。
核心代码**零第三方依赖**,Python ≥ 3.10(推荐 3.14)。

> 与实验队友对接的接口约定、数据格式与实验流程,见
> [对接文档.md](docs/对接文档.md)。

## 目录结构

```text
Fanorona-AI/
├── main.py                    # 命令行入口(play / gui / experiment / selftest)
├── requirements.txt           # 核心零依赖;numpy/matplotlib/pygame 为可选增强
├── README.md
│
├── fanorona/                  # 核心包: 游戏环境(纯规则,与 AI 解耦)
│   ├── config.py              # 棋子编码、棋盘尺寸、规则变体 G0/G1/G2、终局参数
│   ├── board.py               # Board/State 不可变数据结构、棋盘连线、初始布局
│   ├── rules.py               # 吃子判定、完整回合动作生成(连吃 DFS)、终局判定
│   ├── game.py                # AIMA 风格博弈接口 + 自动对局循环 + step 接口
│   ├── display.py             # 零依赖文本可视化(终端棋盘)
│   └── gui.py                 # 可选 pygame 图形界面
│
├── agents/                    # 智能体(通过注册表按名字加载,易扩展)
│   ├── __init__.py            # BaseAgent 基类 / HumanAgent / AGENT_FACTORIES 注册表
│   ├── random_agent.py        # 随机策略(均匀随机,不做吃子偏向)
│   ├── greedy_agent.py        # 贪心策略(吃子最多 → 行动能力 → 子力)
│   └── search_agents.py       # 搜索类: Minimax / Alpha-Beta 剪枝 / MCTS
│
├── evaluation/
│   └── heuristics.py          # 特征与评价函数接口(H1~H4,供搜索与 Q-Learning)
│
├── experiments/               # 实验与迁移脚手架
│   ├── protocol.py            # 统一评估协议(固定种子/交换先后手/参数/汇总)
│   ├── transfer.py            # 三种迁移模式 + 学习曲线接口(供 Q-Learning 接入)
│   ├── tournament.py          # 批量对局、CSV 记录、汇总统计
│   └── plot.py                # matplotlib 图表(无则降级 ASCII 柱状图)
│
├── rl/                        # 强化学习预留
│   ├── env.py                 # gym 风格环境 FanoronaEnv(reset/step/observe)
│   └── README.md              # RL 阶段路线图(动作空间方案、Q-Learning 对接说明)
│
├── docs/
│   └── 对接文档.md            # 与实验队友对接的接口/数据/流程说明
│
├── tests/
│   └── test_rules.py          # 规则自检(吃子/连吃/G0-G2_forced/终局/脚手架)
│
└── results/                   # 输出目录(运行时自动创建)
    ├── data/                  # 对局明细 CSV
    └── figures/               # 胜率图表 PNG
```

## 快速开始

```bash
cd Fanorona-AI

# 规则自检(推荐第一步)
python main.py selftest

# 终端对局: 人类 vs 随机
python main.py play --p1 human --p2 random

# 终端自动对局(带可视化输出)
python main.py play --p1 random --p2 greedy

# pygame 图形界面(需要 pip install pygame)
python main.py gui --p1 human --p2 greedy

# 批量实验: 200 局,交换先后手,输出 CSV 与图表(需要 matplotlib 才出 PNG)
python main.py experiment --p1 random --p2 greedy --n 200 --rules G0 --plot

# 搜索类智能体对战(用 --pN-opt 传参数)
python main.py play --p1 minimax --p1-opt depth=2 --p2 alphabeta --p2-opt depth=2
python main.py experiment --p1 alphabeta --p1-opt depth=3 --p2 mcts --p2-opt n_iterations=300 --n 20
```

也可从代码调用:

```python
from fanorona import Game, G0
from agents import make_agent

game = Game(9, 5, G0)
result = game.play(make_agent("random", seed=1), make_agent("greedy", seed=2), seed=42)
print(result.winner, result.plies, result.capture_counts)
```

## 核心设计

### 1. 一个完整回合 = 一个 Action

连吃序列被建模为**一个完整回合动作**(讨论文档第八节的建议):

```python
Action(steps=(
    Step((0, 2), (1, 2), "approach", captured=((2, 2), (3, 2))),   # 第 1 次吃子
    Step((1, 2), (1, 3), "approach", captured=((1, 4),)),          # 连吃第 2 次
))
```

这样 Minimax / Alpha-Beta 的 MAX/MIN 交替就是真正的"回合交替",连吃中间步
不会被误当成对手的决策;Greedy 也直接选择整个回合吃子最多的动作。
`Game` 同时提供 AIMA 风格接口(initial_state / actions / result /
terminal_test / utility),后续搜索算法直接复用。

### 2. 规则实现要点(fanorona/rules.py)

- 逼近吃子(approach)/ 撤离吃子(withdrawal),沿方向**循环**吃掉整串敌子
  (参考实现最多只处理 3 枚,已修正);
- 双向吃子同时成立时是两种不同的动作,必须选择其一;
- 强制首吃(mandatory capture);
- 连吃 DFS:同一枚棋子、不能回到已停留位置、不能连续同向吃子、
  连吃中只能继续吃子;G0 允许主动停止连吃;
- 终局:吃光对方 / 对方无合法行动;平局:三次重复局面、残局和棋模式、
  回合数上限。

### 3. 规则变体(config.py)

| 变体      | 含义                                               | mandatory_capture | combo_policy |
| --------- | -------------------------------------------------- | ----------------- | ------------ |
| G0        | 标准迂棋:第一步有吃必吃,可主动放弃连吃(放弃即换手) | True              | optional     |
| G1        | 取消连吃:第一步有吃必吃,每回合至多吃一次           | True              | none         |
| G2        | 最自由:第一步可吃可不吃;选择吃子后连吃规则同 G0    | False             | optional     |
| G2_forced | 强制连吃:第一步有吃必吃,且必须吃到底               | True              | forced       |

切换规则只需一行:`Game(9, 5, G1)`;真实对局、搜索、RL 共用同一份 RuleConfig,
避免"对局与搜索规则不一致"的问题(讨论文档指出的 MCTS 隐患)。

### 4. 实验与迁移脚手架(experiments/)

- `experiments/protocol.py` —— **统一评估协议**:固定测试种子(`base_seed`)、
  交换先后手、固定算力预算(用 `--pN-opt depth=...` 外传)、可选独立测试局面
  (`start_states`)、指标汇总;`run_evaluation()` 是评估侧唯一入口。
- `experiments/transfer.py` —— **三种迁移模式**流水线(DIRECT 直接迁移 /
  FINETUNE 保留权重继续学习 / SCRATCH 从零训练)+ 学习曲线记录,只定义
  接口与流程,**具体学习算法由队友实现**(满足 `Learner` 协议即可被直接驱动)。
  详见 [对接文档.md](docs/对接文档.md)。
- `experiments/tournament.py` —— 批量对局与 CSV 记录;
  `experiments/plot.py` —— 胜率/吃子分布/学习曲线图表(无 matplotlib 降级 ASCII)。

### 5. 扩展指南

- **新增智能体**: 在 `agents/` 新建文件继承 `BaseAgent`,在
  `agents/__init__.py` 的 `AGENT_FACTORIES` 注册,即可用
  `make_agent("名字")` 加载并参与实验;
- **新增评价函数**: 在 `evaluation/heuristics.py` 增加特征并接入 `evaluate()`;
- **新增规则变体**: 新建 `RuleConfig` 组合即可,所有模块自动生效;
- **RL**: 见 `rl/README.md`(环境已就绪: reset/step/观察/动作掩码)。

## 参考与致谢

- 游戏规则与项目结构参考 [crdsteixeira/AI_project](https://github.com/crdsteixeira/AI_project)(波尔图大学 AI 课程项目)、
  [Treeniks/fanorona-python](https://github.com/Treeniks/fanorona-python)(MIT)、
  [ahenrij/fanorona](https://github.com/ahenrij/fanorona) 与
  [aimacode/aima-python](https://github.com/aimacode/aima-python)(MIT);
- 本实现重新编写了连吃动作生成(DFS)、无限长直线吃子、规则变体配置与
  AIMA 风格接口;沿用第三方代码处请遵循相应仓库许可证并在报告中说明
  (课程学术规范,见讨论文档第十一节)。
