import unittest

from nanotrade.maker import replay, Result


def run_case(**changes):
    params = dict(side="buy", limit=100, size=5, bid=100, ask=102,
                  ahead=3, trades=[])
    return replay(**(params | changes))


class MakerTests(unittest.TestCase):
    def test_post_only(self):
        for side, price in [("buy", 102), ("buy", 103), ("sell", 100), ("sell", 99)]:
            self.assertEqual(run_case(side=side, limit=price),
                             Result("rejected", 0, 5, 0, ()))

    def test_no_inferred_fill(self):
        self.assertEqual(run_case().status, "resting")
        self.assertEqual(run_case(trades=[(1, "buy", 100, 9), (2, "sell", 99, 9),
                                         (3, "sell", 101, 9)]), run_case())

    def test_fifo(self):
        events = [(1, "sell", 100, 3), (2, "sell", 100, 2),
                  (3, "sell", 100, 99), (4, "sell", 100, 8)]
        self.assertEqual(run_case(trades=events[:1]), Result("resting", 0, 5, 0, ()))
        self.assertEqual(run_case(trades=events[:2]), Result("partial", 2, 3, 0, ((2, 2),)))
        self.assertEqual(run_case(trades=events), Result("filled", 5, 0, 0, ((2, 2), (3, 3))))

    def test_sell(self):
        self.assertEqual(run_case(side="sell", limit=102, trades=[(1, "buy", 102, 4)]).filled, 1)

    def test_inside(self):
        self.assertEqual(run_case(limit=101, ahead=0).status, "resting")

    def test_validation(self):
        for change in [dict(limit=101), dict(ask=100), dict(bid=103), dict(ahead=-1),
                       dict(size=True), dict(limit=1.5), dict(side="long"), dict(size=0)]:
            with self.assertRaises(ValueError):
                run_case(**change)
        for event in [(1, "sell", 100, 1), (2, "buy", 100, 0), (2, "?", 100, 1)]:
            with self.assertRaises(ValueError):
                run_case(trades=[(1, "sell", 100, 8), event])

    def test_conservation(self):
        for ahead in range(10):
            for volume in range(1, 20):
                result = run_case(ahead=ahead, trades=[(1, "sell", 100, volume)])
                self.assertEqual(result.filled, min(5, max(0, volume - ahead)))
                self.assertEqual(result.remaining + result.filled, 5)
