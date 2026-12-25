"""Picks this week's trending short videos and writes videos.json."""
import json, math, os, re, datetime as dt
from urllib.parse import urlencode
from urllib.request import urlopen

KEY = os.environ["YT_API_KEY"]
BLOCKED = []  # channel names to skip, e.g. ["Some Face Channel"]
# theme: (places in the list, search words)
THEMES = {
    "Discipline": (4, "discipline motivation|self control habits"),
    "Self-development": (4, "self improvement|how to achieve your goals"),
    "Awareness": (3, "self awareness|psychology life lessons"),
    "Faith": (3, "christian motivation|bible wisdom for life"),
}
PASS_SCORE = 40  # lower it if a theme comes up short
PREACHY = re.compile(r"jesus|god says|god is telling|god message", re.I)  # kept to the Faith places

def score(views_per_day, views, likes, comments):
    """0-100: speed of views (60), like rate (25), comment rate (15)."""
    speed = min(max((math.log10(max(views_per_day, 1)) - 3) / 2, 0), 1)  # 1k/day = 0, 100k/day = full
    liked = min(likes / max(views, 1) / 0.05, 1)
    talked = min(comments / max(views, 1) / 0.005, 1)
    return round(60 * speed + 25 * liked + 15 * talked)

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
today = str(now.date())
since = (now - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
history = json.load(open("history.json")) if os.path.exists("history.json") else {}
taken = {i for i, day in history.items() if day != today}
picks = []

theme_of = {}
for theme, (_, queries) in THEMES.items():
    for q in queries.split("|"):
        res = api("search", part="id", type="video", q=q, maxResults=50, order="viewCount",
                  videoDuration="short", publishedAfter=since, relevanceLanguage="en")
        for i in res["items"]:
            theme_of.setdefault(i["id"]["videoId"], theme)
ids = [i for i in theme_of if i not in taken]
pool = []
for n in range(0, len(ids), 50):
    res = api("videos", part="snippet,contentDetails,statistics,status", id=",".join(ids[n:n + 50]))
    for v in res["items"]:
        s, st, length = v["snippet"], v["statistics"], seconds(v["contentDetails"]["duration"])
        if not 0 < length <= 120 or s["channelTitle"] in BLOCKED or not english(s):
            continue
        posted = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
        views = int(st.get("viewCount", 0))
        per_day = round(views / max((now - posted).total_seconds() / 86400, 1))
        points = score(per_day, views, int(st.get("likeCount", 0)), int(st.get("commentCount", 0)))
        theme = theme_of[v["id"]]
        if points >= PASS_SCORE and (theme == "Faith" or not PREACHY.search(s["title"])):
            pool.append({"id": v["id"], "theme": theme, "title": s["title"], "channel": s["channelTitle"],
                         "secs": length, "per_day": per_day, "score": points,
                         "cc": v["status"]["license"] == "creativeCommon"})
for p in sorted(pool, key=lambda p: -p["score"]):
    if (sum(x["theme"] == p["theme"] for x in picks) < THEMES[p["theme"]][0]
            and sum(x["channel"] == p["channel"] for x in picks) < 2):
        picks.append(p)
        history[p["id"]] = today

json.dump({"date": today, "videos": picks}, open("videos.json", "w"))
json.dump(history, open("history.json", "w"))
print(len(picks), "videos picked")
