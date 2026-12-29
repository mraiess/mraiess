"""Build the Afterglow contribution animation and update only public project metadata.
Run from the repository root. Uses public GitHub HTML and REST data only.
"""
from pathlib import Path
from urllib.parse import quote
from refresh_profile import parse_calendar, get
from datetime import date, timedelta
from xml.sax.saxutils import escape
import re, json, os, urllib.request

ASSETS = Path('assets')
REPOS = ('Skill_Swap','RestoMargin')
LEVELS = ('NONE','FIRST_QUARTILE','SECOND_QUARTILE','THIRD_QUARTILE','FOURTH_QUARTILE')
PALETTE = ('#302347','#6546ac','#a470ee','#ff66b1','#ffce77')
LETTER_COLORS = ('#78f5ff','#90d4ff','#b8acff','#ee99ef','#ff79bf','#ff939f','#ffce78')
PIXELS = {
 'M':'10001 11011 10101 10101 10001 10001 10001',
 'R':'11110 10001 10001 11110 10100 10010 10001',
 'A':'01110 10001 10001 11111 10001 10001 10001',
 'I':'11111 00100 00100 00100 00100 00100 11111',
 'E':'11111 10000 10000 11110 10000 10000 11111',
 'S':'01111 10000 10000 01110 00001 00001 11110'
}
def fetch():
    # Same public-calendar parser that passed the profile workflow regression tests.
    days=[(d.isoformat(), level, count) for d, level, count in
          parse_calendar(get("https://github.com/users/mraiess/contributions"))]
    repos=[]
    for name in REPOS:
        url=f"https://api.github.com/repos/mraiess/{quote(name, safe='')}"
        repo=get(url, True)
        if repo.get('private') is not False or repo.get('full_name','').lower()!=f'mraiess/{name}'.lower():
            raise ValueError('Project must be public and match the original owner')
        commit=get(url+'/commits/'+quote(repo['default_branch'],safe=''),True)
        latest=commit['commit']['committer']['date'][:10]
        repos.append((name,repo.get('language') or '—',repo['stargazers_count'],latest))
    return {'days':days,'repos':repos}

def text(x,y,label,size=22,color='#c4b9df',anchor='start',weight=500):
    return f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" font-family="DejaVu Sans,Arial,sans-serif">{escape(str(label))}</text>'

def grid(days):
    if not 365<=len(days)<=372: raise ValueError('Expected a full year')
    first=date.fromisoformat(days[0][0])
    start=first-timedelta(days=(first.weekday()+1)%7)
    weeks=((date.fromisoformat(days[-1][0])-start).days//7)+1
    margin=(1200-(weeks-1)*20-16)//2
    records=[]
    for n,(key,level,count) in enumerate(days):
        d=date.fromisoformat(key)
        if d!=first+timedelta(days=n) or level not in range(5) or not isinstance(count,int) or count<0 or bool(count)!=bool(level):
            raise ValueError('Invalid calendar date or level')
        week,weekday=divmod((d-start).days,7)
        records.append((margin+week*20,110+weekday*20,PALETTE[level],count,d))
    return records

def split(records,needed):
    # Every lit day supplies a first tile. Busy days can split into more tiles
    # up to the actual number of contributions. No totals or Git history change.
    active=[i for i,r in enumerate(records) if r[3]]
    if not active:return []
    if len(active)>needed:
        return [active[(i*len(active))//needed] for i in range(needed)]
    assigned={i:1 for i in active}
    for _ in range(needed-len(active)):
        winner=max(active,key=lambda i:records[i][3]/(1+assigned[i]))
        assigned[winner]+=1
    return [i for i in active for _ in range(assigned[i])]

def plan(days):
    records=grid(days)
    targets=[(600-20*23-9+23*(i*6+x),100+23*y,LETTER_COLORS[i])
         for i,letter in enumerate('MRAIESS') for x in range(5)
         for y,row in enumerate(PIXELS[letter].split()) if row[x]=='1']
    sources=split(records,len(targets))
    used=set(); animated=[]
    for j,(idx,(tx,ty,end)) in enumerate(zip(sources,targets)):
        x,y,color,count,d=records[idx]
        # Destination columns settle in order, with a small vertical arc.
        delay=round(3.2*(tx-125)/930+(j*17%7)*.28,2)
        bend=((j*19)%45)-22
        dx,dy=tx-x,ty-y
        start=(0,0,color)
        mid=(round(dx*.45),round(dy*.4+bend),end)
        finish=(dx,dy,end)
        frames=[(0,start),(28+delay,start),(38+delay,mid),(49+delay,finish),
                (77+delay,finish),(86+delay,mid),(95+delay,start),(100,start)]
        animated.append((x,y,idx,frames))
        used.add(idx)
    return records,animated,used

def card(days):
    records,animated,used=plan(days)
    total=sum(row[3] for row in records)
    start,end=records[0][-1],records[-1][-1]
    title=f'{total:,} contributions · {start.isoformat()} – {end.isoformat()} · MRAIESS'
    css=['.cal{animation:cal 14s linear infinite}@keyframes cal{0%,27%,99%,100%{opacity:1}36%,87%{opacity:0}}',
         '.spark{opacity:0;animation:spark 14s linear infinite}@keyframes spark{0%,51%,85%,100%{opacity:0}57%,77%{opacity:1}}']
    base='<rect width="1200" height="326" rx="20" fill="#140e2d"/>'
    base+='<path d="M54 20Q56 40 73 41Q56 42 54 62Q52 42 35 41Q52 40 54 20Z" fill="#fd78be"/>'
    base+=text(89,52,'GitHub activity',33,'#fff3ff','start',700)+text(1151,50,f'{total:,} contributions',26,'#80eefb','end',600)
    base+='<path d="M48 69H1152" stroke="#392654" stroke-width="1.5"/>'
    calendar='';moving='';extra=''
    for i,(x,y,col,count,d) in enumerate(records):
        if d.day==1 and x<1099:
            calendar+=text(x,97,d.strftime('%b'),18)
        if i not in used:
            calendar+=f'<rect x="{x}" y="{y}" width="16" height="16" rx="3.5" fill="{col}"/>'
    calendar+=text(68,294,f'{start:%d %b %Y} – {end:%d %b %Y}',20)
    calendar+=text(925,294,'Less',19,anchor='end')+text(1132,294,'More',19,anchor='end')
    for j,col in enumerate(PALETTE):
        calendar+=f'<rect x="{943+25*j}" y="278" width="17" height="17" rx="4" fill="{col}"/>'
    if not animated:
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 326">'+base+calendar+'</svg>'
    for j,(x,y,index,frames) in enumerate(animated):
        stops=''.join(f'{pct:g}%{{transform:translate({dx}px,{dy}px);fill:{color}}}' for pct,(dx,dy,color) in frames)
        css.append(f'@keyframes a{j}{{{stops}}}')
        moving+=f'<rect x="{x}" y="{y}" width="16" height="16" rx="3.5" fill="{records[index][2]}" style="animation:a{j} 14s cubic-bezier(.35,.1,.44,1) infinite"/>'
    for x,y,k in [(75,151,1.2),(96,190,.58),(1117,202,1.15),(1099,169,.49),(344,282,.45),(864,285,.5)]:
        extra+=f'<path transform="translate({x} {y}) scale({k})" fill="#ffb5df" d="M0 -14Q1 -1 11 0Q1 1 0 14Q-1 1 -11 0Q-1 -1 0 -14Z"/>'
    extra+='<path d="M407 288H793" stroke="#754397" stroke-width="2"/><path d="M600 282l7 6 -7 6 -7 -6Z" fill="#ff80ba"/>'
    css.append('@media(prefers-reduced-motion:reduce){*{animation:none!important}}')
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="326" viewBox="0 0 1200 326" role="img">'
            f'<title>{title}</title><style>{"".join(css)}</style>'+base+
            f'<g class="cal">{calendar}</g><g class="spark" opacity="0">{extra}</g>{moving}</svg>')

def project_meta(repo):
    name,lang,stars,latest=repo
    if name not in REPOS or type(stars)!=int or stars<0:raise ValueError('Unexpected project')
    if not re.fullmatch(r'[A-Za-z0-9#. +–—-]{1,18}',lang):raise ValueError('Unexpected language')
    day=date.fromisoformat(latest)
    return text(52,262,f'{lang}   ·   ★ {stars}   ·   Latest commit  {day:%d %b %Y}',23,'#ded2f9')

def write_files(data,folder=ASSETS):
    outputs={folder/'afterglow-activity.svg':card(data['days'])}
    for name,repo in zip(('skillswap','restomargin'),data['repos'],strict=True):
        path=folder/('afterglow-'+name+'.svg')
        old=path.read_text('utf8')
        begin,end='<!--start-meta-->','<!--end-meta-->'
        if old.count(begin)!=1 or old.count(end)!=1:raise ValueError('Missing metadata markers')
        outputs[path]=old.split(begin)[0]+begin+project_meta(repo)+end+old.split(end)[1]
    for path,content in outputs.items():
        path.write_text(content,encoding='utf8')

if __name__=='__main__':
    write_files(fetch())
