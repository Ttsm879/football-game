'use client';
import Link from 'next/link'; import {usePathname} from 'next/navigation';
const links=[['/','今日推荐'],['/history','历史战绩'],['/statistics','数据中心']];
export default function Nav(){const p=usePathname();return <header><nav><Link className="brand" href="/"><i>胜</i><span>胜算<small>数据足球实验室</small></span></Link><div className="navlinks">{links.map(([h,n])=><Link className={p===h?'active':''} href={h} key={h}>{n}</Link>)}</div><span className="live"><b/> 数据已更新</span></nav></header>}
