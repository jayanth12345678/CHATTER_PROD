"""Pure Connect 4 rules. The board is the server's, never the client's."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.games import connect4
from app.schemas import GameMovePayload

DRAW_BOARD = [
    1, 1, 1, 2, 1, 1, 1,
    1, 1, 1, 2, 1, 1, 1,
    1, 1, 2, 1, 2, 1, 1,
    2, 2, 2, 1, 2, 2, 2,
    1, 1, 1, 2, 1, 1, 1,
    1, 1, 1, 2, 1, 1, 1,
]


def board_with(*cells: tuple[int, int, int]) -> list[int]:
    board = connect4.empty_board()
    for row, column, player in cells:
        board[row * connect4.COLS + column] = player
    return board


def test_empty_board_is_42_open_cells():
    board = connect4.empty_board()
    assert len(board) == 42
    assert connect4.is_empty_board(board)
    assert connect4.legal_columns(board) == list(range(7))


def test_boolean_is_not_a_column():
    assert connect4.valid_column(0)
    assert not connect4.valid_column(True)
    assert not connect4.valid_column(False)
    with pytest.raises(ValueError):
        connect4.drop(connect4.empty_board(), True, connect4.HOST)


def test_move_payload_rejects_boolean_and_string_columns():
    game_id = uuid.uuid4()
    assert GameMovePayload(game_id=game_id, column=3).column == 3
    for bad in (True, "3", 3.0):
        with pytest.raises(ValidationError):
            GameMovePayload(game_id=game_id, column=bad)


def test_discs_fall_to_the_bottom_and_stack():
    board, row = connect4.drop(connect4.empty_board(), 3, connect4.HOST)
    assert row == 0
    assert board[3] == connect4.HOST

    board, row = connect4.drop(board, 3, connect4.GUEST)
    assert row == 1
    assert board[10] == connect4.GUEST


def test_full_column_is_a_client_error():
    board = connect4.empty_board()
    for row in range(connect4.ROWS):
        board, _ = connect4.drop(board, 0, connect4.HOST)
    with pytest.raises(ValueError, match="full"):
        connect4.drop(board, 0, connect4.GUEST)


def test_invalid_columns_and_boards_are_rejected():
    with pytest.raises(ValueError):
        connect4.drop(connect4.empty_board(), 7, connect4.HOST)
    with pytest.raises(ValueError):
        connect4.drop(connect4.empty_board()[:41], 0, connect4.HOST)
    with pytest.raises(ValueError):
        connect4.drop(connect4.empty_board(), 0, 3)
    assert connect4.winner([0] * 10) is None
    assert connect4.board_from_payload([0] * 10) is None
    assert connect4.board_from_payload([9] * 42) is None


@pytest.mark.parametrize(
    ("cells", "player"),
    [
        (
            [(0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1)],
            connect4.HOST,
        ),
        (
            [(0, 2, 2), (1, 2, 2), (2, 2, 2), (3, 2, 2)],
            connect4.GUEST,
        ),
        (
            [(0, 0, 1), (1, 1, 1), (2, 2, 1), (3, 3, 1)],
            connect4.HOST,
        ),
        (
            [(0, 3, 2), (1, 2, 2), (2, 1, 2), (3, 0, 2)],
            connect4.GUEST,
        ),
    ],
)
def test_four_in_a_row_wins(cells, player):
    assert connect4.winner(board_with(*cells)) == player


def test_three_in_a_row_is_not_a_win():
    board = board_with((0, 0, 1), (0, 1, 1), (0, 2, 1))
    assert connect4.winner(board) is None


def test_full_board_can_be_a_draw():
    assert connect4.board_full(DRAW_BOARD)
    assert connect4.winner(DRAW_BOARD) is None
    assert connect4.legal_columns(DRAW_BOARD) == []


def test_payload_round_trip_validates_untrusted_json():
    board = board_with((0, 0, 1), (0, 1, 2), (5, 6, 1))
    assert connect4.board_from_payload(board) == board
    assert connect4.board_from_payload("not a board") is None
    assert connect4.board_from_payload([True] + [0] * 41) is None
    assert connect4.board_from_payload([1.0] + [0] * 41) is None
    assert connect4.board_from_payload([3] + [0] * 41) is None
