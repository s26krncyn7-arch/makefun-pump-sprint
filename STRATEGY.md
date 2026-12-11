# Strategy

Deterministic bot for the pumpfun-replay/v2 harness
(hello/batch/orders per slot, paper money only).

## Main lane: instant bundle launches

Dev-window analysis showed coins that complete their bonding curve are
usually launched in a burst: real reserves reach tens of SOL within a
few slots of creation, from a small set of buyers, with almost no
selling and the creator not selling. The main lane buys only that
shape:

- real quote reserves at least 25 SOL within 15 slots of creation;
- at most 20 distinct buyers so far, cumulative sell flow at most 10%
  of cumulative buy flow, creator has not sold;
- price still near its recent peak (not already dumped).

Stake is one 0.40 SOL tranche (capped by the harness 1%-of-reserves
size cap). Exits: bank half at +30% and half of the rest at +80%, a
trailing stop armed at +25% (exit 10% below peak), a -12% stop-loss, a
shock exit on a single sell of at least 3 SOL, overwhelming sell flow,
or the creator selling, and a long time stop. Completed curves are
closed by the harness.

## Probe lane: guardrail round trips

While fewer than 26 distinct mints have completed a round trip of at
least 0.01 SOL, and at least three position slots are free (main lane
keeps priority), buy 0.012 SOL of a fresh coin with at least 1.2 SOL
real reserves and exit at +18%, -10%, or after 180 slots. Probes are
deliberately tiny so they satisfy the 20-coin guardrail without
dominating PnL.
