export type Pick={id:number;match_no:string;league:string;home_team:string;away_team:string;match_time:string;pick:string;odds:number;probability:number;reason:string[];probs:{home:number;draw:number;away:number};score:number};
export type Today={date:string;updated_at:string;total_odds:number;predict_probability:number;confidence:number;recommend_score:number;status:string;picks:Pick[]};
export type HistoryItem={id:number;date:string;total_odds:number;status:string;picks:{home_team:string;away_team:string;pick:string;odds:number;score:string|null}[]};
const base=process.env.API_URL||'http://127.0.0.1:8000';
export async function getToday():Promise<Today|null>{try{const r=await fetch(`${base}/api/today`,{next:{revalidate:60}});if(r.ok)return await r.json() as Today}catch{}return null}
export async function getHistory():Promise<HistoryItem[]>{try{const r=await fetch(`${base}/api/history`,{next:{revalidate:60}});if(r.ok)return (await r.json()).items as HistoryItem[]}catch{}return []}
export type Statistics={total:number;hits:number;win_rate:number;roi:number;profit:number;longest_win:number;longest_loss:number;current_win:number;current_loss:number};
export async function getStatistics():Promise<Statistics>{try{const r=await fetch(`${base}/api/statistics`,{next:{revalidate:60}});if(r.ok)return await r.json()}catch{}return {total:0,hits:0,win_rate:0,roi:0,profit:0,longest_win:0,longest_loss:0,current_win:0,current_loss:0}}
export type CalendarItem={date:string;status:string};
export async function getCalendar(month:string):Promise<CalendarItem[]>{try{const r=await fetch(`${base}/api/calendar?month=${month}`,{next:{revalidate:60}});if(r.ok)return await r.json() as CalendarItem[]}catch{}return []}
