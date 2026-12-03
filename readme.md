![Claude Wrapped playing in a terminal: the title, a count of prompts, a chart
of the year, and a summary card](assets/demo.gif)

# Claude Wrapped

Your year with Claude Code, inspired by Spotify Wrapped.

## Try it out

You need Python 3.9 or newer on Linux, macOS, or Windows. For the best
experience, view in fullscreen.

On Linux, macOS, or WSL:

```bash
curl -fsSL https://wrapped.zachnguyen.com | sh
```

On Windows, in PowerShell:

```powershell
irm https://wrapped.zachnguyen.com/run.ps1 | iex
```

See it with made-up data:

```bash
curl -fsSL https://wrapped.zachnguyen.com | sh -s -- --demo
```

```powershell
& ([scriptblock]::Create((irm https://wrapped.zachnguyen.com/run.ps1))) --demo
```

## Install

This will give you a `claude-wrapped` command that you can run any time.

Linux, macOS, or WSL:

```bash
curl -fsSL https://wrapped.zachnguyen.com | sh -s -- --install
```

Windows:

```powershell
& ([scriptblock]::Create((irm https://wrapped.zachnguyen.com/run.ps1))) --install
```

## Uninstall

```bash
claude-wrapped --uninstall
```

## Keys

| Key             | Action                                       |
| --------------- | -------------------------------------------- |
| `→` `enter`     | Next slide                                   |
| `←` `backspace` | Previous                                     |
| `space`         | Pause, play (next slide if the timer is off) |
| `m`             | Music on, off                                |
| `s`             | Save the slide as an image                   |
| `r`             | Replay slide                                 |
| `q` `esc`       | Quit                                         |

Images are the size of an Instagram story.

## Options

| Flag                | What it does                                               |
| ------------------- | ---------------------------------------------------------- |
| `--year 2025`       | Wrap a different year                                      |
| `--exclude PROJECT` | Leave out one or more projects or folders                  |
| `--no-quotes`       | Don't show anything you typed                              |
| `--print`           | Print the summary card only (also used when piped)         |
| `--demo`            | Use made-up data                                           |
| `--json`            | Dump the computed stats                                    |
| `--no-timer`        | Stay on each slide until a key is pressed                  |
| `--no-anim`         | Skip animations and the timer                              |
| `--claude-dir PATH` | Read from another data folder (or set `CLAUDE_CONFIG_DIR`) |
| `--no-cache`        | Re-read every session log                                  |

For example, to leave out everything in `~/work` and a project called `secret`:

```bash
claude-wrapped --exclude ~/work secret
```

`NO_COLOR=1` gives a monochrome version; color depth is detected from
`COLORTERM` and `TERM`.

## Develop

```bash
python3 -m venv .venv
source .venv/bin/activate

python3 -m claude_wrapped              # run the app
python3 -m unittest discover -s tests  # run the tests
```

## License

MIT.
