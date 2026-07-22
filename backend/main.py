import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__),'..','.env'))
from fastapi import FastAPI,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from db import init_db,conn
from service import generate,today_payload
from report_ai import create_report,AIReportError
import json
from results import settle_recommendations
from tasks import run_with_retry

scheduler=AsyncIOScheduler(timezone='Asia/Shanghai')
@asynccontextmanager
async def lifespan(app):
    init_db()
    if not today_payload():
        try:await run_with_retry('generate_recommendation',generate)
        except Exception:pass
    try:await run_with_retry('settle_results',settle_recommendations)
    except Exception:pass
    for hour in [8,9,10,12,15,17,18]:scheduler.add_job(run_with_retry,'cron',hour=hour,minute=0,id=f'update-{hour}',replace_existing=True,args=['generate_recommendation',generate])
    scheduler.add_job(run_with_retry,'interval',minutes=30,id='settle-results',replace_existing=True,args=['settle_results',settle_recommendations],max_instances=1,coalesce=True)
    scheduler.start();yield;scheduler.shutdown()
app=FastAPI(title='胜算 API',version='1.0.0',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:3000'],allow_methods=['*'],allow_headers=['*'])
@app.get('/api/health')
def health():return {'ok':True,'ai_provider':'deepseek','model':os.getenv('DEEPSEEK_MODEL','deepseek-v4-pro')}
@app.get('/api/today')
def today():
    data=today_payload()
    if not data:raise HTTPException(404,'今日暂无符合条件的推荐')
    return data
@app.post('/api/admin/generate')
async def regenerate():await run_with_retry('generate_recommendation_manual',generate);return today_payload()
@app.post('/api/admin/settle')
async def settle():return await run_with_retry('settle_results_manual',settle_recommendations)
@app.get('/api/history')
def history(page:int=1,size:int=20):
    with conn() as c:
        rows=c.execute('SELECT * FROM recommendations ORDER BY date DESC LIMIT ? OFFSET ?',(size,(page-1)*size)).fetchall();items=[]
        for row in rows:
            details=c.execute('SELECT m.home_team,m.away_team,m.score,d.pick,d.odds FROM recommendation_details d JOIN matches m ON m.id=d.match_id WHERE d.recommend_id=?',(row['id'],)).fetchall()
            item=dict(row);item['picks']=[dict(x) for x in details];items.append(item)
    return {'page':page,'items':items}
@app.get('/api/calendar')
def calendar(month:str|None=None):
    with conn() as c:rows=c.execute('SELECT date,status FROM recommendations WHERE date LIKE ? ORDER BY date',((month or str(__import__('datetime').date.today())[:7])+'%',)).fetchall()
    return [dict(x) for x in rows]
@app.get('/api/statistics')
def statistics():
    with conn() as c: rows=c.execute("SELECT status,total_odds FROM recommendations WHERE status IN ('hit','miss') ORDER BY date").fetchall()
    total=len(rows);hits=sum(x['status']=='hit' for x in rows);profit=sum((x['total_odds']-1) if x['status']=='hit' else -1 for x in rows)
    longest_win=longest_loss=current_win=current_loss=0
    for row in rows:
        if row['status']=='hit':current_win+=1;current_loss=0;longest_win=max(longest_win,current_win)
        else:current_loss+=1;current_win=0;longest_loss=max(longest_loss,current_loss)
    return {'total':total,'hits':hits,'win_rate':hits/total if total else 0,'roi':profit/total if total else 0,'profit':profit,'longest_win':longest_win,'longest_loss':longest_loss,'current_win':current_win,'current_loss':current_loss}
@app.get('/api/tasks/logs')
def task_logs(limit:int=50,task_name:str|None=None):
    limit=max(1,min(limit,200))
    with conn() as c:
        if task_name:rows=c.execute('SELECT * FROM task_logs WHERE task_name=? ORDER BY id DESC LIMIT ?',(task_name,limit)).fetchall()
        else:rows=c.execute('SELECT * FROM task_logs ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [dict(x) for x in rows]
@app.get('/api/match/{match_id}')
def match(match_id:int):
    data=today_payload()
    for x in (data or {}).get('picks',[]):
        if x['id']==match_id:return x
    raise HTTPException(404,'赛事不存在')
@app.post('/api/analysis/today')
async def today_analysis(refresh:bool=False):
    try:
        init_db();data=today_payload()
        if not data:raise HTTPException(404,'今日暂无推荐，无法生成分析报告')
        with conn() as c:
            rec=c.execute('SELECT id FROM recommendations WHERE date=?',(data['date'],)).fetchone();cached=c.execute('SELECT * FROM recommendation_reports WHERE recommend_id=?',(rec['id'],)).fetchone()
        if cached and not refresh:return {'cached':True,'model':cached['model'],'report':json.loads(cached['content'])}
        source={'date':data['date'],'official_odds_updated_at':data['updated_at'],'total_odds':data['total_odds'],'estimated_probability':data['predict_probability'],'recommended_matches':data['picks']}
        report,model=await create_report(source)
        with conn() as c:c.execute('INSERT OR REPLACE INTO recommendation_reports(recommend_id,model,content,created_at) VALUES(?,?,?,datetime("now"))',(rec['id'],model,json.dumps(report,ensure_ascii=False)))
        return {'cached':False,'model':model,'report':report}
    except HTTPException:raise
    except AIReportError as exc:raise HTTPException(503,str(exc))
    except Exception as exc:raise HTTPException(500,f'分析服务内部错误: {type(exc).__name__}: {exc}')
