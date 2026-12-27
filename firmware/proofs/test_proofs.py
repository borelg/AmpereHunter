"""Proves claims about the firmware's C code with CBMC: for every possible input, not only for examples.

Run: python3 firmware/proofs/test_proofs.py -v    Requires: cbmc (Ubuntu: apt install cbmc)
Every proof also looks for overflows, divisions by zero, accesses outside a buffer and loops without end.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "src")
FILES = ["ranges.c", "calibration.c"]
CHECKS = ["bounds", "pointer", "div-by-zero", "signed-overflow", "conversion", "undefined-shift", "pointer-overflow"]

# File, function, and how often a loop may run. CBMC reports an error if that is not enough
PROOFS = [("ranges", "start", 5), ("ranges", "conversion", 5), ("ranges", "result", 5),
          ("calibration", "average", 5), ("calibration", "zero", 5), ("calibration", "resistance", 5),
          ("calibration", "defaults", 5),
          ("commands", "line", 5), ("commands", "word", 65), ("commands", "digits", 5),
          ("commands", "meaning", 21), ("commands", "refused", 5),
          ("frames", "sample", 5), ("frames", "outputs", 5), ("frames", "layout", 5)]

# Deliberate mistakes, to show that the proofs notice them: file, correct code, wrong code, proof
MISTAKES = [
    ("ranges.c", "tripped && r->now != HIGH", "tripped && r->now == FINE", "conversion"),
    ("ranges.c", "raw < 0 ? -raw : raw", "raw", "result"),
    ("ranges.c", ">= DOWN_COUNT", ">= DOWN_COUNT - 1", "result"),
    ("ranges.c", "|| r->skip) {", ") {", "result"),
    ("ranges.c", "1000000LL / (2", "1000000 / (2", "start"),
    ("calibration.c", "pa <= 0", "pa < 0", "resistance"),
    ("calibration.c", " || !within(leak, MAX_LEAK)", "", "zero"),
    ("commands.c", "line->length < TOO_LONG", "line->length <= TOO_LONG", "line"),
    ("commands.c", "line->text[0] = '?';", ";", "line"),
    ("commands.c", "*end ? end + 1 : end", "end + 1", "word"),
    ("commands.c", "value > largest ? -1 : value", "value", "digits"),
    ("commands.c", "output < 0 || state < 0", "state < 0", "meaning"),
    ("frames.h", "us * 6554 >> 16", "us * 6553 >> 16", "sample"),
    ("frames.h", "raw & 0xfffff", "raw & 0x7ffff", "sample"),
]


def prove(proof, source=SOURCE, folder=HERE):
    """Return the claims with their results, and those that failed."""
    file, function, loops = proof
    command = ["cbmc", "--json-ui", "--arch", "arm", "-I", os.path.join(HERE, "arm"), "-I", source, "-I", folder, os.path.join(folder, file + ".c"),
               *(os.path.join(source, name) for name in FILES), "--function", function,
               "--unwind", str(loops), "--unwindset", "strcmp.0:9", "--unwinding-assertions", *(f"--{check}-check" for check in CHECKS)]
    start = time.monotonic()
    output = json.loads(subprocess.run(command, capture_output=True, text=True, timeout=600).stdout)
    results = next((part["result"] for part in output if "result" in part), None)
    if results is None:
        raise RuntimeError("\n".join(part.get("messageText", "") for part in output))
    claims = [r["description"] for r in results if r["property"].startswith(function + ".assertion")]
    failed = [f'{r["description"]} ({r["sourceLocation"].get("file", "?").split("/")[-1]}:'
              f'{r["sourceLocation"].get("line", "?")})' for r in results if r["status"] != "SUCCESS"]
    return claims, failed, len(results), time.monotonic() - start


class Proofs(unittest.TestCase):
    def test_claims(self):
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for proof, (claims, failed, checks, seconds) in zip(PROOFS, pool.map(prove, PROOFS)):
                print(f"\n{proof[0]}: {proof[1]}, {checks} checks in {seconds:.1f} s")
                print("".join(f"  {claim}\n" for claim in claims), end="")
                with self.subTest(proof=proof[:2]):
                    self.assertEqual(failed, [])

    def test_mistakes_are_noticed(self):
        proofs = {function: (file, function, loops) for file, function, loops in PROOFS}

        def notice(mistake):
            name, right, wrong, function = mistake
            with tempfile.TemporaryDirectory() as folder:
                shutil.copytree(SOURCE, os.path.join(folder, "src"))
                shutil.copytree(HERE, os.path.join(folder, "proofs"))
                path = os.path.join(folder, "src", name)
                with open(path) as file:
                    code = file.read()
                self.assertEqual(code.count(right), 1, f"{right} in {name}")
                with open(path, "w") as file:
                    file.write(code.replace(right, wrong))
                return prove(proofs[function], os.path.join(folder, "src"), os.path.join(folder, "proofs"))[1]

        print()
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for mistake, failed in zip(MISTAKES, pool.map(notice, MISTAKES)):
                print(f"  {mistake[1]}  ->  {mistake[2] or 'nothing'}: {failed[0] if failed else 'NOT NOTICED'}")
                with self.subTest(mistake=mistake):
                    self.assertTrue(failed)


if __name__ == "__main__":
    unittest.main()
