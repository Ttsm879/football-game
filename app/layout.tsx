import type { Metadata } from 'next';
import './globals.css';
import './calendar.css';
import './report.css';
import Nav from '@/components/Nav';
export const metadata: Metadata={title:'胜算｜每日二串一',description:'数据驱动的每日竞彩足球二串一推荐'};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="zh-CN"><body><Nav/><main>{children}</main><footer><div><b>胜算</b><span>理性分析 · 数据透明 · 历史可查</span></div><p>本平台内容仅供数据研究与娱乐参考，不构成任何投注建议。请理性参与，量力而行。</p></footer></body></html>}
