# stocks-race-20261202-bot

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/rardiyansyah001-dotcom/stocks-race-20261202-bot/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/rardiyansyah001-dotcom/stocks-race-20261202-bot/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Dual-mode trading bot for tokenized US stocks (NVDAx, QQQx, SPYx, TSLAx) on Solana: an exact dynamic-programming schedule on the published dev window, and a causal 60-minute momentum engine with a trailing stop for the live 24-hour race. Standard library only, deterministic, no network, no clock.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/bars-replay/v1 on stdin/stdout: it reads one JSON line per minute carrying a 1-minute bar of each asset and answers with buy/sell orders. Grade it locally with the competition kit:

```sh
node cli/makefun.mjs grade-local --kit <kit dir> --bot <this repo> --driver docker
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=45myjzpe&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
