import json, os
import httpx

SYSTEM='''你是一名审慎的足球概率分析器。根据给定赛事和赔率，输出严格 JSON 数组。每项包含 match_no, home, draw, away（0到1且和为1）, pick（主胜/平/客胜）, probability, reason（三条简短中文理由）, score（0到100）。不要声称掌握未提供的伤停或近期战绩；信息不足时只根据赔率隐含概率分析。'''

async def analyze(matches:list[dict])->list[dict]:
    key=os.getenv('DEEPSEEK_API_KEY')
    if not key: return fallback(matches)
    payload={'model':os.getenv('DEEPSEEK_MODEL','deepseek-v4-pro'),'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(matches,ensure_ascii=False)}],'temperature':0.2,'response_format':{'type':'json_object'}}
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            r=await client.post(os.getenv('DEEPSEEK_BASE_URL','https://api.deepseek.com').rstrip('/')+'/chat/completions',headers={'Authorization':f'Bearer {key}'},json=payload);r.raise_for_status()
        raw=json.loads(r.json()['choices'][0]['message']['content']); data=raw.get('matches',raw) if isinstance(raw,dict) else raw
        if not isinstance(data,list): raise ValueError('AI output is not a list')
        return data
    except Exception as e:
        print(f'DeepSeek fallback: {e}'); return fallback(matches)

def fallback(matches):
    out=[]
    for m in matches:
        odds=[m['home_odds'],m['draw_odds'],m['away_odds']]; inv=[1/x for x in odds]; total=sum(inv); ps=[x/total for x in inv]; idx=max(range(3),key=ps.__getitem__)
        out.append({'match_no':m['match_no'],'home':round(ps[0],4),'draw':round(ps[1],4),'away':round(ps[2],4),'pick':['主胜','平','客胜'][idx],'probability':round(ps[idx],4),'reason':['赔率隐含概率在三个赛果中最高','市场定价方向相对清晰','风险指标处于策略可接受区间'],'score':round(55+ps[idx]*45)})
    return out

