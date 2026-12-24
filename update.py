"""Picks this week's trending short videos and writes videos.json."""
import json, math, os, re, datetime as dt
from urllib.parse import urlencode
from urllib.request import urlopen

KEY = os.environ["YT_API_KEY"]
BLOCKED = []  # channel names to skip, e.g. ["Some Face Channel"]
# One audience: Christians who want to grow
QUERIES = [
    "christian motivation", "christian discipline", "christian self improvement",
    "god fearing life lessons", "christian self awareness", "bible wisdom for success",
    "christian morality", "christian goals purpose animation",
]
PASS_SCORE = 55  # lower it if too few videos pass
WANT = 14

def score(views_per_day, views, likes, comments):
    """0-100: speed of views (60), like rate (25), comment rate (15)."""
    speed = min(max((math.log10(max(views_per_day, 1)) - 3) / 2, 0), 1)  # 1k/day = 0, 100k/day = full
    liked = min(likes / max(views, 1) / 0.05, 1)
    talked = min(comments / max(views, 1) / 0.005, 1)
    return round(60 * speed + 25 * liked + 15 * talked)

def api(path, **params):
    params["key"] = KEY
    with urlopen(f"https://www.googleapis.com/youtube/v3/{path}?{urlencode(params)}", timeout=30) as r:
        return json.load(r)

def seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    return sum(int(v or 0) * s for v, s in zip(m.groups(), (3600, 60, 1))) if m else 9999

now = dt.datetime.now(dt.timezone.utc)
today = str(now.date())
since = (now - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
history = json.load(open("history.json")) if os.path.exists("history.json") else {}
taken = {i for i, day in history.items() if day != today}
picks = []

ids = []
for q in QUERIES:
    res = api("search", part="id", type="video", q=q, maxResults=50, order="viewCount",
              videoDuration="short", publishedAfter=since, relevanceLanguage="en")
    ids += [i["id"]["videoId"] for i in res["items"]]
ids = [i for i in dict.fromkeys(ids) if i not in taken]
pool = []
for n in range(0, len(ids), 50):
    res = api("videos", part="snippet,contentDetails,statistics,status", id=",".join(ids[n:n + 50]))
    for v in res["items"]:
        s, st, length = v["snippet"], v["statistics"], seconds(v["contentDetails"]["duration"])
        if not 0 < length <= 120 or s["channelTitle"] in BLOCKED:
            continue
        posted = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
        views = int(st.get("viewCount", 0))
        per_day = round(views / max((now - posted).total_seconds() / 86400, 1))
        points = score(per_day, views, int(st.get("likeCount", 0)), int(st.get("commentCount", 0)))
        if points >= PASS_SCORE:
            pool.append({"id": v["id"], "title": s["title"], "channel": s["channelTitle"], "secs": length,
                         "per_day": per_day, "score": points,
                         "cc": v["status"]["license"] == "creativeCommon"})
for p in sorted(pool, key=lambda p: -p["score"]):
    if len(picks) == WANT:
        break
    if sum(x["channel"] == p["channel"] for x in picks) < 2:
        picks.append(p)
        history[p["id"]] = today

json.dump({"date": today, "videos": picks}, open("videos.json", "w"))
json.dump(history, open("history.json", "w"))
print(len(picks), "videos picked")
