from __future__ import annotations

import threading


# Heavy background work checks this flag before it starts. The voice request
# path owns it only while speech recognition is actively running.
VOICE_ACTIVE = threading.Event()
