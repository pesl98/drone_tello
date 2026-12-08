"""Exercises the fake S1 the way the agent loop and panel will use it.

  python -m pytest tests/test_fake_s1.py
"""
import numpy as np
import pytest

from s1 import FakeS1, FakeS1Telemetry, FakeS1Video, FakeS1World, S1Error


def build():
    world = FakeS1World()
    return FakeS1(world), FakeS1Telemetry(world), FakeS1Video(world), world


def test_connect_and_battery():
    s1, telem, _, _ = build()
    s1.connect()
    assert s1.battery() == 95
    assert telem.summary()["battery_pct"] == 95
    assert s1.get_sn().startswith("FAKE")


def test_turn_updates_heading():
    s1, telem, _, world = build()
    s1.turn(90)
    assert telem.state["yaw"] == 90
    s1.turn(-45)
    assert telem.state["yaw"] == 45
    s1.turn(999)                 # clamped to +180
    assert world.body_yaw == (45 + 180) % 360


def test_drive_updates_position():
    s1, telem, _, _ = build()
    s1.drive(50, 0)              # 0.5 m forward
    s1.drive(0, 20)              # 0.2 m right
    assert telem.state["x"] == pytest.approx(0.5)
    assert telem.state["y"] == pytest.approx(0.2)


def test_gimbal_pans_view_without_turning_body():
    s1, telem, video, world = build()
    before = video.frame.copy()
    s1.gimbal(pitch=0, yaw=30)   # look right, body unchanged
    assert world.body_yaw == 0
    assert telem.state["yaw"] == 0
    assert not np.array_equal(before, video.frame)   # the view moved
    s1.recenter()
    assert world.gimbal_yaw == 0


def test_gimbal_pitch_clamped():
    s1, _, _, world = build()
    s1.gimbal(pitch=90, yaw=0)   # past the +35 limit
    assert world.gimbal_pitch == 35


def test_fire_disabled_by_default():
    s1, _, _, _ = build()
    with pytest.raises(S1Error):
        s1.fire()
    s1.fire_enabled = True
    s1.fire(times=1)             # now allowed, no error
    assert any(a == "fire" for _, a, _ in s1.log)


def test_video_frame_shape():
    _, _, video, _ = build()
    f = video.wait_frame()
    assert f.shape == (720, 960, 3)
