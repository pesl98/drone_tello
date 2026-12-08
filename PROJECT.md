# Claude flies a Tello drone

Project write-up, December 2026. Repo: `pesl98/drone_trello`, branch `phase-1-3`.

## Goal

Recreate [Oleks Gorpynich's experiment](https://oleksgorpynich.com/blog/claude-drone): a large language model
flies a cheap DJI/Ryze Tello drone, using only the camera image, to find an object in a room and centre it.
The model never sends raw commands. It calls tools, and a harness checks each call for safety before the
drone moves.

## What we did

| Step | Result |
| --- | --- |
| Plan | 7-phase plan, based on the blog post (the author published no code) |
| Driver | Python UDP driver for the Tello SDK: commands (8889), telemetry (8890), H.264 video (11111) |
| Hardware test | `scripts/manual_test.py`: take off, turn, take photos, land. Worked first time on Peter's Tello |
| Agent loop | Each step: newest frame + telemetry + short step history -> model -> one tool call -> safety guard -> drone |
| Model providers | Swappable: Claude (Anthropic API), OpenRouter, Ollama (local), mock |
| Safety guard | Limits on every move, optional depth model (Depth Anything V2) for forward clearance |
| "Found" check | Image matcher, plus a second, independent model check of the claim |
| Control panel | Flask web app: live video, telemetry, manual flight, mission form, dry run, step log with frames |
| Real flights | Two AI missions on 7 Dec 2026 (see Results) |

Problems solved on the way: the laptop needs two networks (drone Wi-Fi plus a cable for internet); the Tello
sends binary status packets on the command port, which broke the first connect; Windows reports an unreachable
drone as `WinError 10054`; a failed connect left UDP ports locked.

## Results

Two missions, flown for real with Claude (`claude-opus-5-5`, effort `low`):

1. **"Find the picture" (no reference photo), 23 steps.** Claude scanned the room in 45 degree turns, completed
   a full turn, moved sideways, then found a framed race-car picture and climbed to frame it.
2. **"Find this bust" (reference photo of a white statue on a windowsill), 30 steps.** Claude recognised the
   bust in the first frames and kept it in view the whole flight. By step 30 it was almost centred.

What worked:

- Recognition and reasoning were good. Claude correctly described what it saw and why it chose each action.
- Model time was 1.5 to 4 seconds per step, about 2.5 s on average. A full step took about 4 s. The blog
  reported about 9 s.
- The guard and logging worked. Every step is saved with its frame in `logs/`.

What did not work (fixed, not yet re-flown):

- **Overshooting:** it turned +30 and -30 degrees back and forth around a target that was about 15 degrees off.
  Fix: centring rules in the prompt (small turns near the centre) and waiting for a fresh frame after each move.
- **No "found":** the feature matcher matched the background (window, buildings) of the reference photo instead
  of the plain white bust, and Claude waited for it. Fix: Claude reports "found" itself; a second model call
  confirms it when the matcher can't.

## How it works

```
 camera frame (UDP 11111) --> newest-frame decoder --+--> model provider --> one tool call
 telemetry    (UDP 8890)  --> height, battery, yaw --+         |
                                                               v
                         drone <-- driver (UDP 8889) <-- safety guard (limits, depth)
```

- **Tools the model can call:** `takeoff`, `move(direction, cm)`, `rotate(degrees)`, `hover`,
  `report_found(note)`, `give_up(reason)`, `land`.
- **Stateless steps:** every request carries the goal, telemetry, the last 10 steps as text and the current
  frame (640 px JPEG). This keeps requests small and works the same with every provider.
- **Safety guard (`agent/guard.py`):** moves 20 to 100 cm, turns up to 90 degrees, max 2 m high, at least
  30 cm above the floor, land under 20% battery. Forward moves need 0.35 m clearance (depth model), otherwise
  they are capped at 40 cm. Sideways and back moves are capped at 50 cm, because the camera can't see that way.
- **Move commands are never retried** (not safe to repeat). Queries are retried.
- **Keep-alive:** a status query every 5 s, because the Tello lands itself after 15 s without commands.
- **Panel:** Space lands, Esc stops the motors. Dry run uses live video but never moves the drone.

## Hardware limits (Ryze Tello)

| Limit | Effect |
| --- | --- |
| One fixed forward camera, no gimbal | Can't look down or sideways; must turn the whole drone to scan |
| No obstacle sensors | All collision safety comes from guessing depth from one image |
| 720p video over Wi-Fi with lag and artefacts | Decisions use slightly old, blurry frames |
| Drone is its own Wi-Fi access point (plain Tello) | Laptop needs a second network for internet |
| About 10 min flight time per battery, 80 g airframe | Short missions; drifts in drafts; heating vents can push it |
| Position only by downward sensor, no GPS | Drifts over time; moves are approximate (a "50 cm" move isn't exact) |
| Coarse commands (min 20 cm, step-by-step) | Fine centring is slow; no smooth tracking |
| Closed firmware, SDK 1.3 | No access to raw sensors; binary packets mixed into the text channel |

## Next project: the same concept on a DJI RoboMaster S1

The RoboMaster S1 is a ground robot with mecanum wheels (moves in any direction), a 2-axis gimbal with a
camera, a gel-bead and infrared blaster, hit sensors, and on-board vision (lines, markers, people, gestures).

**Why it fits well**

- Ground robot: no crashes from the air, longer runs, and no hovering drift.
- Gimbal: the camera can look around without moving the robot, so scanning and centring are much easier.
- Better sensors: wheel odometry, IMU, armour hit sensors, built-in detection of markers and people.
- The same harness design carries over: newest frame -> model -> tool call -> guard -> robot.

**The catch: SDK access.** DJI's official [Plaintext SDK](https://robomaster-dev.readthedocs.io/en/latest/text_sdk/intro.html)
(TCP port 40923, video and push streams, the `robomaster` Python package) is officially for the
**RoboMaster EP**. On the S1 it has to be [unlocked with a community hack](https://github-wiki-see.page/m/HU-ICT-LAB/RobotWars/wiki/Enabeling-the-API-on-S1)
that uses the app's Python sandbox to enable ADB and install the EP's SDK files. It can void the warranty
and a firmware update could block it. Connection options are in DJI's
[access methods page](https://robomaster-dev.readthedocs.io/en/latest/text_sdk/connection.html):
Wi-Fi direct (192.168.2.1), USB (192.168.42.2) or the robot joining your home network, which also solves
the two-network problem.

**Suggested plan**

1. Unlock the SDK on the S1 (or use an EP Core) and confirm the text SDK: `command;`, chassis, gimbal, video.
2. Write `robomaster/driver.py` with the same interface style as `tello/driver.py`, plus a fake robot for tests.
3. New tools: `drive(x, y, cm)`, `turn(degrees)`, `gimbal(pitch, yaw)`, `look_around`, `report_found`,
   later `follow(target)` and `fire` (off by default).
4. Guard for a ground robot: speed limit, stop on hit sensor, depth check before driving forward,
   no blaster unless enabled.
5. Missions: find and centre an object, patrol a route, follow a person, find a vision marker.
   Add voice (below) once driving works.
6. Reuse the panel, providers, logging and verification unchanged.


**Voice: talk to the robot, and it talks back**

The S1 has a speaker and its camera has a microphone, so missions can be spoken instead of typed.

- **Listen:** the SDK has an audio stream, and the EP Python SDK can record it
  (`ep_camera.record_audio(save_file, seconds, sample_rate)`, see
  [Getting started (EP)](https://robomaster-dev.readthedocs.io/en/latest/python_sdk/beginner_ep.html)).
  Turn speech into text on the laptop (for example Whisper locally, or a speech-to-text API), then hand the text
  to the agent as the goal: "go find the red car", "stop", "come back".
- **Talk back:** turn Claude's short reasoning or result into speech on the laptop (text-to-speech), and play the
  WAV file on the robot's speaker. The EP Python SDK has audio playback, but check it works on an unlocked S1.
  If it doesn't, play it on the laptop speaker instead.
- **Safety words:** "stop" and "freeze" are handled by the harness directly, without waiting for the model.
- **New tools:** `say(text)` for the model, plus a `listen` step between missions.

**Fun things to try**

Safety first for the blaster: everyone in the room wears eye protection (glasses or goggles), only shoot at
objects, never at people or pets, keep a clear backstop behind the targets, and keep `fire` switched off in
the guard until a mission really needs it. The infrared beam is the safe option indoors: it scores hits
without firing gel beads.

1. **Toy soldier hunt:** set up plastic model soldiers around the room. Claude searches, counts them, aims with
   the gimbal, says "target acquired", and fires the infrared beam (or gel beads, with eye protection on).
   Score: soldiers found and hit per minute.
2. **Hide and seek:** hide a toy, say "find the dinosaur", and Claude searches the room and reports where it is.
3. **Guard dog:** the robot watches a doorway and says "Who goes there?" when a person walks in.
4. **Tour guide:** Claude drives round the room and describes what it sees, out loud.
5. **Treasure map:** put RoboMaster vision markers around the house as clues. Each marker tells Claude where to
   go next.
6. **Follow me:** the robot follows you around and keeps you centred with the gimbal.
7. **Sock patrol:** find socks and other things lying on the floor, and report a "tidy-up list".
8. **Laser tag:** two S1 robots, two Claude players, infrared hits only. The built-in hit sensors keep score.
9. **Drone + robot team:** the Tello flies up and spots a target, and the S1 drives to it.
10. **Obstacle course:** build a course with books and boxes. Claude must reach a goal without touching anything.
11. **Simon says:** you say commands ("turn left", "shoot the blue soldier") and Claude only obeys when you say
    "Simon says".
12. **Commentator:** Claude commentates its own mission like a sports reporter, out loud.

**Expected gains over the Tello:** gimbal for centring, no flight-time limit of 10 minutes, safer testing,
built-in vision as a second opinion.

### Progress so far (8 December 2026)

The S1 is unlocked and under SDK control from the PC. Confirmed on the real robot (firmware `00.06.0521`):

- **SDK link over USB.** The `robomaster` Python SDK connects over RNDIS (robot `192.168.42.2`, PC
  `192.168.42.3`). Serial and firmware version read back.
- **Camera.** Live 1280x720 frames to the PC.
- **Gimbal.** Relative pitch/yaw moves and recenter.
- **Telemetry.** Battery, attitude and chassis-position push streams.
- **Code.** A new `s1/` package parallel to `tello/`: `driver.py`, `telemetry.py`, `video.py` and a
  hardware-free `fake.py`, with `scripts/manual_test_s1.py` (the first hardware test) and
  `tests/test_fake_s1.py` (7 passing). It is named `s1`, not `robomaster`, so it does not shadow the pip SDK.

Two fixes were needed and are worth recording:

- **Bringing up the SDK on `00.06.0521`.** The community hack's `patch.sh` relaunches the DJI services with
  init's `start`/`stop`, which this firmware's shell lacks, so the SDK port never opened. The services do
  start through init's property channel instead, over root adb:
  `setprop ctl.start dji_sys; setprop ctl.start dji_hdvt_uav; setprop ctl.start dji_vision`.
  Launching the daemons bare from the shell does not work.
- **An SDK bug.** `robomaster` 0.1.1.68 compares the connection type with `is`, so a non-interned string
  (e.g. one from `sys.argv`) matches no branch and crashes the connect with `UnboundLocalError: proxy_addr`.
  `s1/driver.py` maps the type to the SDK's own constants to avoid it.

### Do we have full control? Not yet — current limitations

Confirmed: SDK connection, camera, gimbal, telemetry. **Not yet exercised or confirmed on hardware:**

- **Driving (chassis wheels).** `drive` / `turn` are written but have never run on the real robot.
- **Blaster.** Never fired; kept disabled in the driver (`fire_enabled=False`).
- **Audio.** Playing sounds on the speaker and recording the camera mic are untested on this unlocked S1.
- **Other SDK modules** (LEDs, vision/marker detection, armour hit sensors) are available but untried here.

Setup is manual and does not survive a power-cycle:

- **USB only so far.** The robot was in USB mode; AP (join `RMS1-...`) and STA (home Wi-Fi) are untested from this PC.
- **No DHCP on the USB link.** The PC's USB adapter must be set by hand to a static `192.168.42.3/24` (needs admin).
- **The unlock resets on reboot.** After each power-off the bind-mounts and services must be re-applied
  (re-run the hack, then the `setprop ctl.start` lines) before the SDK works again.
- **Battery runs down fast** and was at 6%; keep it on charge between sessions.

### Getting control of the S1: unlock and connection options

**1. Unlock the SDK (what we did).** The S1 ships with the SDK switched off. On firmware `00.06.0521`:

- Get root adb through the community hack (the RoboMaster app's Python sandbox escape).
- Bind-mount the EP's `dji.json` and the patched `dji_hdvt_uav` over the stock files.
- Start the services through init's property channel (this firmware's init has no `start`/`stop`, so the
  hack's `patch.sh` fails):
  `adb shell "setprop ctl.start dji_sys; setprop ctl.start dji_hdvt_uav; setprop ctl.start dji_vision"`.
- **It resets on every power-off.** The bind-mounts and service start must be re-applied after each boot.

**2. Send commands once unlocked.** Two ways. USB needs the unlock above; UART is believed to need it too:

| Route | Wiring | Protocol | Status |
|---|---|---|---|
| **Laptop over USB** | USB cable; robot serves the SDK at `192.168.42.2`, no DHCP, so the PC's USB adapter is set to a static `192.168.42.3/24` (needs admin) | Official `robomaster` Python SDK, used by `s1/` | Works |
| **ESP32 over UART** | ESP32 TX to S1 motion-controller RX and RX to TX (crossed), shared GND; 115200 8N1, 3.3 V TTL, so no level shifter | Plaintext (text) SDK, e.g. `command;` then `chassis speed x 0.5;` | Not tried |

UART is **believed** to need the unlock too, but this has not been tested without it. `command;` switches SDK
mode on at runtime, and that may or may not depend on the root/EP-file unlock. If UART turns out to work
without the unlock, it would also bypass it, and would be a much simpler route than CAN.

**3. CAN bus (bypasses the unlock; the only confirmed bypass unless UART works without it).** The S1's modules talk over an internal CAN bus.
Tap an unused connector (top of the turret under a rubber plug, or a free hit-detector socket): a
differential pair like RS-485, plus GND and about 12 V. Two ways to drive it:

- **ESP32** with its built-in TWAI (CAN) controller plus an external transceiver such as an SN65HVD230.
- **Raspberry Pi or Jetson** with a CAN interface (SocketCAN) running the reverse-engineered
  `robomaster_sdk_can` (C++).

No firmware change, and it survives power-off, but it needs extra hardware and protocol work.
To confirm first: whether the S1's bus is standard CAN or a DJI variant (bit rate, framing).

**4. Flashing custom firmware: not viable.** The kernel and ramdisk are encrypted (no OTP key to repack them),
`/system` is verified at boot (`system_check` reverts patches and reflashes stock), and anything persistent
can only live in `/data`. Community consensus is "don't".

### Next steps (tomorrow)

1. **Charge, reconnect, re-run** `scripts/manual_test_s1.py rndis` to confirm the link (re-apply the service
   bring-up first if the robot was powered off).
2. **Test driving on hardware:** robot up on a box with the wheels clear, a short `drive` then `turn`, then on
   the floor. Ask before any wheel move.
3. **Wire the S1 into the agent loop:** S1 tools (`drive`, `turn`, `gimbal`, `look_around`, `report_found`,
   `give_up`) and a ground-robot guard (speed cap, depth check before driving forward, stop on hit sensor,
   blaster off).
4. **Reuse the panel, providers and logging** with the S1 as for the Tello; add `FAKE_S1` wiring in the controller.
5. **First S1 mission:** find and centre an object, using the gimbal to scan.
6. **Later:** audio in/out for voice, then the fun missions.

## How to run

See `README.md`: setup, network, `python app.py`, then `http://127.0.0.1:5000`.
