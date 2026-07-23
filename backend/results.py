import os
from datetime import date,timedelta
import httpx
from db import conn

RESULT_URL=os.getenv('SPORTTERY_RESULT_API_URL','https://webapi.sporttery.cn/gateway/uniform/football/getUniformMatchResultV1.qry')
RESULT_HEADERS={'Accept':'application/json, text/plain, */*','Referer':'https://www.sporttery.cn/jc/zqsgkj/','User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36'}

class ResultSyncError(RuntimeError):pass

async def fetch_results(start_date:str,end_date:str)->list[dict]:
    rows=[];page=1
    async with httpx.AsyncClient(timeout=30,follow_redirects=True) as client:
        while page<=30:
            params={'matchBeginDate':start_date,'matchEndDate':end_date,'leagueId':'','pageSize':10,'pageNo':page,'isFix':0,'matchPage':1,'pcOrWap':1}
            try:r=await client.get(RESULT_URL,params=params,headers=RESULT_HEADERS);r.raise_for_status();payload=r.json()
            except Exception as exc:raise ResultSyncError(f'竞彩网赛果请求失败: {exc}') from exc
            if str(payload.get('errorCode'))!='0':raise ResultSyncError(payload.get('errorMessage') or '竞彩网赛果接口返回异常')
            value=payload.get('value') or {};batch=value.get('matchResult') or [];rows.extend(batch);total=int(value.get('total') or len(batch))
            if len(rows)>=total or not batch:break
            page+=1
    return rows

def _pick_flag(pick:str)->str:return {'主胜':'H','平':'D','客胜':'A'}[pick]

def recalculate_statistics():
    with conn() as c:
        c.execute('DELETE FROM statistics')
        settled=c.execute("SELECT date,status,total_odds FROM recommendations WHERE status IN ('hit','miss') ORDER BY date").fetchall();hits=0;profit=0.0
        for index,row in enumerate(settled,1):
            hit=row['status']=='hit';hits+=int(hit);profit+=(row['total_odds']-1 if hit else -1)
            c.execute('INSERT INTO statistics(date,hit,profit,roi,win_rate) VALUES(?,?,?,?,?)',(row['date'],int(hit),profit,profit/index,hits/index))

async def settle_recommendations()->dict:
    with conn() as c:
        pending=c.execute("SELECT DISTINCT date FROM recommendations WHERE status='pending' ORDER BY date").fetchall()
    if not pending:return {'official_results':0,'matches_updated':0,'recommendations_settled':0}
    earliest=max(date.today()-timedelta(days=30),date.fromisoformat(pending[0]['date'])-timedelta(days=1));results=await fetch_results(str(earliest),str(date.today()))
    official={int(x['matchId']):x for x in results if str(x.get('matchResultStatus'))=='2' and x.get('sectionsNo999') and x.get('winFlag') in ('H','D','A')}
    updated=settled_count=0
    with conn() as c:
        # Keep match metadata available for history even after a fixture is no
        # longer returned by the selling endpoint.
        for item in results:
            match_id=item.get('matchId')
            if match_id is None:continue
            c.execute('''INSERT INTO matches(id,match_no,league,home_team,away_team,match_time,status,home_odds,draw_odds,away_odds)
                VALUES(?,?,?,?,?,?,"pending",?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    match_no=COALESCE(excluded.match_no,matches.match_no),
                    league=COALESCE(excluded.league,matches.league),
                    home_team=COALESCE(excluded.home_team,matches.home_team),
                    away_team=COALESCE(excluded.away_team,matches.away_team),
                    match_time=COALESCE(matches.match_time,excluded.match_time)''',(
                int(match_id),item.get('matchNumStr'),item.get('leagueNameAbbr'),
                item.get('allHomeTeam') or item.get('homeTeam'),
                item.get('allAwayTeam') or item.get('awayTeam'),
                item.get('matchDate'),item.get('h'),item.get('d'),item.get('a')))
        for match_id,item in official.items():
            cur=c.execute("UPDATE matches SET score=?,result=?,status='finished' WHERE id=? AND status!='finished'",(item['sectionsNo999'],item['winFlag'],match_id));updated+=cur.rowcount
        recommendations=c.execute("SELECT id,total_odds,date FROM recommendations WHERE status='pending'").fetchall()
        for rec in recommendations:
            details=c.execute('SELECT d.pick,m.status,m.result FROM recommendation_details d JOIN matches m ON m.id=d.match_id WHERE d.recommend_id=?',(rec['id'],)).fetchall()
            if len(details)!=2 or any(x['status']!='finished' for x in details):continue
            hit=all(_pick_flag(x['pick'])==x['result'] for x in details);status='hit' if hit else 'miss'
            c.execute('UPDATE recommendations SET status=? WHERE id=?',(status,rec['id']));settled_count+=1
    recalculate_statistics()
    return {'official_results':len(official),'matches_updated':updated,'recommendations_settled':settled_count}
