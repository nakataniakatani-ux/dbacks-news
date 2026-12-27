"""試合結果・順位・ワイルドカードを取得して、index.html に差し込むスクリプト"""
import json
import re
import html
import urllib.request
from datetime import datetime, timezone, timedelta, date

API = "https://statsapi.mlb.com/api/v1"
TEAM_ID = 109        # Dbacks
DIVISION_ID = 203    # ナ・リーグ西地区
WILDCARD_SPOTS = 3   # ワイルドカード出場枠
WILDCARD_ROWS = 6    # ワイルドカード表の表示チーム数
JST = timezone(timedelta(hours=9))
START, END = "<!--GAMES-->", "<!--/GAMES-->"
LAYOUT_OPEN = '<div class="layout"><main>'
LAYOUT_CLOSE = "</main></div><!--/layout-->"
JUMP = '<p class="jump"><a href="#side">試合結果・順位表へ ↓</a></p>'
HEADING = '<h2 class="sec">Dbacks関連ニュース</h2>'

# 背景写真(米空軍撮影・パブリックドメイン / Wikimedia Commons)
BG_FILE = "Reserve_A-10_Warthogs_Flyover_2023_World_Series_(8099146).jpg"
BG_URL = f"https://commons.wikimedia.org/wiki/Special:FilePath/{BG_FILE}?width=1600"
CREDIT = (
    '<p class="meta credit">背景写真: Staff Sgt. Tyler J. Bolken / '
    '米空軍(パブリックドメイン)via Wikimedia Commons</p>'
)

# フォント(Google Fonts): 見出し・数字=Oswald / 本文・日本語=Zen Kaku Gothic New
FONT_URL = (
    "https://fonts.googleapis.com/css2?family=Oswald:wght@500;700"
    "&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap"
)

TWO_WORD = ("Red Sox", "White Sox", "Blue Jays")

TABS = (
    '<nav class="tabs"><button type="button">試合</button>'
    '<button type="button">順位</button><button type="button">成績</button></nav>'
)
# 成績タブの中身は fetch_players.py が <!--P3--> の位置に差し込む
P3 = '<!--P3--><p class="meta nodata">成績データがありません</p>'

TABS_JS = """<script>
(function(){
  var tabs=document.querySelectorAll('#side .tabs button');
  var panels=document.querySelectorAll('#side .panel');
  function show(n){
    for(var i=0;i<tabs.length;i++){
      tabs[i].className=(i===n)?'on':'';
      panels[i].hidden=(i!==n);
    }
  }
  for(var i=0;i<tabs.length;i++){
    (function(n){tabs[n].addEventListener('click',function(){show(n);});})(i);
  }
  show(0);
})();
</script>"""

CSS = """<style>
@import url("__FONT__");
:root{--bg:#0d0709;--fg:#f2ece0;--sub:#b9a99a;--card:rgba(24,11,14,.90);
  --accent:#e3d4ad;--teal:#30ced8;
  --head:"Oswald","Zen Kaku Gothic New","Hiragino Sans",sans-serif;
  --body:"Zen Kaku Gothic New","Hiragino Sans",-apple-system,sans-serif}
body{font-family:var(--body);font-weight:500;line-height:1.7}
body::before{content:"";position:fixed;inset:0;z-index:-1;
  background:linear-gradient(180deg,rgba(30,30,32,.66),rgba(10,10,12,.88)),
  url("__BG__") center/cover no-repeat}
body{max-width:1080px}
h1{font-family:var(--head);font-weight:700;letter-spacing:.05em;
  background:linear-gradient(90deg,#a71930,#3a0a14 70%,#000);color:#e3d4ad;
  padding:12px 16px;border-radius:12px;margin:8px 0 6px;font-size:1.5rem;
  border-bottom:3px solid var(--teal)}
.layout{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}
.jump{margin:8px 0;font-size:.9rem}
.jump a{color:var(--teal)}
#side{scroll-margin-top:12px}
@media (min-width:860px){
  .layout{grid-template-columns:minmax(0,1fr) 340px;align-items:start;gap:24px}
  #side{position:sticky;top:12px;max-height:calc(100vh - 24px);overflow-y:auto}
  .jump{display:none}
}
.tabs{display:flex;gap:6px;margin:0 0 10px}
.tabs button{flex:1;padding:8px 0;border:0;border-bottom:3px solid transparent;border-radius:8px;
  cursor:pointer;font-family:var(--head);font-weight:700;font-size:.95rem;letter-spacing:.04em;
  background:rgba(24,11,14,.90);color:#b9a99a}
.tabs button.on{color:#e3d4ad;border-bottom-color:var(--teal);background:#2a1217}
.box,article{background:var(--card);border-top:3px solid #a71930;border-radius:10px;
  box-shadow:0 2px 8px rgba(0,0,0,.4)}
.box{padding:12px 14px;margin:0 0 12px}
article .ja{color:#f2ece0;font-weight:700}
article .ja:hover{color:var(--teal);text-decoration:underline}
article .en{font-family:var(--head);font-weight:500;letter-spacing:.02em}
article .sum{line-height:1.75}
.box h2,.sec{font-family:var(--head);font-weight:700;letter-spacing:.04em;
  font-size:1.05rem;margin:0 0 8px;color:#e3d4ad}
.box h2{border-bottom:1px solid rgba(48,206,216,.35);padding-bottom:6px;margin-bottom:6px}
.sec{margin:8px 0;border-left:4px solid var(--teal);padding-left:8px}
.box table{width:100%;border-collapse:collapse;font-size:.92rem}
.box td,.box th{padding:4px 6px;text-align:right;border-bottom:1px solid rgba(227,212,173,.12);
  font-family:var(--head);font-weight:500;letter-spacing:.02em}
.box tr:last-child td{border-bottom:none}
.box td:first-child,.box th:first-child{text-align:left}
.box th{color:var(--sub);font-weight:500;font-size:.8rem}
.box tr.me{background:rgba(167,25,48,.40);font-weight:700;color:#fff}
.box tr.me td{font-weight:700}
.box tr.me td:first-child{border-left:3px solid var(--teal)}
.box tr.cut td{border-bottom:2px dashed var(--teal)}
.pill{display:inline-block;min-width:1.9em;text-align:center;border-radius:6px;
  padding:1px 6px;font-weight:700;font-size:.85rem}
.pill.win{background:var(--teal);color:#06292c}
.pill.lose{background:#5a4a4d;color:#e8e0d8}
.pill.draw{background:#7a6a60;color:#fff}
.credit{margin-top:24px;text-align:center}
</style>""".replace("__BG__", BG_URL).replace("__FONT__", FONT_URL)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal-dbacks-news)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def tname(name):
    """チーム名を英語の短い名前にする(例: San Diego Padres → Padres)"""
    if "Diamondbacks" in name or name == "D-backs":
        return "Dbacks"
    for t in TWO_WORD:
        if name.endswith(t):
            return t
    return name.split()[-1]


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
            res, cls = "分", "draw"
        oname = html.escape(tname(opp["team"]["name"]))
        rows.append(
            f'<tr><td>{when:%m/%d}</td><td>{mark} {oname}</td>'
            f'<td>{ms}-{ps}</td><td><span class="pill {cls}">{res}</span></td></tr>'
        )
    result = (
        f'<table>{"".join(rows)}</table>' if rows
        else '<p class="meta">試合データがありません</p>'
    )

    rows = []
    for g in upcoming:
        me, opp, is_home, when = parse(g)
        mark = "vs" if is_home else "@"
        oname = html.escape(tname(opp["team"]["name"]))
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
        name = html.escape(tname(t["team"]["name"]))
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
    cands = cands[:WILDCARD_ROWS]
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
        name = html.escape(tname(t["team"]["name"]))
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
    games_block = standings_block = wildcard_block = ""

    try:
        start = today - timedelta(days=200)
        end = today + timedelta(days=14)
        data = get(f"{API}/schedule?sportId=1&teamId={TEAM_ID}&startDate={start}&endDate={end}")
        games = [g for d in data.get("dates", []) for g in d.get("games", [])]
        games_block = games_html(games)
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
        standings_block = standings_html(season, div_teams)
        print("地区順位:", len(div_teams), "チーム")
        wildcard_block = wildcard_html(season, all_teams)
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

    aside = (
        START + CSS + '<aside id="side">' + TABS
        + '<section class="panel">' + games_block + "</section>"
        + '<section class="panel">' + standings_block + wildcard_block + "</section>"
        + '<section class="panel">' + P3 + "</section>"
        + "</aside>" + TABS_JS + END
    )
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
