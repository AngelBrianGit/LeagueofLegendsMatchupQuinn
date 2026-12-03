#!/usr/bin/env python3
"""
Offline deep-dive on the Quinn games already downloaded into ./riot_cache.
No API key needed and no Riot calls; it only reads the cached match + timeline files.
Safe to run while quinn_firstblood.py is still downloading (it skips files mid-write).

    py quinn_deep_extract.py          (run from the folder that has riot_cache)

Writes quinn_deep.csv (one row per game). 
"""
import csv, glob, json, os, sys, urllib.request
from datetime import datetime, timezone

CACHE = "riot_cache"
QUINN = 133
FALLBACK_FINISHED = {6698,6676,3814,3036,3031,3033,6672,3095,6695,3153,3156,6697,3026,2523,6673,3071,6699,3032,
                     3139,3143,3179,3142,6694,3004,3072,3094,3046,3085,6675,3161,3748,3053,3074,6333,3508,6610,3302}
FALLBACK_NAMES = {6698:"Profane Hydra",6676:"The Collector",3814:"Edge of Night",3036:"Lord Dominik's Regards",3031:"Infinity Edge",3033:"Mortal Reminder",6672:"Kraken Slayer",3095:"Stormrazor",6695:"Serpent's Fang",3153:"Blade of The Ruined King",3156:"Maw of Malmortius",6697:"Hubris",3026:"Guardian Angel",2523:"Hexoptics C44",6673:"Immortal Shieldbow",3071:"Black Cleaver",6699:"Voltaic Cyclosword",3032:"Yun Tal Wildarrows",3139:"Mercurial Scimitar",3143:"Randuin's Omen",3179:"Umbral Glaive",3142:"Youmuu's Ghostblade",3072:"Bloodthirster",3046:"Phantom Dancer",3004:"Manamune",3006:"Berserker's Greaves",3009:"Boots of Swiftness",3047:"Plated Steelcaps",3111:"Mercury's Treads",3008:"Gluttonous Greaves"}
BOOTS = {3006,3008,3009,3047,3111,3158,3020,3010,3013,3170,3171,3172,3173,3174,3175,3176}

def load_items():
    try:
        with urllib.request.urlopen("https://ddragon.leagueoflegends.com/api/versions.json", timeout=20) as r:
            v = json.loads(r.read())[0]
        with urllib.request.urlopen(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/en_US/item.json", timeout=30) as r:
            data = json.loads(r.read())["data"]
        names = {int(k): x["name"] for k, x in data.items()}
        fin = {int(k) for k, x in data.items() if not x.get("into") and x.get("gold", {}).get("total", 0) >= 2000 and int(k) not in BOOTS}
        boots = {int(k) for k, x in data.items() if "Boots" in x.get("tags", []) and int(k) != 1001} | BOOTS
        champs = {}
        with urllib.request.urlopen(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/en_US/champion.json", timeout=30) as r:
            for c in json.loads(r.read())["data"].values(): champs[c["id"]] = c["name"]
        return names, fin, boots, champs
    except Exception:
        return dict(FALLBACK_NAMES), FALLBACK_FINISHED, BOOTS, {}

def zone(pos):
    if not pos: return ""
    x, y = pos.get("x", 0), pos.get("y", 0)
    if (x < 4200 and y < 4200) or (x > 10600 and y > 10600): return "Base"
    if x < 2200 or y > 12600 or (x < 4600 and y > 10200): return "Top lane"
    if y < 2200 or x > 12600 or (x > 10200 and y < 4600): return "Bot lane"
    if abs(x - y) < 1700: return "Mid lane"
    if abs((x + y) - 14800) < 1500: return "River"
    return "Jungle"

def load(p):
    try:
        with open(p, encoding="utf-8") as fh: return json.load(fh)
    except Exception: return None

def main():
    if not os.path.isdir(CACHE): sys.exit("No riot_cache folder here - run this from the folder where quinn_firstblood.py ran (Downloads).")
    INAMES, FIN, BOOT, CN = load_items()
    nm = lambda p: CN.get(p["championName"], p["championName"]) if p else ""
    iname = lambda i: INAMES.get(i, str(i))
    files = sorted(glob.glob(os.path.join(CACHE, "timelines", "*.json")))
    print(f"{len(files)} cached timelines found")
    rows = []
    for n, tp in enumerate(files, 1):
        mid = os.path.basename(tp)[:-5]
        m, tl = load(os.path.join(CACHE, "matches", mid + ".json")), load(tp)
        if not m or not tl: continue
        info = m["info"]; P = {p["participantId"]: p for p in info["participants"]}
        q = next((p for p in info["participants"] if p["championId"] == QUINN), None)
        if not q or info.get("gameDuration", 0) < 300: continue
        qid, qt, pos = q["participantId"], q["teamId"], q.get("teamPosition") or ""
        opp = next((p for p in info["participants"] if p["teamId"] != qt and pos and p.get("teamPosition") == pos), None)
        ejg = next((p for p in info["participants"] if p["teamId"] != qt and p.get("teamPosition") == "JUNGLE"), None)
        ajg = next((p for p in info["participants"] if p["teamId"] == qt and p.get("teamPosition") == "JUNGLE"), None)
        oid, ejid = (opp or {}).get("participantId"), (ejg or {}).get("participantId")
        enemies = [p for p in info["participants"] if p["teamId"] != qt]
        allies = [p for p in info["participants"] if p["teamId"] == qt and p is not q]
        e_dmg = sum(p.get("totalDamageDealtToChampions", 0) for p in enemies) or 1
        e_ap = sum(p.get("magicDamageDealtToChampions", 0) for p in enemies) / e_dmg
        ch = q.get("challenges", {}) or {}
        frames = tl["info"]["frames"]
        def diff(minute, key):
            if not oid or len(frames) <= minute: return ""
            f = frames[minute]["participantFrames"]; a, b = f[str(qid)], f[str(oid)]
            if key == "cs": return (a["minionsKilled"] + a["jungleMinionsKilled"]) - (b["minionsKilled"] + b["jungleMinionsKilled"])
            return a[key] - b[key]
        ev = [e for fr in frames for e in fr["events"]]
        kills = sorted([e for e in ev if e["type"] == "CHAMPION_KILL"], key=lambda e: e["timestamp"])
        T14 = 14 * 60000
        q_deaths_early = [e for e in kills if e.get("victimId") == qid and e["timestamp"] < T14]
        gank_deaths = [e for e in q_deaths_early if ejid and (e.get("killerId") == ejid or ejid in (e.get("assistingParticipantIds") or []))]
        solo_deaths_opp = [e for e in q_deaths_early if e.get("killerId") == oid and not e.get("assistingParticipantIds")]
        q_takedowns = [e for e in kills if e.get("killerId") == qid or qid in (e.get("assistingParticipantIds") or [])]
        roam = [e for e in q_takedowns if 0 < e["timestamp"] < T14 and zone(e.get("position")) not in ("Top lane", "Base")]
        lv6 = next((e["timestamp"] for e in ev if e["type"] == "LEVEL_UP" and e.get("participantId") == qid and e.get("level") == 6), None)
        opp_lv6 = next((e["timestamp"] for e in ev if e["type"] == "LEVEL_UP" and e.get("participantId") == oid and e.get("level") == 6), None)
        buys = [e for e in ev if e["type"] == "ITEM_PURCHASED" and e.get("participantId") == qid]
        fin = []
        for e in buys:
            if e["itemId"] in FIN and e["itemId"] not in [x[0] for x in fin]: fin.append((e["itemId"], e["timestamp"]))
        boots_t = next((e["timestamp"] for e in buys if e["itemId"] in BOOT), None)
        skills = "".join({1:"Q",2:"W",3:"E",4:"R"}.get(e.get("skillSlot"), "?") for e in ev
                         if e["type"] == "SKILL_LEVEL_UP" and e.get("participantId") == qid and e.get("levelUpType") == "NORMAL")[:18]
        towers = [e for e in ev if e["type"] == "BUILDING_KILL" and e.get("buildingType") == "TOWER_BUILDING"]
        lane_key = {"TOP":"TOP_LANE","MIDDLE":"MID_LANE","BOTTOM":"BOT_LANE"}.get(pos)
        my_outer = next((e["timestamp"] for e in towers if lane_key and e.get("laneType") == lane_key and e.get("towerType") == "OUTER_TURRET" and e.get("teamId") == qt), None)
        their_outer = next((e["timestamp"] for e in towers if lane_key and e.get("laneType") == lane_key and e.get("towerType") == "OUTER_TURRET" and e.get("teamId") != qt), None)
        plates_taken = sum(1 for e in ev if e["type"] == "TURRET_PLATE_DESTROYED" and e.get("killerId") == qid)
        mins = lambda t: round(t/60000, 2) if t else ""
        row = {
            "match_id": mid, "region": mid.split("_")[0].replace("1", ""), "patch": ".".join(info["gameVersion"].split(".")[:2]),
            "date": datetime.fromtimestamp(info["gameCreation"]/1000, timezone.utc).strftime("%Y-%m-%d"),
            "player": f'{q.get("riotIdGameName","")}#{q.get("riotIdTagline","")}', "role": pos.title(), "win": int(q["win"]),
            "game_min": round(info["gameDuration"]/60, 1), "surrender": int(q.get("gameEndedInSurrender", False) or q.get("gameEndedInEarlySurrender", False)),
            "lane_opponent": nm(opp), "enemy_jungler": nm(ejg), "ally_jungler": nm(ajg),
            "enemy_team": ", ".join(nm(p) for p in enemies), "ally_team": ", ".join(nm(p) for p in allies),
            "enemy_magic_dmg_share": round(e_ap, 3),
            "kills": q["kills"], "deaths": q["deaths"], "assists": q["assists"],
            "kill_participation": round(ch.get("killParticipation", 0), 3), "solo_kills": ch.get("soloKills", ""),
            "dmg_to_champs": q.get("totalDamageDealtToChampions"), "team_dmg_share": round(ch.get("teamDamagePercentage", 0), 3),
            "dmg_taken": q.get("totalDamageTaken"), "dmg_to_buildings": q.get("damageDealtToBuildings"),
            "turret_plates": ch.get("turretPlatesTaken", plates_taken), "turrets_killed": q.get("turretKills"),
            "first_tower_kill_or_assist": int(q.get("firstTowerKill", False) or q.get("firstTowerAssist", False)),
            "gold_per_min": round(ch.get("goldPerMinute", 0)), "cs": q["totalMinionsKilled"] + q["neutralMinionsKilled"],
            "lane_cs_first_10": ch.get("laneMinionsFirst10Minutes", ""), "max_cs_lead_on_opp": ch.get("maxCsAdvantageOnLaneOpponent", ""),
            "max_level_lead_on_opp": ch.get("maxLevelLeadLaneOpponent", ""),
            "early_laning_gold_xp_adv": ch.get("earlyLaningPhaseGoldExpAdvantage", ""), "laning_gold_xp_adv": ch.get("laningPhaseGoldExpAdvantage", ""),
            "vision_score": q.get("visionScore"), "wards_placed": q.get("wardsPlaced"), "wards_killed": q.get("wardsKilled"),
            "control_wards": q.get("visionWardsBoughtInGame"), "ult_casts": q.get("spell4Casts"),
            "time_dead_sec": q.get("totalTimeSpentDead"), "skillshots_dodged": ch.get("skillshotsDodged", ""),
            "grubs_herald_takedowns": (ch.get("voidMonsterKill", 0) or 0) + (ch.get("riftHeraldTakedowns", 0) or 0), "dragon_takedowns": ch.get("dragonTakedowns", ""),
            "gd_5": diff(5, "totalGold"), "gd_10": diff(10, "totalGold"), "gd_15": diff(15, "totalGold"), "gd_20": diff(20, "totalGold"),
            "xpd_10": diff(10, "xp"), "csd_10": diff(10, "cs"), "csd_15": diff(15, "cs"),
            "level6_min": mins(lv6), "opp_level6_min": mins(opp_lv6),
            "deaths_pre14": len(q_deaths_early), "gank_deaths_pre14": len(gank_deaths), "solo_deaths_to_opp_pre14": len(solo_deaths_opp),
            "roam_takedowns_pre14": len(roam), "roam_takedowns_after_6_pre14": sum(1 for e in roam if lv6 and e["timestamp"] >= lv6),
            "first_item": iname(fin[0][0]) if fin else "", "first_item_min": mins(fin[0][1]) if fin else "",
            "second_item": iname(fin[1][0]) if len(fin) > 1 else "", "second_item_min": mins(fin[1][1]) if len(fin) > 1 else "",
            "third_item": iname(fin[2][0]) if len(fin) > 2 else "", "third_item_min": mins(fin[2][1]) if len(fin) > 2 else "",
            "boots_min": mins(boots_t), "skill_order": skills,
            "own_lane_outer_tower_lost_min": mins(my_outer), "enemy_lane_outer_tower_taken_min": mins(their_outer),
        }
        for k in range(1, 21): row[f"gd_m{k}"] = diff(k, "totalGold")
        rows.append(row)
        if n % 250 == 0: print(f"  {n}/{len(files)}")
    if not rows: sys.exit("No complete Quinn games found in the cache yet.")
    with open("quinn_deep.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"Done: {len(rows)} games -> quinn_deep.csv")

if __name__ == "__main__":
    main()
