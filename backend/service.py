import itertools,json
from datetime import date,datetime
from db import conn
from ai import analyze
from sporttery import fetch_matches

async def generate():
    matches,source_updated=await fetch_matches()
    # A Sporttery business day can contain fixtures that kick off after midnight.
    # The API may also repeat a fixture, so make the refresh idempotent by its
    # stable upstream identifier instead of relying on match_time's calendar day.
    matches=list({m['source_id']:m for m in matches}.values())
    if len(matches)<2:return {'matches':len(matches),'recommendation':False,'reason':'可分析赛事少于两场'}
    ai_input=[{k:v for k,v in m.items() if k!='source_id'} for m in matches]
    predictions=await analyze(ai_input); candidates=[]
    for m,p in zip(matches,predictions):
        mid=m['source_id']
        pick=p['pick']; odds=m[['home_odds','draw_odds','away_odds'][['主胜','平','客胜'].index(pick)]]; candidates.append((mid,m,p,odds))
    combos=[x for x in itertools.combinations(candidates,2) if x[0][3]*x[1][3]>=2]
    if not combos:return {'matches':len(matches),'recommendation':False,'reason':'无总赔率达到2.00的组合'}
    best=max(combos,key=lambda c:c[0][2]['probability']*c[1][2]['probability'])
    total=best[0][3]*best[1][3]; prob=best[0][2]['probability']*best[1][2]['probability']
    with conn() as c:
        # Replace today's recommendation only after fetching, analysis and
        # selection have all succeeded. The transaction preserves the previous
        # recommendation if any write below fails.
        c.execute('DELETE FROM recommendation_details WHERE recommend_id IN (SELECT id FROM recommendations WHERE date=?)',(str(date.today()),))
        c.execute('DELETE FROM recommendations WHERE date=?',(str(date.today()),))
        for m in matches:
            c.execute('''INSERT INTO matches(id,match_no,league,home_team,away_team,match_time,status,home_odds,draw_odds,away_odds)
                VALUES(?,?,?,?,?,? ,"pending",?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    match_no=excluded.match_no,league=excluded.league,
                    home_team=excluded.home_team,away_team=excluded.away_team,
                    match_time=excluded.match_time,status=excluded.status,
                    home_odds=excluded.home_odds,draw_odds=excluded.draw_odds,
                    away_odds=excluded.away_odds''',
                (m['source_id'],m['match_no'],m['league'],m['home_team'],m['away_team'],m['match_time'],m['home_odds'],m['draw_odds'],m['away_odds']))
        updated=(source_updated.split(' ')[-1][:5] if source_updated else datetime.now().strftime('%H:%M'))
        cur=c.execute('INSERT INTO recommendations(date,match1_id,match2_id,total_odds,predict_probability,recommend_score,status,updated_at) VALUES(?,?,?,?,?,?,?,?)',(str(date.today()),best[0][0],best[1][0],total,prob,(best[0][2]['score']+best[1][2]['score'])/2,'pending',updated));rid=cur.lastrowid
        for mid,m,p,odds in best:c.execute('INSERT INTO recommendation_details(recommend_id,match_id,pick,probability,odds,reason,home_prob,draw_prob,away_prob,ai_score) VALUES(?,?,?,?,?,?,?,?,?,?)',(rid,mid,p['pick'],p['probability'],odds,json.dumps(p['reason'],ensure_ascii=False),p['home'],p['draw'],p['away'],p['score']))
    return {'matches':len(matches),'recommendation':True,'recommendation_id':rid,'total_odds':round(total,4)}

def today_payload():
    with conn() as c:
        r=c.execute('SELECT * FROM recommendations WHERE date=?',(str(date.today()),)).fetchone()
        if not r:return None
        rows=c.execute('SELECT m.*,d.* FROM recommendation_details d JOIN matches m ON m.id=d.match_id WHERE d.recommend_id=?',(r['id'],)).fetchall()
    return {'date':r['date'],'updated_at':r['updated_at'],'total_odds':r['total_odds'],'predict_probability':r['predict_probability'],'confidence':min(95,round(r['recommend_score']*.9)),'recommend_score':r['recommend_score'],'status':r['status'],'picks':[{'id':x['match_id'],'match_no':x['match_no'],'league':x['league'],'home_team':x['home_team'],'away_team':x['away_team'],'match_time':x['match_time'],'pick':x['pick'],'odds':x['odds'],'probability':x['probability'],'reason':json.loads(x['reason']),'probs':{'home':round(x['home_prob']*100,1),'draw':round(x['draw_prob']*100,1),'away':round(x['away_prob']*100,1)},'score':x['ai_score']} for x in rows]}
