# Quinn Build Planner

A one-page site that recommends Quinn's build path for a given role, region and enemy team.

Pick **Top / Jungle / Mid**, a region (**NA / EUW / KR**) and up to five enemy champions. The page lays out:

- **Build path:** start item → first item → boots → items 2–6, each with the win rate and game count behind it.
- **Matchup:** Diamond+ win rate and rating, the one-tricks' record, gold leads, first-blood odds, and how hard the enemy jungler ganks.
- **Runes, spells, skills:** keystone (with a better-performing alternative when the data shows one), summoners, full skill order.
- **Why this build:** every choice tagged with where it came from: `D+ 16.23` (LoLalytics), `One-tricks` (onetricks.gg / Riot API) or `Comp rule` (general itemization logic for the enemy team's damage, tanks, healing, assassins and CC).

It's a static site: `index.html` plus `data/quinn.json`. No build step, no server code.

## Run it locally

Browsers block `fetch()` from `file://`, so serve the folder instead of double-clicking `index.html`:

```
python -m http.server 8000
```

Then open http://localhost:8000.

## Host it on GitHub Pages

1. The site lives in this repo: https://github.com/AngelBrianGit/LeagueofLegendsMatchupQuinn
2. In the repo: **Settings → Pages → Build and deployment → Source: Deploy from a branch**, branch `main`, folder `/ (root)`.
3. The site appears at https://angelbriangit.github.io/LeagueofLegendsMatchupQuinn/ within a minute or two.

## Refresh the data (each patch)

The site only reads `data/quinn.json`. It's built from the analysis workbook (`Quinn_Matchup_Builds_patch16.23.xlsx`):

```
pip install openpyxl
python scripts/build_data.py path/to/Quinn_Matchup_Builds_patch16.23.xlsx
```

Open and save the workbook in Excel first so formula cells have values. Commit the new `data/quinn.json`; Pages redeploys on push.

The workbook itself is assembled from three sources:

| Source | What it gives | How it's pulled |
|---|---|---|
| [LoLalytics](https://lolalytics.com/lol/quinn/build/) Diamond+ | Matchup win rates, region builds, skill orders | Read from the counters and build pages per role, region and patch |
| [onetricks.gg](https://www.onetricks.gg/champions/ranking/Quinn) | ~12,000 Master+ one-trick games: items, runes, boots per opponent | Collected from the build page for every region × role × opponent |
| [Riot API](https://developer.riotgames.com/) match-v5 + timelines | First blood, gold @5/10/15/20, gank deaths, roams, plates | `scripts/quinn_firstblood.py`, then `scripts/quinn_deep_extract.py` |

### Riot API scripts

```
set RIOT_API_KEY=RGAPI-your-key          (Windows; use export on macOS/Linux)
python scripts/quinn_firstblood.py --ids quinn_onetricks_match_ids.csv --patch-min 16.20
python scripts/quinn_deep_extract.py
```

- A free development key from developer.riotgames.com expires every 24 hours. Keep it out of the repo (`.gitignore` covers `.env`).
- Responses are cached in `riot_cache/` (about 2 GB for 2,000 games), which is ignored by git.
- `scripts/quinn_riot_pull.py` is an alternative that scans each player's recent games instead of using a match list.

## How the recommendation works

In `index.html`, function `plan()`:

1. **First item:** the one-tricks' most-built first item against that opponent; switches to the best-performing one when it has 8+ games and wins at least 5 points more. Falls back to the region's Diamond+ core.
2. **Boots:** Mercury's Treads into 3+ magic-damage threats (or heavy CC with 2+), Plated Steelcaps into 2+ auto-attack carries with little magic, otherwise the best one-trick boots for the matchup or the region default.
3. **Items 2–3:** Lord Dominik's Regards early into 2+ tanks or a tank laner; Edge of Night into 2+ assassins, 3+ heavy CC or an assassin laner; Mortal Reminder into 2+ healers or a healing laner; otherwise the region core.
4. **Items 4–6:** Infinity Edge if missing, then the region's most-played 4th/5th items, with the last slot defensive: Maw of Malmortius into magic burst, Immortal Shieldbow into AD assassins or auto carries, otherwise Guardian Angel.

Champion profiles (class, damage type, healing, heavy CC) are a hand-written table at the top of the script; edit it as champions change.

## Legal

Quinn Build Planner isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc.

Stats come from LoLalytics, onetricks.gg and the Riot Games API; check each site's terms before you publish their data.
