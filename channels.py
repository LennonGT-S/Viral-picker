"""Discovers trending faceless-style Shorts on psychology, discipline and awakening."""
import json, os, re, datetime as dt
from urllib.parse import urlencode
from urllib.request import urlopen

KEY = os.environ["YT_API_KEY"]
QUERIES = [
    "psychology animation", "stickman psychology", "stickman self improvement", "discipline animation",
    "stoicism animation", "human behavior explained animation", "self awareness animation",
    "dark psychology facts", "mindset animated story", "awakening consciousness animation",
]
BLOCKED = []  # channel names to skip, e.g. ["Some Face Channel"]
FACELESS = re.compile(r"animat|stick ?(man|figure)|faceless|illustrat|cartoon|doodle|whiteboard|narrat|stoic|facts", re.I)
PREACHY = re.compile(r"jesus|god says|god is telling|god message", re.I)
DAYS, WANT, PER_CHANNEL = 14, 30, 2

COMMON = re.compile(r"\b(the|you|your|of|how|why|is|and|when|what|this|that|with|are|to|for|my)\b", re.I)

def english(s):
    """YouTube's language tag if set, otherwise guess from the title."""
    if any(c.isalpha() and ord(c) > 0x24F for c in s["title"]):  # non-Latin script
        return False
    lang = s.get("defaultAudioLanguage") or s.get("defaultLanguage")
    if lang and lang != "zxx":
        return lang.startswith("en")
    return bool(COMMON.search(s["title"]))

def api(path, **params):
    params["key"] = KEY
    with urlopen(f"https://www.googleapis.com/youtube/v3/{path}?{urlencode(params)}", timeout=30) as r:
        return json.load(r)

def seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    return sum(int(v or 0) * s for v, s in zip(m.groups(), (3600, 60, 1))) if m else 9999

now = dt.datetime.now(dt.timezone.utc)
since = (now - dt.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
ids = []
for q in QUERIES:
    res = api("search", part="id", type="video", q=q, maxResults=50, order="viewCount",
              videoDuration="short", publishedAfter=since, relevanceLanguage="en")
    ids += [i["id"]["videoId"] for i in res["items"]]
ids = list(dict.fromkeys(ids))

found = []
for n in range(0, len(ids), 50):
    found += api("videos", part="snippet,contentDetails,statistics", id=",".join(ids[n:n + 50]))["items"]

info = {}
channel_ids = list(dict.fromkeys(v["snippet"]["channelId"] for v in found))
for n in range(0, len(channel_ids), 50):
    for c in api("channels", part="snippet", id=",".join(channel_ids[n:n + 50]), maxResults=50).get("items", []):
        info[c["id"]] = c["snippet"]

videos = []
for v in found:
    s, length = v["snippet"], seconds(v["contentDetails"]["duration"])
    c = info.get(s["channelId"])
    if not c or not 0 < length <= 120 or not english(s) or PREACHY.search(s["title"]) or c["title"] in BLOCKED:
        continue
    clues = " ".join([s["title"], s.get("description", ""), " ".join(s.get("tags", [])),
                      c["title"], c.get("description", "")])
    if not FACELESS.search(clues):
        continue
    age = max((now - dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 86400, 1)
    videos.append({"id": v["id"], "title": s["title"], "secs": length, "channel": s["channelId"],
                   "per_day": round(int(v["statistics"].get("viewCount", 0)) / age)})

channels, total = {}, 0
for v in sorted(videos, key=lambda x: -x["per_day"]):
    if total == WANT:
        break
    cid = v.pop("channel")
    c = channels.setdefault(cid, {"name": info[cid]["title"],
                                  "handle": info[cid].get("customUrl", "").lstrip("@"), "videos": []})
    if len(c["videos"]) < PER_CHANNEL:
        c["videos"].append(v)
        total += 1

json.dump(list(channels.values()), open("channels.json", "w"))
print(total, "videos from", len(channels), "channels")
