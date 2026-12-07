"""Web control panel. Run:  python app.py   then open http://127.0.0.1:5000

Only listens on this computer (127.0.0.1).
"""
import time

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request, send_from_directory

from agent.config import DEFAULT_MODELS
from agent.mission import LOG_ROOT
from web.controller import Controller, demo_target_jpeg

app = Flask(__name__, template_folder="web/templates")
ctl = Controller()


def ok(msg):
    return jsonify({"ok": True, "message": msg})


def fail(e):
    return jsonify({"ok": False, "message": str(e)}), 400


@app.get("/")
def index():
    s = ctl.settings
    return render_template("index.html", s=s, models=DEFAULT_MODELS)


@app.post("/api/connect")
def connect():
    try:
        fake = request.json.get("fake") if request.is_json else None
        return ok(ctl.connect(fake=fake))
    except Exception as e:
        return fail(e)


@app.post("/api/disconnect")
def disconnect():
    return ok(ctl.disconnect())


@app.post("/api/manual")
def manual():
    try:
        d = request.json
        return ok(ctl.manual(d["action"], d.get("value")))
    except Exception as e:
        return fail(e)


@app.post("/api/mission/start")
def mission_start():
    try:
        f = request.form
        ref = None
        up = request.files.get("reference")
        if up and up.filename:
            ref = cv2.imdecode(np.frombuffer(up.read(), np.uint8), cv2.IMREAD_COLOR)
            if ref is None:
                raise ValueError("could not read the reference image")
        elif f.get("use_demo_target") == "on":
            ref = cv2.imdecode(np.frombuffer(demo_target_jpeg(), np.uint8), cv2.IMREAD_COLOR)
        msg = ctl.start_mission(
            f.get("goal") or "Find the target picture and centre it in the camera view.",
            ref,
            provider=f.get("provider"),
            model=f.get("model"),
            effort=f.get("effort"),
            max_steps=int(f.get("max_steps") or ctl.settings.max_steps),
            dry_run=f.get("dry_run") == "on",
        )
        return ok(msg)
    except Exception as e:
        return fail(e)


@app.post("/api/mission/stop")
def mission_stop():
    return ok(ctl.stop_mission())


@app.get("/api/status")
def status():
    return jsonify(ctl.status())


@app.get("/api/events")
def events():
    since = int(request.args.get("since", 0))
    return jsonify(ctl.events[since:])


@app.get("/logs/<path:p>")
def logs(p):
    return send_from_directory(LOG_ROOT, p)


@app.get("/demo_target.jpg")
def demo_target():
    return Response(demo_target_jpeg(), mimetype="image/jpeg")


@app.get("/video.mjpg")
def video():
    def gen():
        while True:
            frame = ctl.jpeg_frame()
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            time.sleep(1 / 15)
    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, threaded=True, debug=False)
