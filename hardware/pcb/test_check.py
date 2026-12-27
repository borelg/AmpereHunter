"""Makes sure check.py passes the real board and rejects faulty ones.

Run: python3 hardware/pcb/test_check.py      Requires: KiCad 7 with its Python module
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "ampere_hunter.kicad_pcb")) as file:
    BOARD = file.read()
NETS = {name: number for number, name in re.findall(r'^  \(net (\d+) "([^"]*)"\)', BOARD, re.M)}


def run(text):
    """Check a board and return the exit code and the output."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(shutil.copytree(HERE, os.path.join(folder, "pcb")), "ampere_hunter.kicad_pcb")
        with open(path, "w") as out:
            out.write(text)
        done = subprocess.run([sys.executable, os.path.join(HERE, "check.py")], capture_output=True, text=True,
                              env={**os.environ, "BOARD": path})
    return done.returncode, done.stdout + done.stderr


class Check(unittest.TestCase):
    def fails(self, text, words):
        self.assertNotEqual(text, BOARD)
        code, output = run(text)
        self.assertNotEqual(code, 0, output)
        self.assertIn(words, output)

    def test_real_board(self):
        code, output = run(BOARD)
        print(output)
        self.assertEqual(code, 0)

    def test_track_on_the_wrong_net(self):
        wrong = re.sub(r"(  \(segment [^\n]*\(net )%s\)" % NETS["SDA"], r"\g<1>%s)" % NETS["SCL"], BOARD, count=1)
        self.fails(wrong, "track touches")

    def test_missing_track(self):
        self.fails(re.sub(r"  \(segment [^\n]*\(net %s\)[^\n]*\n" % NETS["SDA"], "", BOARD), "unconnected")

    def test_wrong_part_value(self):
        self.fails(BOARD.replace('"100R 1%"', '"10R 1%"'), "NOT OK")


if __name__ == "__main__":
    unittest.main()
