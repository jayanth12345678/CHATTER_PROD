"""Pure Tic Tac Toe rules.

The board is a flat list of nine cells in reading order:

    index = row * 3 + column

`0` is empty, `1` is the host (X) and `2` is the guest (O). Nothing here touches
the database or the network, so a modified client can never claim a cell, invent
a winner, or move twice.
"""

from __future__ import annotations

from collections.abc import Sequence

SIZE = 3
CELLS = SIZE * SIZE
EMPTY = 0
HOST = 1
GUEST = 2
WIN_LINES: tuple[tuple[int, int, int], ...] = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)


def empty_board() -> list[int]:
    return [EMPTY] * CELLS


def is_empty_board(board: Sequence[int]) -> bool:
    return len(board) == CELLS and all(cell == EMPTY for cell in board)


def valid_cell(cell: int) -> bool:
    """Bools are ints in Python; a boolean index is never a valid move."""
    return isinstance(cell, int) and not isinstance(cell, bool) and 0 <= cell < CELLS


def play(board: Sequence[int], cell: int, player: int) -> list[int]:
    """Return the new board, or raise ValueError for a client error.

    The caller translates the exception into a stable `GAME_CELL_TAKEN` error.
    """
    if player not in (HOST, GUEST):
        raise ValueError("unknown player")
    if not valid_cell(cell):
        raise ValueError("cell out of range")
    if len(board) != CELLS:
        raise ValueError("board is malformed")
    if board[cell] != EMPTY:
        raise ValueError("cell is taken")
    next_board = list(board)
    next_board[cell] = player
    return next_board


def winner(board: Sequence[int]) -> int | None:
    """Scan every line. Used for the authoritative result, never a client hint."""
    if len(board) != CELLS:
        return None
    for first, middle, last in WIN_LINES:
        player = board[first]
        if player != EMPTY and board[middle] == player and board[last] == player:
            return player
    return None


def winning_line(board: Sequence[int]) -> tuple[int, int, int] | None:
    """The winning line, for callers that want the display cells as well."""
    if len(board) != CELLS:
        return None
    for line in WIN_LINES:
        first, middle, last = line
        player = board[first]
        if player != EMPTY and board[middle] == player and board[last] == player:
            return line
    return None


def board_full(board: Sequence[int]) -> bool:
    return len(board) == CELLS and all(cell != EMPTY for cell in board)


def legal_cells(board: Sequence[int]) -> list[int]:
    if len(board) != CELLS:
        return []
    return [cell for cell in range(CELLS) if board[cell] == EMPTY]


def board_from_payload(raw: object) -> list[int] | None:
    """Validate a stored board before using it. JSON is untrusted input."""
    if not isinstance(raw, list) or len(raw) != CELLS:
        return None
    board: list[int] = []
    for cell in raw:
        if isinstance(cell, bool) or not isinstance(cell, int):
            return None
        if cell not in (EMPTY, HOST, GUEST):
            return None
        board.append(cell)
    return board
