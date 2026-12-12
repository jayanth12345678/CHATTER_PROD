"""Pure Tic Tac Toe rules. The board is the server's, never the client's."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.games import tic_tac_toe as ttt
from app.schemas import GameCellPayload

DRAW_BOARD = [
    1, 2, 1,
    1, 2, 2,
    2, 1, 1,
]


def board_with(*cells: tuple[int, int]) -> list[int]:
    board = ttt.empty_board()
    for index, player in cells:
        board[index] = player
    return board


def test_empty_board_is_nine_open_cells():
    board = ttt.empty_board()
    assert len(board) == 9
    assert ttt.is_empty_board(board)
    assert ttt.legal_cells(board) == list(range(9))


def test_boolean_is_not_a_cell():
    assert ttt.valid_cell(0)
    assert ttt.valid_cell(8)
    assert not ttt.valid_cell(True)
    assert not ttt.valid_cell(False)
    with pytest.raises(ValueError):
        ttt.play(ttt.empty_board(), True, ttt.HOST)


def test_cell_payload_rejects_boolean_and_out_of_range():
    game_id = uuid.uuid4()
    assert GameCellPayload(game_id=game_id, cell=4).cell == 4
    for bad in (True, "4", 4.0, -1, 9):
        with pytest.raises(ValidationError):
            GameCellPayload(game_id=game_id, cell=bad)


def test_play_claims_one_square_and_rejects_a_taken_one():
    board = ttt.play(ttt.empty_board(), 4, ttt.HOST)
    assert board[4] == ttt.HOST
    with pytest.raises(ValueError, match="taken"):
        ttt.play(board, 4, ttt.GUEST)
    with pytest.raises(ValueError):
        ttt.play(board, 9, ttt.GUEST)
    with pytest.raises(ValueError):
        ttt.play(board, 0, 3)


@pytest.mark.parametrize(
    ("cells", "player"),
    [
        ([(0, 1), (1, 1), (2, 1)], ttt.HOST),
        ([(3, 2), (4, 2), (5, 2)], ttt.GUEST),
        ([(0, 1), (3, 1), (6, 1)], ttt.HOST),
        ([(2, 2), (5, 2), (8, 2)], ttt.GUEST),
        ([(0, 1), (4, 1), (8, 1)], ttt.HOST),
        ([(2, 2), (4, 2), (6, 2)], ttt.GUEST),
    ],
)
def test_three_in_a_line_wins(cells, player):
    board = board_with(*cells)
    assert ttt.winner(board) == player
    assert ttt.winning_line(board) is not None


def test_two_in_a_line_is_not_a_win():
    board = board_with((0, 1), (1, 1))
    assert ttt.winner(board) is None
    assert ttt.winning_line(board) is None


def test_full_board_can_be_a_draw():
    assert ttt.board_full(DRAW_BOARD)
    assert ttt.winner(DRAW_BOARD) is None
    assert ttt.legal_cells(DRAW_BOARD) == []


def test_payload_round_trip_validates_untrusted_json():
    board = board_with((0, 1), (4, 2), (8, 1))
    assert ttt.board_from_payload(board) == board
    assert ttt.board_from_payload("not a board") is None
    assert ttt.board_from_payload([0] * 8) is None
    assert ttt.board_from_payload([True] + [0] * 8) is None
    assert ttt.board_from_payload([1.0] + [0] * 8) is None
    assert ttt.board_from_payload([3] + [0] * 8) is None
