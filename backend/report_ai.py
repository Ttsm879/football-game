import json,os
from datetime import datetime
import httpx
REPORT_SYSTEM='''你是审慎、透明的竞彩足球数据分析师。只能使用输入中提供的赛事和官方赔率，不得虚构球队近况、伤停、阵容、天气或历史交锋。输出严格 JSON 对象，中文撰写，结构为：title；executive_summary；matches（两项，每项包含 match_no, fixture, pick, confidence_label, dimensions，其中 dimensions 必须包含 probability、odds_structure、market_signal、risk_scenarios 四个字符串字段，以及 verdict）；combination（包含 total_odds、estimated_probability、correlation、key_risks、best_case、worst_case）；risk_level（低/中/高）；conclusion；disclaimer。分析应清楚区分客观赔率数据与模型推断，不承诺命中。'''
class AIReportError(RuntimeError):pass
async def create_report(data:dict)->tuple[dict,str]:
    key=os.getenv('DEEPSEEK_API_KEY');model=os.getenv('DEEPSEEK_MODEL','deepseek-v4-pro')
    if not key:raise AIReportError('未配置 DeepSeek API Key')
    payload={'model':model,'messages':[{'role':'system','content':REPORT_SYSTEM},{'role':'user','content':json.dumps(data,ensure_ascii=False)}],'temperature':0.25,'response_format':{'type':'json_object'}}
    try:
        async with httpx.AsyncClient(timeout=60) as client:r=await client.post(os.getenv('DEEPSEEK_BASE_URL','https://api.deepseek.com').rstrip('/')+'/chat/completions',headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'},json=payload);r.raise_for_status();report=json.loads(r.json()['choices'][0]['message']['content'])
    except httpx.HTTPStatusError as exc:raise AIReportError(f'DeepSeek 请求失败（HTTP {exc.response.status_code}），请检查 API Key 和模型名称') from exc
    except Exception as exc:raise AIReportError(f'DeepSeek 报告生成失败: {exc}') from exc
    report['generated_at']=datetime.now().isoformat(timespec='seconds');return report,model
