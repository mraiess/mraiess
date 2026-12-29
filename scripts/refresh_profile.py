#!/usr/bin/env python3
"""Refresh only the public profile cards. No access to private repositories."""
import argparse
from collections import Counter
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER = "mraiess"
ROOT = Path(__file__).resolve().parents[1]
THEMES = {
    "dark": dict(bg="#070c0b", panel="#101b18", stroke="#29483a", accent="#88f7b3",
                 muted="#9dad9d", fg="#f0f7ed", levels=["#15201b","#18513a","#268c55","#54cc87","#a0ffb6"],
                 amber="#ffc477", blue="#8ce0ec"),
    "light": dict(bg="#f4f8f3", panel="#e6efe7", stroke="#c4e4ce", accent="#12784a",
                  muted="#456256", fg="#132920", levels=["#e2eae2","#b4e3c1","#6ac589","#2f945a","#0b5731"],
                  amber="#a4580d", blue="#16748a"),
}

class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tips = {}
        self.tip = None
        self.parts = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and "data-date" in a and "data-level" in a and "id" in a:
            self.cells[a["id"]] = (a["data-date"], int(a["data-level"]))
        if tag == "tool-tip" and a.get("for", "").startswith("contribution-day-component-"):
            self.tip, self.parts = a["for"], []
    def handle_data(self, data):
        if self.tip:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.tip:
            self.tips[self.tip] = "".join(self.parts).strip()
            self.tip = None

def parse_calendar(html):
    parser = Calendar()
    parser.feed(html)
    result = []
    for key, (day, level) in parser.cells.items():
        if key not in parser.tips:
            raise ValueError(f"Missing tooltip for {day}")
        m = re.fullmatch(r"(No|[0-9,]+) contributions? on .+\.?", parser.tips[key])
        if not m or not 0 <= level <= 4:
            raise ValueError(f"Unexpected tooltip: {parser.tips[key]}")
        count = 0 if m[1] == "No" else int(m[1].replace(",", ""))
        if (count == 0) != (level == 0):
            raise ValueError(f"Count/level mismatch on {day}")
        result.append((date.fromisoformat(day), level, count))
    result.sort()
    # GitHub aligns the rolling year to calendar weeks, so its public
    # grid can include up to six extra days. Keep the actual counts,
    # but reject truncated, oversized, duplicate or gapped calendars.
    if not 365 <= len(result) <= 372 or any(b[0]-a[0] != timedelta(days=1) for a,b in zip(result,result[1:])):
        raise ValueError("Incomplete or non-contiguous contribution calendar")
    return result

def get(url, api=False):
    headers = {"User-Agent": "mraiess-profile-refresh", "Accept-Language": "en-US"}
    if api:
        headers.update({"Accept":"application/vnd.github+json",
                        "X-GitHub-Api-Version":"2022-11-28"})
        if os.getenv("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request(url, headers=headers), timeout=25) as r:
        return json.load(r) if api else r.read().decode("utf-8")

def public_repos():
    out = []
    for page in range(1, 101):
        data = get(f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}", True)
        if not isinstance(data, list):
            raise ValueError("Repository response is not a list")
        out.extend(r for r in data if not r["private"] and not r["fork"])
        if len(data) < 100:
            return out
    raise ValueError("Too many repository pages")

def external_prs():
    query = f"is:pr is:public author:{USER} -user:{USER}"
    all_prs = []
    total = None
    for page in range(1, 11):
        params = urlencode(dict(q=query, sort="updated", order="desc", per_page=100, page=page))
        data = get("https://api.github.com/search/issues?" + params, True)
        if data.get("incomplete_results") or data["total_count"] > 1000:
            raise ValueError("Incomplete pull request search")
        total = data["total_count"]
        all_prs.extend(data["items"])
        if len(all_prs) >= total:
            break
    if len(all_prs) != total or len({r["id"] for r in all_prs}) != total:
        raise ValueError("Inconsistent pull request pagination")
    return all_prs

def streaks(days):
    best = run = 0
    for _, _, count in days:
        run = run + 1 if count else 0
        best = max(best, run)
    # GitHub's final calendar date may still be in progress.
    latest = days[:-1] if days[-1][2] == 0 else days
    current = 0
    for _, _, count in reversed(latest):
        if not count:
            break
        current += 1
    return current, best

def text(x,y,s,size,color,weight=500,anchor="start",klass=""):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" class="{klass}">{escape(str(s))}</text>'

def rect(x,y,w,h,color,r=0,stroke=None,extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"'+(f' stroke="{stroke}"' if stroke else "")+f' {extra}/>'

CSS = """
text{font-family:ui-monospace,'DejaVu Sans Mono',Consolas,monospace}
.cell{animation:appear .45s both}.trail{animation:pulse 5s ease-in-out infinite}
.bar{animation:grow .8s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:left center}
.signal{animation:signal 3.8s ease-in-out infinite}.draw{stroke-dasharray:300;animation:draw 3.6s ease-in-out infinite}
@keyframes appear{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
@keyframes pulse{0%,100%{opacity:.25}50%{opacity:.95}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes signal{0%,100%{opacity:.55}50%{opacity:1}}
@keyframes draw{0%{stroke-dashoffset:300}55%,100%{stroke-dashoffset:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""

def svg(height, title, t, parts):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1520 {height}" role="img" aria-label="{escape(title,quote=True)}"><title>{escape(title)}</title><style>{CSS}</style>{rect(0,0,1520,height,t["bg"])}'+ "".join(parts) + '</svg>\n'

def activity(days, t):
    total=sum(c for _,_,c in days); active=sum(c>0 for _,_,c in days)
    current,best=streaks(days)
    parts=[text(55,55,"ACTIVITY / 12 MONTHS",24,t["accent"],700),
           text(1465,55,"PUBLIC GITHUB CALENDAR",20,t["muted"],anchor="end")]
    for i,(n,label) in enumerate([(total,"CONTRIBUTIONS"),(active,"ACTIVE DAYS"),(current,"CURRENT STREAK"),(best,"LONGEST STREAK")]):
        x=55+i*355
        parts += [rect(x,78,345,95,t["panel"],12,t["stroke"]),text(x+20,126,n,42,t["fg"],700),
                  text(x+20,151,label,17,t["muted"])]
    start=days[0][0]; offset=(start.weekday()+1)%7
    step=24; x0=151; y0=213
    last_month=None
    last_label_col=-10
    for i,(d,level,count) in enumerate(days):
        col,row=divmod(i+offset,7)
        x,y=x0+col*step,y0+row*step
        if d.month != last_month:
            if col < 52 and col-last_label_col >= 3 and not (i == 0 and d.day > 22):
                parts.append(text(x,y0-12,d.strftime("%b"),15,t["muted"]))
                last_label_col=col
            last_month=d.month
        parts.append(rect(x,y,17,17,t["levels"][level],4,extra=f'class="cell" style="animation-delay:{col*0.015:.3f}s"'))
    for i,label in [(1,"Mon"),(3,"Wed"),(5,"Fri")]:
        parts.append(text(92,y0+i*step+13,label,15,t["muted"]))
    parts += [text(55,412,f"{days[0][0].isoformat()} — {days[-1][0].isoformat()}",16,t["muted"]),
              text(1465,412,"DAILY REFRESH  /  LESS → MORE",16,t["muted"],anchor="end")]
    return svg(430,f"{total} contributions, {active} active days, current streak {current}, longest streak {best}.",t,parts)

def stats(repos, prs, t):
    bylang=Counter(r["language"] for r in repos if r.get("language"))
    total=sum(bylang.values())
    merged=sum(bool(p["pull_request"].get("merged_at")) for p in prs)
    opened=sum(p["state"]=="open" for p in prs)
    closed=len(prs)-opened-merged
    parts=[text(55,53,"SIGNAL / PUBLIC REPOSITORIES",24,t["accent"],700),
           text(1465,53,"PRIMARY LANGUAGES · NON-FORK REPOS",20,t["muted"],anchor="end"),
           rect(55,84,790,285,t["panel"],14,t["stroke"]),
           rect(865,84,600,285,t["panel"],14,t["stroke"]),
           text(80,124,"LANGUAGE DISTRIBUTION",22,t["fg"],700)]
    colors=[t["accent"],t["blue"],t["amber"],t["levels"][3],t["levels"][2],t["muted"]]
    top=bylang.most_common(6)
    for i,(lang,count) in enumerate(top):
        y=155+i*32
        parts += [text(80,y+17,lang,18,t["fg"]),rect(280,y,415,17,t["bg"],8),
                  rect(280,y,415*count/max(total,1),17,colors[i],8,extra='class="bar"'),
                  text(810,y+17,f"{count}/{total}",18,t["muted"],anchor="end")]
    parts += [text(895,124,"EXTERNAL PULL REQUESTS",22,t["fg"],700)]
    for i,(n,label,col) in enumerate([(opened,"OPEN",t["amber"]),(merged,"MERGED",t["accent"]),(closed,"CLOSED",t["muted"])]):
        x=900+i*180
        parts += [text(x,191,n,54,col,700),text(x,220,label,18,t["muted"])]
    parts += [text(895,271,f"{len(repos)} original public repositories",19,t["fg"]),
              text(895,308,"PR counts exclude my own repositories.",16,t["muted"]),
              text(55,405,"Languages count repositories, not skill level or lines of code.",17,t["muted"])]
    return svg(425,f"Public original repositories: {len(repos)}. External pull requests: {opened} open, {merged} merged, {closed} closed.",t,parts)

def oss(prs,t):
    parts=[text(55,55,"OPEN SOURCE / RECENT ACTIVITY",24,t["accent"],700),
           text(1465,55,"REAL PULL REQUEST STATUS",20,t["muted"],anchor="end")]
    for i,p in enumerate(prs[:3]):
        y=80+i*81
        repo=p["repository_url"].split("/repos/")[-1]
        title=p["title"]
        title=title[:77]+"…" if len(title)>78 else title
        status="MERGED" if p["pull_request"].get("merged_at") else p["state"].upper()
        color=t["accent"] if status=="MERGED" else (t["amber"] if status=="OPEN" else t["muted"])
        parts += [rect(55,y,1410,70,t["panel"],12,t["stroke"]),text(80,y+26,f"{repo}  #{p['number']}",18,t["muted"]),
                  text(80,y+53,title,22,t["fg"],600),
                  rect(1265,y+18,175,34,t["bg"],17,t["stroke"]),
                  f'<circle cx="1285" cy="{y+35}" r="5" fill="{color}" class="signal"/>',
                  text(1357,y+41,status,18,color,700,anchor="middle")]
    if not prs:
        parts.append(text(55,115,"No public external pull requests found.",22,t["muted"]))
    height=max(175,80+81*min(len(prs),3)+12)
    return svg(height,"Recent public external pull requests and GitHub status.",t,parts)

def footer(t):
    parts=[rect(55,22,1410,180,t["panel"],17,t["stroke"]),
           f'<path d="M90 148 V75 L137 119 L184 75 V148" fill="none" stroke="{t["accent"]}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" class="draw"/>',
           f'<path d="M90 148 V75 L137 119 L184 75 V148" fill="none" stroke="{t["fg"]}" stroke-width="2" opacity=".5"/>',
           text(235,93,"BUILD. TEST. IMPROVE.",34,t["fg"],700),
           text(235,134,"Always learning. Always shipping.",22,t["muted"]),
           rect(1090,60,340,90,t["bg"],12,t["stroke"]),
           text(1260,97,"mraiess.cv",23,t["accent"],700,"middle"),
           text(1260,127,"PORTFOLIO / CONNECT",15,t["muted"],anchor="middle"),
           f'<circle cx="1420" cy="36" r="5" fill="{t["accent"]}" class="signal"/>']
    return svg(224,"Build. Test. Improve. Mohamed Raiess.",t,parts)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--fixture-dir",type=Path,help="Use captured public responses for offline testing")
    a=ap.parse_args()
    if a.fixture_dir:
        days=parse_calendar((a.fixture_dir/"contributions.data").read_text())
        repos=[r for r in json.loads((a.fixture_dir/"repos.data").read_text()) if not r["private"] and not r["fork"]]
        pr_data=json.loads((a.fixture_dir/"prs.data").read_text())
        if pr_data["incomplete_results"] or len(pr_data["items"])!=pr_data["total_count"]:
            raise ValueError("Incomplete fixture")
        prs=pr_data["items"]
    else:
        days=parse_calendar(get(f"https://github.com/users/{USER}/contributions"))
        repos=public_repos()
        prs=external_prs()
    # All input must succeed before any output is replaced.
    outputs={}
    for theme,t in THEMES.items():
        for name,content in [("activity",activity(days,t)),("stats",stats(repos,prs,t)),("oss",oss(prs,t)),("footer",footer(t))]:
            outputs[ROOT/"assets"/f"studio-{name}-{theme}.svg"]=content
    for path,content in outputs.items():
        path.write_text(content,encoding="utf-8")
    print(f"{sum(c for _,_,c in days)} contributions, {len(repos)} original public repos, {len(prs)} external PRs; {len(outputs)} cards refreshed")

if __name__=="__main__":
    main()
