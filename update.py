"""Picks this week's trending short videos for three tabs and writes videos.json."""
import json, os, re, datetime as dt
from urllib.parse import urlencode
from urllib.request import urlopen

KEY = os.environ["YT_API_KEY"]
MIN_PER_DAY = 10_000  # trending bar: lower to 5_000 if tabs come out nearly empty
DAYS = 7
# topic: (places per tab, search words)
TOPICS = {
    "Discipline": (4, "discipline self control"),
    "Self-awareness": (4, "self awareness"),
    "Character": (3, "integrity moral lesson"),
    "Purpose": (3, "purpose perseverance"),
}
TABS = {"people": "speech", "faceless": "wisdom", "cartoon": "animation"}  # extra search word

CARTOON = re.compile(r"cartoon|animat|stick ?(man|men|figure)|doodle|whiteboard|anime", re.I)
FACELESS = re.compile(r"faceless|narrat|voice ?over|stoic|wisdom|quotes|ai[ -](art|generated|story)|cinematic", re.I)
UNWANTED = re.compile(r"dark psychology|manipulat|alpha male|sigma|get rich|millionaire|seduc|sexy|"
                      r"god says|god is telling|god message|miss your blessing|don'?t skip", re.I)
COMMON = re.compile(r"\b(the|you|your|of|how|why|is|and|when|what|this|that|with|are|to|for|my)\b", re.I)

def english(s):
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

def words(title):
    return {w for w in re.findall(r"[a-z]{3,}", title.lower()) if not COMMON.fullmatch(w)}

def load(name, default):
    return json.load(open(name, encoding="utf-8")) if os.path.exists(name) else default

now = dt.datetime.now(dt.timezone.utc)
today = str(now.date())
since = (now - dt.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
# your corrections: {"Channel name": "people" | "faceless" | "cartoon" | "skip"}
marks = load("marks.json", {})
history = load("history.json", {})
taken = {i for i, day in history.items() if day != today}

topic_of = {}
for topic, (_, terms) in TOPICS.items():
    for extra in TABS.values():
        res = api("search", part="id", type="video", q=f"{terms} {extra}", maxResults=50, order="viewCount",
                  videoDuration="short", publishedAfter=since, relevanceLanguage="en")
        for i in res["items"]:
            topic_of.setdefault(i["id"]["videoId"], topic)

pool, ids = [], [i for i in topic_of if i not in taken]
for n in range(0, len(ids), 50):
    res = api("videos", part="snippet,contentDetails,statistics", id=",".join(ids[n:n + 50]))
    for v in res["items"]:
        s, st, length = v["snippet"], v["statistics"], seconds(v["contentDetails"]["duration"])
        clues = " ".join([s["title"], s.get("description", ""), " ".join(s.get("tags", [])), s["channelTitle"]])
        if not 0 < length <= 120 or not english(s) or UNWANTED.search(s["title"]):
            continue
        posted = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
        views, likes = int(st.get("viewCount", 0)), int(st.get("likeCount", 0))
        per_day = round(views / max((now - posted).total_seconds() / 86400, 1))
        if per_day < MIN_PER_DAY or likes < views * 0.01 or int(st.get("commentCount", 0)) < 5:
            continue
        guess = "cartoon" if CARTOON.search(clues) else "faceless" if FACELESS.search(clues) else "people"
        tab = marks.get(s["channelTitle"], guess)
        if tab in TABS:
            pool.append({"id": v["id"], "tab": tab, "topic": topic_of[v["id"]], "title": s["title"],
                         "channel": s["channelTitle"], "secs": length, "per_day": per_day})

tabs = {name: [] for name in TABS}
channels, titles = set(), []
for p in sorted(pool, key=lambda p: -p["per_day"]):
    chosen = tabs[p["tab"]]
    w = words(p["title"])
    copycat = any(len(w & t) > 0.6 * max(len(w | t), 1) for t in titles)
    if (p["channel"] in channels or copycat
            or sum(x["topic"] == p["topic"] for x in chosen) >= TOPICS[p["topic"]][0]):
        continue
    chosen.append(p)
    channels.add(p["channel"])
    titles.append(w)
    history[p["id"]] = today

json.dump({"date": today, "tabs": tabs}, open("videos.json", "w"))
json.dump(history, open("history.json", "w"))
print({name: len(videos) for name, videos in tabs.items()})
