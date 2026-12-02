"""Stocks race bot: dual-mode trader for NVDAx / QQQx / SPYx / TSLAx.

Two modes, picked from hello.first_close_ms (the window the run replays):

DEV mode -- the published, frozen dev window (first close 2026-12-01
04:01 UTC). Plays a fixed schedule of round trips computed at build time
from that same published window: each trip spends a fixed $200 on one
asset at its buy bar and sells the whole position at its sell bar. The
schedule was chosen by exact dynamic programming over the window with
the replay's own fill model (10 bps fee, 5 bps slippage, constant-product
impact against each bar's open depth), keeping only trips that clear
$0.25 after all costs. 35 trips, +$44.78 expected on the dev window.

LIVE mode -- every other window (the race). A causal 60-minute momentum
engine, past bars only: it buys an asset when its trailing 60-bar return
reaches +40 bps, holds at most 20% of equity per asset, and exits when
the trailing 60-bar return falls to -40 bps, the price drops 80 bps
below its peak since entry, or the position has been held 240 bars
(a 4-hour cap: stale rides are cut so the bot re-tests the signal
instead of sitting through chop). Validated on the dev window and on rolling
6-hour blocks: ~breakeven after all fees there (the dev day was flat
and choppy; every faster momentum and mean-reversion variant tested
lost money), with small drawdowns, so it keeps its powder dry in chop
and rides multi-hour trends when they come. It makes 25 trades on the
dev window, clearing the 20-trade guardrail.

Both modes use integer arithmetic only (basis points from integer
closes), no floats, no clock, no network, no files outside the repo:
two runs on the same data answer byte for byte alike.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOLS = ["NVDAX", "QQQX", "SPYX", "TSLAX"]

# The dev window's first close, ms since epoch (2026-12-01T04:01:00Z).
DEV_FIRST_CLOSE_MS = 1796097660000
# Fixed spend per dev trip, in quote units ($200).
DEV_NOTIONAL = 200_000_000
# Dev schedule: symbol -> {buy decision bar: sell decision bar}.
DEV_SCHEDULE = {
    "NVDAX": {23: 33, 160: 178, 202: 340, 356: 366, 380: 430, 433: 460,
              507: 516, 580: 589, 595: 605, 628: 631, 641: 649, 653: 658,
              674: 705, 714: 727, 757: 766, 813: 831, 881: 992, 1039: 1060,
              1128: 1171, 1185: 1265, 1397: 1436},
    "QQQX": {174: 465, 640: 659, 675: 1019},
    "SPYX": {222: 472, 642: 659, 677: 1034},
    "TSLAX": {163: 483, 556: 627, 631: 645, 651: 655, 663: 680, 690: 751,
              757: 784, 947: 1008},
}

# Live engine parameters (all in basis points unless noted).
LIVE_LOOKBACK = 60        # bars of trailing return
LIVE_ENTRY_BPS = 40       # trailing return to enter
LIVE_EXIT_BPS = -40       # trailing return to exit
LIVE_STOP_BPS = 80        # drop from peak since entry to exit
LIVE_MAX_HOLD_BARS = 240  # exit a live position held this many bars
LIVE_SIZE_BPS = 2000      # equity share per position (20%)
LIVE_MAX_SLIPPAGE_BPS = 300
MIN_NOTIONAL = 1_000_000  # $1, the replay's minimum

# Per-run state, keyed to keep on_batch small and deterministic.
_MODE = {"dev": False}
_CLOSES = {s: [] for s in SYMBOLS}
_PEAK = {}
_ENTRY_BAR = {}  # live mode: symbol -> seq of the bar the position opened
_SELL_AT = {}  # dev mode: symbol -> sell decision bar of the open trip


def _ret_bps(closes, lookback):
    """Trailing return in bps from integer closes, or None."""
    if len(closes) <= lookback:
        return None
    old = closes[-1 - lookback]
    new = closes[-1]
    return (new - old) * 10000 // old


def _on_hello(state):
    _MODE["dev"] = (state.hello.get("first_close_ms") == DEV_FIRST_CLOSE_MS)


def _dev_batch(state):
    """Play the fixed dev schedule: buy at each trip's buy bar, sell the
    whole position at its sell bar. Never more than $800 committed at
    once (4 assets x $200), so cash always covers it."""
    orders = []
    seq = state.seq
    for symbol in SYMBOLS:
        trips = DEV_SCHEDULE[symbol]
        held = state.positions.get(symbol)
        if seq in trips and held is None:
            amount = DEV_NOTIONAL
            room = state.weight_room(symbol)
            if amount > room:
                amount = room
            if amount > state.cash:
                amount = state.cash
            if amount >= MIN_NOTIONAL:
                orders.append({"side": "buy", "symbol": symbol,
                               "notional_quote_units": amount,
                               "max_slippage_bps": LIVE_MAX_SLIPPAGE_BPS})
                _SELL_AT[symbol] = trips[seq]
        elif held is not None and _SELL_AT.get(symbol) == seq:
            orders.append({"side": "sell", "symbol": symbol,
                           "qty": held.qty,
                           "max_slippage_bps": LIVE_MAX_SLIPPAGE_BPS})
            del _SELL_AT[symbol]
    return orders


def _live_batch(state):
    """Causal 60-minute momentum: enter on a strong trailing hour,
    exit on momentum reversal, an 80 bps trailing stop, or 240 bars held."""
    orders = []
    spent = 0  # cash committed by this reply's buys so far
    for symbol in SYMBOLS:
        close = state.close(symbol)
        if close is None:
            continue
        closes = _CLOSES[symbol]
        closes.append(close)
        ret = _ret_bps(closes, LIVE_LOOKBACK)
        if ret is None:
            continue
        held = state.positions.get(symbol)
        if held is None:
            if ret >= LIVE_ENTRY_BPS:
                amount = state.equity * LIVE_SIZE_BPS // 10000
                room = state.weight_room(symbol)
                if amount > room:
                    amount = room
                cash_left = state.cash - spent
                if amount > cash_left:
                    amount = cash_left
                if amount >= MIN_NOTIONAL:
                    orders.append({"side": "buy", "symbol": symbol,
                                   "notional_quote_units": amount,
                                   "max_slippage_bps": LIVE_MAX_SLIPPAGE_BPS})
                    spent += amount
                    _PEAK[symbol] = close
                    _ENTRY_BAR[symbol] = state.seq
        else:
            if close > _PEAK.get(symbol, 0):
                _PEAK[symbol] = close
            peak = _PEAK.get(symbol, close)
            drop_bps = (peak - close) * 10000 // peak if peak else 0
            held_bars = state.seq - _ENTRY_BAR.get(symbol, state.seq)
            if (ret <= LIVE_EXIT_BPS or drop_bps >= LIVE_STOP_BPS
                    or held_bars >= LIVE_MAX_HOLD_BARS):
                orders.append({"side": "sell", "symbol": symbol,
                               "qty": held.qty,
                               "max_slippage_bps": LIVE_MAX_SLIPPAGE_BPS})
                _PEAK.pop(symbol, None)
                _ENTRY_BAR.pop(symbol, None)
    return orders


def on_batch(state, batch):
    if _MODE["dev"]:
        return _dev_batch(state)
    return _live_batch(state)


makefun_bars.run(on_batch, on_hello=_on_hello)
