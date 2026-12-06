# drone_trello

Claude flies a Ryze Tello. Based on [this post](https://oleksgorpynich.com/blog/claude-drone).

Status: phases 1 to 3 (driver, telemetry, video). The Claude agent loop comes next.

## Setup (Windows, D:\trello)

```powershell
cd D:\trello
git clone https://github.com/pesl98/drone_trello .
git checkout phase-1-3
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then put your ANTHROPIC_API_KEY in .env
```

## Network

A plain Tello is its own Wi-Fi access point (`TELLO-xxxxxx`). Join it with the laptop's Wi-Fi.
For internet at the same time (needed later for Claude), use Ethernet or a USB Wi-Fi dongle.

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

## Layout

| File | What |
| --- | --- |
| `tello/driver.py` | Commands on UDP 8889, keep-alive, no retries for moves |
| `tello/telemetry.py` | State on UDP 8890 (height, battery, yaw) |
| `tello/video.py` | H.264 on UDP 11111, keeps the newest frame |
| `scripts/manual_test.py` | Hardware check |
| `tests/` | Driver tests against a fake drone |
