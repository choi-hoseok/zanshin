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
/zanshin:constrain agents keep storing local time where UTC is required
```

It finds the cause of one problem and compares up to three ways to stop it. For each, it counts the past mistakes it would miss and the good work it would block. Then it waits for you to choose and writes down the decision. Give that to shuhari's `/dojo` to build.

```
/zanshin:look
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

The script only reads transcripts on your machine and prints counts and samples. It masks common token formats, but not every secret. When you run `/zanshin:look`, Claude reads that output like any other command output.

Claude Code can change its transcript format in any release. If the script finds nothing to read, it stops with an error.

## License

MIT
