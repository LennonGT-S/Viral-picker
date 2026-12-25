"""Best recent Shorts from faceless psychology and awakening channels."""
import json, os, re, datetime as dt
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

KEY = os.environ["YT_API_KEY"]
# add or remove channel handles here
HANDLES = ["Psych2go", "PsychLoopTV", "MindDisciplineAnimation", "UnseenSelfStories",
           "apexpsychologyyt", "PhilosophiesforLife", "brainosophic",
           "HiddenHumanNature-f6r", "easyactually"]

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
channels = []
for handle in HANDLES:
    found = api("channels", part="snippet,contentDetails", forHandle=handle).get("items")
    if not found:
        print("Not found:", handle)
        continue
    uploads = found[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    try:
        items = api("playlistItems", part="contentDetails", playlistId=uploads, maxResults=50)["items"]
    except HTTPError as e:
        print("Skipped:", handle, e.code)
        continue
    ids = ",".join(i["contentDetails"]["videoId"] for i in items)
    videos = []
    for v in api("videos", part="snippet,contentDetails,statistics", id=ids)["items"] if ids else []:
        posted = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        age, length = (now - posted).total_seconds() / 86400, seconds(v["contentDetails"]["duration"])
        if age <= 14 and 0 < length <= 120 and english(v["snippet"]):
            videos.append({"id": v["id"], "title": v["snippet"]["title"], "secs": length,
                           "per_day": round(int(v["statistics"].get("viewCount", 0)) / max(age, 1))})
    videos.sort(key=lambda x: -x["per_day"])
    channels.append({"name": found[0]["snippet"]["title"], "handle": handle, "videos": videos[:3]})

json.dump(channels, open("channels.json", "w"))
print(len(channels), "channels listed")
