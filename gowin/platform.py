"""Shared facade for game sessions, local players and independent replay cursors."""

import random
from typing import Optional
from uuid import uuid4

from .accounts import Accounts
from .board import GameError
from .game import Game
from .players import Player, computer_move
from .recording import Match, Replay, apply_event
from .storage import Archive


class Platform:
    def __init__(self, accounts=None, rng=None):
        self.match: Optional[Match] = None
        self.replay: Optional[Replay] = None
        self.accounts = accounts or Accounts()
        self.rng = rng or random.Random()
        self.logins = [None, None]

    def _live(self):
        if self.replay:
            raise GameError("请先退出回放。")
        if self.match is None:
            raise GameError("请先开始游戏或读取存档。")
        return self.match.game

    def account(self, action, seat, name=None, password=None):
        if seat not in ("black", "white") or action not in ("register", "login", "logout"):
            raise GameError("请选择黑方或白方及账号操作。")
        if self.replay or (self.match and not self.match.game.outcome):
            raise GameError("请在对局开始前或结束后设置账号。")
        i = 0 if seat == "black" else 1
        if action == "logout":
            self.logins[i] = None
            return "已退出账号。"
        if name is not None and self.logins[1-i] == name:
            raise GameError("同一账号无法同时占用两席。")
        self.accounts.authenticate(name, password, register=action == "register")
        self.logins[i] = name
        return f"{name} 已登录。"

    def start(self, kind, size, black="human", white="human"):
        if self.replay or (self.match and self.match.game.outcome is None):
            raise GameError("已有进行中的对局或回放。")
        players = tuple(Player(role, name if role == "human" else None)
                        for role, name in zip((black, white), self.logins))
        game = Game(kind, size)
        self.match = Match(game, uuid4().hex, players)
        return f"已开始 {size}×{size} {game.rules.label}，黑方先行。"

    def restart(self):
        game = self._live()
        if game.outcome is not None:
            raise GameError("对局已结束，请开始新局。")
        self.match = Match(Game(game.kind, game.board.size), uuid4().hex, self.match.players)
        return f"已重新开始{game.rules.label}，黑方先行。"

    def _seats_match(self, players):
        return all(not player.name or player.name == login
                   for player, login in zip(players, self.logins))

    def _perform(self, event):
        game = self._live()
        if not self._seats_match(self.match.players):
            raise GameError("请先在对应席位登录原对局账号。")
        was_over = game.outcome is not None
        old_used = game.undos_used
        message = apply_event(game, event)
        if (game.outcome or was_over) and any(p.name for p in self.match.players):
            try:
                self.accounts.result(self.match)
            except GameError:
                # Reconstruct only on a failed transaction. The rejected event is the last one.
                prefix = game.events()[:-1]
                restored = Game(game.kind, game.board.size)
                restored.undos_used = old_used - prefix.count(("undo",))
                for prior in prefix:
                    apply_event(restored, prior)
                self.match.game = restored
                raise
        return message

    def act(self, action, coordinate=None):
        game = self._live()
        if action not in ("play", "pass", "resign", "undo"):
            raise GameError("未知的对局操作。")
        if action != "undo" and self.match.players[game.next_side - 1].role != "human":
            raise GameError("当前为 AI 回合。")
        if action != "play" and coordinate is not None:
            raise GameError("该操作无需坐标。")
        return self._perform((action, coordinate) if action == "play" else (action,))

    @property
    def ai_pending(self):
        return bool(not self.replay and self.match and not self.match.game.outcome and
                    self.match.players[self.match.game.next_side-1].role != "human")

    def token(self):
        return f"{self.match.key}/{self.match.game.event_count}"

    def ai_step(self, token=None):
        game = self._live()
        if token is not None and token != self.token():
            raise GameError("局面已更新。")
        if not self.ai_pending:
            raise GameError("当前没有待执行的 AI 回合。")
        player = self.match.players[game.next_side-1]
        action, coord = computer_move(game, player, self.rng)
        return player.label + " · " + self._perform((action, coord) if coord is not None else (action,))

    def archive(self):
        self._live()
        m = self.match
        data = Archive.encode(m.game, m.key, m.players)
        if any(p.name for p in m.players) and self._seats_match(m.players):
            self.accounts.remember(m, data)
        return data

    def restore(self, payload):
        if self.replay:
            raise GameError("请先退出回放。")
        candidate = Archive.match(payload)
        if not self._seats_match(candidate.players):
            raise GameError("续局需要原玩家在对应席位登录。使用回放可直接观看。")
        self.match = candidate
        game = candidate.game
        return f"已读取 {game.board.size}×{game.board.size} {game.rules.label}存档。"

    def open_replay(self, payload=None):
        if payload is None:
            self._live()
        match = self.match if payload is None else Archive.match(payload)
        self.replay = Replay(match)
        return "已进入回放。"

    def navigate(self, action, position=None):
        if self.replay is None:
            raise GameError("请先打开录像。")
        if action == "exit":
            self.replay = None
            return "已退出回放。"
        if action in ("next", "prev"):
            position = self.replay.cursor + (1 if action == "next" else -1)
        elif action != "seek":
            raise GameError("回放指令无效。")
        return self.replay.seek(position)

    def library(self):
        return self.accounts.library(self.logins) if any(self.logins) else []

    def watch_owned(self, key):
        return self.open_replay(self.accounts.recording(key, self.logins))

    def view(self):
        if not self.replay and not self.match:
            return None
        m = self.replay.source if self.replay else self.match
        game = self.replay.game if self.replay else m.game
        view = game.view()
        view["players"] = []
        for player in m.players:
            games, wins = self.accounts.stats(player.name) if player.name else (0, 0)
            view["players"].append(dict(label=player.label, name=player.name, role=player.role,
                                        games=games, wins=wins))
        view["ai_pending"] = self.ai_pending
        view["token"] = None if self.replay else self.token()
        view["replay"] = (dict(step=self.replay.cursor, total=len(self.replay.events),
                               message=self.replay.message) if self.replay else None)
        return view
