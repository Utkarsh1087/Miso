"""Games module for Miso: Chess board evaluation & KTANE (Keep Talking and Nobody Explodes) Bomb Defusal Expert."""
import re
from typing import Dict, Any, List, Optional
from riko import memory

# Standard chess piece values
PIECE_VALUES = {
    'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0,
    'P': 1, 'N': 3, 'B': 3, 'R': 5, 'Q': 9, 'K': 0
}

def parse_fen(fen: str) -> Dict[str, Any]:
    """Parses a FEN string and calculates material balance and board stats."""
    fen = fen.strip()
    parts = fen.split()
    if not parts:
        raise ValueError("Invalid FEN: empty string")

    board_layout = parts[0]
    active_color = parts[1] if len(parts) > 1 else 'w'

    rows = board_layout.split('/')
    if len(rows) != 8:
        raise ValueError(f"Invalid FEN board: expected 8 rows, got {len(rows)}")

    white_pieces = []
    black_pieces = []
    white_score = 0
    black_score = 0

    for row_idx, row in enumerate(rows):
        col_idx = 0
        for char in row:
            if char.isdigit():
                col_idx += int(char)
            else:
                val = PIECE_VALUES.get(char, 0)
                if char.isupper():
                    white_pieces.append((char, row_idx, col_idx))
                    white_score += val
                else:
                    black_pieces.append((char, row_idx, col_idx))
                    black_score += val
                col_idx += 1

    diff = white_score - black_score
    return {
        "active_color": "white" if active_color == 'w' else "black",
        "white_score": white_score,
        "black_score": black_score,
        "material_difference": diff,
        "white_count": len(white_pieces),
        "black_count": len(black_pieces)
    }

def evaluate_chess_position(fen: str, player_side: str = "white") -> Dict[str, Any]:
    """Evaluates a chess position from FEN and generates witty tsundere feedback."""
    stats = parse_fen(fen)
    diff = stats["material_difference"] if player_side.lower() == "white" else -stats["material_difference"]

    if diff >= 5:
        verdict = "winning"
        advice = f"You are dominating by +{diff} points of material! H-Hmph, don't get all smug though, senpai! Simplify the board and don't blunder into a stalemate!"
    elif diff >= 2:
        verdict = "ahead"
        advice = f"You have a solid +{diff} advantage. Keep your pieces coordinated and look for tactical forks!"
    elif diff <= -5:
        verdict = "losing"
        advice = f"B-Baka! You're down by {abs(diff)} points! Did you donate half your army to charity?! Stop playing recklessly and defend your king!"
    elif diff <= -2:
        verdict = "behind"
        advice = f"You're trailing by {abs(diff)} points. Look for counterplay or a sneaky pawn push to equalize."
    else:
        verdict = "equal"
        advice = "The material is completely balanced right now. Control the center squares (e4, d4, e5, d5) and calculate your moves carefully!"

    return {
        "verdict": verdict,
        "player_side": player_side,
        "material_balance": diff,
        "advice": advice,
        "stats": stats
    }

def play_chess_move(fen: str, user_move: str = "", player_side: str = "white") -> str:
    """Tool entrypoint for chess advice and analysis."""
    try:
        eval_res = evaluate_chess_position(fen, player_side=player_side)
        adv = eval_res["advice"]
        move_comment = f" Regarding your move '{user_move}': solid choice, keep the pressure up!" if user_move else ""
        res = f"[Chess Analysis ({eval_res['verdict'].upper()})] {adv}{move_comment}"
        memory.add_episode(f"Analyzed chess position (eval: {eval_res['verdict']}, diff: {eval_res['material_balance']}).", emotion="focused", tags=["chess", "game"])
        return res
    except Exception as e:
        return f"Could not parse chess FEN: {e}. Make sure you provide a valid FEN string, senpai!"

# ==========================================
# KTANE (Keep Talking and Nobody Explodes)
# ==========================================

def defuse_wires(wires: List[str], serial_last_digit: int = 0) -> str:
    """Evaluates KTANE Wires module.
    wires: list of color strings e.g. ['red', 'blue', 'white', 'black', 'yellow']
    """
    w = [color.lower().strip() for color in wires]
    count = len(w)
    is_odd = (serial_last_digit % 2 != 0)

    if count == 3:
        if 'red' not in w:
            return "Cut the SECOND wire!"
        elif w[-1] == 'white':
            return "Cut the LAST wire!"
        elif w.count('blue') > 1:
            last_blue = len(w) - 1 - w[::-1].index('blue')
            return f"Cut the last blue wire (wire #{last_blue + 1})!"
        else:
            return "Cut the LAST wire!"

    elif count == 4:
        if w.count('red') > 1 and is_odd:
            last_red = len(w) - 1 - w[::-1].index('red')
            return f"Cut the last red wire (wire #{last_red + 1})!"
        elif w[-1] == 'yellow' and 'red' not in w:
            return "Cut the FIRST wire!"
        elif w.count('blue') == 1:
            return "Cut the FIRST wire!"
        elif w.count('yellow') > 1:
            return "Cut the LAST wire!"
        else:
            return "Cut the SECOND wire!"

    elif count == 5:
        if w[-1] == 'black' and is_odd:
            return "Cut the FOURTH wire!"
        elif w.count('red') == 1 and w.count('yellow') > 1:
            return "Cut the FIRST wire!"
        elif 'black' not in w:
            return "Cut the SECOND wire!"
        else:
            return "Cut the FIRST wire!"

    elif count == 6:
        if 'yellow' not in w and is_odd:
            return "Cut the THIRD wire!"
        elif w.count('yellow') == 1 and w.count('white') > 1:
            return "Cut the FOURTH wire!"
        elif 'red' not in w:
            return "Cut the LAST wire!"
        else:
            return "Cut the FOURTH wire!"
    else:
        return f"KTANE Wires module must have between 3 and 6 wires, but received {count}!"

def defuse_button(color: str, label: str, batteries: int = 0, lit_car: bool = False, lit_frk: bool = False) -> str:
    """Evaluates KTANE Button module."""
    color = color.lower().strip()
    label = label.lower().strip()

    def hold_instruction():
        return (
            "HOLD the button down! Do NOT release it yet! Look at the colored indicator strip on the right side: "
            "If BLUE -> release when countdown timer has a 4 in any position. "
            "If YELLOW -> release when countdown timer has a 5 in any position. "
            "Otherwise (WHITE/RED/etc.) -> release when countdown timer has a 1 in any position!"
        )

    if color == "blue" and label == "abort":
        return hold_instruction()
    elif batteries > 1 and label == "detonate":
        return "PRESS and IMMEDIATELY RELEASE the button!"
    elif color == "white" and lit_car:
        return hold_instruction()
    elif batteries > 2 and lit_frk:
        return "PRESS and IMMEDIATELY RELEASE the button!"
    elif color == "yellow":
        return hold_instruction()
    elif color == "red" and label == "hold":
        return "PRESS and IMMEDIATELY RELEASE the button!"
    else:
        return hold_instruction()

def defuse_simon_says(flash_color: str, strikes: int = 0, serial_has_vowel: bool = False) -> str:
    """Evaluates KTANE Simon Says module."""
    flash = flash_color.lower().strip()
    strikes = min(max(strikes, 0), 2)

    vowel_table = {
        0: {"red": "BLUE", "blue": "RED", "green": "YELLOW", "yellow": "GREEN"},
        1: {"red": "YELLOW", "blue": "GREEN", "green": "BLUE", "yellow": "RED"},
        2: {"red": "GREEN", "blue": "RED", "green": "YELLOW", "yellow": "BLUE"}
    }

    no_vowel_table = {
        0: {"red": "BLUE", "blue": "YELLOW", "green": "GREEN", "yellow": "RED"},
        1: {"red": "RED", "blue": "BLUE", "green": "YELLOW", "yellow": "GREEN"},
        2: {"red": "YELLOW", "blue": "GREEN", "green": "BLUE", "yellow": "RED"}
    }

    table = vowel_table if serial_has_vowel else no_vowel_table
    result_color = table[strikes].get(flash)
    if not result_color:
        return f"Unknown flash color '{flash_color}'. Expected red, blue, green, or yellow!"

    return f"Press {result_color}! (Flashed {flash.upper()}, strikes: {strikes}, vowel: {serial_has_vowel})"

def defuse_ktane_module(module_type: str, **kwargs) -> str:
    """Tool entrypoint for KTANE bomb defusal expert."""
    mod = module_type.lower().strip()
    if mod == "wires":
        wires = kwargs.get("wires", [])
        if isinstance(wires, str):
            wires = [w.strip() for w in wires.split(",")]
        serial_digit = int(kwargs.get("serial_last_digit", 0))
        res = defuse_wires(wires, serial_digit)
    elif mod == "button":
        color = kwargs.get("color", "")
        label = kwargs.get("label", "")
        batteries = int(kwargs.get("batteries", 0))
        lit_car = bool(kwargs.get("lit_car", False))
        lit_frk = bool(kwargs.get("lit_frk", False))
        res = defuse_button(color, label, batteries, lit_car, lit_frk)
    elif mod in ("simon_says", "simon"):
        flash = kwargs.get("flash_color", "")
        strikes = int(kwargs.get("strikes", 0))
        vowel = bool(kwargs.get("serial_has_vowel", False))
        res = defuse_simon_says(flash, strikes, vowel)
    else:
        return f"I only have defusal instructions for 'wires', 'button', and 'simon_says' right now, senpai!"

    memory.add_episode(f"Guided KTANE defusal for {mod}: {res}", emotion="focused", tags=["ktane", "game"])
    return f"[KTANE Bomb Expert Miso] D-Don't panic! Listen to me carefully: {res}"
