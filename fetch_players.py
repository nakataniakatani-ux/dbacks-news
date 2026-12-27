"""選手成績(MLB公式)からチーム内ランキングを作り、index.html に差し込むスクリプト"""
import json
import re
import html
import urllib.request
from datetime import date

API = "https://statsapi.mlb.com/api/v1"
TEAM_ID = 109        # Dbacks
START, END = "<!--PLAYERS-->", "<!--/PLAYERS-->"
MARKER = "<!--P3-->"
TOP = 5
FG_URL = "https://www.fangraphs.com/teams/diamondbacks"

# (表示名, 項目名, 大きいほど上位か, 最低条件)
HITTING = [
    ("OPS", "ops", True, "pa"),
    ("出塁率", "obp", True, "pa"),
    ("長打率", "slg", True, "pa"),
    ("本塁打", "homeRuns", True, None),
    ("盗塁", "stolenBases", True, None),
]
PITCHING = [
    ("防御率", "era", False, "ip"),
    ("イニング数", "inningsPitched", True, None),
    ("K%", "kPct", True, "ip"),
    ("BB%", "bbPct", False, "ip"),
]
RATE_KEYS = {"avg", "ops", "obp", "slg", "era", "kPct", "bbPct"}
PCT_KEYS = {"kPct", "bbPct"}

CSS = """<style>
.rank summary{cursor:pointer;font-weight:bold;color:#e3d4ad;padding:6px 0;
  border-bottom:1px solid rgba(48,206,216,.25)}
.rank summary:hover{color:#30ced8}
.rank .sub{color:#b9a99a;font-size:.8rem;font-weight:normal}
.rank h3{font-size:.9rem;margin:12px 0 4px;color:#30ced8}
.rank a{color:#30ced8}
.rank .fg{margin:12px 0 0;font-size:.85rem}
</style>"""


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal-dbacks-news)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def innings(v):
    """投球回 '150.1' を 150.33 のような数にする"""
    try:
        whole, _, frac = str(v).partition(".")
        return int(whole) + int(frac or 0) / 3
    except ValueError:
        return 0.0


def derive(st):
    """K% と BB% を計算して成績に足す(奪三振・与四球 ÷ 対戦打者数)"""
    st = dict(st)
    bf = num(st.get("battersFaced"))
    if bf:
        so, bb = num(st.get("strikeOuts")), num(st.get("baseOnBalls"))
        if so is not None:
            st["kPct"] = so / bf * 100
        if bb is not None:
            st["bbPct"] = bb / bf * 100
    return st


def team_games(season):
    try:
        data = get(f"{API}/standings?leagueId=104&season={season}&standingsTypes=regularSeason")
        for rec in data.get("records", []):
            for t in rec["teamRecords"]:
                if t["team"]["id"] == TEAM_ID:
                    return t["wins"] + t["losses"]
    except Exception as ex:
        print("試合数の取得に失敗:", repr(ex))
    return 162


def fetch_players(group, season):
    """選手ごとの成績を [(名前, 成績)] で返す"""
    out = []
    try:
        url = (f"{API}/stats?stats=season&group={group}&season={season}"
               f"&sportId=1&teamId={TEAM_ID}&playerPool=ALL&limit=200")
        data = get(url)
        for sp in data.get("stats", [{}])[0].get("splits", []):
            if sp.get("team", {}).get("id", TEAM_ID) != TEAM_ID:
                continue
            p = sp.get("player", {})
            out.append((p.get("fullName", "?"), derive(sp.get("stat", {}))))
    except Exception as ex:
        print(f"{group}の取得に失敗(方法1):", repr(ex))
    if out:
        return out

    try:
        url = (f"{API}/teams/{TEAM_ID}/roster?rosterType=fullSeason&season={season}"
               f"&hydrate=person(stats(group=[{group}],type=[season],season={season}))")
        data = get(url)
        for r in data.get("roster", []):
            p = r.get("person", {})
            for s in p.get("stats", []):
                for sp in s.get("splits", [])[:1]:
                    out.append((p.get("fullName", "?"), derive(sp.get("stat", {}))))
    except Exception as ex:
        print(f"{group}の取得に失敗(方法2):", repr(ex))
    return out


def ranking(players, key, high, need, games):
    rows = []
    for name, st in players:
        if key == "inningsPitched":
            v = innings(st.get("inningsPitched"))
        else:
            v = num(st.get(key))
        if v is None:
            continue
        if need == "pa" and (num(st.get("plateAppearances")) or 0) < 3.1 * games:
            continue
        if need == "ip" and innings(st.get("inningsPitched")) < games:
            continue
        if key not in RATE_KEYS and v <= 0:
            continue
        shown = f"{v:.1f}%" if key in PCT_KEYS else st.get(key)
        rows.append((v, name, shown))
    rows.sort(key=lambda r: (-r[0] if high else r[0], r[1]))
    return rows[:TOP]


def section(title, cats, players, games):
    if not players:
        return ""
    parts = [f"<h3>{title}</h3>"]
    first = True
    for label, key, high, need in cats:
        rows = ranking(players, key, high, need, games)
        if not rows:
            continue
        note = {"pa": "(規定打席以上)", "ip": "(規定投球回以上)"}.get(need, "")
        body = "".join(
            f"<tr><td>{n}. {html.escape(name)}</td><td>{html.escape(str(val))}</td></tr>"
            for n, (v, name, val) in enumerate(rows, 1)
        )
        is_open = " open" if first else ""
        first = False
        parts.append(
            f'<details{is_open}><summary>{label} <span class="sub">{note}</span></summary>'
            f"<table>{body}</table></details>"
        )
    return "".join(parts)


def main():
    today = date.today()
    season = today.year if today.month >= 3 else today.year - 1
    games = team_games(season)

    hit = fetch_players("hitting", season)
    pit = fetch_players("pitching", season)
    print("打者:", len(hit), "人 / 投手:", len(pit), "人(チーム", games, "試合)")
    if not hit and not pit:
        print("選手成績を取得できなかったので、何も追加しません")
        return

    link = (f'<p class="fg meta">データはMLB公式です。'
            f'<a href="{FG_URL}" target="_blank" rel="noopener">'
            f'FanGraphsでDbacksの成績を見る ↗</a></p>')
    block = (
        START + CSS
        + f'<div class="box rank"><h2>チーム内ランキング({season}年)</h2>'
        + section("打者", HITTING, hit, games)
        + section("投手", PITCHING, pit, games)
        + link
        + "</div>" + END
    )

    with open("index.html", encoding="utf-8") as f:
        page = f.read()
    page = re.sub(re.escape(START) + ".*?" + re.escape(END), "", page, flags=re.S)
    page = re.sub(r'<p class="meta nodata">.*?</p>', "", page, flags=re.S)
    if MARKER in page:
        page = page.replace(MARKER, MARKER + block, 1)
    elif "</aside>" in page:
        page = page.replace("</aside>", block + "</aside>", 1)
    else:
        print("差し込み先(サイドバー)が見つかりません")
        return
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page)
    print("チーム内ランキングを追加しました")


if __name__ == "__main__":
    main()
