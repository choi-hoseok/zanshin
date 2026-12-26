# zanshin

残心, the mind that stays after the arrow is gone.

**release the arrow, watch where it lands, then aim again.**

[shuhari](https://github.com/choi-hoseok/shuhari) is for doing the work. zanshin is for looking back on it, across sessions and repos, so the next one goes better.

This is an early draft. What it does will change.

## Install

```
/plugin install zanshin --marketplace choi-hoseok/zanshin
```

To try a local copy:

```bash
claude --plugin-dir ./zanshin
```

## Use

```
/zanshin:collect
```

It reads the Claude Code session records on your computer for the current folder, counts failures with a script, and suggests up to three problems to look at. It stores nothing, and the same command gives the same list again. It needs Python 3.9 or later. It masks common token formats in what it prints, but not every secret.

It finds only some failures today. What it looks for will change.

```
/zanshin:collect what did this week cost?
```

It adds up the tokens at list price and splits them by message, subagent, kind of token, skill, tool, model, effort, context size, or day. The dollars are an estimate, not your bill. Claude Code deletes session records after 30 days unless you change `cleanupPeriodDays`, so older work is gone.

```
/zanshin:constrain agents keep storing local time where UTC is required
```

It finds the cause of one problem and compares up to three ways to stop it. For each, it counts the past mistakes it would miss and the good work it would block. Then it waits for you to choose and writes down the decision. It changes nothing itself.

## License

MIT
