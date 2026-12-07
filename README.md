# drone_trello

Claude flies a Ryze Tello. Based on [this post](https://oleksgorpynich.com/blog/claude-drone).

Status: phases 1 to 6. Driver, video and telemetry are tested on a real Tello. The agent loop, guard and web panel are tested on a fake drone.

## Setup (Windows, D:\trello)

```powershell
cd D:\trello
git clone https://github.com/pesl98/drone_trello .
git checkout phase-1-3
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-depth.txt   # optional: depth guard (large download)
copy .env.example .env   # then fill in your API key(s)
```

## Network

A plain Tello is its own Wi-Fi access point (`TELLO-xxxxxx`) without internet. So:

- **Wi-Fi** -> `TELLO-xxxxxx` (the drone)
- **Ethernet cable** (or phone USB tethering) -> internet (for Claude / OpenRouter)

If websites stop loading once both are connected, Windows is sending internet traffic to the drone.
Give the cable priority (PowerShell as administrator; check names with `Get-NetIPInterface`):

```powershell
Set-NetIPInterface -InterfaceAlias "Ethernet" -InterfaceMetric 10
Set-NetIPInterface -InterfaceAlias "Wi-Fi" -InterfaceMetric 50
```

Close `manual_test.py` and the Tello phone app before using the panel: only one program can talk to the drone.

The first time Python runs, Windows asks to allow it through the firewall.
Allow it on **private and public** networks, or no telemetry or video arrives (UDP 8890 and 11111).

## Test

```powershell
python -m pytest tests                 # no drone needed
python scripts\manual_test.py          # connect, battery, telemetry, one photo in frames\
python scripts\manual_test.py --fly    # plus takeoff, turn 90, land
```

Fly with prop guards, in an open room, nobody nearby.
Ctrl+C lands. A second Ctrl+C stops the motors (the drone drops).

## Web control panel

```powershell
python app.py
```

Open http://127.0.0.1:5000. You get live video, telemetry, manual flight buttons and an AI mission form.

- **Connect fake drone** lets you try everything without hardware (a simulated room with a demo target).
- **Space** lands, **Esc** stops the motors.
- **Dry run** runs the model on live video but never moves the drone. Do this first with the real drone on the table.
- Each mission is logged in `logs\<date-time>\` (frames + `steps.jsonl`).

## Model providers

Pick one in the panel or with `PROVIDER` in `.env`.

| Provider | Setting | Notes |
| --- | --- | --- |
| Claude (default) | `ANTHROPIC_API_KEY` | `claude-opus-5-5`. `EFFORT=low` keeps steps fast |
| OpenRouter | `OPENROUTER_API_KEY` | Any model with vision and tool calling. Check the exact model id on openrouter.ai |
| Ollama (local) | `ollama serve` running | Needs a vision model, e.g. `qwen2.5vl:7b`. Small local models are much weaker pilots |
| mock | nothing | Scripted moves, for testing |

## Safety guard

Every action passes `agent/guard.py` before the drone moves:

- Moves 20 to 100 cm, turns up to 90 degrees, max height 2 m, at least 30 cm above the floor.
- Forward moves need 0.35 m clearance left, measured by the depth model. Without it, forward is capped at 40 cm.
- Back, left and right are capped at 50 cm (the camera can't see that way).
- Under 20% battery the drone lands.
- `report_found` is double-checked (`VERIFY=any`): first the image matcher, and if that can't confirm it, a
  separate model call compares the frame with the reference photo. The matcher works well on flat, textured
  targets (posters, paintings); plain objects like a white statue need the model check.
- Crop the reference photo to the object. Background in the photo (windows, buildings) confuses the matcher.

## Layout

| File | What |
| --- | --- |
| `tello/driver.py` | Commands on UDP 8889, keep-alive, no retries for moves |
| `tello/telemetry.py` | State on UDP 8890 (height, battery, yaw) |
| `tello/video.py` | H.264 on UDP 11111, keeps the newest frame |
| `tello/fake.py` | Fake drone for testing |
| `agent/providers.py` | Claude, OpenRouter, Ollama, mock |
| `agent/mission.py` | The step loop and logging |
| `agent/guard.py`, `agent/depth.py` | Safety checks, depth model |
| `agent/matcher.py` | Verifies the target is in view |
| `app.py`, `web/` | Flask control panel |
| `scripts/manual_test.py` | Hardware check |
| `tests/` | Tests, no drone or API key needed |
