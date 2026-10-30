from decimal import Decimal

from market_mcp.models import Level, OrderBook

D = Decimal


def make_book():
    return OrderBook(
        symbol="BTC-USD",
        bids=(Level(D("100.00"), D("1.5")), Level(D("99.50"), D("2"))),
        asks=(Level(D("100.50"), D("0.7")), Level(D("101.00"), D("3"))),
    )


def test_best_prices_spread_and_mid():
    book = make_book()
    assert book.best_bid == D("100.00")
    assert book.best_ask == D("100.50")
    assert book.spread == D("0.50")
    assert book.mid == D("100.25")


def test_empty_side_gives_none():
    book = OrderBook(symbol="X", bids=(), asks=(Level(D("1"), D("1")),))
    assert book.best_bid is None
    assert book.spread is None
    assert book.mid is None


def test_to_dict_uses_strings_and_respects_depth():
    d = make_book().to_dict(depth=1)
    assert d["spread"] == "0.50"
    assert d["bids"] == [{"price": "100.00", "size": "1.5"}]
    assert len(d["asks"]) == 1
