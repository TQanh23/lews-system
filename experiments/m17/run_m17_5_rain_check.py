"""m17_5 S7: 72 h rain of the first district of the replay bulletin, added up again without lews.area.rule."""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from lews.area import bulletin, feed

b = bulletin.load("replay")
d = b["districts"][0]
c = feed.cells()
c = c[c["district"] == d["name"]]
t0 = datetime.fromisoformat(b["issued_utc"])
q = {"latitude": ",".join(map(str, c["lat"])), "longitude": ",".join(map(str, c["lon"])), "hourly": "precipitation",
     "timezone": "GMT", "timeformat": "unixtime", "cell_selection": "nearest",  # as feed.py; the default "land" is another cell (D4)
     "start_date": (t0 - timedelta(days=3)).date(),
     "end_date": (t0 + timedelta(days=7)).date()}
req = urllib.request.Request(f"{feed.ARCHIVE_URL}?{urllib.parse.urlencode(q)}", headers={"User-Agent": "lews-prototype"})
with urllib.request.urlopen(req, timeout=60) as r:
    js = json.load(r)
best = 0.0
for x in js if isinstance(js, list) else [js]:
    mm = dict(zip(x["hourly"]["time"], x["hourly"]["precipitation"]))
    for h in range(1, 169):  # the window of 72 h that ends h hours after the start of the week
        end = int(t0.timestamp()) + h * 3600
        best = max(best, sum(mm[end - k * 3600] for k in range(72)))
print(d["name"], "bulletin", d["r72_max_mm"], "by hand", round(best, 3), "PASS" if abs(best - d["r72_max_mm"]) < 0.1 else "FAIL")
