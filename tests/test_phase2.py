import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gowin.accounts import Accounts
from gowin.board import Stone, GameError
from gowin.game import Game
from gowin.platform import Platform
from gowin.players import Player, computer_move
from gowin.storage import Archive


class ReversiTests(unittest.TestCase):
    def test_opening_legal_points_and_undo(self):
        g = Game("reversi", 8)
        self.assertEqual({g.board.coordinate(i) for i,_ in g.legal_moves()}, {"D3","C4","F5","E6"})
        with self.assertRaises(GameError):
            g.play("A1")
        initial = bytes(g.board.cells)
        self.assertIn("翻转 1 枚", g.play("D3"))
        self.assertEqual(g.view()["discs"], [4, 1])
        g.undo()
        self.assertEqual(bytes(g.board.cells), initial)
        with self.assertRaises(GameError):
            Game("reversi", 9)

    def test_eight_rays_and_draw(self):
        g = Game("reversi", 8)
        b = g.board
        b.cells[:] = bytes(64)
        for ray in g.rules.rays[b.index("D4")]:
            b.cells[ray[0]], b.cells[ray[1]] = Stone.WHITE, Stone.BLACK
        self.assertIn("翻转 8 枚", g.play("D4"))
        self.assertEqual(g.outcome.winner, Stone.BLACK)
        self.assertIn("双方均无合法", g.outcome.reason)
        b.cells[:] = bytes([1, 2]*32)
        _, outcome = g.rules.resolve(b, 0, Stone.BLACK, set())
        self.assertIsNone(outcome.winner)

    def test_forced_pass_and_final_result_from_real_play(self):
        seen = False
        for seed in range(12):
            game, rng = Game("reversi", 8), Random(seed)
            while not game.outcome:
                side = game.next_side
                coord = computer_move(game, Player("ai1"), rng)[1]
                previous = bytes(game.board.cells)
                message = game.play(coord)
                if "自动弃权" in message:
                    seen = True
                    self.assertEqual(game.next_side, side)
                    self.assertFalse(list(game.rules.moves(game.board, side.opponent)))
                    if not game.undos_used:
                        game.undo()
                        self.assertEqual(previous, bytes(game.board.cells))
                        self.assertEqual(game.play(coord), message)
            black, white = game.view()["discs"]
            self.assertEqual(game.outcome.winner, None if black == white else (1 if black > white else 2))
        self.assertTrue(seen)

    def test_ai_levels_choose_legal_moves_in_all_games(self):
        for kind in ("go","gomoku","reversi"):
            for level in ("ai1","ai2"):
                game = Game(kind, 8)
                base = bytes(game.board.cells)
                _, c = computer_move(game, Player(level), Random(7))
                self.assertEqual(base, bytes(game.board.cells))
                game.play(c)

    def test_scoring_ai_takes_fifth_stone(self):
        g = Game("gomoku", 8)
        for c in "A1 A2 B1 B2 C1 C2 D1 D2".split():
            g.play(c)
        self.assertEqual(computer_move(g, Player("ai2"), Random(0)), ("play","E1"))


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "accounts.sqlite3"
        self.p = Platform(Accounts(self.db), Random(1))

    def register_pair(self):
        self.p.account("register","black","甲","黑方密码")
        self.p.account("register","white","乙","白方密码")

    def test_persistent_authentication_and_duplicate_seat(self):
        self.register_pair()
        other = Platform(Accounts(self.db))
        with self.assertRaises(GameError):
            other.account("login","white","乙","错误")
        other.account("login","black","甲","黑方密码")
        with self.assertRaises(GameError):
            other.account("login","white","甲","黑方密码")
        other.account("logout","black")
        self.assertEqual(other.logins,[None,None])
        self.assertNotIn("黑方密码".encode(), self.db.read_bytes())

    def test_replay_isolated_and_includes_undo(self):
        p=self.p
        p.start("reversi",8)
        for act, c in [("play","D3"),("undo",None),("play","C4"),("resign",None)]:
            p.act(act,c)
        before = p.view()
        p.open_replay(p.archive())
        for step,discs in [(0,[2,2]),(1,[4,1]),(2,[2,2]),(4,[4,1]),(1,[4,1])]:
            p.navigate("seek",step)
            self.assertEqual(p.view()["discs"],discs)
        with self.assertRaises(GameError):
            p.act("play","D3")
        with self.assertRaises(GameError):
            p.navigate("seek",5)
        p.navigate("exit")
        self.assertEqual(before,p.view())

    def test_scores_idempotent_and_undo_reverses_settlement(self):
        self.register_pair()
        p=self.p
        p.start("gomoku",8)
        p.act("resign")
        data=p.archive()
        self.assertEqual(p.accounts.stats("甲"),(1,0))
        self.assertEqual(p.accounts.stats("乙"),(1,1))
        p.restore(data)
        p.open_replay()
        p.navigate("next"); p.navigate("exit")
        self.assertEqual(p.accounts.stats("乙"),(1,1))
        p.act("undo")
        self.assertEqual(p.accounts.stats("甲"),(0,0))
        p.act("play","A1"); p.act("resign")
        self.assertEqual(p.accounts.stats("甲"),(1,1))

    def test_account_library_and_resume_identity(self):
        self.register_pair()
        self.p.start("reversi",8,"human","ai1")
        self.p.act("play","D3"); data=self.p.archive()
        self.assertNotIn("密码".encode(),data)
        key=self.p.library()[0]["id"]
        other=Platform(Accounts(self.db))
        with self.assertRaises(GameError):
            other.restore(data)
        other.open_replay(data); other.navigate("exit")
        with self.assertRaises(GameError):
            other.watch_owned(key)
        other.account("login","black","甲","黑方密码")
        other.restore(data)
        self.assertTrue(other.ai_pending)
        other.watch_owned(key)
        self.assertFalse(other.ai_pending)

    def test_terminal_undo_requires_original_seats(self):
        self.register_pair()
        self.p.start("reversi", 8)
        self.p.act("resign")
        self.p.account("logout", "black")
        with self.assertRaises(GameError):
            self.p.act("undo")
        self.assertEqual(self.p.accounts.stats("乙"), (1, 1))
        self.p.account("login", "black", "甲", "黑方密码")
        self.p.act("undo")
        self.assertEqual(self.p.accounts.stats("乙"), (0, 0))

    def test_ai_turn_and_duplicate_tick(self):
        p=self.p
        p.start("reversi",8,"ai1","ai2")
        token=p.token()
        with self.assertRaises(GameError):
            p.act("play","D3")
        p.ai_step(token)
        with self.assertRaises(GameError):
            p.ai_step(token)
        while p.ai_pending:
            p.ai_step()
        self.assertTrue(p.view()["outcome"])
        self.assertLessEqual(p.view()["turns"],60)

    def test_legacy_archive_and_failed_load(self):
        d=dict(version=1, game="go", size=8, undos_used=2, moves=[["play","B1"]])
        self.p.restore(json.dumps(d).encode())
        self.assertEqual(self.p.view()["undo_left"],1)
        self.assertEqual(self.p.view()["players"][0]["label"],"游客")
        before=self.p.view()
        bad=json.loads(self.p.archive());bad["moves"].append(["play","B1"])
        with self.assertRaises(GameError):
            self.p.restore(json.dumps(bad).encode())
        self.assertEqual(self.p.view(),before)

    def test_failed_result_write_restores_game(self):
        self.register_pair()
        self.p.start("reversi",8)
        before=self.p.view()
        with patch.object(self.p.accounts,"result",side_effect=GameError("写入失败")):
            with self.assertRaises(GameError):
                self.p.act("resign")
        self.assertEqual(self.p.view(),before)
