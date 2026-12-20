"""Descriptive simulation metrics and chronological fixed-policy holdout tests."""
from decimal import Decimal, localcontext
from statistics import stdev
from .backtest import SimulationError, ZERO
from .strategies import MIN_COMPARISON_OBSERVATIONS, compare

MIN_SEGMENT = MIN_COMPARISON_OBSERVATIONS


def describe(result):
    """Empirical per-observation metrics; never annualized or predictive.

    Realized sell-event P&L uses moving weighted-average virtual acquisition
    cost, inclusive of buy and sell fees. It is not a closed-position return.
    """
    with localcontext() as ctx:
        ctx.prec = 60
        changes = []
        undefined = 0
        for before, after in zip(result.points, result.points[1:]):
            if before.equity == ZERO:
                undefined += 1
            else:
                changes.append((after.equity-before.equity)/before.equity*100)
        units = cost = ZERO
        realized = []
        for fill in result.fills:
            if fill.side == "buy":
                units += fill.quantity
                cost += fill.gross_quote + fill.fee_quote
            elif fill.side == "sell":
                if fill.quantity > units or units <= ZERO:
                    raise SimulationError("virtual inventory does not cover sell fill")
                basis = cost if fill.quantity == units else cost * fill.quantity / units
                realized.append(fill.gross_quote-fill.fee_quote-basis)
                cost -= basis
                units -= fill.quantity
            else:
                raise SimulationError("invalid virtual fill side")
        return {
            "initial_cash": result.initial_cash,
            "final_equity": result.final_equity,
            "return_pct": result.return_pct,
            "drawdown_pct": result.max_drawdown_pct,
            "fees": result.total_fees,
            "fills": len(result.fills),
            "observations": len(result.points),
            "defined_return_intervals": len(changes),
            "undefined_return_intervals": undefined,
            "mean_observation_return_pct": sum(changes,ZERO)/len(changes) if changes else None,
            "sample_observation_volatility_pct": stdev(changes) if len(changes)>=2 else None,
            "realized_sell_events": len(realized),
            "realized_total_quote": sum(realized,ZERO),
            "mean_realized_sell_pnl_quote": sum(realized,ZERO)/len(realized) if realized else None,
            "positive_sell_event_pct": Decimal(sum(pnl>ZERO for pnl in realized))*100/len(realized) if realized else None,
            "expired_signals": result.expired_signals,
            "unfilled_signals": result.unfilled_signals,
        }


def describe_comparison(results):
    """Keep policy order; express excess total returns in percentage points."""
    with localcontext() as ctx:
        ctx.prec = 60
        cash_return=results["cash"].return_pct
        buy_hold_return=results["buy-hold"].return_pct
        reports={}
        for name,result in results.items():
            item=describe(result)
            item["excess_vs_cash_pp"]=result.return_pct-cash_return
            item["excess_vs_buy_hold_pp"]=result.return_pct-buy_hold_return
            reports[name]=item
        return reports


def chronological_holdout(books, *, split_percent=70, **config):
    """Evaluate fixed policies with disjoint chronological segments.

    No parameter fitting, optimization or state transfer. Each segment starts
    with identical virtual cash and fresh policy warm-up. A viewed holdout is
    not independently unseen data; this is a descriptive diagnostic only.
    """
    books=tuple(books)
    if type(split_percent) is not int or not 50<=split_percent<=80:
        raise SimulationError("development split must be 50–80 percent")
    if any(b.timestamp_ms<=a.timestamp_ms for a,b in zip(books,books[1:])):
        raise SimulationError("evaluation observations must be strictly chronological")
    if books and any((book.symbol,book.region)!=(books[0].symbol,books[0].region) for book in books):
        raise SimulationError("mixed markets in holdout evaluation")
    cut=len(books)*split_percent//100
    development,holdout=books[:cut],books[cut:]
    if min(len(development),len(holdout))<MIN_SEGMENT:
        raise SimulationError(f"each segment requires at least {MIN_SEGMENT} observations; "
                              f"split gives {len(development)} and {len(holdout)}")
    def segment(items):
        return {"observations":len(items),"first_timestamp_ms":items[0].timestamp_ms,
                "last_timestamp_ms":items[-1].timestamp_ms,
                "strategies":describe_comparison(compare(items,**config))}
    return {"symbol":books[0].symbol,"split_percent":split_percent,
            "development":segment(development),"holdout":segment(holdout),
            "warning":"Fixed-policy diagnostic only; not independent evidence of a profitable edge."}
