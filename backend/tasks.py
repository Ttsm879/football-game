import asyncio,json,traceback
from datetime import datetime
from db import conn

async def run_with_retry(task_name:str,operation,retries:int=3,base_delay:int=3):
    last_error=None
    for attempt in range(1,retries+1):
        started=datetime.now().isoformat(timespec='seconds')
        try:
            result=await operation();finished=datetime.now().isoformat(timespec='seconds')
            with conn() as c:c.execute('INSERT INTO task_logs(task_name,status,attempt,started_at,finished_at,message,details) VALUES(?,?,?,?,?,?,?)',(task_name,'success',attempt,started,finished,'任务执行成功',json.dumps(result,ensure_ascii=False) if result is not None else None))
            return result
        except Exception as exc:
            last_error=exc;finished=datetime.now().isoformat(timespec='seconds');final=attempt==retries
            with conn() as c:c.execute('INSERT INTO task_logs(task_name,status,attempt,started_at,finished_at,message,details) VALUES(?,?,?,?,?,?,?)',(task_name,'failed' if final else 'retrying',attempt,started,finished,str(exc),traceback.format_exc(limit=8)))
            if not final:await asyncio.sleep(base_delay*(2**(attempt-1)))
    raise last_error
