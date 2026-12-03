#!/usr/bin/env python3
"""
Pull ranked Solo/Duo Quinn games for high-elo Quinn one-tricks straight from the Riot API.

Usage
-----
1. Get a key at https://developer.riotgames.com (sign in with your Riot account; the
   free "Development API Key" lasts 24 hours).
2. Run (Python 3.8+, no extra packages needed):

       python3 quinn_riot_pull.py                  # asks for your key (not echoed, not saved)
       RIOT_API_KEY=RGAPI-... python3 quinn_riot_pull.py --per-player 50

   Useful options:
       --per-player N   Quinn games to keep per player (default 30)
       --scan N         how many recent ranked games to look through per player (default 150)
       --since DATE     only games on/after this date, YYYY-MM-DD (default 2026-09-01)
       --no-timelines   skip timelines (2x faster, but no gold @15, purchase order or skill order)
       --players FILE   your own player list: CSV with columns region,riot_id (region = NA1/EUW1/KR)

3. When it finishes, send me quinn_otp_games.csv and I'll add it to the workbook.

It caches every API response in ./riot_cache, so if it stops (Ctrl+C, key expired, laptop
sleeps) just run it again and it picks up where it left off.

Rate limits: a dev key allows 20 requests/second and 100 requests/2 minutes. The script
stays under both, so a full run (53 players x 30 games with timelines) takes roughly 60-80 min.
"""
import argparse, csv, getpass, json, os, sys, time, urllib.parse, urllib.request, urllib.error
from collections import deque
from datetime import datetime, timezone

QUINN = 133
QUEUE_SOLO = 420

# Master+ Quinn players from onetricks.gg (NA / EUW / KR), pulled Oct 31, 2026
PLAYERS = [
 ("EUW1","zng zng zng#11111","Challenger"),("NA1","Lazzaro#NA1","Challenger"),("KR","살퀸레#KR1","Challenger"),
 ("EUW1","aLenny#fieri","Master"),("EUW1","bird and spiders#nepal","Master"),("EUW1","plptheboss#EUW","Master"),
 ("EUW1","Quinntana#SCOTT","Master"),("KR","qiuqiu12#КR1","Grandmaster"),("NA1","IronicBlueIron#NA1","Grandmaster"),
 ("EUW1","sjrsapq#EUW","Master"),("NA1","I AM ELATION#AHAHA","Grandmaster"),("NA1","Anthony#ils","Grandmaster"),
 ("NA1","MANIACALMARMOT17#2001","Grandmaster"),("NA1","xirion#NA1","Grandmaster"),("KR","코코아현#0404","Master"),
 ("EUW1","Hide on Bird#QUINN","Master"),("EUW1","Tempo GOD#S16","Master"),("EUW1","jolkipalki#блин","Master"),
 ("EUW1","Kumiko#12345","Master"),("EUW1","MRTmusic#TECH","Master"),("NA1","MantaBadger#5225","Master"),
 ("KR","팀운이전부인게임#KR3","Master"),("EUW1","eva002#eva02","Master"),("EUW1","COLUMBUS#DEAD","Master"),
 ("EUW1","PumpkinFriend#EUW","Master"),("KR","멍장학#KR2","Master"),("EUW1","Freak Andell#saus","Master"),
 ("NA1","Xiø#NA1","Master"),("EUW1","krepo#0000","Master"),("EUW1","doupa#quinn","Master"),
 ("EUW1","Cioshi6#Olla","Master"),("NA1","QuinnAD#Valor","Master"),("EUW1","Glaceon#evo","Master"),
 ("EUW1","patrick chirac#benco","Master"),("NA1","Encrovian#Encro","Master"),("EUW1","myQQ1035716422#EUW","Master"),
 ("KR","함엄식#KR1","Master"),("EUW1","Rheost#EUW","Master"),("KR","BTC5억#KR2","Master"),
 ("KR","칸 나#nyang","Master"),("EUW1","Kongen#1234","Master"),("KR","눈을찔러 빨러마#1766","Master"),
 ("EUW1","AerialTempo#001","Master"),("KR","퀸 탑#777","Master"),("KR","종쓱이#1788","Master"),
 ("KR","퀸 탑#퀸무새","Master"),("NA1","SΘMΛΤΙC#KORR","Master"),("NA1","ban malph#NA1","Master"),
 ("NA1","IronicRedIron#NA1","Master"),("NA1","Fuzzies#NA1","Master"),("NA1","Alphey#NA1","Master"),
 ("NA1","Durian#SNIFF","Master"),("NA1","Lagwar#NA1","Master"),
]
CLUSTER = {"NA1": "americas", "EUW1": "europe", "KR": "asia"}
SHARDS = {5008:"Adaptive Force",5005:"Attack Speed",5007:"Ability Haste",5010:"Move Speed",5001:"Health Scaling",
          5011:"Health",5013:"Tenacity & Slow Resist",5002:"Armor",5003:"Magic Resist"}
SKILL = {1:"Q",2:"W",3:"E",4:"R"}
CACHE = "riot_cache"

class Riot:
    def __init__(self, key):
        self.key = key
        self.windows = [(18, 1.0, deque()), (95, 120.0, deque())]   # a little under 20/1s and 100/2min
        self.calls = 0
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
    def get(self, url, cache_path=None):
        if cache_path and os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as fh: return json.load(fh)
        for attempt in range(6):
            self._wait()
            req = urllib.request.Request(url, headers={"X-Riot-Token": self.key, "User-Agent": "quinn-otp-sheet/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8")); self.calls += 1
                    if cache_path:
                        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                        with open(cache_path, "w", encoding="utf-8") as fh: json.dump(data, fh)
                    return data
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = int(e.headers.get("Retry-After", "10")); print(f"  rate limited, waiting {wait}s"); time.sleep(wait); continue
                if e.code in (500, 502, 503, 504): time.sleep(2 * (attempt + 1)); continue
                if e.code in (401, 403):
                    sys.exit("Riot rejected the API key (401/403). Dev keys expire after 24h - grab a fresh one and rerun; cached data is kept.")
                if e.code == 404: return None
                raise
            except (urllib.error.URLError, TimeoutError):
                time.sleep(3 * (attempt + 1))
        return None

def ddragon():
    def j(u):
        with urllib.request.urlopen(u, timeout=30) as r: return json.loads(r.read().decode("utf-8"))
    v = j("https://ddragon.leagueoflegends.com/api/versions.json")[0]
    base = f"https://ddragon.leagueoflegends.com/cdn/{v}/data/en_US"
    items = {int(k): x["name"] for k, x in j(f"{base}/item.json")["data"].items()}
    champs = {int(x["key"]): x["name"] for x in j(f"{base}/champion.json")["data"].values()}
    spells = {int(x["key"]): x["name"] for x in j(f"{base}/summoner.json")["data"].values()}
    runes, styles = {}, {}
    for st in j(f"{base}/runesReforged.json"):
        styles[st["id"]] = st["name"]
        for slot in st["slots"]:
            for r in slot["runes"]: runes[r["id"]] = r["name"]
    # item tags/depth so we can split finished items from components
    raw = j(f"{base}/item.json")["data"]
    finished = {int(k) for k, x in raw.items() if not x.get("into") and x.get("gold", {}).get("total", 0) >= 2000}
    boots = {int(k) for k, x in raw.items() if "Boots" in x.get("tags", []) and int(k) != 1001}
    return v, items, champs, spells, runes, styles, finished, boots

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-player", type=int, default=30)
    ap.add_argument("--scan", type=int, default=150)
    ap.add_argument("--since", default="2026-09-01")
    ap.add_argument("--no-timelines", action="store_true")
    ap.add_argument("--players")
    ap.add_argument("--out", default="quinn_otp_games.csv")
    a = ap.parse_args()

    key = os.environ.get("RIOT_API_KEY") or getpass.getpass("Riot API key (RGAPI-...): ").strip()
    if not key: sys.exit("No API key given.")
    riot = Riot(key)
    print("Loading item/rune/champion names from Data Dragon...")
    ver, ITEMS, CHAMPS, SPELLS, RUNES, STYLES, FINISHED, BOOTS = ddragon()
    players = PLAYERS
    if a.players:
        with open(a.players, encoding="utf-8") as fh:
            players = [(r["region"].strip(), r["riot_id"].strip(), r.get("tier", "").strip()) for r in csv.DictReader(fh)]
    since = int(datetime.strptime(a.since, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())

    rows = []
    for n, (region, rid, tier) in enumerate(players, 1):
        cl = CLUSTER.get(region)
        if not cl: print(f"skip {rid}: region {region} not supported"); continue
        name, tag = rid.rsplit("#", 1)
        acc = riot.get(f"https://{cl}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/"
                       f"{urllib.parse.quote(name.strip())}/{urllib.parse.quote(tag.strip())}",
                       os.path.join(CACHE, "accounts", f"{region}_{urllib.parse.quote(rid, safe='')}.json"))
        if not acc: print(f"[{n}/{len(players)}] {rid}: account not found (renamed?) - skipped"); continue
        puuid = acc["puuid"]
        ids = []
        for start in range(0, a.scan, 100):
            cnt = min(100, a.scan - start)
            page = riot.get(f"https://{cl}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids"
                            f"?queue={QUEUE_SOLO}&type=ranked&startTime={since}&start={start}&count={cnt}") or []
            ids += page
            if len(page) < cnt: break
        kept = 0
        for mid in ids:
            if kept >= a.per_player: break
            m = riot.get(f"https://{cl}.api.riotgames.com/lol/match/v5/matches/{mid}", os.path.join(CACHE, "matches", f"{mid}.json"))
            if not m: continue
            info = m["info"]; parts = info["participants"]
            me = next((p for p in parts if p["puuid"] == puuid), None) or next((p for p in parts if (p.get("riotIdGameName","").lower(), p.get("riotIdTagline","").lower()) == (name.strip().lower(), tag.strip().lower())), None)
            if not me or me["championId"] != QUINN: continue
            if info.get("gameDuration", 0) < 300: continue   # remakes
            kept += 1
            opp = next((p for p in parts if p["teamId"] != me["teamId"] and p["teamPosition"] == me["teamPosition"] and me["teamPosition"]), None)
            perks = me["perks"]; prim, sec = perks["styles"][0], perks["styles"][1]
            sel = [s["perk"] for s in prim["selections"]] + [s["perk"] for s in sec["selections"]]
            st = perks.get("statPerks", {})
            final_items = [me[f"item{i}"] for i in range(6) if me[f"item{i}"]]
            row = {
                "match_id": mid, "date": datetime.fromtimestamp(info["gameCreation"]/1000, timezone.utc).strftime("%Y-%m-%d"),
                "patch": ".".join(info["gameVersion"].split(".")[:2]), "region": region.replace("1", ""), "player": rid, "tier": tier,
                "role": {"TOP":"Top","JUNGLE":"Jungle","MIDDLE":"Mid","BOTTOM":"Bot","UTILITY":"Support"}.get(me["teamPosition"], me["teamPosition"] or "?"),
                "opponent": CHAMPS.get(opp["championId"], opp["championId"]) if opp else "",
                "win": int(me["win"]), "kills": me["kills"], "deaths": me["deaths"], "assists": me["assists"],
                "cs": me["totalMinionsKilled"] + me["neutralMinionsKilled"], "minutes": round(info["gameDuration"]/60, 1),
                "gold": me["goldEarned"], "dmg_to_champs": me["totalDamageDealtToChampions"],
                "keystone": RUNES.get(sel[0], sel[0]), "primary_tree": STYLES.get(prim["style"], prim["style"]),
                "secondary_tree": STYLES.get(sec["style"], sec["style"]),
                "runes": ", ".join(RUNES.get(x, str(x)) for x in sel[1:]),
                "shards": " / ".join(SHARDS.get(st.get(k), str(st.get(k))) for k in ("offense", "flex", "defense")),
                "summoners": " + ".join(SPELLS.get(s, str(s)) for s in (me["summoner1Id"], me["summoner2Id"])),
                "boots": next((ITEMS[i] for i in final_items if i in BOOTS), ""),
                "final_items": " | ".join(ITEMS.get(i, str(i)) for i in final_items if i not in BOOTS),
                "gold_diff_15": "", "cs_diff_15": "", "item_order": "", "first_item": "", "second_item": "", "third_item": "",
                "skill_order_1_18": "",
            }
            if not a.no_timelines:
                tl = riot.get(f"https://{cl}.api.riotgames.com/lol/match/v5/matches/{mid}/timeline", os.path.join(CACHE, "timelines", f"{mid}.json"))
                if tl:
                    pid = me["participantId"]
                    oid = opp["participantId"] if opp else None
                    frames = tl["info"]["frames"]
                    if len(frames) > 15 and oid:
                        f15 = frames[15]["participantFrames"]
                        row["gold_diff_15"] = f15[str(pid)]["totalGold"] - f15[str(oid)]["totalGold"]
                        cs = lambda x: x["minionsKilled"] + x["jungleMinionsKilled"]
                        row["cs_diff_15"] = cs(f15[str(pid)]) - cs(f15[str(oid)])
                    bought, skills, undone = [], [], []
                    for fr in frames:
                        for ev in fr["events"]:
                            if ev.get("participantId") != pid: continue
                            if ev["type"] == "ITEM_PURCHASED": bought.append(ev["itemId"])
                            elif ev["type"] == "ITEM_UNDO" and ev.get("beforeId") in bought: bought.remove(ev["beforeId"])
                            elif ev["type"] == "SKILL_LEVEL_UP" and ev.get("levelUpType") == "NORMAL": skills.append(SKILL.get(ev["skillSlot"], "?"))
                    core = [i for i in bought if i in FINISHED and i not in BOOTS]
                    seen = []; [seen.append(i) for i in core if i not in seen]
                    row["item_order"] = " > ".join(ITEMS.get(i, str(i)) for i in seen)
                    for k, col in enumerate(("first_item", "second_item", "third_item")):
                        row[col] = ITEMS.get(seen[k], "") if len(seen) > k else ""
                    row["skill_order_1_18"] = " ".join(skills[:18])
            rows.append(row)
        print(f"[{n}/{len(players)}] {rid} ({region}): {kept} Quinn games kept from {len(ids)} ranked games  | API calls so far: {riot.calls}")
        write(rows, a.out)   # save progress after every player
    print(f"\nDone: {len(rows)} Quinn games -> {a.out}  (Data Dragon {ver})")

def write(rows, out):
    if not rows: return
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\nStopped - rerun the same command to resume from cache.")
