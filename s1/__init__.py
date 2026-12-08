"""RoboMaster S1 hardware layer for drone_trello.

Named `s1` (not `robomaster`) so it does not shadow the pip SDK package of
that name. Mirrors the tello package: a driver plus telemetry and video,
and a hardware-free fake for tests and the panel.

Real use shares one connected SDK Robot across driver, telemetry and video:

    from s1 import S1, S1Telemetry, S1Video
    s1 = S1(conn_type="rndis"); s1.connect()
    telem = S1Telemetry(s1._robot)
    video = S1Video(s1._robot)
"""
from .driver import S1, S1Error           # noqa: F401
from .telemetry import S1Telemetry        # noqa: F401
from .video import S1Video                # noqa: F401
from .fake import (FakeS1, FakeS1Telemetry, FakeS1Video, FakeS1World)  # noqa: F401
