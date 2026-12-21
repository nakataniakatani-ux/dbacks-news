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

if __name__ == "__main__":
    main()
