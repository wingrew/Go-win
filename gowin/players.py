"""Seat configuration and interchangeable move selection strategies."""

from dataclasses import dataclass
from typing import Optional
from .board import GameError


@dataclass(frozen=True)
class Player:
    role: str = "human"
    name: Optional[str] = None

    def __post_init__(self):
        if self.role not in ("human", "ai1", "ai2"):
            raise GameError("角色必须为 human、ai1 或 ai2。")
        if self.name is not None and (self.role != "human" or not isinstance(self.name, str)
                                      or not 1 <= len(self.name) <= 32):
            raise GameError("录像中的玩家身份无效。")

    @property
    def label(self):
        if self.role == "human":
            return self.name or "游客"
        return "AI 一级" if self.role == "ai1" else "AI 二级"


class RandomAI:
    def choose(self, game, moves, rng):
        return rng.choice(moves)[0]


class ScoringAI:
    @staticmethod
    def _line(board, i, side):
        row, col = divmod(i, board.size)
        best = 0
        for dy, dx in ((1, 0), (0, 1), (1, 1), (1, -1)):
            count, ends = 1, 0
            for sign in (-1, 1):
                y, x = row + sign * dy, col + sign * dx
                while 0 <= y < board.size and 0 <= x < board.size:
                    v = board.cells[y * board.size + x]
                    if v != side:
                        ends += int(v == 0)
                        break
                    count += 1
                    y, x = y + sign * dy, x + sign * dx
            score = 100000 if count >= 5 else (6 ** count) * ends
            best = max(best, score)
        return best

    def choose(self, game, moves, rng):
        board, side = game.board, game.next_side
        n = board.size
        def score(move):
            i, changed = move
            r, c = divmod(i, n)
            if game.kind == "gomoku":
                own = self._line(board, i, side)
                other = self._line(board, i, side.opponent)
                return max(own * 1.1, other)
            if game.kind == "go":
                liberties = sum(not board.cells[j] for j in board.neighbors[i])
                return len(changed) * 12 + liberties
            # Corners are permanent. Avoid handing the opponent access to an empty corner.
            edge_r, edge_c = min(r, n-1-r), min(c, n-1-c)
            if edge_r == edge_c == 0:
                return 1000
            corner_r = 0 if r < n//2 else n-1
            corner_c = 0 if c < n//2 else n-1
            danger = max(edge_r, edge_c) == 1 and not board.cells[corner_r*n+corner_c]
            board.cells[i] = side
            for j in changed:
                board.cells[j] = side
            try:
                mobility = sum(1 for _ in game.rules.moves(board, side.opponent))
            finally:
                board.cells[i] = 0
                for j in changed:
                    board.cells[j] = side.opponent
            material = len(changed) if board.cells.count(0) <= 12 else -len(changed)
            return 16 * (min(edge_r, edge_c) == 0) - 90 * danger - 4 * mobility + material
        rng.shuffle(moves)
        return max(moves, key=score)[0]


def computer_move(game, player, rng):
    strategies = {"ai1": RandomAI, "ai2": ScoringAI}
    if player.role not in strategies:
        raise GameError("当前轮到玩家。")
    # A Go computer settles late positions by passing; two computers thus finish in finite time.
    if game.kind == "go" and game.turn_count >= 2 * game.board.size ** 2:
        return "pass", None
    moves = list(game.legal_moves())
    if not moves:
        if game.rules.allows_pass:
            return "pass", None
        raise GameError("当前没有合法棋步。")
    i = strategies[player.role]().choose(game, moves, rng)
    return "play", game.board.coordinate(i)
