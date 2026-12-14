"""Othello rules. Every captured ray must end at a friendly disc."""

from .board import Board, GameError, Stone
from .rules import Outcome, Rules


class ReversiRules(Rules):
    label = "黑白棋"
    change_label = "翻转"

    def opening(self, board: Board):
        n = board.size
        if n % 2:
            raise GameError("黑白棋边长须为 8 至 18 的偶数。")
        a, b = n // 2 - 1, n // 2
        for row, col in ((a, a), (a, b), (b, a), (b, b)):
            board.cells[row * n + col] = Stone.WHITE if row == col else Stone.BLACK
        self.rays = []
        for index in range(n * n):
            row, col = divmod(index, n)
            directions = []
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1),
                           (1, 1), (1, -1), (-1, 1), (-1, -1)):
                r, c = row + dy, col + dx
                ray = []
                while 0 <= r < n and 0 <= c < n:
                    ray.append(r * n + c)
                    r, c = r + dy, c + dx
                if len(ray) >= 2:
                    directions.append(tuple(ray))
            self.rays.append(tuple(directions))

    def flips(self, board, index, side):
        cells = board.cells
        enemy = 3 - side
        changed = []
        for ray in self.rays[index]:
            if cells[ray[0]] != enemy:
                continue
            for length, endpoint in enumerate(ray[1:], 1):
                if cells[endpoint] != enemy:
                    if cells[endpoint] == side:
                        changed.extend(ray[:length])
                    break
        return tuple(changed)

    def moves(self, board, side, positions=()):
        for i, cell in enumerate(board.cells):
            if not cell:
                flips = self.flips(board, i, side)
                if flips:
                    yield i, flips

    def captures(self, board, index, side, positions):
        flips = self.flips(board, index, side)
        if not flips:
            raise GameError("此处不能夹住对方棋子。")
        return flips

    def replacement(self, side):
        return side

    def resolve(self, board, index, side, positions):
        if next(self.moves(board, side.opponent), None) is not None:
            return side.opponent, None
        if next(self.moves(board, side), None) is not None:
            return side, None
        black, white = board.cells.count(Stone.BLACK), board.cells.count(Stone.WHITE)
        winner = None if black == white else (Stone.BLACK if black > white else Stone.WHITE)
        reason = "棋盘已满" if 0 not in board.cells else "双方均无合法棋步"
        return side.opponent, Outcome(winner, f"{reason}，黑 {black} 比白 {white}")

    def after_play(self, board, index, side, positions):
        return self.resolve(board, index, side, positions)[1]
