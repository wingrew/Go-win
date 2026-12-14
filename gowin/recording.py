"""A replay cursor owns a separate game and never submits match results."""

from dataclasses import dataclass
from .board import GameError
from .game import Game
from .players import Player


def apply_event(game, event):
    if len(event) == 2 and event[0] == "play":
        return game.play(event[1])
    if len(event) == 1 and event[0] in ("pass", "resign", "undo"):
        return {"pass": game.pass_turn, "resign": game.resign, "undo": game.undo}[event[0]]()
    raise GameError("无法识别的录像操作。")


@dataclass
class Match:
    game: Game
    key: str
    players: tuple[Player, Player]


class Replay:
    def __init__(self, match):
        self.source = match
        self.events = match.game.events()
        self.initial_undos = match.game.undos_used - self.events.count(("undo",))
        self.reset()

    def reset(self):
        self.game = Game(self.source.game.kind, self.source.game.board.size)
        self.game.undos_used = self.initial_undos
        self.cursor = 0
        self.message = "初始局面"

    def seek(self, target):
        if type(target) is not int or not 0 <= target <= len(self.events):
            raise GameError("已到录像边界。")
        if target < self.cursor:
            self.reset()
        while self.cursor < target:
            self.message = apply_event(self.game, self.events[self.cursor])
            self.cursor += 1
        return self.message
