import sys, json, subprocess, datetime as dt, urllib.parse
sys.path.insert(0, 'scripts')
import bot_claims as bc

NOW = dt.datetime.now(dt.timezone.utc)
def gh(args):
    r = subprocess.run(['gh']+args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write('GHFAIL:'+' '.join(args)+':'+r.stderr.strip()+'\n')
        return ''
    return r.stdout

# 1. enumerate open threads with bot-claim in comments (search API, paginated)
nums=[]
page=1
while True:
    q='repo:asimov-agent/llgenie is:open bot-claim in:comments'
    raw=gh(['api',f'search/issues?q={urllib.parse.quote(q)}&per_page=100&page={page}'])
    if not raw: break
    obj=json.loads(raw)
    items=obj.get('items',[])
    nums += [i['number'] for i in items]
    if len(items)<100: break
    page+=1
nums=sorted(set(nums))
print(f'THREADS={len(nums)} NOW={NOW.strftime("%Y-%m-%dT%H:%M:%SZ")}')

def get_comments(n):
    out=[]; p=1
    while True:
        raw=gh(['api',f'repos/asimov-agent/llgenie/issues/{n}/comments?per_page=100&page={p}'])
        if not raw: break
        arr=json.loads(raw)
        out+=arr
        if len(arr)<100: break
        p+=1
    return out

live=[]; expired=[]; released=[]; total_claims=0; total_done=0
import concurrent.futures
comments_map={}
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
    futs={ex.submit(get_comments,n):n for n in nums}
    for f in concurrent.futures.as_completed(futs):
        comments_map[futs[f]]=f.result()

live=[]; expired=[]; released=[]
for n in nums:
    cs=comments_map.get(n,[])
    events=[]
    for c in cs:
        body=c.get('body') or ''
        m=bc.CLAIM_RE.search(body)
        d=bc.DONE_RE.search(body)
        if m:
            at=dt.datetime.strptime(m.group('at'),'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
            ttl=dt.timedelta(minutes=int(m.group('ttl'))) if m.group('ttl') else None
            events.append({'at':at,'type':'claim','bot':m.group('bot').lower(),'work':m.group('work'),'ttl':ttl,'run':m.group('run'),'cid':c.get('id')})
            total_claims+=1
        if d:
            at=dt.datetime.strptime(d.group('at'),'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
            kind=(d.group('what') or '').strip().lower()
            events.append({'at':at,'type':'done','bot':d.group('bot').lower(),'kind':kind,'cid':c.get('id')})
            total_done+=1
    events.sort(key=lambda e:e['at'])
    claims=[e for e in events if e['type']=='claim']
    for idx,C in enumerate(claims):
        # superseded by a later claim from same bot, or released by a later bot-done
        later=[e for e in events if e['at']>C['at'] or (e['at']==C['at'] and e is not C)]
        later_same_claim=[e for e in later if e['type']=='claim' and e['bot']==C['bot']]
        later_done=[e for e in later if e['type']=='done']
        if later_same_claim or later_done:
            released.append((n,C['at'],C['bot'],C['work'],C['cid']))
            continue
        window=C['ttl'] or bc.CLAIM_TTL
        age=NOW-C['at']
        if age<=window:
            live.append((n,C['at'],C['bot'],C['work'],window,C['run'],C['cid']))
        else:
            expired.append((n,C['at'],C['bot'],C['work'],window,C['run'],C['cid']))

print(f'TOTAL_CLAIM_MARKERS={total_claims} TOTAL_DONE_MARKERS={total_done}')
print(f'LIVE={len(live)} EXPIRED={len(expired)} RELEASED={len(released)}')
print('--- LIVE ---')
for n,at,bot,work,win,run,cid in sorted(live,key=lambda x:-x[1].timestamp()):
    print(f'#{n} cid={cid} {bot} {work} ttl={int(win.total_seconds()//60)}m at={at.strftime("%Y-%m-%dT%H:%M:%SZ")} run={run}')
print('--- EXPIRED (newest 12) ---')
for n,at,bot,work,win,run,cid in sorted(expired,key=lambda x:-x[1].timestamp())[:12]:
    print(f'#{n} cid={cid} {bot} {work} ttl={int(win.total_seconds()//60)}m at={at.strftime("%Y-%m-%dT%H:%M:%SZ")} exp={(at+win).strftime("%Y-%m-%dT%H:%M:%SZ")} run={run}')
