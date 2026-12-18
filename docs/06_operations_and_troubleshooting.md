# 6. Operations and troubleshooting

## 6.1 Machine

| | |
|---|---|
| Laptop | ASUS, Intel i5-9300H, 8 GB RAM, NVIDIA GTX 1650 4 GB, Windows 11 |
| Python | 3.14 via the `py` launcher (`python` is not on PATH) |
| Shells | Git Bash and PowerShell 5.1 |
| Ollama | local server on `127.0.0.1:11434`, started by the Ollama tray app |

## 6.2 Run times (measured)

| Job | Time | Notes |
|---|---|---|
| Amex stage 2, 191 items, phi4-mini | 2 h 14 min | long texts; ~1.5 h of it on the Power Saver plan |
| Amex stage 3 | 79 s | |
| Stage 4 | < 1 s | no model |
| Golden eval, 50 items | ~20–40 min per model | 6–40 s per item; a looping item takes 2–5 min before it fails |

## 6.3 Power and speed

**Rules:** plugged in, **High Performance** power plan, laptop not asleep.

| Setting | Effect measured |
|---|---|
| Power Saver plan, plugged in (found 17 Dec) | GPU 615 MHz, 16 W |
| High Performance, plugged in | GPU 1,860–1,875 MHz, 36–38 W, 98–100% busy |
| High Performance, **on battery** (18 Dec) | GPU 645 MHz, and the laptop **sleeps after 10 idle minutes** — a sleeping laptop freezes a run |

- Windows 11 greys out *Settings → Power mode* while an old-style plan such as
  Power Saver is active. Switch the plan directly:
  `powercfg /setactive 6fecc5ae-f350-48a5-b669-b472cb895ccf` (High Performance),
  check with `powercfg /getactivescheme`, go back with
  `powercfg /setactive SCHEME_BALANCED`.
- A momentary low GPU clock during a run is normal: about a third of the
  model runs on the CPU and the GPU waits during those phases.
- Closing other apps helps little (Chrome, VS Code use little CPU).

## 6.4 Incidents and fixes

| Date | Symptom | Cause | Fix |
|---|---|---|---|
| 17 Dec | Stage 2 at ~2 min/item | Power Saver plan | High Performance plan (D-064) |
| 17 Dec | CFPB HTTP 403 | custom User-Agent rejected | default Python UA (D-021) |
| 17 Dec | FOS search redirected | wrong parameter `Keywords` | `Keyword` |
| 17 Dec, 18 Dec | Regex broken in written code | shell heredoc / sed turned `\b` into a backspace character | edit with the editor tool; check for `\x08` characters |
| 17 Dec | Excel showed `â€™` for `’` and `Â£` for £ | CSV without BOM | write UTF-8 with BOM (D-075) |
| 17 Dec night | Eval stalled at 15/50 for 12 h | model in a repetition loop and/or laptop asleep on battery | output cap (D-061); stay plugged in (D-079) |
| 18 Dec | Ollama stuck at "Stopping…", no progress | two eval runs competing (a stale overnight run was not stopped before a new one started) | stop all runs, restart Ollama (below); check processes first (D-078) |
| 18 Dec | 18 cached "answers" were connection errors | scorer cached failures | failures never cached (D-074) |
| 18 Dec | qwen3:4b failing on long decisions after ~250 s | loop inside the quote string | quote max 300 chars (D-062) |

## 6.5 Useful commands

```bash
# What is Ollama doing? (model loaded, CPU/GPU split)
ollama ps
# Live generation progress (tokens generated so far for the current answer)
powershell "Get-Content $env:LOCALAPPDATA\Ollama\server.log -Tail 5"
# GPU clock / load / power
nvidia-smi --query-gpu=clocks.sm,utilization.gpu,power.draw --format=csv
# Is a pipeline or eval run already going? (check before starting another)
powershell "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Select ProcessId,CommandLine"
```

**Restart a stuck Ollama** (PowerShell):

```powershell
Get-Process ollama*, llama-server -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Process "$env:LOCALAPPDATA\Programs\Ollama\ollama app.exe"
# wait until this answers:
Invoke-RestMethod http://127.0.0.1:11434/api/version
```

**Resume safely:** stage 2 and the golden eval both save every answer as they
go, so after any crash just run the same command again.

## 6.6 Possible speed-ups not yet applied

- `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0` (user environment
  variables, then restart Ollama) shrink the model's working memory so more of
  it fits on the 4 GB GPU. Output is effectively unchanged. Not applied yet.
- Skip stage 2 entirely when only stage 3 changes — the cache already does this.
