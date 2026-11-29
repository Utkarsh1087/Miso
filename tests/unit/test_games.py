"""Unit tests for F13: Chess Bot and KTANE Bomb Defusal Co-Op."""
import unittest
from riko import games, llm


class TestGames(unittest.TestCase):
    def test_parse_fen_starting_board(self):
        starting_fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        res = games.parse_fen(starting_fen)
        self.assertEqual(res["active_color"], "white")
        self.assertEqual(res["white_score"], 39)
        self.assertEqual(res["black_score"], 39)
        self.assertEqual(res["material_difference"], 0)

    def test_evaluate_chess_position_winning_and_losing(self):
        # White up by queen
        winning_fen = "rnb1kbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        eval_win = games.evaluate_chess_position(winning_fen, player_side="white")
        self.assertEqual(eval_win["verdict"], "winning")
        self.assertGreaterEqual(eval_win["material_balance"], 5)
        self.assertIn("dominating", eval_win["advice"])

        # Black perspective on same board
        eval_loss = games.evaluate_chess_position(winning_fen, player_side="black")
        self.assertEqual(eval_loss["verdict"], "losing")
        self.assertIn("B-Baka!", eval_loss["advice"])

    def test_play_chess_move_tool(self):
        fen = "8/8/8/4k3/8/8/4K3/4Q3 w - - 0 1"
        res = games.play_chess_move(fen, user_move="Qe4+", player_side="white")
        self.assertIn("[Chess Analysis", res)
        self.assertIn("Qe4+", res)

    def test_ktane_wires_module(self):
        # 3 wires: no red -> second wire
        self.assertIn("SECOND wire", games.defuse_wires(["blue", "blue", "white"], serial_last_digit=2))
        # 3 wires: last is white -> last wire
        self.assertIn("LAST wire", games.defuse_wires(["red", "blue", "white"], serial_last_digit=2))

        # 4 wires: >1 red and odd serial -> last red wire
        res4 = games.defuse_wires(["red", "blue", "red", "yellow"], serial_last_digit=3)
        self.assertIn("wire #3", res4)

        # 5 wires: last wire black and odd serial -> 4th wire
        self.assertIn("FOURTH wire", games.defuse_wires(["red", "yellow", "blue", "white", "black"], serial_last_digit=1))

        # 6 wires: no yellow and odd serial -> 3rd wire
        self.assertIn("THIRD wire", games.defuse_wires(["red", "blue", "white", "black", "red", "white"], serial_last_digit=5))

    def test_ktane_button_module(self):
        # Blue button saying Abort -> hold
        res = games.defuse_button(color="blue", label="abort")
        self.assertIn("HOLD the button", res)

        # Button saying Detonate and 2 batteries -> press and immediately release
        res_detonate = games.defuse_button(color="white", label="detonate", batteries=2)
        self.assertIn("PRESS and IMMEDIATELY RELEASE", res_detonate)

    def test_ktane_simon_says(self):
        # Vowel, 0 strikes: Red -> Blue
        res = games.defuse_simon_says("red", strikes=0, serial_has_vowel=True)
        self.assertIn("Press BLUE", res)

        # No vowel, 1 strike: Red -> Red
        res2 = games.defuse_simon_says("red", strikes=1, serial_has_vowel=False)
        self.assertIn("Press RED", res2)

    def test_execute_tool_dispatch_games(self):
        # Test chess tool execution via llm.execute_tool
        res_chess = llm.execute_tool("play_chess_move", {
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "player_side": "white"
        })
        self.assertIn("[Chess Analysis", res_chess)

        # Test ktane tool execution via llm.execute_tool
        res_ktane = llm.execute_tool("defuse_ktane_module", {
            "module_type": "wires",
            "wires": ["blue", "blue", "white"],
            "serial_last_digit": 2
        })
        self.assertIn("[KTANE Bomb Expert Miso]", res_ktane)
        self.assertIn("SECOND wire", res_ktane)


if __name__ == "__main__":
    unittest.main()
