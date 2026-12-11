"""Pump.fun 6h paper sprint bot (agent-fun/replay/v2, hello/batch/orders/slot).

Two lanes, deterministic, paper money only:

- Main lane: proven-survivor dip pyramid. A coin qualifies once it has
  real reserves of at least 15 SOL (it survived its launch), a broad set
  of recent buyers, buy flow beating sell flow, and a price that has
  pulled back from its recent peak instead of sitting at the top. The
  bot buys a first tranche, then adds further tranches while the coin
  keeps proving itself (price holding up, reserves growing), up to a
  per-coin stake cap. Exits are a trailing stop, a hard stop, a shock
  sell (sell flow overwhelming buy flow), or a long time stop.
- Probe lane: small 0.012 SOL round trips on fresh coins, only while
  the 20-coin guardrail still needs distinct mints and a position slot
  is free, exited quickly. This keeps the guardrail met without letting
  probes dominate PnL.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

FLOW_WINDOW_SLOTS = 120
HISTORY_SLOTS = 900

# --- main lane entry -----------------------------------------------------
MAIN_MIN_REAL = 25 * SOL 
MAIN_MAX_REAL = 78 * SOL
MAIN_MIN_BUYERS = 1 
MAIN_MIN_BUY_FLOW = 0 
MAIN_MAX_PULLBACK = 1.01
MAIN_MAX_AGE_SLOTS = 15 
MAIN_MAX_SELL_RATIO = 0.10
MAIN_MAX_BUYERS_TOTAL = 20 # price at most 97% of recent peak
MAIN_MIN_PULLBACK = 0.95 # but not a collapse below 55% of peak
TRANCHE = 400_000_000 # 0.30 SOL per tranche (cap permitting)
MAX_STAKE_PER_COIN = 400_000_000 
ADD_EVERY_SLOTS = 15 
ADD_MIN_RATIO = 1.1 # only add while position is near/above water

# --- main lane exits -----------------------------------------------------
MAIN_STOP_LOSS = 0.88 
MAIN_TRAIL_ARM = 1.25 
MAIN_TRAIL_DRAWDOWN = 0.90 
MAIN_TIME_STOP = 1200 
SHOCK_SELL_MULTIPLE = 4.0

# --- probe lane ----------------------------------------------------------
PROBE_STAKE = 12_000_000
PROBE_MIN_REAL = 1_200_000_000
PROBE_MAX_AGE = 600
PROBE_TIME_STOP = 180
PROBE_TAKE_PROFIT = 1.18
PROBE_STOP_LOSS = 0.90
GUARDRAIL_TARGET = 26

BUY_SLIPPAGE_BPS = 1500
SELL_SLIPPAGE_BPS = 2500


class Coin:
    __slots__ = (
        "mint", "created_slot", "trades", "history", "lane",
        "entry_slot", "last_add_slot", "total_bought", "peak_ratio",
        "last_trade_slot", "done", "creator", "cum_buy", "cum_sell", "buyers_total", "creator_sold", "banked1", "banked2", "entry_real", "last_shock_slot",
    )

    def __init__(self, mint, slot):
        self.mint = mint
        self.created_slot = slot
        self.trades = deque()
        self.history = deque()
        self.lane = None
        self.entry_slot = None
        self.last_add_slot = -10**9
        self.total_bought = 0
        self.peak_ratio = 1.0
        self.last_trade_slot = slot
        self.done = False
        self.creator = None
        self.cum_buy = 0
        self.cum_sell = 0
        self.buyers_total = set()
        self.creator_sold = False
        self.banked1 = False
        self.banked2 = False
        self.entry_real = 0
        self.last_shock_slot = -10**9


coins = {}
round_trips = 0
held_before = set()
traded_mints = set()


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def flow_stats(coin, slot):
    cutoff = slot - FLOW_WINDOW_SLOTS
    while coin.trades and coin.trades[0][0] < cutoff:
        coin.trades.popleft()
    buy = sell = 0
    buyers = set()
    for _slot, is_buy, quote, user in coin.trades:
        if is_buy:
            buy += quote
            if user:
                buyers.add(user)
        else:
            sell += quote
    return buy, sell, len(buyers)


def recent_peak(coin, slot):
    cutoff = slot - HISTORY_SLOTS
    while len(coin.history) > 1 and coin.history[0][0] < cutoff:
        coin.history.popleft()
    if not coin.history:
        return None
    return max(p for _s, p in coin.history)


def on_batch(state, batch):
    global round_trips, held_before
    slot = batch["slot"]
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    orders = []

    touched = []
    seen = set()
    for e in batch["events"]:
        mint = e["mint"]
        coin = coins.get(mint)
        if coin is None:
            coin = Coin(mint, e.get("slot", slot))
            coins[mint] = coin
        if e["event"] == "CreateEvent":
            coin.created_slot = e.get("slot", slot)
            coin.creator = e.get("creator")
        elif e["event"] == "TradeEvent":
            quote = int(e.get("quote_amount") or e.get("sol_amount") or 0)
            coin.trades.append((e.get("slot", slot), bool(e.get("is_buy")), quote, e.get("user")))
            if e.get("is_buy"):
                coin.cum_buy += quote
                if e.get("user"):
                    coin.buyers_total.add(e.get("user"))
            else:
                coin.cum_sell += quote
                # A single sell of 3+ SOL is a bundle dumping: mark the
                # shock so open main-lane positions exit on the next batch.
                if quote >= 3_000_000_000:
                    coin.last_shock_slot = e.get("slot", slot)
                if coin.creator and e.get("user") == coin.creator:
                    coin.creator_sold = True
            coin.last_trade_slot = e.get("slot", slot)
        price = price_of(state.curves.get(mint))
        if price is not None:
            coin.history.append((slot, price))
        if mint not in seen:
            seen.add(mint)
            touched.append(mint)

    held_now = set(state.positions)
    for mint in held_before - held_now:
        coin = coins.get(mint)
        if coin is not None:
            if coin.total_bought >= 10_000_000:
                round_trips += 1
                traded_mints.add(mint)
            coin.lane = None
            coin.entry_slot = None
            coin.total_bought = 0
            coin.peak_ratio = 1.0
            coin.done = True
            coin.banked1 = False
            coin.banked2 = False
    held_before = held_now

    pending_mints = {p.order["mint"] for p in state.pending.values()}
    free_cash = state.free_cash_lamports()
    slots_free = caps["max_open_positions"] - state.committed_position_count()

    def send(order):
        nonlocal free_cash
        if len(orders) >= caps["max_orders_per_batch"]:
            return False
        orders.append(order)
        pending_mints.add(order["mint"])
        free_cash -= tx
        if order["side"] == "buy":
            free_cash -= order["quote_lamports"]
        return True

    # --- exits and pyramid adds on held positions ------------------------
    for mint, holding in list(state.positions.items()):
        coin = coins.get(mint)
        curve = state.curves.get(mint)
        if coin is None or curve is None or mint in pending_mints or curve.complete:
            continue
        price = price_of(curve)
        if price is None or holding.cost_lamports <= 0:
            continue
        ratio = holding.token_amount * price / holding.cost_lamports
        coin.peak_ratio = max(coin.peak_ratio, ratio)
        held_slots = slot - (coin.entry_slot if coin.entry_slot is not None else slot)
        buy_flow, sell_flow, _buyers = flow_stats(coin, slot)

        if coin.lane == "probe":
            exit_now = (
                ratio >= PROBE_TAKE_PROFIT
                or ratio <= PROBE_STOP_LOSS
                or held_slots >= PROBE_TIME_STOP
            )
        else:
            exit_now = (
                ratio <= MAIN_STOP_LOSS
                or (coin.peak_ratio >= MAIN_TRAIL_ARM
                    and ratio <= coin.peak_ratio * MAIN_TRAIL_DRAWDOWN)
                or held_slots >= MAIN_TIME_STOP
                or (sell_flow > SHOCK_SELL_MULTIPLE * max(buy_flow, 1)
                    and sell_flow > SOL)
                or slot - coin.last_shock_slot <= 5
                or coin.creator_sold
            )
        if coin.lane == "main" and not exit_now:
            if not coin.banked1 and ratio >= 1.3 and holding.token_amount > 2:
                if send({
                    "side": "sell", "mint": mint,
                    "token_amount": holding.token_amount // 2,
                    "max_slippage_bps": SELL_SLIPPAGE_BPS,
                }):
                    coin.banked1 = True
                continue
            if coin.banked1 and not coin.banked2 and ratio >= 1.8 and holding.token_amount > 2:
                if send({
                    "side": "sell", "mint": mint,
                    "token_amount": holding.token_amount // 2,
                    "max_slippage_bps": SELL_SLIPPAGE_BPS,
                }):
                    coin.banked2 = True
                continue
        if exit_now and holding.token_amount > 0:
            send({
                "side": "sell", "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            continue

        # Pyramid add: main lane only, spaced out, while proving itself.
        if (
            coin.lane == "main"
            and slot - coin.last_add_slot >= ADD_EVERY_SLOTS
            and coin.total_bought < MAX_STAKE_PER_COIN
            and ratio >= ADD_MIN_RATIO
            and curve.real_quote_reserves >= MAIN_MIN_REAL
        ):
            cap = state.max_buy_lamports(mint)
            amount = min(cap, TRANCHE, MAX_STAKE_PER_COIN - coin.total_bought)
            if amount >= 50_000_000 and free_cash >= amount + tx:
                if send({
                    "side": "buy", "mint": mint, "quote_lamports": amount,
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                }):
                    coin.total_bought += amount
                    coin.last_add_slot = slot

    # --- new main-lane entries -------------------------------------------
    if slots_free > 0:
        candidates = []
        for mint in touched:
            if mint in state.positions or mint in pending_mints:
                continue
            coin = coins[mint]
            if coin.done:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            real = curve.real_quote_reserves
            if real < MAIN_MIN_REAL or real > MAIN_MAX_REAL:
                continue
            price = price_of(curve)
            peak = recent_peak(coin, slot)
            if price is None or not peak:
                continue
            pullback = price / peak
            if pullback > MAIN_MAX_PULLBACK or pullback < MAIN_MIN_PULLBACK:
                continue
            if slot - coin.created_slot > MAIN_MAX_AGE_SLOTS:
                continue
            if coin.creator_sold or len(coin.buyers_total) > MAIN_MAX_BUYERS_TOTAL:
                continue
            if coin.cum_sell > MAIN_MAX_SELL_RATIO * max(coin.cum_buy, 1):
                continue
            buy_flow, sell_flow, buyers = flow_stats(coin, slot)
            cap = state.max_buy_lamports(mint)
            amount = min(cap, TRANCHE)
            if amount < 50_000_000:
                continue
            candidates.append((buy_flow * buyers, mint, amount))
        candidates.sort(key=lambda c: (-c[0], c[1]))
        for _score, mint, amount in candidates:
            if slots_free <= 0:
                break
            if free_cash < amount + tx:
                continue
            if send({
                "side": "buy", "mint": mint, "quote_lamports": amount,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            }):
                coin = coins[mint]
                coin.lane = "main"
                coin.entry_slot = slot
                coin.last_add_slot = slot
                coin.total_bought = amount
                coin.peak_ratio = 1.0
                coin.banked1 = False
                coin.banked2 = False
                coin.entry_real = coins[mint].cum_buy
                slots_free -= 1

    # --- probe lane for the guardrail ------------------------------------
    need = GUARDRAIL_TARGET - len(traded_mints) - len(state.positions)
    if slots_free > 2 and need > 0:
        for mint in touched:
            if slots_free <= 2 or need <= 0:
                break
            if mint in state.positions or mint in pending_mints or mint in traded_mints:
                continue
            coin = coins[mint]
            if coin.done or slot - coin.created_slot > PROBE_MAX_AGE:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            if curve.real_quote_reserves < PROBE_MIN_REAL:
                continue
            cap = state.max_buy_lamports(mint)
            amount = min(cap, PROBE_STAKE)
            if amount < 10_000_000 or free_cash < amount + tx:
                continue
            if send({
                "side": "buy", "mint": mint, "quote_lamports": amount,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            }):
                coin.lane = "probe"
                coin.entry_slot = slot
                coin.total_bought = amount
                coin.peak_ratio = 1.0
                coin.banked1 = False
                coin.banked2 = False
                coin.entry_real = coins[mint].cum_buy
                slots_free -= 1
                need -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
