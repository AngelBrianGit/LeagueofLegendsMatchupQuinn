#!/usr/bin/env python3
"""
First-blood analysis for high-elo Quinn games, using the Riot API.

Looks up the exact games in quinn_onetricks_match_ids.csv (collected from onetricks.gg)
and records who got first blood, when, where, and against whom, plus Quinn's early
kills/deaths. Writes quinn_firstblood.csv; send that file back and I'll add it to the workbook.

Run (Python 3.8+, nothing to install), from the folder that has quinn_onetricks_match_ids.csv:

    python3 quinn_firstblood.py                       # Top lane, patches 16.17+  (~2,100 games, ~75 min)
    python3 quinn_firstblood.py --roles top,jungle    # adds jungle (~3,800 games, ~2.5 h)
    python3 quinn_firstblood.py --patch-min 16.1      # whole season (much longer)
    python3 quinn_firstblood.py --limit 300           # quick test run

It asks for your Riot API key (from developer.riotgames.com; not saved) unless RIOT_API_KEY is set.
On Windows the easiest way is:   set RIOT_API_KEY=RGAPI-your-key-here   then   py quinn_firstblood.py Every response is cached in ./riot_cache, so you can stop any time
(Ctrl+C, or when the 24h dev key expires) and rerun the same command to continue.
Results are written every 50 games.
"""
import argparse, csv, json, os, re, sys, time, urllib.request, urllib.error
from collections import deque
from datetime import datetime, timezone

CLUSTER = {"NA1": "americas", "EUW1": "europe", "KR": "asia"}
CACHE = "riot_cache"

class Riot:
    def __init__(self, key):
        self.key = key; self.calls = 0; self.bad = 0
        self.windows = [(18, 1.0, deque()), (95, 120.0, deque())]   # just under dev-key limits
    def _wait(self):
        while True:
            now = time.time(); sleep = 0
            for limit, span, q in self.windows:
                while q and now - q[0] > span: q.popleft()
                if len(q) >= limit: sleep = max(sleep, span - (now - q[0]) + 0.05)
            if sleep <= 0: break
            time.sleep(sleep)
        t = time.time()
        for _, _, q in self.windows: q.append(t)
    def get(self, url, cache_path):
        if os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as fh: return json.load(fh)
        for attempt in range(6):
            self._wait()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.key, "User-Agent": "quinn-firstblood/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8")); self.calls += 1
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as fh: json.dump(data, fh)
                return data
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    w = int(e.headers.get("Retry-After", "10")); print(f"  rate limited, waiting {w}s"); time.sleep(w); continue
                if e.code in (500, 502, 503, 504): time.sleep(2 * (attempt + 1)); continue
                if e.code in (401, 403):
                    sys.exit("\nRiot rejected the API key (401/403). Dev keys expire after 24h - get a fresh one and rerun; progress is cached.")
                if e.code == 404: return None
                if e.code == 400:
                    body = e.read().decode("utf-8", "replace")[:300]
                    self.bad += 1
                    print(f"  Riot said 400 Bad Request for {url.split('/lol/')[-1]}: {body}")
                    if self.bad >= 5 and self.calls == 0:
                        sys.exit("\nEvery request so far was rejected as a bad request. That almost always means the API key "
                                 "got mangled when pasted. Set it with:  set RIOT_API_KEY=RGAPI-...   then rerun.")
                    return None
                raise
            except (urllib.error.URLError, TimeoutError):
                time.sleep(3 * (attempt + 1))
        return None

def champ_names():
    def j(u):
        with urllib.request.urlopen(u, timeout=30) as r: return json.loads(r.read().decode("utf-8"))
    v = j("https://ddragon.leagueoflegends.com/api/versions.json")[0]
    return {x["id"]: x["name"] for x in j(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/en_US/champion.json")["data"].values()}

def zone(pos):
    """Rough Summoner's Rift area from map coordinates (0-14800)."""
    if not pos: return ""
    x, y = pos.get("x", 0), pos.get("y", 0)
    if (x < 4200 and y < 4200) or (x > 10600 and y > 10600): return "Base"
    if x < 2200 or y > 12600 or (x < 4600 and y > 10200): return "Top lane"
    if y < 2200 or x > 12600 or (x > 10200 and y < 4600): return "Bot lane"
    if abs(x - y) < 1700: return "Mid lane"
    if abs((x + y) - 14800) < 1500: return "River"
    return "Jungle"

def mmss(ms): return f"{int(ms//60000)}:{int(ms%60000//1000):02d}" if ms is not None else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="quinn_onetricks_match_ids.csv")
    ap.add_argument("--roles", default="top")
    ap.add_argument("--patch-min", default="16.17")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="quinn_firstblood.csv")
    a = ap.parse_args()
    if not os.path.exists(a.ids): sys.exit(f"Can't find {a.ids} - run this from the folder that has it (e.g. Downloads).")
    pmin = tuple(int(x) for x in a.patch_min.split("."))
    roles = {r.strip().lower() for r in a.roles.split(",")}
    with open(a.ids, encoding="utf-8-sig") as fh:
        games = [r for r in csv.DictReader(fh)
                 if r["role"].lower() in roles and tuple(int(x) for x in r["patch"].split(".")) >= pmin and r["platform"] in CLUSTER]
    games.sort(key=lambda r: -int(r["ts"]))
    if a.limit: games = games[:a.limit]
    cached = sum(os.path.exists(os.path.join(CACHE, "timelines", f'{g["match_id"]}.json')) for g in games)
    left = len(games) - cached
    print(f"{len(games)} games selected ({cached} already cached). About {left*2/95*2:.0f} minutes of API calls left.")

    key = os.environ.get("RIOT_API_KEY") or input("Paste your Riot API key (RGAPI-...) and press Enter: ")
    key = "".join(ch for ch in key if ch.isprintable()).strip().strip('"').strip("'")
    if not re.fullmatch(r"RGAPI-[0-9a-fA-F-]{36}", key):
        sys.exit(f"That doesn't look like a Riot key (got {len(key)} characters starting '{key[:6]}'). "
                 "Copy the whole 'RGAPI-xxxxxxxx-xxxx-...' value from developer.riotgames.com. "
                 "In Command Prompt, right-click to paste, or run:  set RIOT_API_KEY=RGAPI-...")
    print(f"Using key RGAPI-...{key[-4:]}")
    riot = Riot(key)
    try: NAMES = champ_names()
    except Exception: NAMES = {}
    nm = lambda p: NAMES.get(p["championName"], p["championName"]) if p else ""

    rows = []
    for n, g in enumerate(games, 1):
        mid, cl = g["match_id"], CLUSTER[g["platform"]]
        m = riot.get(f"https://{cl}.api.riotgames.com/lol/match/v5/matches/{mid}", os.path.join(CACHE, "matches", f"{mid}.json"))
        tl = riot.get(f"https://{cl}.api.riotgames.com/lol/match/v5/matches/{mid}/timeline", os.path.join(CACHE, "timelines", f"{mid}.json"))
        if not m or not tl: continue
        info = m["info"]; parts = {p["participantId"]: p for p in info["participants"]}
        q = next((p for p in info["participants"] if p["championId"] == 133), None)
        if not q: continue
        qid, qteam = q["participantId"], q["teamId"]
        opp = next((p for p in info["participants"] if p["teamId"] != qteam and q["teamPosition"] and p["teamPosition"] == q["teamPosition"]), None)
        oid = opp["participantId"] if opp else None
        kills = [e for fr in tl["info"]["frames"] for e in fr["events"] if e["type"] == "CHAMPION_KILL"]
        kills.sort(key=lambda e: e["timestamp"])
        fb = kills[0] if kills else None
        def role_in(e):
            if not e: return "No kills"
            if e.get("killerId") == qid: return "Killer"
            if qid in (e.get("assistingParticipantIds") or []): return "Assist"
            if e.get("victimId") == qid: return "Victim"
            return "Not involved"
        qk = [e for e in kills if e.get("killerId") == qid]
        qd = [e for e in kills if e.get("victimId") == qid]
        t10, t15 = 600000, 900000
        killer = parts.get(fb["killerId"]) if fb else None
        victim = parts.get(fb["victimId"]) if fb else None
        fb_team = ("Quinn's team" if killer and killer["teamId"] == qteam else "Enemy team" if killer else
                   ("Enemy team" if victim and victim["teamId"] == qteam else "Quinn's team")) if fb else ""
        fr10 = tl["info"]["frames"][10]["participantFrames"] if len(tl["info"]["frames"]) > 10 else None
        rows.append({
            "match_id": mid, "region": g["platform"].replace("1", ""), "patch": g["patch"],
            "date": datetime.fromtimestamp(info["gameCreation"]/1000, timezone.utc).strftime("%Y-%m-%d"),
            "player": g["player"], "role": q["teamPosition"].title() if q["teamPosition"] else g["role"].title(),
            "lane_opponent": nm(opp), "win": int(q["win"]), "game_min": round(info["gameDuration"]/60, 1),
            "fb_time": mmss(fb["timestamp"]) if fb else "", "fb_sec": round(fb["timestamp"]/1000) if fb else "",
            "fb_team": fb_team, "quinn_in_fb": role_in(fb),
            "fb_killer": nm(killer) if killer else ("Executed" if fb else ""), "fb_victim": nm(victim),
            "fb_assists": ", ".join(nm(parts.get(i)) for i in (fb.get("assistingParticipantIds") or [])) if fb else "",
            "fb_zone": zone(fb.get("position")) if fb else "",
            "fb_quinn_vs_lane_opp": "Yes" if fb and oid and {fb.get("killerId"), fb.get("victimId")} == {qid, oid} else "No",
            "quinn_first_kill": mmss(qk[0]["timestamp"]) if qk else "", "quinn_first_kill_sec": round(qk[0]["timestamp"]/1000) if qk else "",
            "quinn_first_kill_victim": nm(parts.get(qk[0]["victimId"])) if qk else "",
            "quinn_first_death": mmss(qd[0]["timestamp"]) if qd else "", "quinn_first_death_sec": round(qd[0]["timestamp"]/1000) if qd else "",
            "quinn_first_death_killer": nm(parts.get(qd[0]["killerId"])) if qd else "",
            "kills_pre10": sum(e["timestamp"] < t10 for e in qk), "deaths_pre10": sum(e["timestamp"] < t10 for e in qd),
            "kills_pre15": sum(e["timestamp"] < t15 for e in qk), "deaths_pre15": sum(e["timestamp"] < t15 for e in qd),
            "solo_kills_pre15": sum(e["timestamp"] < t15 and not e.get("assistingParticipantIds") for e in qk),
            "solo_kills_on_lane_opp_pre15": sum(e["timestamp"] < t15 and not e.get("assistingParticipantIds") and e.get("victimId") == oid for e in qk),
            "gold_diff_10": (fr10[str(qid)]["totalGold"] - fr10[str(oid)]["totalGold"]) if fr10 and oid else "",
            "quinn_firstBloodKill_flag": int(q.get("firstBloodKill", False)), "quinn_firstBloodAssist_flag": int(q.get("firstBloodAssist", False)),
        })
        if n % 50 == 0 or n == len(games):
            write(rows, a.out); print(f"  {n}/{len(games)} games  | API calls this run: {riot.calls}")
    write(rows, a.out)
    print(f"\nDone: {len(rows)} games -> {a.out}")

def write(rows, out):
    if not rows: return
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\nStopped - rerun the same command to continue from cache.")
