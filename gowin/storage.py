"""Versioned JSON archives. Loading validates by replaying into a fresh match."""

import json
import os
from uuid import UUID, uuid4
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from .board import GameError
from .game import Game
from .recording import Match, apply_event
from .players import Player


class Archive:
    max_bytes = 1024 * 1024
    version = 2

    @classmethod
    def encode(cls, game: Game, key=None, players=(Player(), Player())) -> bytes:
        data = {
            "version": cls.version,
            "game": game.kind,
            "size": game.board.size,
            "undos_used": game.undos_used,
            "moves": game.events(),
            "match_id": key or uuid4().hex,
            "players": [asdict(player) for player in players],
        }
        payload = (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > cls.max_bytes:
            raise GameError("局面超出 1 MiB 的存档上限。")
        return payload

    @classmethod
    def decode(cls, payload: bytes) -> Game:
        return cls.match(payload).game

    @classmethod
    def match(cls, payload: bytes) -> Match:
        if len(payload) > cls.max_bytes:
            raise GameError("存档超过 1 MiB。")
        try:
            data = json.loads(payload.decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise GameError("存档必须是有效的 UTF-8 JSON。") from error
        if not isinstance(data, dict) or type(data.get("version")) is not int:
            raise GameError("存档字段不完整。")
        version = data["version"]
        if version not in (1, 2):
            raise GameError("不支持该存档版本。")
        fields = {"version", "game", "size", "undos_used", "moves"}
        key, players = uuid4().hex, (Player(), Player())
        if version == 2:
            fields.update(("match_id", "players"))
        if fields != data.keys():
            raise GameError("存档字段不完整或无法识别。")
        if version == 2:
            raw = data["players"]
            try:
                key = UUID(hex=data["match_id"]).hex
                if not isinstance(raw, list) or len(raw) != 2:
                    raise ValueError
                if any(not isinstance(x, dict) or set(x) != {"name", "role"} for x in raw):
                    raise ValueError
                players = tuple(Player(**seat) for seat in raw)
                if players[0].name is not None and players[0].name == players[1].name:
                    raise ValueError
            except (AttributeError, TypeError, ValueError) as error:
                raise GameError("录像编号或玩家身份无效。") from error
        game = Game(data["game"], data["size"])
        used, moves = data["undos_used"], data["moves"]
        if type(used) is not int or not 0 <= used <= game.undo_limit or not isinstance(moves, list):
            raise GameError("存档中的悔棋次数或操作记录无效。")
        undo_events = moves.count(["undo"])
        if undo_events > used or (version == 1 and undo_events):
            raise GameError("存档中的悔棋记录不一致。")
        game.undos_used = used - undo_events
        for number, move in enumerate(moves, 1):
            try:
                if not isinstance(move, list):
                    raise GameError("操作格式无效。")
                apply_event(game, move)
            except GameError as error:
                raise GameError(f"存档第 {number} 步无效：{error}") from error
        return Match(game, key, players)

    @classmethod
    def read(cls, path: Path) -> bytes:
        try:
            with path.open("rb") as source:
                return source.read(cls.max_bytes + 1)
        except (OSError, ValueError) as error:
            raise GameError(f"读取失败：{error}") from error

    @staticmethod
    def write(path: Path, payload: bytes):
        temp = None
        try:
            with NamedTemporaryFile(dir=path.parent, prefix=".gowin-", delete=False) as destination:
                temp = Path(destination.name)
                destination.write(payload)
                destination.flush()
                os.fsync(destination.fileno())
            temp.replace(path)
        except (OSError, ValueError) as error:
            raise GameError(f"保存失败：{error}") from error
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
