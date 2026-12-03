#!/usr/bin/env python3
"""
Turn the Quinn workbook (Quinn_Matchup_Builds_*.xlsx) into data/quinn.json for the site.

    pip install openpyxl
    python scripts/build_data.py path/to/Quinn_Matchup_Builds_patch16.23.xlsx

The workbook must have been opened and saved in Excel (or recalculated) so formula
cells have values. The site only reads data/quinn.json.
"""
import json, re, sys, datetime
from openpyxl import load_workbook

NAMEFIX = {"FiddleSticks": "Fiddlesticks"}
def nm(x): return NAMEFIX.get(x, x)
def num(x, nd=4):
    if x is None or x == "" or isinstance(x, str): return None
    if isinstance(x, datetime.timedelta): return round(x.total_seconds())
    return round(float(x), nd)
OPT = re.compile(r"([^/(]+?)\s*\(([\d.]+)%,\s*([\d,]+)\s*g\)")
def options(s):
    """'Edge of Night (64.83%, 145 g) / The Collector (64.29%, 98 g)' -> [{item, wr, games}]"""
    out = []
    for part in str(s or "").split(" / "):
        m = OPT.search(part)
        if m: out.append({"item": m.group(1).strip(), "wr": round(float(m.group(2)) / 100, 4), "games": int(m.group(3).replace(",", ""))})
        elif part.strip() and part.strip() != "None": out.append({"item": part.strip(), "wr": None, "games": None})
    return out
def core_items(s):
    return [re.sub(r"\s*\(.*?\)", "", p).strip() for p in str(s or "").split("·") if p.strip()]

def main(path):
    wb = load_workbook(path, data_only=True)
    out = {"generated": datetime.date.today().isoformat(), "sources": {}}

    ov = wb["Overview"]; out["sources"]["lolalytics"] = ov["A2"].value
    # thresholds
    out["thresholds"] = {"hard": ov["B13"].value, "even": ov["B14"].value, "favored": ov["B15"].value}

    # Matchups (LoLalytics Diamond+)
    m = wb["Matchups"]; mu = {"Top": [], "Jungle": [], "Middle": []}
    for r in range(2, m.max_row + 1):
        role, opp = m.cell(r, 1).value, m.cell(r, 2).value
        if not opp: continue
        mu[role].append({"opp": nm(opp), "profile": m.cell(r, 3).value, "heals": m.cell(r, 4).value == "Y",
                         "wr": num(m.cell(r, 5).value), "d1": num(m.cell(r, 6).value, 2), "d2": num(m.cell(r, 7).value, 2),
                         "games": m.cell(r, 8).value})
    out["matchups"] = mu

    # Adjustments by profile
    aj = wb["Adjustments"]
    out["adjustments"] = {aj.cell(r, 1).value: aj.cell(r, 2).value for r in range(2, 11) if aj.cell(r, 1).value}

    # Builds by region
    b = wb["Builds by Region"]; builds = {}
    for r in range(1, b.max_row + 1):
        if b.cell(r, 2).value == "NA" and b.cell(r, 1).value in ("Top", "Jungle", "Middle"):
            role = b.cell(r, 1).value
            rows = {b.cell(r + k, 1).value: [b.cell(r + k, c).value for c in (2, 3, 4)] for k in range(1, 12)}
            for j, rg in enumerate(("NA", "EUW", "KR")):
                g = lambda lab: rows.get(lab, [None] * 3)[j]
                builds.setdefault(role, {})[rg] = {
                    "summary": g("Win rate / games"), "spells": g("Summoner spells"), "runes": g("Rune trees"),
                    "start": g("Starting items"), "core": core_items(g("Core (items 1–3)")), "core_text": g("Core (items 1–3)"),
                    "i4": options(g("Item 4")), "i5": options(g("Item 5")), "i6": options(g("Item 6")),
                    "skill_priority": g("Skill priority"), "skill_order": g("Skill order lvl 1–15")}
            builds[role]["base"] = rows.get("Combined base build", [None])[0]
    out["builds"] = builds

    rs = wb["Region Stats"]
    out["region_stats"] = [{"role": rs.cell(r, 1).value, "region": rs.cell(r, 2).value, "grade": rs.cell(r, 3).value,
                            "rank": rs.cell(r, 4).value, "wr": num(rs.cell(r, 5).value), "pick": num(rs.cell(r, 6).value),
                            "ban": num(rs.cell(r, 7).value), "games": rs.cell(r, 8).value, "patch": rs.cell(r, 9).value}
                           for r in range(4, 13) if rs.cell(r, 1).value]

    # One-trick matchup builds
    mb = wb["OTP Matchup Builds"]; otp = {"Top": {}, "Jungle": {}}
    def split_pct(s):
        mm = re.match(r"(.+?) \((\d+)%\)", str(s or ""));  return (mm.group(1), int(mm.group(2)) / 100) if mm else (s or "", None)
    def split_best(s):
        mm = re.match(r"(.+?) — (\d+)% / (\d+)", str(s or "")); return {"item": mm.group(1), "wr": int(mm.group(2)) / 100, "games": int(mm.group(3))} if mm else None
    for r in range(5, mb.max_row + 1):
        role, opp = mb.cell(r, 1).value, mb.cell(r, 2).value
        if role not in otp or not opp: continue
        ks, ks_share = split_pct(mb.cell(r, 15).value); bt, bt_share = split_pct(mb.cell(r, 18).value)
        bf = mb.cell(r, 14).value; bfm = re.match(r"(\d+)% / (\d+)", str(bf or ""))
        otp[role][nm(opp)] = {"games": mb.cell(r, 3).value, "wins": mb.cell(r, 4).value, "wr": num(mb.cell(r, 5).value),
            "recent_games": mb.cell(r, 6).value, "recent_wr": num(mb.cell(r, 7).value), "gd15": num(mb.cell(r, 8).value, 0),
            "kda": num(mb.cell(r, 9).value, 2),
            "first": {"item": mb.cell(r, 10).value, "share": num(mb.cell(r, 11).value), "wr": num(mb.cell(r, 12).value)},
            "best_first": {"item": mb.cell(r, 13).value, "wr": int(bfm.group(1)) / 100, "games": int(bfm.group(2))} if mb.cell(r, 13).value and bfm else None,
            "keystone": {"name": ks, "share": ks_share, "wr": num(mb.cell(r, 16).value)}, "best_keystone": split_best(mb.cell(r, 17).value),
            "boots": {"item": bt, "share": bt_share}, "best_boots": split_best(mb.cell(r, 19).value), "second": mb.cell(r, 20).value}
    out["otp_matchups"] = otp
    out["sources"]["otp"] = mb["A2"].value

    # One-trick season builds (recent columns)
    sb = wb["OTP Season Builds"]; season = {}
    for c0, role in ((1, "Top"), (9, "Jungle")):
        cat = None
        for r in range(5, sb.max_row + 1):
            v = sb.cell(r, c0).value
            if v is None: cat = None; continue
            if sb.cell(r, c0 + 1).value == "Games": cat = v; season.setdefault(role, {})[cat] = []; continue
            if cat:
                season[role][cat].append({"name": v, "games": sb.cell(r, c0 + 1).value, "share": num(sb.cell(r, c0 + 2).value),
                    "wr": num(sb.cell(r, c0 + 3).value), "recent_games": sb.cell(r, c0 + 4).value,
                    "recent_share": num(sb.cell(r, c0 + 5).value), "recent_wr": num(sb.cell(r, c0 + 6).value)})
    out["otp_season"] = season; out["sources"]["otp_season"] = sb["A2"].value

    # First blood per opponent (top)
    fb = wb["OTP First Blood"]; fbo = {}
    for r in range(5, fb.max_row + 1):
        opp = fb.cell(r, 6).value
        if not opp or fb.cell(r, 7).value is None or not isinstance(fb.cell(r, 7).value, (int, float)): continue
        v = [fb.cell(r, c).value for c in range(6, 21)]
        fbo[nm(opp)] = {"games": v[1], "wr": num(v[2]), "got_fb": num(v[3]), "fb_victim": num(v[4]), "lane_duel": num(v[5]),
                        "duel_won": num(v[6]), "wr_got_fb": num(v[7]), "wr_other": num(v[8]),
                        "first_kill_sec": num(v[9]), "first_death_sec": num(v[10]), "kills10": num(v[11], 2),
                        "deaths10": num(v[12], 2), "solo_kills_opp15": num(v[13], 2), "gd10": num(v[14], 0)}
    out["first_blood"] = fbo; out["sources"]["riot"] = fb["A1"].value
    fbs = {fb.cell(r, 1).value: {"games": fb.cell(r, 2).value, "share": num(fb.cell(r, 3).value), "wr": num(fb.cell(r, 4).value)}
           for r in range(5, 13) if fb.cell(r, 1).value}
    out["first_blood_summary"] = fbs

    # Early game per opponent + enemy jungler
    eg = wb["OTP Early Game"]; ego = {}
    for r in range(5, eg.max_row + 1):
        opp = eg.cell(r, 7).value
        if not opp or not isinstance(eg.cell(r, 8).value, (int, float)): continue
        v = [eg.cell(r, c).value for c in range(7, 29)]
        ego[nm(opp)] = {"games": v[1], "wr": num(v[2]), "gd5": num(v[3], 0), "gd10": num(v[4], 0), "gd15": num(v[5], 0),
                        "gd20": num(v[6], 0), "csd10": num(v[7], 1), "xpd10": num(v[8], 0), "deaths14": num(v[9], 2),
                        "gank_deaths14": num(v[10], 2), "solo_deaths14": num(v[11], 2), "solo_kills": num(v[12], 2),
                        "roams6": num(v[13], 2), "plates": num(v[14], 1), "lv6": num(v[15], 2), "opp_lv6": num(v[16], 2),
                        "first_item_min": num(v[17], 2), "dmg_share": num(v[20], 3), "first_item": v[21]}
    out["early_game"] = ego
    jg = {}; start = None
    for r in range(1, eg.max_row + 1):
        if eg.cell(r, 1).value == "Enemy jungler": start = r + 1; break
    if start:
        for r in range(start, eg.max_row + 1):
            name = eg.cell(r, 1).value
            if not isinstance(eg.cell(r, 2).value, (int, float)): break
            jg[nm(name)] = {"games": eg.cell(r, 2).value, "wr": num(eg.cell(r, 3).value), "gank_deaths14": num(eg.cell(r, 4).value, 2), "gd10": num(eg.cell(r, 5).value, 0)}
    out["enemy_junglers"] = jg
    def bucket(label):
        for r in range(1, eg.max_row + 1):
            if eg.cell(r, 1).value == label:
                rows = []
                for k in range(r + 1, r + 10):
                    if eg.cell(k, 1).value is None: break
                    rows.append({"label": str(eg.cell(k, 1).value), "games": eg.cell(k, 2).value, "wr": num(eg.cell(k, 4).value)})
                return rows
    out["early_buckets"] = {"gold10": bucket("Gold lead on lane opponent @10"), "gank_deaths": bucket("Deaths to enemy-jungler ganks before 14:00"),
                            "roams": bucket("Roam takedowns after level 6 (before 14:00)"), "first_item_time": bucket("First item finished at")}
    return out

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "Quinn_Matchup_Builds_patch16.23.xlsx"
    data = main(src)
    with open("data/quinn.json", "w", encoding="utf-8") as fh: json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    print("wrote data/quinn.json:", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in data.items()})
