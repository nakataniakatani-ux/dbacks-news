"""試合結果・順位・ワイルドカードを取得して、index.html に差し込むスクリプト"""
import json
import re
import html
import urllib.request
from datetime import datetime, timezone, timedelta, date

API = "https://statsapi.mlb.com/api/v1"
TEAM_ID = 109        # Dバックス
DIVISION_ID = 203    # ナ・リーグ西地区
WILDCARD_SPOTS = 3   # ワイルドカード出場枠
JST = timezone(timedelta(hours=9))
START, END = "<!--GAMES-->", "<!--/GAMES-->"
LAYOUT_OPEN = '<div class="layout"><main>'
LAYOUT_CLOSE = "</main></div><!--/layout-->"
JUMP = '<p class="jump"><a href="#side">試合結果・順位表へ ↓</a></p>'
HEADING = '<h2 class="sec">Dバックス関連ニュース</h2>'

# 背景写真(米空軍撮影・パブリックドメイン / Wikimedia Commons)
BG_FILE = "Reserve_A-10_Warthogs_Flyover_2023_World_Series_(8099146).jpg"
BG_URL = f"https://commons.wikimedia.org/wiki/Special:FilePath/{BG_FILE}?width=1600"
CREDIT = (
    '<p class="meta credit">背景写真: Staff Sgt. Tyler J. Bolken / '
    '米空軍(パブリックドメイン)via Wikimedia Commons</p>'
)

NAMES = {
    "Arizona Diamondbacks": "Dバックス", "Atlanta Braves": "ブレーブス",
    "Baltimore Orioles": "オリオールズ", "Boston Red Sox": "レッドソックス",
    "Chicago Cubs": "カブス", "Chicago White Sox": "ホワイトソックス",
    "Cincinnati Reds": "レッズ", "Cleveland Guardians": "ガーディアンズ",
    "Colorado Rockies": "ロッキーズ", "Detroit Tigers": "タイガース",
    "Houston Astros": "アストロズ", "Kansas City Royals": "ロイヤルズ",
    "Los Angeles Angels": "エンゼルス", "Los Angeles Dodgers": "ドジャース",
    "Miami Marlins": "マーリンズ", "Milwaukee Brewers": "ブルワーズ",
    "Minnesota Twins": "ツインズ", "New York Mets": "メッツ",
    "New York Yankees": "ヤンキース", "Athletics": "アスレチックス",
    "Oakland Athletics": "アスレチックス", "Philadelphia Phillies": "フィリーズ",
    "Pittsburgh Pirates": "パイレーツ", "San Diego Padres": "パドレス",
    "San Francisco Giants": "ジャイアンツ", "Seattle Mariners": "マリナーズ",
    "St. Louis Cardinals": "カージナルス", "Tampa Bay Rays": "レイズ",
    "Texas Rangers": "レンジャーズ", "Toronto Blue Jays": "ブルージェイズ",
    "Washington Nationals": "ナショナルズ",
}

CSS = """<style>
:root{--ov:rgba(255,255,255,.80)}
@media (prefers-color-scheme: dark){:root{--ov:rgba(10,10,14,.80)}}
body::before{content:"";position:fixed;inset:0;z-index:-1;
  background:linear-gradient(var(--ov),var(--ov)),url("__BG__") center/cover no-repeat}
body{max-width:1080px}
.layout{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}
.jump{margin:8px 0;font-size:.9rem}
.jump a{color:var(--accent)}
#side{scroll-margin-top:12px}
@media (min-width:860px){
  .layout{grid-template-columns:minmax(0,1fr) 340px;align-items:start;gap:24px}
  #side{position:sticky;top:12px;max-height:calc(100vh - 24px);overflow-y:auto}
  .jump{display:none}
}
.box{background:var(--card);border-radius:10px;padding:12px 14px;margin:0 0 12px}
.box h2,.sec{font-size:1rem;margin:0 0 8px;color:var(--accent)}
.sec{margin:8px 0;border-left:4px solid #a71930;padding-left:8px}
.box table{width:100%;border-collapse:collapse;font-size:.9rem}
.box td,.box th{padding:4px 6px;text-align:right}
.box td:first-child,.box th:first-child{text-align:left}
.box th{color:var(--sub);font-weight:normal;font-size:.8rem}
.box tr.me{font-weight:bold}
.box tr.cut td{border-bottom:2px dashed #a71930}
.win{color:#2e8b57;font-weight:bold}
.lose{color:#c0392b;font-weight:bold}
.credit{margin-top:24px;text-align:center}
</style>""".replace("__BG__", BG_URL)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal-dbacks-news)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def ja(name):
    return NAMES.get(name, name)


def parse(g):
    home, away = g["teams"]["home"], g["teams"]["away"]
    is_home = home["team"]["id"] == TEAM_ID
    me, opp = (home, away) if is_home else (away, home)
    when = datetime.fromisoformat(g["gameDate"].replace("Z", "+00:00")).astimezone(JST)
    return me, opp, is_home, when


def games_html(games):
    finals = [g for g in games if g["status"]["abstractGameState"] == "Final"][-5:][::-1]
    upcoming = [g for g in games if g["status"]["abstractGameState"] == "Preview"][:3]

    rows = []
    for g in finals:
        me, opp, is_home, when = parse(g)
        mark = "vs" if is_home else "@"
        ms, ps = me.get("score", 0), opp.get("score", 0)
        if ms > ps:
            res, cls = "勝", "win"
        elif ms < ps:
            res, cls = "負", "lose"
        else:
            res, cls = "分", ""
        oname = html.escape(ja(opp["team"]["name"]))
        rows.append(
            f'<tr><td>{when:%m/%d}</td><td>{mark} {oname}</td>'
            f'<td>{ms}-{ps}</td><td class="{cls}">{res}</td></tr>'
        )
    result = (
        f'<table>{"".join(rows)}</table>' if rows
        else '<p class="meta">試合データがありません</p>'
    )

    rows = []
    for g in upcoming:
        me, opp, is_home, when = parse(g)
        mark = "vs" if is_home else "@"
        oname = html.escape(ja(opp["team"]["name"]))
        rows.append(f'<tr><td>{when:%m/%d %H:%M}</td><td>{mark} {oname}</td></tr>')
    nxt = (
        f'<table>{"".join(rows)}</table>' if rows
        else '<p class="meta">次の試合は未定です(オフシーズン中)</p>'
    )

    return (
        f'<div class="box"><h2>直近の試合結果</h2>{result}</div>'
        f'<div class="box"><h2>次の試合(日本時間)</h2>{nxt}</div>'
    )


def standings_html(season, teams):
    if not teams:
        return ""
    rows = []
    for t in teams:
        cls = ' class="me"' if t["team"]["id"] == TEAM_ID else ""
        name = html.escape(ja(t["team"]["name"]))
        rows.append(
            f'<tr{cls}><td>{name}</td><td>{t["wins"]}</td><td>{t["losses"]}</td>'
            f'<td>{t["winningPercentage"]}</td><td>{t["gamesBack"]}</td></tr>'
        )
    head = "<tr><th>チーム</th><th>勝</th><th>敗</th><th>勝率</th><th>差</th></tr>"
    return (
        f'<div class="box"><h2>ナ・リーグ西地区 順位({season}年)</h2>'
        f'<table>{head}{"".join(rows)}</table></div>'
    )


def wildcard_html(season, all_teams):
    """地区首位以外のチームを勝率順に並べ、上位3チームを出場圏とする"""
    cands = [t for t in all_teams if str(t.get("divisionRank")) != "1"]
    if len(cands) <= WILDCARD_SPOTS:
        return ""
    cands.sort(key=lambda t: (float(t["winningPercentage"]), t["wins"]), reverse=True)
    cands = cands[:8]
    ref = cands[WILDCARD_SPOTS - 1]
    ref_diff = ref["wins"] - ref["losses"]

    rows = []
    for i, t in enumerate(cands, 1):
        diff = ((t["wins"] - t["losses"]) - ref_diff) / 2
        if diff > 0:
            gap = f"+{diff:g}"
        elif diff == 0:
            gap = "-"
        else:
            gap = f"{-diff:g}"
        classes = []
        if t["team"]["id"] == TEAM_ID:
            classes.append("me")
        if i == WILDCARD_SPOTS:
            classes.append("cut")
        cls = f' class="{" ".join(classes)}"' if classes else ""
        name = html.escape(ja(t["team"]["name"]))
        rows.append(
            f'<tr{cls}><td>{i}. {name}</td><td>{t["wins"]}</td><td>{t["losses"]}</td>'
            f'<td>{t["winningPercentage"]}</td><td>{gap}</td></tr>'
        )
    head = "<tr><th>チーム</th><th>勝</th><th>敗</th><th>勝率</th><th>差</th></tr>"
    note = '<p class="meta">地区首位を除く。点線より上が出場圏(3位との差)</p>'
    return (
        f'<div class="box"><h2>ナ・リーグ ワイルドカード争い({season}年)</h2>'
        f'<table>{head}{"".join(rows)}</table>{note}</div>'
    )


def main():
    today = date.today()
    season = today.year if today.month >= 3 else today.year - 1
    blocks = []

    try:
        start = today - timedelta(days=200)
        end = today + timedelta(days=14)
        data = get(f"{API}/schedule?sportId=1&teamId={TEAM_ID}&startDate={start}&endDate={end}")
        games = [g for d in data.get("dates", []) for g in d.get("games", [])]
        blocks.append(games_html(games))
        print("試合データ:", len(games), "試合")
    except Exception as ex:
        print("試合データの取得に失敗:", repr(ex))

    try:
        data = get(f"{API}/standings?leagueId=104&season={season}&standingsTypes=regularSeason")
        div_teams, all_teams = [], []
        for rec in data.get("records", []):
            all_teams.extend(rec["teamRecords"])
            if rec.get("division", {}).get("id") == DIVISION_ID:
                div_teams = rec["teamRecords"]
        blocks.append(standings_html(season, div_teams))
        print("地区順位:", len(div_teams), "チーム")
        blocks.append(wildcard_html(season, all_teams))
        print("ワイルドカード:", len(all_teams), "チームから算出")
    except Exception as ex:
        print("順位表の取得に失敗:", repr(ex))

    with open("index.html", encoding="utf-8") as f:
        page = f.read()

    # 前回差し込んだ内容を全部消してから入れ直す
    page = re.sub(re.escape(START) + ".*?" + re.escape(END), "", page, flags=re.S)
    page = page.replace(LAYOUT_OPEN, "").replace(LAYOUT_CLOSE, "")
    page = re.sub(
        r'<p class="jump">.*?</p>|<h2 class="sec">.*?</h2>|<p class="meta credit">.*?</p>',
        "", page, flags=re.S,
    )

    aside = START + CSS + '<aside id="side">' + "".join(blocks) + "</aside>" + END
    first = page.find("<article>")
    last = page.rfind("</article>")
    if first != -1 and last != -1:
        last += len("</article>")
        page = (
            page[:first] + LAYOUT_OPEN + JUMP + HEADING + page[first:last]
            + "</main>" + aside + "</div><!--/layout-->" + page[last:]
        )
    else:
        page = page.replace("</body>", aside + "</body>")
    page = page.replace("</body>", CREDIT + "</body>")

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page)
    print("index.html を更新しました")


if __name__ == "__main__":
    main()
