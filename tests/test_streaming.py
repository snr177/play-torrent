import unittest

from backend.core.streaming import RangeError, parse_range


class RangeTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(parse_range(None, 100), (0, 99, False))
        self.assertEqual(parse_range("bytes=10-19", 100), (10, 19, True))
        self.assertEqual(parse_range("bytes=90-", 100), (90, 99, True))
        self.assertEqual(parse_range("bytes=-5", 100), (95, 99, True))
        self.assertEqual(parse_range("bytes=50-500", 100), (50, 99, True))
        self.assertEqual(parse_range(None, 0), (0, -1, False))

    def test_invalid_ranges(self):
        for value in ("bytes=100-", "bytes=5-1", "bytes=0-1,4-5", "items=0-1", "bytes=-0", "bytes=a-b"):
            with self.assertRaises(RangeError, msg=value):
                parse_range(value, 100)


if __name__ == "__main__":
    unittest.main()
