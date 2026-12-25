"""m17_5: messages of 60 days per preset, old fused level against the sensor level (same states, same m16_10 rule)."""
import pandas as pd
import yaml

from lews.engine.batch import run_states
from lews.fusion.spatial_temporal.matrix_fusion import fuse
from lews.live.core import PRESETS
from lews.notify.events import alert_events

cfg = yaml.safe_load(open("config/notify_config.yaml", encoding="utf-8"))["notify"]
for name in ("DEMO_I6", "FAULTS_I20", "MARKOV_I3"):
    p = PRESETS[name]["params"]
    nf = run_states(p)
    old = [fuse(p["spatial"], t, w, h) for t, w, h in zip(nf["temporal_class"], nf["w3_alarm"], nf["health_ok"])]
    for label, level in (("old", old), ("new", nf["level"])):
        e = alert_events(pd.DataFrame({"scenario": name, "node_id": "x", "site_id": None, "timestamp": nf["timestamp"],
                                       "level": level}), cfg["min_level"], cfg["cooldown_h"], cfg["notify_degraded"])
        e = e[e["decision"] == "NOTIFY"]
        print(name, p["spatial"], label, len(e), e["level"].value_counts().to_dict())
