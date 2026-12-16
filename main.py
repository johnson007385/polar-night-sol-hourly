"""Polar-night dual-momentum bot for agent-fun/bars-replay/v1 (hourly Solana bars).

Strategy, in one paragraph: the final window is only 72 hourly bars and every
round trip pays the 10 bps fee, 5 bps modelled slippage and constant-product
price impact against pool depth (roughly 3-15 bps a side at this capital for
the shallower pools), so the bot trades rarely and only with the trend. It
opens with a small equal-weight probe (35% of capital spread over the whole
universe) so it is never fully absent if the window rallies from the first
bar, then every 12 bars it ranks the universe by trailing 18-bar return,
keeps only the symbols whose 18-bar return is positive (absolute momentum),
holds at most the top four of them at up to 95% total exposure (each capped
by the harness weight cap), sells everything else, and sits in cash when
nothing has positive momentum. Sells go out on the rebalance bar and the
buys they fund go out on the next bar, because a sell's proceeds never fund
a buy in the same reply. The probe guarantees at least seven fills and the
first rebalance sells at least three probe positions (four slots, seven
symbols), so the minimum-trades guardrail is met by construction.

Everything is deterministic: decisions depend only on the bars and account
state the harness sends. No clock, no environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# Strategy parameters (fixed; chosen from local trials on the dev window).
PROBE_FRACTION = 0.35      # share of capital in the opening equal-weight probe
FIRST_REBALANCE = 18       # first rebalance, in trading batches from the start
REBALANCE_EVERY = 12       # bars between rebalances
LOOKBACK = 18              # trailing return window, in bars
TOP_K = 4                  # most symbols held after a rebalance
MAX_EXPOSURE = 0.95        # most of equity invested after a rebalance
MAX_SLIPPAGE_BPS = 1000    # wide enough that a volatile next open still fills

# Per-symbol close history (floats; only ratios are used), in batch order.
_history = {}
# Trading batches seen so far (warm-up batches do not count).
_trading_seq = -1
# Target symbols whose buys are due on the next batch (after sells fill).
_pending_target = None


def _record(state):
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        close = state.close(symbol)
        series = _history.setdefault(symbol, [])
        if close is None:
            # No bar yet: repeat the last known close so indexes stay aligned,
            # or a placeholder that the lookback length check will skip.
            series.append(series[-1] if series else 0.0)
        else:
            series.append(float(close))


def _target():
    """Top symbols by trailing LOOKBACK-bar return, positive return only."""
    scored = []
    for symbol, series in _history.items():
        if len(series) <= LOOKBACK or series[-1 - LOOKBACK] <= 0:
            continue
        trailing = series[-1] / series[-1 - LOOKBACK] - 1.0
        if trailing > 0:
            scored.append((trailing, symbol))
    # Best return first; symbol name breaks ties so the order is deterministic
    # regardless of dict iteration order.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [symbol for _, symbol in scored[:TOP_K]]


def _buys(state, target):
    """Buy each target symbol up toward its equal share of MAX_EXPOSURE."""
    if not target:
        return []
    weight = min(
        state.hello["caps"]["max_weight_bps"] / 10000.0,
        MAX_EXPOSURE / len(target),
    )
    # Invariant guard (no behaviour change): the equal-weight plan must stay
    # inside the harness per-symbol cap and the total exposure cap.
    assert len(target) <= TOP_K
    assert weight <= state.hello["caps"]["max_weight_bps"] / 10000.0 + 1e-12
    assert weight * len(target) <= MAX_EXPOSURE + 1e-12
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders = []
    cash = state.cash
    for symbol in target:
        held = state.positions.get(symbol)
        current = state.value(symbol, held.qty) if held else 0
        wanted = int(weight * state.equity)
        add = wanted - current
        # Only top up when meaningfully underweight; small adds would pay the
        # fee, slippage and impact again for almost no extra exposure.
        if add <= max(50 * 10 ** state.hello["capital"]["quote_scale"] // 1,
                      state.equity // 100):
            continue
        add = min(add, state.weight_room(symbol), cash * 99 // 100)
        if add < min_notional:
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": add,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        cash -= add
    return orders


def on_batch(state, batch):
    global _trading_seq, _pending_target
    _record(state)
    if state.warming_up:
        return []
    _trading_seq += 1

    if _trading_seq == 0:
        # Opening probe: equal slices of PROBE_FRACTION of the starting cash
        # over every priced symbol, each inside the weight cap.
        priced = [e["symbol"] for e in state.hello["symbols"]
                  if state.close(e["symbol"]) is not None]
        if not priced:
            return []
        per_symbol = int(PROBE_FRACTION * state.cash) // len(priced)
        per_symbol = min(per_symbol,
                         state.hello["caps"]["max_weight_bps"] * state.equity // 10000)
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        if per_symbol < min_notional:
            return []
        return [{
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": per_symbol,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        } for symbol in priced]

    if _pending_target is not None:
        target = _pending_target
        _pending_target = None
        return _buys(state, target)

    if _trading_seq < FIRST_REBALANCE:
        return []
    if (_trading_seq - FIRST_REBALANCE) % REBALANCE_EVERY != 0:
        return []

    target = _target()
    sells = [{
        "side": "sell",
        "symbol": symbol,
        "qty": holding.qty,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    } for symbol, holding in sorted(state.positions.items())
        if symbol not in target]
    if sells:
        # Buys wait one bar so the sell proceeds are in cash when they go out.
        _pending_target = target
        return sells
    return _buys(state, target)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
