import os
from datetime import date
import httpx

SPORTTERY_URL=os.getenv('SPORTTERY_API_URL','https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry')
HEADERS={'Accept':'application/json, text/plain, */*','Referer':'https://www.sporttery.cn/','Origin':'https://www.sporttery.cn','User-Agent':'Mozilla/5.0 (compatible; DailyDouble/1.0)'}

class SportteryError(RuntimeError): pass

async def fetch_matches(business_date:str|None=None)->tuple[list[dict],str]:
    target=business_date or str(date.today())
    try:
        async with httpx.AsyncClient(timeout=30,follow_redirects=True) as client:
            response=await client.get(SPORTTERY_URL,params={'channel':'c','poolCode':'had'},headers=HEADERS)
            response.raise_for_status(); payload=response.json()
    except Exception as exc:
        raise SportteryError(f'竞彩网接口请求失败: {exc}') from exc
    if str(payload.get('errorCode'))!='0' or not payload.get('success'):
        raise SportteryError(payload.get('errorMessage') or '竞彩网返回异常')
    value=payload.get('value') or {}; matches=[]
    for group in value.get('matchInfoList') or []:
        for item in group.get('subMatchList') or []:
            had=item.get('had') or {}
            if item.get('businessDate')!=target or item.get('isHide') or item.get('matchStatus')!='Selling': continue
            try: odds=[float(had['h']),float(had['d']),float(had['a'])]
            except (KeyError,TypeError,ValueError): continue
            matches.append({'source_id':int(item['matchId']),'match_no':item['matchNumStr'],'league':item['leagueAbbName'],'home_team':item['homeTeamAllName'],'away_team':item['awayTeamAllName'],'match_time':f"{item['matchDate']} {item['matchTime'][:5]}",'home_odds':odds[0],'draw_odds':odds[1],'away_odds':odds[2]})
    return matches,value.get('lastUpdateTime') or ''
