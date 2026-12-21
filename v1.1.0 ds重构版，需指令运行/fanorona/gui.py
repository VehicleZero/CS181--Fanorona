"""可选的 pygame 图形界面(未安装 pygame 时调用会抛出带提示的 RuntimeError)。

交互方式:
- 人类玩家: 点击己方棋子(高亮合法落点)→ 点击落点;
  若该落点对应多个动作(逼近/撤离二选一,或不同连吃路线),按数字键选择。
- AI 对局: 自动播放,可随时关闭窗口;ESC 退出。

文本可视化(display.py)是零依赖的主可视化,本模块是增强版。
"""
from __future__ import annotations

import sys

from .board import State
from .config import BLACK, EMPTY, PLAYER_NAMES, WHITE
from .game import Game
from .rules import Action

try:
    import pygame
    PYGAME_OK = True
except ImportError:
    pygame = None
    PYGAME_OK = False

# 颜色
BG = (238, 232, 213)
LINE = (90, 80, 60)
WHITE_C = (250, 250, 250)
BLACK_C = (35, 35, 35)
RING = (80, 160, 80)
HINT = (200, 160, 40)
LAST = (220, 120, 40)
TEXT = (40, 40, 40)


def _action_en(a: Action) -> str:
    """动作的英文描述(GUI 内置字体不含中文字形)。"""
    from .display import pos_name
    parts = []
    for s in a.steps:
        if s.kind == "paika":
            parts.append(f"{pos_name(s.start)}->{pos_name(s.end)}")
        else:
            parts.append(f"{pos_name(s.start)}->{pos_name(s.end)}"
                         f"({s.kind} x{len(s.captured)})")
    return "; ".join(parts)


class GuiHuman:
    """GUI 中的人类玩家(由 GuiApp 驱动,点击落子)。"""
    name = "human_gui"

    def __init__(self):
        self.app: "GuiApp | None" = None

    def choose_action(self, game: Game, state: State) -> Action:
        assert self.app is not None, "GuiHuman 需要由 GuiApp 驱动"
        return self.app.wait_human_move(game, state)


class GuiApp:
    """pygame 窗口: 绘制棋盘、处理人类点击、驱动自动对局。"""

    def __init__(self, game: Game, agent_white, agent_black,
                 cell: int = 90, margin: int = 100, delay: float = 0.6):
        if not PYGAME_OK:
            raise RuntimeError(
                "未安装 pygame,无法启动图形界面。\n"
                "  安装: pip install pygame\n"
                "  或改用文本界面: python main.py play")
        pygame.init()
        self.game = game
        self.agents = {WHITE: agent_white, BLACK: agent_black}
        self.cell = cell
        self.margin = margin
        self.delay = delay
        width = margin * 2 + (game.cols - 1) * cell
        height = margin * 2 + (game.rows - 1) * cell + 90
        self.screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption("Fanorona")
        # 使用内置字体(pygame.font.Font(None))而不是 SysFont:
        # 1) 某些 Windows 环境下 SysFont 枚举系统字体存在 bug(pygame 2.6.x);
        # 2) 内置字体不含 CJK 字形,因此界面文字统一使用英文。
        self.font = pygame.font.Font(None, 22)
        self.small_font = pygame.font.Font(None, 18)
        for a in self.agents.values():
            if isinstance(a, GuiHuman):
                a.app = self
        self.last_action: Action | None = None

    # ---------------- 坐标换算 ----------------
    def grid_to_pixel(self, pos):
        c, r = pos
        return self.margin + c * self.cell, self.margin + r * self.cell

    def pixel_to_grid(self, px):
        x, y = px
        for c in range(self.game.cols):
            for r in range(self.game.rows):
                gx, gy = self.grid_to_pixel((c, r))
                if abs(x - gx) <= self.cell * 0.45 and abs(y - gy) <= self.cell * 0.45:
                    return c, r
        return None

    # ---------------- 绘制 ----------------
    def draw(self, selected=None, hints=(), menu=None) -> None:
        self.screen.fill(BG)
        st = self.game.state
        # 连线
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                p = self.grid_to_pixel((c, r))
                for d in st.board.moves_from((c, r)):
                    q = self.grid_to_pixel(st.board.adjacent((c, r), d))
                    pygame.draw.line(self.screen, LINE, p, q, 2)
        # 棋子
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                v = st.board.get(c, r)
                if v == EMPTY:
                    continue
                px = self.grid_to_pixel((c, r))
                color = WHITE_C if v == WHITE else BLACK_C
                pygame.draw.circle(self.screen, color, px, int(self.cell * 0.38))
                pygame.draw.circle(self.screen, (70, 70, 70), px, int(self.cell * 0.38), 2)
        # 高亮
        if selected is not None:
            pygame.draw.circle(self.screen, RING, self.grid_to_pixel(selected),
                               int(self.cell * 0.45), 4)
        for h in hints:
            pygame.draw.circle(self.screen, HINT, self.grid_to_pixel(h),
                               int(self.cell * 0.18))
        if self.last_action is not None:
            pygame.draw.circle(self.screen, LAST,
                               self.grid_to_pixel(self.last_action.last_pos),
                               int(self.cell * 0.45), 3)
        # 状态栏(英文: 内置字体不支持中文)
        w, b = st.board.counts()
        done, outcome, reason = self.game.outcome()
        if done:
            if outcome == WHITE:
                text = "White wins!"
            elif outcome == BLACK:
                text = "Black wins!"
            else:
                text = "Draw"
            text += f" ({reason})"
        else:
            text = (f"Turn {st.ply} | {PLAYER_NAMES[st.to_move]} to move | "
                    f"W {w} B {b} | captured W {self.game.captures[0]} "
                    f"B {self.game.captures[1]}")
        surf = self.font.render(text, True, TEXT)
        self.screen.blit(surf, (10, self.margin + self.game.rows * self.cell + 15))
        if self.last_action is not None:
            s2 = self.small_font.render(f"Last: {_action_en(self.last_action)}", True, TEXT)
            self.screen.blit(s2, (10, self.margin + self.game.rows * self.cell + 42))
        # 菜单(逼近/撤离或连吃路线选择)
        if menu:
            for i, line in enumerate(menu):
                s3 = self.small_font.render(f"{i + 1}: {line}", True, (150, 30, 30))
                self.screen.blit(s3, (12, 12 + i * 22))
        pygame.display.flip()

    # ---------------- 人类输入 ----------------
    def wait_human_move(self, game: Game, state: State) -> Action:
        actions = game.actions(state)
        by_piece: dict[tuple, list[Action]] = {}
        for a in actions:
            by_piece.setdefault(a.piece, []).append(a)
        selected = None
        while True:
            hints = ({a.steps[0].end for a in by_piece[selected]}
                     if selected else ())
            self.draw(selected, hints=hints)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    raise SystemExit
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    raise SystemExit
                if ev.type != pygame.MOUSEBUTTONDOWN or ev.button != 1:
                    continue
                pos = self.pixel_to_grid(ev.pos)
                if pos is None:
                    continue
                if selected is None:
                    if pos in by_piece:
                        selected = pos
                    continue
                if pos == selected:                      # 取消选择
                    selected = None
                    continue
                if pos in by_piece:                      # 改选另一枚棋子
                    selected = pos
                    continue
                cands = [a for a in by_piece[selected] if a.steps[0].end == pos]
                if not cands:
                    selected = None
                    continue
                if len(cands) == 1:
                    self.last_action = cands[0]
                    return cands[0]
                choice = self.ask_menu([_action_en(a) for a in cands])
                if choice is not None:
                    self.last_action = cands[choice]
                    return cands[choice]
                selected = None

    def ask_menu(self, lines: list[str]) -> int | None:
        """弹出菜单,按数字键选择;ESC 返回 None。"""
        while True:
            self.draw(menu=lines)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    raise SystemExit
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        return None
                    if pygame.K_1 <= ev.key <= pygame.K_9:
                        i = ev.key - pygame.K_1
                        if i < len(lines):
                            return i
                    if ev.key in (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3,
                                  pygame.K_KP4, pygame.K_KP5, pygame.K_KP6,
                                  pygame.K_KP7, pygame.K_KP8, pygame.K_KP9):
                        i = ev.key - pygame.K_KP1
                        if i < len(lines):
                            return i

    # ---------------- 主循环 ----------------
    def run(self):
        """启动窗口并自动进行对局,直到关闭窗口。"""
        self.game.reset()
        self.draw()
        pygame.time.wait(400)
        while True:
            done, outcome, reason = self.game.outcome()
            if done:
                self.draw()
                self._wait_close()
                pygame.quit()
                return outcome
            st = self.game.state
            agent = self.agents[st.to_move]
            action = agent.choose_action(self.game, st)
            if action not in self.game.actions(st):
                raise ValueError(f"{getattr(agent, 'name', agent)} 非法动作: {action}")
            self.last_action = action
            self.game.step(action)
            self.draw()
            if not isinstance(agent, GuiHuman):
                pygame.time.wait(int(self.delay * 1000))

    def _wait_close(self) -> None:
        while True:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    return
            pygame.time.wait(50)
