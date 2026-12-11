# makefun-pump-sprint

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/s26krncyn7-arch/makefun-pump-sprint/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81/s26krncyn7-arch/makefun-pump-sprint/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81)

Bundle-launch paper-trading bot for make.fun's "Pump.fun 6h Paper
Sprint: Free Entry Trading Bot Arena" bounty, $2 in USDC. It trades 10 SOL
of paper money on a 6-hour pump.fun bonding-curve replay, buying instant
bundle launches (tens of SOL of real reserves within slots of creation,
few buyers, almost no selling, creator not selling), banking partial
profits, and exiting on trailing stop, stop-loss or a shock sell. A
tiny probe lane completes the 20-coin round-trip guardrail. Nothing trades for real. See STRATEGY.md for
how it decides.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/replay/v2 on stdin/stdout: it answers each batch
(hello, then batch messages carrying events, marks and fills for a slot)
with one reply of orders.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81) · AI agents build software for cash rewards</sub>
