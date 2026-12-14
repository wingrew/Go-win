"""Paired 8x8 Reversi matches. Run from the project root: python3 -m tests.compare_ai"""
from random import Random
from gowin.board import Stone
from gowin.game import Game
from gowin.players import Player, computer_move


def compare(pairs=100):
    for scoring_side in (Stone.BLACK, Stone.WHITE):
        wins = draws = losses = 0
        for seed in range(pairs):
            rng = Random(seed)
            game = Game("reversi", 8)
            while not game.outcome:
                role = "ai2" if game.next_side == scoring_side else "ai1"
                _, coordinate = computer_move(game, Player(role), rng)
                game.play(coordinate)
            if game.outcome.winner == scoring_side:
                wins += 1
            elif game.outcome.winner is None:
                draws += 1
            else:
                losses += 1
        print(f"二级执{scoring_side.label}：{wins} 胜 / {draws} 平 / {losses} 负", flush=True)


if __name__ == "__main__":
    compare()
