"""Selective survivor bot for the pump.fun six-hour paper sprint.

Only a bot that finishes above holding cash can take a paid place here,
so this one is built to say no. It never touches a young curve: the
first minutes of a pump.fun launch belong to the creator and bundled
wallets, and chasing them means funding their exit. A curve earns a buy
only after it has survived, and only while its tape shows demand that
is broad (many distinct wallets), one-sided (sells are a small share
of buys), and unconcentrated (no wallet and no single print dominates).
Breadth is the one Sybil signal the replay makes cheap.

Risk is capped three ways: each mint is bought at most once, each entry
is a small fraction of the 10 SOL bankroll, and total exposure has a
hard ceiling well under the drawdown guardrail. Exits key off close
value -- what a sell returns after curve and transaction fees -- rather
than mark price, which flatters thin curves. The ladder banks half
early, then trails the remainder tightly: in a contest that pays only
above cash, giving back a winner hurts more than missing the last leg.

The 20-distinct-coin minimum is protected by pacing probes: if the
round-tripped coin count falls behind a schedule reaching the
mid-twenties before the window closes, a tiny buy on a liquid,
never-traded curve is sold again as soon as it lands.

No clock, no randomness, no network; sorted or insertion-ordered
iteration only, so both graded executions agree byte for byte.
Malformed events are skipped individually.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

LAMPORTS = 1_000_000_000
FEE_RATE = 0.0125  # 95 bps protocol + 30 bps creator fallback

# Entry gate: survived curve, broad one-sided demand, honest price.
AGE_FLOOR = 750            # slots since creation before any buy
LOOKBACK = 20              # tape window the signal reads, in slots
FRESH = 6                  # newest slots that must still be net buying
NET_FLOOR_SOL = 3.4        # net inflow over the lookback
FRESH_NET_SOL = 0.35       # net inflow over the newest FRESH slots
PRINT_FLOOR = 7            # buy prints inside the lookback
BUYER_FLOOR = 12           # distinct buying wallets inside the lookback
SELL_SHARE_CAP = 0.40      # sell SOL as a share of buy SOL
PRINT_SHARE_CAP = 0.38     # largest single buy as a share of buy SOL
WALLET_SHARE_CAP = 0.34    # largest single wallet as a share of buy SOL
RISE_BAND = (0.08, 0.80)   # price gain over the lookback must sit inside
HIGH_FRACTION = 0.97       # price within 3% of the lookback high
RESERVE_BAND_SOL = (14.0, 64.0)  # real quote reserves at entry

# Sizing: small, one shot per mint, capped in aggregate.
STAKE_SOL = 0.16
STAKE_STRONG_SOL = 0.20    # when buyer breadth is exceptional
STRONG_BUYERS = 15
STAKE_FLOOR_SOL = 0.13     # below this the order cap makes it pointless
EXPOSURE_CAP_SOL = 1.1
BUY_SLIP_BPS = 900
SELL_SLIP_BPS = 10_000

# Exits, all on close value after fees.
BANK_HALF = 0.35           # sell half at +35%
BANK_ALL = 1.00            # sell everything at +100%
STOP = 0.13                # sell everything below -13%
TRAIL_GAP = 0.15           # after banking half, exit 15% under the peak
FLOW_LOOKBACK = 28
FLOW_DRAIN_SOL = -0.9      # outflow that ends an underwater hold
FLOW_AFTER = 80            # slots held before the flow exit may fire
HOLD_CAP = 800             # time exit, in slots

# Guardrail pacing probes.
COIN_TARGET = 24
PACE_SPAN = 38_000         # slots over which the target ramps in
PROBE_SOL = 0.015
PROBE_RESERVE_SOL = 4.0

RETAIN = LOOKBACK + 40
TAPE_LIMIT = 5000


class CurveTape:
    __slots__ = ("rows", "born")

    def __init__(self, born):
        self.rows = []  # (slot, signed SOL, wallet, price)
        self.born = born


class Position:
    __slots__ = ("since", "basis", "peak", "halved", "probe", "closing")

    def __init__(self, since, basis, probe):
        self.since = since
        self.basis = basis          # lamports of remaining cost
        self.peak = 1.0             # best close-value ratio seen
        self.halved = False
        self.probe = probe
        self.closing = False        # full sell in flight; send no second one


tapes = {}
book = {}            # mint -> Position
ever_bought = set()
coins_done = set()   # mints with a filled buy of at least 0.01 SOL
run_start = None


def get_tape(mint, slot):
    tape = tapes.get(mint)
    if tape is None:
        if len(tapes) >= TAPE_LIMIT:
            for stale in list(tapes):
                if stale not in book:
                    del tapes[stale]
                    break
        tape = CurveTape(slot)
        tapes[mint] = tape
    return tape


def parse_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def ingest(batch, now):
    """Record the batch's trades; return the mints that printed."""
    printed = []
    for event in batch.get("events") or []:
        if not isinstance(event, dict):
            continue
        mint = event.get("mint")
        slot = event.get("slot")
        if not isinstance(mint, str) or not isinstance(slot, int):
            continue
        kind = event.get("event")
        if kind == "CreateEvent":
            tape = get_tape(mint, slot)
            if tape.born is None or slot < tape.born:
                tape.born = slot
            continue
        if kind != "TradeEvent":
            continue
        sol = parse_int(event.get("sol_amount"))
        vq = parse_int(event.get("virtual_quote_reserves"))
        vt = parse_int(event.get("virtual_token_reserves"))
        if sol is None or not vq or not vt:
            continue
        signed = sol / LAMPORTS
        if not event.get("is_buy"):
            signed = -signed
        tape = get_tape(mint, slot)
        tape.rows.append((slot, signed, event.get("user") or "", vq / vt))
        floor = now - RETAIN
        while tape.rows and tape.rows[0][0] < floor:
            tape.rows.pop(0)
        printed.append(mint)
    return printed


def signal(tape, now):
    """Buyer count if the tape passes every gate, else None."""
    edge = now - LOOKBACK
    buys = sells = fresh_net = 0.0
    prints = 0
    biggest = 0.0
    wallets = {}
    first_price = None
    peak_price = 0.0
    last_price = 0.0
    for slot, signed, wallet, price in tape.rows:
        if slot <= edge:
            first_price = price
            continue
        if first_price is None:
            first_price = price
        last_price = price
        peak_price = max(peak_price, price)
        if slot > now - FRESH:
            fresh_net += signed
        if signed > 0:
            buys += signed
            prints += 1
            biggest = max(biggest, signed)
            wallets[wallet] = wallets.get(wallet, 0.0) + signed
        else:
            sells -= signed
    if not first_price or last_price <= 0 or buys <= 0:
        return None
    rise = last_price / first_price - 1.0
    ok = (
        buys - sells >= NET_FLOOR_SOL
        and fresh_net >= FRESH_NET_SOL
        and prints >= PRINT_FLOOR
        and len(wallets) >= BUYER_FLOOR
        and sells <= SELL_SHARE_CAP * buys
        and biggest <= PRINT_SHARE_CAP * buys
        and max(wallets.values()) <= WALLET_SHARE_CAP * buys
        and RISE_BAND[0] <= rise <= RISE_BAND[1]
        and last_price >= HIGH_FRACTION * peak_price
    )
    return len(wallets) if ok else None


def flow_over(tape, now, span):
    edge = now - span
    return sum(signed for slot, signed, _w, _p in tape.rows if slot > edge)


def exit_value_sol(state, mint, tokens, tx_sol):
    curve = state.curves.get(mint)
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    vt = curve.virtual_token_reserves
    gross = curve.virtual_quote_reserves * tokens / (vt + tokens)
    return gross / LAMPORTS * (1.0 - FEE_RATE) - tx_sol


def apply_fills(batch):
    for fill in batch.get("fills") or []:
        if not isinstance(fill, dict):
            continue
        mint = fill.get("mint")
        if str(fill.get("client_id") or "").startswith("_"):
            book.pop(mint, None)  # harness close: completion or flatten
            continue
        if str(fill.get("status") or "") == "rejected":
            pos = book.get(mint)
            if pos is not None and fill.get("side") == "buy":
                del book[mint]
            elif pos is not None and fill.get("side") == "sell":
                pos.closing = False
            continue
        if fill.get("side") == "buy" and mint in book:
            if book[mint].basis >= LAMPORTS // 100:
                coins_done.add(mint)


def sell(mint, tokens):
    return {
        "side": "sell",
        "mint": mint,
        "token_amount": int(tokens),
        "max_slippage_bps": SELL_SLIP_BPS,
    }


def buy(mint, lamports):
    return {
        "side": "buy",
        "mint": mint,
        "quote_lamports": int(lamports),
        "max_slippage_bps": BUY_SLIP_BPS,
    }


def manage_exits(state, now, tx_sol, budget):
    orders = []
    for mint in sorted(book):
        if len(orders) >= budget:
            break
        pos = book[mint]
        holding = state.positions.get(mint)
        if holding is None or pos.closing:
            continue
        if pos.probe:
            orders.append(sell(mint, holding.token_amount))
            pos.closing = True
            continue
        value = exit_value_sol(state, mint, holding.token_amount, tx_sol)
        if value is None or pos.basis <= 0:
            continue
        ratio = value / (pos.basis / LAMPORTS)
        pos.peak = max(pos.peak, ratio)
        age = now - pos.since
        bail = (
            ratio >= 1.0 + BANK_ALL
            or ratio <= 1.0 - STOP
            or age >= HOLD_CAP
            or (pos.halved and ratio <= pos.peak * (1.0 - TRAIL_GAP))
        )
        if not bail and ratio < 1.0 and age >= FLOW_AFTER:
            tape = tapes.get(mint)
            if tape is not None and flow_over(tape, now, FLOW_LOOKBACK) <= FLOW_DRAIN_SOL:
                bail = True
        if bail:
            orders.append(sell(mint, holding.token_amount))
            pos.closing = True
        elif not pos.halved and ratio >= 1.0 + BANK_HALF:
            half = holding.token_amount // 2
            if half > 0:
                orders.append(sell(mint, half))
                pos.halved = True
                pos.basis //= 2
    return orders


def fresh_entries(state, printed, now, tx_sol, budget, free_sol, room):
    ranked = []
    checked = set()
    for mint in printed:
        if mint in checked or mint in ever_bought or mint in book:
            continue
        checked.add(mint)
        curve = state.curves.get(mint)
        tape = tapes.get(mint)
        if curve is None or tape is None or curve.complete:
            continue
        born = curve.created_slot if curve.created_slot is not None else tape.born
        if born is None or now - born < AGE_FLOOR:
            continue
        reserve = curve.real_quote_reserves / LAMPORTS
        if not RESERVE_BAND_SOL[0] <= reserve <= RESERVE_BAND_SOL[1]:
            continue
        buyers = signal(tape, now)
        if buyers is not None:
            ranked.append((-buyers, mint))
    ranked.sort()

    exposure = sum(p.basis for p in book.values()) / LAMPORTS
    orders = []
    for neg_buyers, mint in ranked:
        if len(orders) >= budget or room <= 0:
            break
        want = STAKE_STRONG_SOL if -neg_buyers >= STRONG_BUYERS else STAKE_SOL
        size = min(want, state.max_buy_lamports(mint) / LAMPORTS)
        if size < STAKE_FLOOR_SOL:
            continue
        if exposure + size > EXPOSURE_CAP_SOL or free_sol < size + tx_sol:
            continue
        lamports = int(size * LAMPORTS)
        orders.append(buy(mint, lamports))
        book[mint] = Position(now, lamports, probe=False)
        ever_bought.add(mint)
        exposure += size
        free_sol -= size + tx_sol
        room -= 1
    return orders, free_sol, room


def pacing_probe(state, now, tx_sol, free_sol, room):
    if room <= 0 or free_sol < PROBE_SOL + tx_sol:
        return None
    due = int(COIN_TARGET * min(1.0, (now - run_start) / PACE_SPAN))
    if len(coins_done) + len(book) >= due:
        return None
    lamports = int(PROBE_SOL * LAMPORTS)
    best = None  # (reserve, mint): the deepest curve makes the cheapest probe
    for mint, curve in state.curves.items():
        if mint in ever_bought or mint in book or curve.complete:
            continue
        tape = tapes.get(mint)
        if tape is not None and flow_over(tape, now, LOOKBACK) > 1.0:
            continue  # a live candidate; do not spend its one shot on a probe
        reserve = curve.real_quote_reserves
        if reserve / LAMPORTS < PROBE_RESERVE_SOL:
            continue
        if state.max_buy_lamports(mint) < lamports:
            continue
        if best is None or (reserve, mint) > best:
            best = (reserve, mint)
    if best is None:
        return None
    mint = best[1]
    book[mint] = Position(now, lamports, probe=True)
    ever_bought.add(mint)
    return buy(mint, lamports)


def on_batch(state, batch):
    global run_start
    now = batch["slot"]
    if run_start is None:
        run_start = now
    apply_fills(batch)
    pending_mints = {p.order["mint"] for p in state.pending.values()}
    for mint in list(book):
        if mint not in state.positions and mint not in pending_mints:
            if now - book[mint].since > 40:
                del book[mint]
    printed = ingest(batch, now)
    tx_sol = state.tx_fee_lamports() / LAMPORTS
    cap = state.hello["caps"]["max_orders_per_batch"]

    orders = manage_exits(state, now, tx_sol, cap)
    room = state.hello["caps"]["max_open_positions"] - state.committed_position_count()
    free_sol = state.free_cash_lamports() / LAMPORTS
    fresh, free_sol, room = fresh_entries(
        state, printed, now, tx_sol, cap - len(orders), free_sol, room
    )
    orders.extend(fresh)
    if len(orders) < cap:
        probe = pacing_probe(state, now, tx_sol, free_sol, room)
        if probe is not None:
            orders.append(probe)
    return orders[:cap]


if __name__ == "__main__":
    makefun_bot.run(on_batch)
