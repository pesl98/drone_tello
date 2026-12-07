"""Agent loop, guard, matcher and web app on the fake drone. No hardware, no API key."""
import time

from agent.config import Settings
from agent.guard import Guard
from agent.matcher import TargetMatcher
from agent.mission import Mission
from agent.providers import MockProvider, parse_text_decision
from tello.fake import FakeTelemetry, FakeTello, FakeVideo, FakeWorld
from web.controller import _demo_target


def settings(**kw):
    s = Settings(provider="mock", use_depth=False, fake_drone=True)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def world():
    w = FakeWorld(target_bgr=_demo_target(), target_yaw=135)
    return w, FakeTello(w), FakeTelemetry(w), FakeVideo(w)


def test_guard_limits():
    g = Guard(settings())
    st = {"bat": 80, "h": 150, "tof": 150}
    assert g.check("move", {"direction": "forward", "cm": 50}, st, None, False)[0] is False  # not flying
    ok, _, a = g.check("move", {"direction": "forward", "cm": 100}, st, None, True)
    assert ok and a["cm"] == 40          # capped without depth
    assert g.check("move", {"direction": "up", "cm": 80}, st, None, True)[0] is False  # ceiling
    ok, _, a = g.check("rotate", {"degrees": 200}, st, None, True)
    assert ok and a["degrees"] == 90
    assert g.check("move", {"direction": "left", "cm": 30}, {"bat": 10}, None, True)[0] is False
    assert g.check("move", {"direction": "down", "cm": 50}, {"bat": 80, "h": 60, "tof": 60}, None, True)[0] is False


def test_guard_depth_blocks_forward():
    import numpy as np

    class Near:
        def depth_map(self, f):
            return np.full((72, 96), 0.6, np.float32)

    g = Guard(settings(), Near())
    st = {"bat": 80, "h": 100}
    assert g.check("move", {"direction": "forward", "cm": 50}, st, np.zeros((72, 96, 3)), True)[0] is False
    assert g.check("move", {"direction": "forward", "cm": 20}, st, np.zeros((72, 96, 3)), True)[0] is True


def test_matcher_on_fake_world():
    w, *_ = world()
    m = TargetMatcher(_demo_target())
    assert not m.match(w.view())["found"]
    w.yaw = 135
    r = m.match(w.view())
    assert r["found"] and TargetMatcher.is_centered(r)


def test_mission_finds_target():
    w, drone, telem, video = world()
    script = [("takeoff", {}), ("rotate", {"degrees": 90}), ("report_found", {"note": "too early?"}),
              ("rotate", {"degrees": 45}), ("report_found", {"note": "centred"})]
    m = Mission(drone, telem, video, MockProvider(script=script), Guard(settings()), settings(),
                "find it", _demo_target())
    m.run()
    assert m.result == "found"
    early = [r for r in m.records if r.get("tool") == "report_found"][0]
    assert early["allowed"] is False      # first claim was rejected
    assert w.state["h"] > 0               # still hovering after success


def test_mission_refusal_then_land():
    w, drone, telem, video = world()
    script = [("move", {"direction": "forward", "cm": 50}), ("takeoff", {}), ("land", {})]
    m = Mission(drone, telem, video, MockProvider(script=script), Guard(settings()), settings(), "x")
    m.run()
    assert m.records[0]["allowed"] is False and m.result == "landed" and w.state["h"] == 0


def test_dry_run_sends_nothing():
    w, drone, telem, video = world()
    m = Mission(drone, telem, video, MockProvider(script=[("takeoff", {}), ("rotate", {"degrees": 45})]),
                Guard(settings()), settings(dry_run=True), "x")
    m.run()
    assert drone.log == [] and w.state["h"] == 0


def test_text_decision_fallback():
    d = parse_text_decision('I will turn. {"tool": "rotate", "args": {"degrees": 30}}', ["rotate", "land"])
    assert d.tool == "rotate" and d.args == {"degrees": 30}
    assert parse_text_decision("no idea", ["rotate"]).tool == "none"


def test_web_app_fake_mission():
    import app as webapp
    webapp.ctl.settings = settings(max_steps=6)
    c = webapp.app.test_client()
    assert c.get("/").status_code == 200
    assert c.post("/api/connect", json={"fake": True}).json["ok"]
    assert c.post("/api/manual", json={"action": "takeoff"}).json["ok"]
    assert c.post("/api/manual", json={"action": "rotate", "value": 30}).json["ok"]
    assert c.post("/api/manual", json={"action": "land"}).json["ok"]
    r = c.post("/api/mission/start", data={"goal": "test", "provider": "mock", "max_steps": "6"})
    assert r.json["ok"], r.json
    for _ in range(100):
        if not c.get("/api/status").json["mission"]["running"]:
            break
        time.sleep(0.1)
    assert c.get("/api/status").json["mission"]["result"] == "landed"
    assert len(c.get("/api/events").json) >= 4
    c.post("/api/disconnect")


def test_failed_connect_frees_ports(monkeypatch):
    """A failed real connect must release UDP 8889/8890, so a retry isn't 'port busy'."""
    import functools
    import tello
    from tello import driver as drv
    from web.controller import Controller

    monkeypatch.setattr(drv, "CMD_PORT", 18899)  # nothing listens here
    monkeypatch.setattr(tello, "Tello", functools.partial(drv.Tello, ip="127.0.0.1", timeout=0.2, local_port=18898))
    ctl = Controller(settings(use_depth=False))
    for _ in range(2):
        try:
            ctl.connect(fake=False)
            assert False, "should fail"
        except Exception as e:
            assert "TELLO Wi-Fi" in str(e), e
        assert ctl.drone is None and ctl.telem is None


def test_model_verify_when_matcher_misses():
    """White bust case: the matcher can't see it, the second model check confirms it."""
    import numpy as np
    w, drone, telem, video = world()
    plain = np.full((300, 400, 3), 235, np.uint8)  # featureless reference: matcher always misses
    script = [("takeoff", {}), ("report_found", {"note": "bust centred"})]
    m = Mission(drone, telem, video, MockProvider(script=script, verdict=True), Guard(settings()),
                settings(), "find the bust", plain)
    m.run()
    assert m.result == "found" and "second model check" in m.records[-2]["guard"]

    w, drone, telem, video = world()
    m = Mission(drone, telem, video, MockProvider(script=list(script), verdict=True), Guard(settings()),
                settings(verify="matcher"), "find the bust", plain)
    m.run()
    assert m.result != "found"
