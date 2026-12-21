# rl/ — 强化学习接口(预留)

这一目录是**为后续强化学习阶段预留的接口**,当前版本只提供环境封装,
不包含训练算法。核心代码在 `rl/env.py`。

## 1. 接口总览

```python
from rl.env import FanoronaEnv

env = FanoronaEnv(rules=G0, opponent="random", reward_shaping=0.0)
obs = env.reset()                      # (4, 5, 9) float 观察
for t in range(1000):
    actions = env.legal_actions()      # 当前合法完整回合动作(变长列表)
    mask = env.legal_action_mask()     # 动作合法性掩码
    obs, reward, done, info = env.step(env.sample_action())
    if done:
        break
```

- **观察**: 4 通道二值平面 `[我方, 对方, 空点, 是否我方行棋]`,
  通道优先 (C, H, W);装有 numpy 返回 `np.float32`,否则返回嵌套 list。
- **奖励**: 终局 ±1(稀疏);`reward_shaping>0` 时每吃一子加对应塑形奖励。
- **对手**: 构造时指定(`opponent="random"` / `"greedy"` / 任意已注册智能体),
  训练方 step 之后环境自动代打对手。

## 2. 与 proposal 中 Approximate Q-Learning 的对应关系

proposal 计划: 状态空间 3^45 太大,普通 Q-Learning 无法遍历,因此采用
**特征加权的近似 Q-Learning**,四种特征(棋子数量、行动能力、吃子潜力、
安全风险)已经实现在 `evaluation/heuristics.py` 中,并可直接被 Q 函数复用:

```python
from evaluation.heuristics import evaluate
from rl.env import FanoronaEnv

env = FanoronaEnv()
obs = env.reset()
score = evaluate(env.game, env.state, env.player)   # 加权线性评价
```

Q 学习阶段可把"动作 = 当前局面的合法完整回合动作列表下标"直接使用
(变长动作空间 + 合法性过滤,见下节),特征权重即为待学习参数。

## 3. 动作空间问题与两条路线

完整回合动作(含连吃序列)是**变长**的,不能直接当固定维度的 DQN 输出。
两条可选路线(建议在 RL 阶段开始时二选一):

- **路线 A(表格 / 近似 Q-Learning,与 proposal 一致)**:
  动作 = `legal_actions()` 列表下标;Q 表以 `(board, to_move)` 为键、
  值为动作评分。状态空间大时用 `evaluation.heuristics.evaluate` 的特征加权。
- **路线 B(深度 RL,action masking)**:
  把动作拆成**微动作** `(起点, 终点, 吃子方式)`,每执行一个微动作
  更新一次棋盘;用掩码屏蔽非法微动作,并引入"结束回合"动作来表达主动
  停止连吃。此时 `rules.captures_for` / `rules.apply_step` 可直接复用,
  只需在 `rl/env.py` 增加一个微动作版环境(如 `MicroStepEnv`)。

## 4. 对接 gymnasium / stable-baselines3(可选)

本项目刻意不依赖 gym;如需对接,只需按 gymnasium 的 `Env` 协议包一层:

```python
class GymFanorona(gymnasium.Env):
    def reset(self, *, seed=None, options=None): ...
    def step(self, action): ...          # 内部调用 FanoronaEnv.step
    def action_mask(self): ...           # 返回合法动作掩码
```

训练脚本骨架(伪代码,后续阶段实现):

```python
env = FanoronaEnv(opponent="random")     # 先用随机对手预训练
for episode in range(N_EPISODES):
    obs = env.reset()
    done = False
    while not done:
        action = policy(obs, env.legal_actions())   # ε-greedy / 网络 + mask
        obs, reward, done, info = env.step(action)
        replay.push(...); train_step(...)
    # 周期性地与 greedy/minimax 对手评估胜率
```

## 5. 对局数据与实验

- 训练日志建议复用 `experiments/tournament.py` 的 CSV 记录格式;
- 训练曲线可用 `experiments/plot.py` 扩展绘图。
