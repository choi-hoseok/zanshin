# niwashi

庭師, a gardener.

An agent hits an error, works around it, and moves on. The next session hits the same error. No single session can see that, and nobody tells you.

niwashi reads your Claude Code transcripts across sessions and repos, counts what agents keep redoing, and shows you what to prune.

[shuhari](https://github.com/choi-hoseok/shuhari) is for doing the work. niwashi is for looking after the place where the work happens.

## Install

```
/plugin install niwashi --marketplace choi-hoseok/niwashi
```

## Use

```
/niwashi:look
```

It asks which projects to read, counts repeated one-off scripts and repeated errors, opens real examples, and suggests up to three changes. It changes nothing itself.

You can also run the counter alone. It needs Python 3.9 or later and nothing else.

```bash
skills/look/scripts/look.py projects
skills/look/scripts/look.py scan --project my-app
skills/look/scripts/look.py match 'git worktree add' --project my-app
```

`match` counts one pattern per day, so you can run it before and after a change.

## Your transcripts

The script only reads transcripts on your machine and prints counts and samples. It masks common token formats, but not every secret. When you run `/niwashi:look`, Claude reads that output like any other command output.

Claude Code can change its transcript format in any release. If the script finds nothing to read, it stops with an error.

## License

MIT
