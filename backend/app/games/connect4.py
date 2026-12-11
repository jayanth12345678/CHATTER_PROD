"""Pure Connect 4 rules.

The board is a flat list of 42 cells, indexed bottom row first:
`index = row * COLS + column` with row 0 at the bottom. Nothing here touches the
database or the network, so the rules can be exhaustively tested and reused by
the service without letting a client claim a win.
"""

from __future__ import annotations

from collections.abc import Sequence

ROWS = 6
COLS = 7
EMPTY = 0
HOST = 1
GUEST = 2
WIN_LENGTH = 4
_CELLS = ROWS * COLS
_DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


def empty_board() -> list[int]:
    return [EMPTY] * _CELLS


def is_empty_board(board: Sequence[int]) -> bool:
    return len(board) == _CELLS and all(cell == EMPTY for cell in board)


def valid_column(column: int) -> bool:
    """Bools are ints in Python; a boolean column is never a valid move."""
    return isinstance(column, int) and not isinstance(column, bool) and 0 <= column < COLS


def column_open(board: Sequence[int], column: int) -> bool:
    if len(board) != _CELLS or not valid_column(column):
        return False
    return board[column] == EMPTY


def drop(
    board: Sequence[int], column: int, player: int
) -> tuple[list[int], int]:
    """Return the new board and the landing row, or raise ValueError.

    A full column is a client error, not a server failure; callers translate the
    exception into a stable `GAME_COLUMN_FULL` error.
    """
    if player not in (HOST, GUEST):
        raise ValueError("unknown player")
    if not valid_column(column):
        raise ValueError("column out of range")
    if len(board) != _CELLS:
        raise ValueError("board is malformed")
    for row in range(ROWS):
        index = row * COLS + column
        if board[index] == EMPTY:
            next_board = list(board)
            next_board[index] = player
            return next_board, row
    raise ValueError("column is full")


def winner(board: Sequence[int]) -> int | None:
    """Scan every line. Used for the authoritative result, never a client hint."""
    if len(board) != _CELLS:
        return None
    for row in range(ROWS):
        for column in range(COLS):
            player = board[row * COLS + column]
            if player == EMPTY:
                continue
            for delta_row, delta_column in _DIRECTIONS:
                end_row = row + delta_row * (WIN_LENGTH - 1)
                end_column = column + delta_column * (WIN_LENGTH - 1)
                if not (0 <= end_row < ROWS and 0 <= end_column < COLS):
                    continue
                if all(
                    board[(row + delta_row * step) * COLS + column + delta_column * step]
                    == player
                    for step in range(1, WIN_LENGTH)
                ):
                    return player
    return None


def board_full(board: Sequence[int]) -> bool:
    return len(board) == _CELLS and all(cell != EMPTY for cell in board)


def legal_columns(board: Sequence[int]) -> list[int]:
    return [column for column in range(COLS) if column_open(board, column)]


def board_from_payload(raw: object) -> list[int] | None:
    """Validate a stored board before using it. JSON is untrusted input."""
    if not isinstance(raw, list) or len(raw) != _CELLS:
        return None
    board: list[int] = []
    for cell in raw:
        if isinstance(cell, bool) or not isinstance(cell, int):
            return None
        if cell not in (EMPTY, HOST, GUEST):
            return None
        board.append(cell)
    return board
