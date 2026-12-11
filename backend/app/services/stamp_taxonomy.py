"""The ten positive stamps, in display order.

One constant for the catalog, the rating validator, and the aggregation means a
client can never invent a tag and a label never drifts between screens.
"""

from __future__ import annotations

from app.models.enums import VibeStamp

STAMP_LABELS: dict[str, str] = {
    VibeStamp.FUNNY.value: "Funny",
    VibeStamp.GREAT_LISTENER.value: "Great listener",
    VibeStamp.WHOLESOME.value: "Wholesome",
    VibeStamp.CHAOTIC_GOOD.value: "Chaotic good",
    VibeStamp.DEEP.value: "Deep",
    VibeStamp.CALM.value: "Calm",
    VibeStamp.BOLD.value: "Bold",
    VibeStamp.GAME_MASTER.value: "Game master",
    VibeStamp.KIND.value: "Kind",
    VibeStamp.INTERESTING.value: "Interesting",
}
