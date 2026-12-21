import unittest

from nanotrade.bankroll import Account, Rules, Window, order, pair, gbp


def cycle(**changes):
    params = dict(account=Account(), rules=Rules(10), size=10, buy=100, sell=105,
                  entry=Window(100, 101, ((1, "sell", 100, 10),)),
                  exit_window=Window(104, 105, ((2, "buy", 105, 10),)))
    return pair(**(params | changes))


class PaperTests(unittest.TestCase):
    def test_round_trip(self):
        first, last = cycle()
        self.assertEqual(first.account, Account(1499, 10, 1001, 0, 1))
        self.assertEqual(last.account, Account(2547, 0, 0, 47, 3))
        self.assertEqual(cycle(account=last.account)[1].account, Account(2594, 0, 0, 94, 6))

    def test_max_spend(self):
        first, last = cycle(size=25)
        self.assertEqual(first.result.status, "insufficient-cash")
        self.assertEqual(first.account, Account())
        self.assertIsNone(last)
        self.assertEqual(cycle(size=25, rules=Rules())[0].result.filled, 10)

    def test_partial_entry(self):
        first, last = cycle(entry=Window(100, 101, ((1, "sell", 100, 7),), 4))
        self.assertEqual(first.result.filled, 3)
        self.assertEqual(last.result.filled, 3)
        self.assertEqual(last.account.cash, 2513)

    def test_minimum(self):
        for rules in (Rules(min_lots=11), Rules(min_pence=1001)):
            first, last = cycle(rules=rules)
            self.assertEqual(first.result.status, "below-minimum")
            self.assertIsNone(last)
        first, last = cycle(rules=Rules(min_lots=5), entry=Window(100, 101, ((1, "sell", 100, 4),)))
        self.assertEqual(last.result.status, "below-minimum")
        self.assertEqual(last.account, first.account)

    def test_partial_exit_then_close(self):
        _, last = cycle(exit_window=Window(104, 105, ((2, "buy", 105, 4),)))
        self.assertEqual(last.account, Account(1918, 6, 601, 19, 2))
        close = order(last.account, Rules(10), "sell", 90, 6, Window(89, 90, ((3, "buy", 90, 6),)))
        self.assertEqual(close.account, Account(2457, 0, 0, -43, 3))
        self.assertEqual(gbp(close.account.realised), "-£0.43")

    def test_no_short(self):
        self.assertEqual(order(Account(), Rules(), "sell", 105, 1,
                               Window(104, 105, ())).result.status, "insufficient-lots")

    def test_unfilled_or_crossing(self):
        for window in (Window(100, 101, ()), Window(99, 100, ((1, "sell", 100, 10),))):
            first, last = cycle(entry=window)
            self.assertEqual(first.account, Account())
            self.assertIsNone(last)
        first, last = cycle(exit_window=Window(105, 106, ((2, "buy", 105, 10),)))
        self.assertEqual(last.account, first.account)
        self.assertEqual(last.result.status, "rejected")

    def test_invalid(self):
        for args in (dict(size=True), dict(size=0), dict(buy=1.5),
                     dict(exit_window=Window(104, 105, ((1, "buy", 105, 10),)))):
            with self.assertRaises(ValueError):
                cycle(**args)
        for fee in (-1, True, 10001):
            with self.assertRaises(ValueError):
                Rules(fee)

    def test_conservation(self):
        for fee in (0, 1, 10, 100):
            for volume in range(1, 11):
                for receipt in cycle(rules=Rules(fee), exit_window=Window(
                        104, 105, ((2, "buy", 105, volume),))):
                    a = receipt.account
                    self.assertEqual(a.cash + a.cost, 2500 + a.realised)
