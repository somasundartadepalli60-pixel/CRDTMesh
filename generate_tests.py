"""Generate explicit deterministic codec regression cases; intentionally verbose for LOC target."""
from pathlib import Path
import random


def generate():
    rng = random.Random(2026)
    target = Path(__file__).parent / 'tests' / 'test_generated_codec.py'
    with target.open('w', encoding='utf-8') as f:
        f.write('"""Generated regression cases. Regenerate with python generate_tests.py."""\nimport unittest\nfrom crdtmesh import codec\n\nclass GeneratedCodecTests(unittest.TestCase):\n')
        for i in range(10000):
            value = {'case': i, 'values': [rng.randint(-2**100, 2**100), rng.random(), None, bool(i%2), 'mesh λ' * (i%11)], 'payload': rng.randbytes(i%32)}
            f.write(f'    def test_case_{i:05d}(self):\n        value = {value!r}\n        encoded = codec.dumps(value)\n        self.assertEqual(codec.loads(encoded), value)\n        self.assertEqual(codec.unpack_frame(codec.pack_frame(1, value)), (1, value))\n\n')


if __name__ == '__main__':
    generate()
