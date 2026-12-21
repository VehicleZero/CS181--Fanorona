"""棋盘与状态数据结构。

设计要点:
- Board 是不可变、可哈希的数据类: cells 为行主序元组,cells[r*cols+c]。
  不可变使得局面重复检测、搜索缓存、RL 经验回放都直接可用(直接放入 set/dict)。
- State = Board + 行棋方 + 回合数,同样不可变。
- 棋盘连线关系(与标准迂棋棋盘一致):
    * 横、竖方向相邻点全部相连(9 条竖线 × 5 条横线);
    * 对角线只连接"强交点": 满足 (col + row) 为偶数的点。
      (参考实现 Board.py 的 displacements 表即按此规则手工书写,本文件改为程序生成。)
- 初始布局: 白 22 子、黑 22 子,中心 (4, 2) 留空(9×5);5×5、3×3 同理。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from .config import BLACK, DEFAULT_COLS, DEFAULT_ROWS, EMPTY, WHITE

Pos = tuple[int, int]  # (列, 行),均为 0 起


@dataclass(frozen=True, slots=True)
class Board:
    cols: int
    rows: int
    cells: tuple[int, ...]  # 行主序: cells[r * cols + c]

    def __post_init__(self) -> None:
        if len(self.cells) != self.cols * self.rows:
            raise ValueError("cells 长度与棋盘尺寸不符")

    # ---------------- 基本访问 ----------------
    def in_bounds(self, c: int, r: int) -> bool:
        return 0 <= c < self.cols and 0 <= r < self.rows

    def get(self, c: int, r: int) -> int:
        return self.cells[r * self.cols + c]

    def replace(self, c: int, r: int, value: int) -> "Board":
        """把 (c, r) 处的棋子改为 value,返回新棋盘(原棋盘不变)。"""
        cells = list(self.cells)
        cells[r * self.cols + c] = value
        return Board(self.cols, self.rows, tuple(cells))

    def remove(self, positions) -> "Board":
        """移除多枚棋子(用于吃子),返回新棋盘。"""
        cells = list(self.cells)
        for (c, r) in positions:
            cells[r * self.cols + c] = EMPTY
        return Board(self.cols, self.rows, tuple(cells))

    def pieces(self, player: int) -> list[Pos]:
        """player 方所有棋子的位置列表。"""
        return [(c, r)
                for r in range(self.rows)
                for c in range(self.cols)
                if self.cells[r * self.cols + c] == player]

    def counts(self) -> tuple[int, int]:
        """返回 (白棋数, 黑棋数)。"""
        return self.cells.count(WHITE), self.cells.count(BLACK)

    # ---------------- 连线方向 ----------------
    def moves_from(self, pos: Pos) -> Iterator[Pos]:
        """从 pos 出发、沿棋盘连线可用的单位方向向量。

        横竖方向任何点都有;对角线仅强交点((c+r) 为偶数)有。
        """
        c, r = pos
        if c > 0:
            yield (-1, 0)
        if c < self.cols - 1:
            yield (1, 0)
        if r > 0:
            yield (0, -1)
        if r < self.rows - 1:
            yield (0, 1)
        if (c + r) % 2 == 0:  # 强交点
            if c > 0 and r > 0:
                yield (-1, -1)
            if c < self.cols - 1 and r > 0:
                yield (1, -1)
            if c > 0 and r < self.rows - 1:
                yield (-1, 1)
            if c < self.cols - 1 and r < self.rows - 1:
                yield (1, 1)

    @staticmethod
    def adjacent(p: Pos, d: Pos) -> Pos:
        return p[0] + d[0], p[1] + d[1]

    @staticmethod
    def neg(d: Pos) -> Pos:
        return -d[0], -d[1]

    def __str__(self) -> str:
        from .display import render_board
        return render_board(self)


@dataclass(frozen=True, slots=True)
class State:
    """一个棋局状态: 棋盘 + 行棋方 + 回合数。"""
    board: Board
    to_move: int  # WHITE 或 BLACK
    ply: int = 0


# ---------------- 初始布局 ----------------
def _initial_value(cols: int, rows: int, c: int, r: int) -> int:
    """(cols, rows) 尺寸下 (c, r) 处的初始棋子。"""
    if (cols, rows) == (9, 5):
        if r < 2:
            return BLACK
        if r > 2:
            return WHITE
        m = (c + 1) % 5
        if m == 0:
            return EMPTY            # 中心 (4, 2) 留空
        return BLACK if m in (1, 3) else WHITE
    if (cols, rows) == (5, 5):
        if r < 2:
            return BLACK
        if r > 2:
            return WHITE
        if c == 2:
            return EMPTY
        return BLACK if c in (0, 3) else WHITE
    if (cols, rows) == (3, 3):
        if (c, r) == (1, 1):
            return EMPTY
        if r == 0:
            return BLACK if c < 2 else WHITE
        if r == 1:
            return BLACK if c == 0 else WHITE
        return WHITE
    raise ValueError(f"不支持的棋盘尺寸: {(cols, rows)},可选 9x5 / 5x5 / 3x3")


def initial_board(cols: int = DEFAULT_COLS, rows: int = DEFAULT_ROWS) -> Board:
    """标准初始棋盘(与参考实现 Board.get_new_grid 的布局一致)。"""
    cells = [
        _initial_value(cols, rows, c, r)
        for r in range(rows)
        for c in range(cols)
    ]
    return Board(cols, rows, tuple(cells))


def board_from_string(text: str) -> Board:
    """从字符画解析棋盘,方便测试与摆残局。

    每行是一排格子: 'W' 白、'B' 黑、'.' 空(可用空格等任意分隔符,自动忽略)。
    行数 = 棋盘行数,列数取最长行的格子数。

    示例:
        b = board_from_string(\"\"\"
            W . B
            . . .
            B . W
        \"\"\")
    """
    lines = [ln for ln in text.strip().splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    grid = [[ch for ch in ln if ch in "WB."] for ln in lines]
    rows = len(grid)
    cols = max(len(r) for r in grid)
    cells = []
    for r in range(rows):
        for c in range(cols):
            ch = grid[r][c] if c < len(grid[r]) else "."
            cells.append(WHITE if ch == "W" else BLACK if ch == "B" else EMPTY)
    return Board(cols, rows, tuple(cells))
