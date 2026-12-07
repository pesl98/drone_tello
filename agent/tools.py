"""The drone actions the model can call. Neutral format, converted per provider."""

TOOLS = [
    {"name": "takeoff", "description": "Take off and hover at about 80 cm.",
     "schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}},
    {"name": "move", "description": "Fly straight. Forward is the camera direction. 20 to 100 cm.",
     "schema": {"type": "object", "properties": {
         "direction": {"type": "string", "enum": ["forward", "back", "left", "right", "up", "down"]},
         "cm": {"type": "integer", "description": "distance in cm, 20 to 100"}},
         "required": ["direction", "cm"], "additionalProperties": False}},
    {"name": "rotate", "description": "Turn in place. Positive = clockwise (right), negative = left. Max 90.",
     "schema": {"type": "object", "properties": {"degrees": {"type": "integer"}},
                "required": ["degrees"], "additionalProperties": False}},
    {"name": "hover", "description": "Stay in place and get a fresh camera frame.",
     "schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}},
    {"name": "report_found", "description": "Say the target is in view and centred. The harness verifies it.",
     "schema": {"type": "object", "properties": {"note": {"type": "string"}},
                "required": ["note"], "additionalProperties": False}},
    {"name": "give_up", "description": "Stop the mission and land, with the reason.",
     "schema": {"type": "object", "properties": {"reason": {"type": "string"}},
                "required": ["reason"], "additionalProperties": False}},
    {"name": "land", "description": "Land now.",
     "schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}},
]

SYSTEM_PROMPT = """You pilot a small indoor drone (DJI/Ryze Tello) through tools. You call exactly one tool per step.
Each step you get the newest frame from the forward camera, telemetry and a log of your earlier steps.

Rules:
- A safety guard checks every move and may refuse it. Read refusals in the log and choose another action.
- The camera only looks forward and sees about 70 degrees side to side. To scan the room, rotate 30 to 45 degrees.
- To centre something, turn by its distance from the centre: at the left or right edge of the frame turn
  about 30 degrees, halfway to the edge about 15, a little off centre 5 to 10. Do not overshoot: if your last
  turn moved the target past the centre, turn back by less than half of it.
- Each frame is taken after your previous action finished.
- Prefer small moves (20 to 50 cm). Never fly toward something closer than about 1 m.
- When the target is clearly in view and near the centre of the frame, call report_found. Do not wait for the
  target detector: it often misses plain or white objects. The harness double-checks your claim.
- If you cannot find the target after a full turn and a few repositionings, call give_up.
- Keep any text you write to one short sentence about why you chose the action."""


VERIFY_TOOL = {"name": "verdict",
               "description": "Your verdict about the current frame.",
               "schema": {"type": "object", "properties": {
                   "target_visible": {"type": "boolean"},
                   "centred": {"type": "boolean", "description": "the target's middle is within the central third of the frame"},
                   "reason": {"type": "string"}},
                   "required": ["target_visible", "centred", "reason"], "additionalProperties": False}}

VERIFY_PROMPT = """You check a drone's claim that it has found a target. You get a reference photo of the target and the
current camera frame. Be strict: the same object must be visible, not just something similar. Call the verdict tool."""
