"""Validate and inspect local virtual-session journals without external access."""
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

from .safejson import loads
from .backtest import SimulationError
from .feed import FeedError, symbol_code
from .session import validate_paper

MAX_JOURNAL_BYTES = 2_000_000


class JournalError(Exception):
    """Malformed, incompatible, or internally inconsistent journal."""


def _number(value, name, *, lower=None, upper=None):
    if not isinstance(value, (int, str)) or isinstance(value, bool):
        raise JournalError(f"invalid {name}")
    try:
        if len(str(value)) > 256:
            raise InvalidOperation
        n = Decimal(value)
    except (ValueError, InvalidOperation) as exc:
        raise JournalError(f"invalid {name}") from exc
    if not n.is_finite() or abs(n.as_tuple().exponent) > 1000 or abs(n) > Decimal("1e50") or (
        lower is not None and n < lower) or (upper is not None and n > upper
    ):
        raise JournalError(f"invalid {name}")
    return n


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise JournalError(f"invalid {name}")
    return value


def validate_journal(raw):
    """Validate report shape and internal arithmetic, not source authenticity."""
    try:
        if not isinstance(raw, dict) or raw.get("mode") != "paper":
            raise JournalError("expected a NanoTrade paper-session journal")
        version = raw.get("schema_version", 1)  # v0.5 reports lacked the field
        if type(version) is not int or version != 1:
            raise JournalError("unsupported journal schema version")
        if raw["symbol"] != symbol_code(raw["symbol"]):
            raise JournalError("noncanonical market symbol")
        status = raw["status"]
        if status not in {"completed", "aborted", "interrupted"}:
            raise JournalError("invalid session status")
        requested = _integer(raw["requested"], "requested", 2, 120)
        attempted = _integer(raw["attempted"], "attempted", 0, requested)
        observed = _integer(raw["observations"], "observations", 0, attempted)
        duplicates = _integer(raw["duplicates"], "duplicates", 0, attempted-observed)
        _integer(raw["inserted"], "inserted", 0, observed)
        _integer(raw["interval_seconds"], "interval_seconds", 2, 60)
        if status == "completed" and (attempted != requested or observed+duplicates != attempted or raw["error"] is not None):
            raise JournalError("inconsistent completed session")
        if status != "completed" and not isinstance(raw["error"], str):
            raise JournalError("missing stop reason")
        config = raw["assumptions"]
        if not isinstance(config, dict):
            raise JournalError("missing paper assumptions")
        validate_paper(raw["strategy"], config)
        initial = _number(config["initial_cash"], "initial cash", lower=Decimal("0.00000001"))
        paper = raw["paper"]
        if paper is None:
            if status == "completed" and observed >= 2:
                raise JournalError("completed session lacks virtual result")
            return raw
        if not isinstance(paper, dict) or paper["symbol"] != raw["symbol"]:
            raise JournalError("paper result symbol mismatch")
        with localcontext() as ctx:
            ctx.prec = 60
            if _number(paper["initial_cash"], "result initial cash", lower=0) != initial:
                raise JournalError("initial cash mismatch")
            points = paper["points"]
            fills = paper["fills"]
            if not isinstance(points, list) or not 2 <= len(points) <= observed:
                raise JournalError("invalid point count")
            if status == "completed" and len(points) != observed:
                raise JournalError("completed session point count mismatch")
            if not isinstance(fills, list) or len(fills) >= len(points):
                raise JournalError("invalid fill count")
            times = []
            peak = initial
            drawdown = Decimal(0)
            final = None
            for point in points:
                timestamp = _integer(point["timestamp_ms"], "point timestamp", 1, 253402300799999)
                if times and timestamp <= times[-1]:
                    raise JournalError("nonchronological point history")
                times.append(timestamp)
                cash = _number(point["cash"], "cash", lower=0)
                units = _number(point["units"], "units", lower=0)
                equity = _number(point["equity"], "equity", lower=0)
                if len(times) == 1 and (cash != initial or units != 0 or equity != initial):
                    raise JournalError("invalid opening portfolio")
                if equity < cash:
                    raise JournalError("equity below cash")
                peak = max(peak, equity)
                drawdown = max(drawdown, (peak-equity)/peak*100)
                final = (cash, units, equity)

            if final != tuple(_number(paper[name], name, lower=0) for name in
                              ("final_cash", "final_units", "final_equity")):
                raise JournalError("final portfolio mismatch")
            expected_return = (final[2]-initial)/initial*100
            if expected_return != _number(paper["return_pct"], "return percentage"):
                raise JournalError("return mismatch")
            if drawdown != _number(paper["max_drawdown_pct"], "drawdown", lower=0, upper=100):
                raise JournalError("drawdown mismatch")
            charge = Decimal(0)
            previous = times[0]
            for fill in fills:
                time = _integer(fill["timestamp_ms"], "fill timestamp", 1, 253402300799999)
                if time <= previous or time not in times or fill["side"] not in {"buy", "sell"}:
                    raise JournalError("invalid fill chronology or side")
                previous = time
                if (_number(fill["quantity"], "quantity", lower=0) <= 0 or
                    _number(fill["gross_quote"], "gross", lower=0) <= 0):
                    raise JournalError("empty virtual fill")
                charge += _number(fill["fee_quote"], "fee", lower=0)
                _number(fill["remaining"], "remaining", lower=0)
            if charge != _number(paper["total_fees"], "total fees", lower=0):
                raise JournalError("fee total mismatch")
            _integer(paper["expired_signals"], "expired signals", 0, len(points)-1)
            _integer(paper["unfilled_signals"], "unfilled signals", 0, len(points)-1)
            if type(paper["terminal_signal_unexecuted"]) is not bool:
                raise JournalError("invalid terminal signal flag")
        return raw
    except (KeyError, TypeError, AttributeError, FeedError, SimulationError,
            InvalidOperation, OverflowError, ValueError) as exc:
        if isinstance(exc, JournalError):
            raise
        raise JournalError("invalid paper journal structure or assumptions") from exc


def load_journal(path):
    try:
        with Path(path).open("rb") as file:
            data = file.read(MAX_JOURNAL_BYTES+1)
        if len(data) > MAX_JOURNAL_BYTES:
            raise JournalError("journal exceeds 2 MB")
        parsed = loads(data)
        return validate_journal(parsed)
    except (OSError, ValueError, UnicodeError) as exc:
        raise JournalError(f"cannot read journal: {exc}") from exc


def journal_summary(raw):
    raw = validate_journal(raw)
    result = raw["paper"]
    return {"symbol":raw["symbol"], "status":raw["status"], "error":raw["error"],
            "strategy":raw["strategy"], "observations":raw["observations"],
            "requested":raw["requested"], "attempted":raw["attempted"],
            "fee_bps":raw["assumptions"]["fee_bps"],
            "virtual_result": None if result is None else {
                key:result[key] for key in ("initial_cash","final_equity","return_pct",
                                           "max_drawdown_pct","total_fees","final_cash","final_units")
            } | {"fills":len(result["fills"])}}
