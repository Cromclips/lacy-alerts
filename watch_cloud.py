"""Cloud version of the Lacy live-moment watcher (runs on GitHub Actions).
Polls the streamer's Twitch clips every 3 min for ~5h50m. When viewers clip a NEW moment (5+ different viewer
titles or 150+ views within 90 s), it posts the moment + clip links to a Discord webhook (secret DISCORD_WEBHOOK)."""
import os, re, json, time, subprocess, urllib.request
CH = os.environ.get("CHANNEL", "lacy"); HOOK = os.environ["DISCORD_WEBHOOK"]
RUN_FOR = float(os.environ.get("RUN_MINUTES", "350")) * 60; START = time.time()
STREAMY = re.compile(r"moment \d|^clip ?\d*$|TAPCAP|!CLIP|🏆|🎄|👑|KING OF LA|GIVEAWAY|🕊|⭐|!CLIPPING", re.I)

def sh(c): return subprocess.run(c, capture_output=True, text=True).stdout
def live(): return sh(["yt-dlp", "--no-warnings", "--skip-download", "--print", "%(is_live)s", f"https://www.twitch.tv/{CH}"]).strip() == "True"
def post(content):
    req = urllib.request.Request(HOOK, data=json.dumps({"content": content[:1900], "username": "Clip watcher"}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "clip-watcher"})
    urllib.request.urlopen(req, timeout=20)

def moments():
    E = sorted([e for e in json.loads(sh(["yt-dlp", "--flat-playlist", "--no-warnings", "-J",
                f"https://www.twitch.tv/{CH}/clips?filter=clips&range=24hr"]) or "{}").get("entries", []) if e.get("timestamp")],
               key=lambda e: e["timestamp"])
    G = []
    for e in E:
        if G and e["timestamp"] - G[-1][-1]["timestamp"] <= 90: G[-1].append(e)
        else: G.append([e])
    out = []
    for g in G:
        fans = [e for e in g if not STREAMY.search(e["title"] or "")]
        out.append(dict(t0=g[0]["timestamp"], distinct=len(set(re.sub(r"\W", "", (e["title"] or "").lower()) for e in fans)),
                        clips=len(g), views=sum(e.get("view_count") or 0 for e in g),
                        top=sorted(fans or g, key=lambda e: -(e.get("view_count") or 0))[:3]))
    return out

seen = {m["t0"] // 60 for m in moments()}  # anything already out when this run starts is old news
was_live = None
while time.time() - START < RUN_FOR:
    try:
        L = live()
        if L != was_live and was_live is not None: post(f"🔴 **{CH} is live**" if L else f"⚫ {CH} ended the stream")
        was_live = L
        if L:
            for m in moments():
                k = m["t0"] // 60
                # Twitch's listing shifts a moment's first clip between polls: within 5 min of a seen one = same moment
                if any(abs(k - s) <= 5 for s in seen) or time.time() - m["t0"] > 45 * 60: continue
                if m["distinct"] >= 5 or m["views"] >= 150:
                    seen.add(k)
                    lines = "\n".join(f"• {e['title']} ({e.get('view_count') or 0} views) {e['url']}" for e in m["top"])
                    post(f"🎬 **New {CH} moment** ({m['distinct']} viewers clipped it, {m['views']} views)\n{lines}")
    except Exception as e:
        print("error", e, flush=True)
    time.sleep(180)
