import {translations, readLocale, type Locale} from './i18n'
import {useState,useRef,useEffect, Fragment} from 'react'
import {createRoot} from 'react-dom/client'

const paths = {
  plus:'M12 5v14M5 12h14', up:'M12 20V4m-7 7 7-7 7 7', close:'M6 6l12 12M6 18 18 6',
  side:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM9 4v16',
  pen:'M13 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11q2 0 2-2v-6M10 14l1-4 8-8 3 3-8 8z',
  search:'M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 5 6',
  book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  tune:'M3 7h5m4 0h9M3 17h10m4 0h4M8 4h4v6H8zM13 14h4v6h-4z',
  down:'m6 9 6 6 6-6', arrow:'M5 12h14m-6-6 6 6-6 6',
  file:'M14 3H5v18h14V8zM14 3v6h5M9 13h6m-6 4h4',
  chip:'M6 6h12v12H6zM9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3M10 10h4v4h-4z',
  stop:'M6 6h12v12H6z', save:'M6 3h12v18l-6-4-6 4z',
  copy:'M8 8h12v13H8zM4 16V3h12', trash:'M4 6h16M6 6l1 15h10l1-15M9 6V3h6v3',
  school:'M2 9 12 4 22 9 12 14Z M6 11V17Q12 21 18 17V11 M22 9V16',
  life:'M5 3H19V21H5ZM3 7H7M3 12H7M3 17H7M10 8H16M10 12H15',
  graph:'M8 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm14 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM10 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM8 7l8 4m-6 7 6-4M6 9l1 7',
  team:'M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM3 20v-1q0-5 8-5t8 5v1M18 5q5 3 0 6M20 15q3 1 3 5',
  chat:'M5 4h14q2 0 2 2v10q0 2-2 2H9l-5 3V6q0-2 1-2Z'
}
type SymbolName=keyof typeof paths
function Icon({name}:{name:SymbolName}) {
 return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
function Planet(){
 return <svg viewBox="0 0 64 64" width="38" height="38" aria-hidden="true">
 <circle cx="32" cy="32" r="21" fill="currentColor"/><g transform="rotate(-28 32 32)" fill="none">
 <path d="M12 27C-10 30-1 41 32 40S73 28 52 27" stroke="var(--paper)" strokeWidth="6"/>
 <path d="M9 27C-10 30-1 41 32 40S73 28 55 27" stroke="currentColor" strokeWidth="3"/></g>
 <path d="M42 7l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z" fill="var(--paper)"/></svg>
}
function Terrain(){
 return <svg className="terrain" viewBox="0 0 1200 190" preserveAspectRatio="none" aria-hidden="true">
 {Array.from({length:32},(_,i)=><path key={i} d={`M-20 ${30+i*6} C165 ${-35+i*10} 240 ${210-i*1.6} 485 ${155+i*3} S825 ${12+i*8} 970 ${83+i*4} S1130 ${-10+i*7} 1220 ${23+i*7}`}/>)}
 </svg>
}
type Mode='roles'|'tools'|'demo'|'library'|'local'
type Source=[string,string]
const roleNames={research:'研究员',translate:'翻译员',check:'审校员',teach:'教师'}
type Role=keyof typeof roleNames
const roleOrder=Object.keys(roleNames) as Role[]
type Reading={
 status:'preview'|'ready'|'retry'|'conflict'|'exhausted'|'done'|'cancelled',
 next?:Role,used:number,budget:number,handoff:Role[],results:{role:Role,text:string}[],
 model:string,port:string
}
type Turn={saved?:boolean,reading?:Reading,ticket?:string,q:string,a:string,refs:Source[],error?:string,mode:Mode}
type History={id:string,title:string,questions:string[]}
type Draft={mode:Mode,question:string,model:string,port:string,history:Source[],attachment:string,topic:string,offset:number}
function inline(s:string){
 return s.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g).map((v,i)=>v.startsWith('**')?<strong key={i}>{v.slice(2,-2)}</strong>:v.startsWith('`')?<code key={i}>{v.slice(1,-1)}</code>:v)
}
function Markdown({text}:{text:string}){
 return <div className="markdown">{text.split('```').map((part,n)=>n%2?<pre key={n}>{part}</pre>:
 <Fragment key={n}>{part.split('\n').map((v,i)=>/^#{1,4} /.test(v)?<h3 key={i}>{inline(v.replace(/^#+ /,''))}</h3>:<div key={i}>{inline(v.replace(/^[-*] /,'• '))||' '}</div>)}</Fragment>)}</div>
}
function readSaved():History[]{
 try{return JSON.parse(sessionStorage.getItem('civ.questions')||'[]')}catch{return []}
}
type LinkItem={id?:string,version?:number,left:string,leftType:string,relation:string,right:string,rightType:string,label:string,quote:string}
type Snapshot={items:LinkItem[],links:number,nodes:number}
const kinds=['人物','时间','事件','书籍','课程','物资','概念']
const emptyLink={left:'',leftType:'概念',relation:'',right:'',rightType:'概念',label:'',quote:''}
const channelName='civenthra.knowledge.changed'

function MemoryPanel({source,close}:{source?:Source,close:()=>void}){
 const [graph,setGraph]=useState<Snapshot>({items:[],links:0,nodes:0})
 const [draft,edit]=useState<LinkItem|null>(source?{...emptyLink,label:source[0],quote:source[1]}:null)
 const [query,search]=useState(''),[node,focusNode]=useState<Source|null>(null)
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('')
 const updates=useRef<BroadcastChannel|null>(null)
 const serial=useRef(0),panel=useRef<HTMLElement>(null)
 function resetFilter(){focusNode(null);search('')}
 function show(item:LinkItem|null){
  edit(item);setError('');setMessage('');panel.current?.scrollTo(0,0)
 }
 async function request(op:'list'|'save'|'delete'|'export'|'rebuild',item?:LinkItem){
  const id=++serial.current
  setBusy(true);setError('');setMessage('')
  const write=op==='save'||op==='delete'
  const body=op==='save'?{op,item,confirmed:true}:op==='delete'?{op,id:item?.id,version:item?.version,confirmed:true}:{op}
  try{
   const r=await fetch('/api/memory',{method:'POST',headers:{'Content-Type':'application/json',
    'X-Civenthra-Token':document.querySelector<HTMLMetaElement>('meta[name="token"]')!.content},
    body:JSON.stringify(body),cache:'no-store'})
   const data=await r.json()
   if(!r.ok)throw Error(data.error||'请重新打开图谱核对记录。')
   if(write&&'BroadcastChannel' in window){
    const channel=updates.current||new BroadcastChannel(channelName)
    channel.postMessage('refresh');if(!updates.current)channel.close()
   }
   if(id!==serial.current)return
   setGraph(data)
   if(write||op==='rebuild'){
    show(null);resetFilter()
    setMessage(op==='save'?'已保存至本机':op==='delete'?'已删除关系':'已从现有记录重建图谱')
   }
   if(op==='export'){
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
    link.download='civenthra-memory-'+Date.now()+'.json'
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
   }
  }catch(err){
   if(id===serial.current)setError(err instanceof Error?err.message:'未能读取图谱，请重新打开。')
  }finally{if(id===serial.current)setBusy(false)}
 }
 useEffect(()=>{
  void request('list')
  const channel='BroadcastChannel' in window?new BroadcastChannel(channelName):null
  function refresh(){
   setGraph({items:[],nodes:0,links:0});edit(current=>current?.id?null:current)
   resetFilter();void request('list')
  }
  updates.current=channel
  if(channel)channel.onmessage=refresh
  window.addEventListener('pageshow',refresh)
  return ()=>{serial.current++;updates.current=null;channel?.close();window.removeEventListener('pageshow',refresh)}
 },[])
 const needle=query.trim().toLowerCase()
 const visible=graph.items.filter(v=>node?
  v.leftType===node[0]&&v.left===node[1]||v.rightType===node[0]&&v.right===node[1]:
  [v.left,v.right,v.leftType,v.rightType,v.relation,v.label,v.quote].some(s=>s.toLowerCase().includes(needle)))
 function endpoint(type:string,name:string){
  return <button className="vertex" aria-pressed={node?.[0]===type&&node[1]===name}
   onClick={()=>{search('');focusNode([type,name]);panel.current?.scrollTo(0,0)}}>
   <small>{type}</small>{name}</button>
 }
 function fields(side:'left'|'right',title:string){
  if(!draft)return null
  const kind=side==='left'?'leftType':'rightType'
  return <label>{title}<span className="node-fields">
   <select aria-label={title+'类型'} value={draft[kind]} onChange={e=>edit({...draft,[kind]:e.target.value})}>
   {kinds.map(k=><option key={k}>{k}</option>)}</select>
   <input required maxLength={160} aria-label={title+'名称'} placeholder={side==='left'?'例如，排队':'例如，社会规范'}
    value={draft[side]} onChange={e=>edit({...draft,[side]:e.target.value})}/></span></label>
 }
 return <section className="panel knowledge" ref={panel} aria-label="知识图谱">
 <header><Icon name="graph"/><strong>知识图谱</strong><div className="spacer"/>
 <span>{graph.nodes} 个节点 · {graph.links} 条关系</span>
 <button aria-label="关闭" onClick={close}><Icon name="close"/></button></header>
 {error&&<p className="error" role="alert">{error}</p>}
 {message&&<div role="status">{message}</div>}
 {draft?<form onSubmit={e=>{e.preventDefault();if(!busy)void request('save',draft)}}>
 <fieldset disabled={busy}><legend>{draft.id?'编辑关系':'新增关系'}</legend>
 {fields('left','起点')}
 <label>关系名称<input required maxLength={80} placeholder="例如，体现" value={draft.relation} onChange={e=>edit({...draft,relation:e.target.value})}/></label>
 {fields('right','终点')}
 <label>出处<input required maxLength={512} placeholder="书名、章节或记录日期" value={draft.label} onChange={e=>edit({...draft,label:e.target.value})}/></label>
 <label>依据原文<textarea required rows={4} maxLength={4096} placeholder="摘录能说明这条关系的文字" value={draft.quote} onChange={e=>edit({...draft,quote:e.target.value})}/></label>
 <p>请核对出处和引文。确认后以明文保存在本机，不会发送给模型。</p>
 <div className="graph-bar"><button type="button" onClick={()=>show(null)}>取消</button><button className="new" type="submit">确认保存</button></div>
 </fieldset></form>:<>
 <div className="graph-bar">
 <button className="new" disabled={busy} onClick={()=>show(emptyLink)}><Icon name="plus"/>新增关系</button>
 <button disabled={busy} onClick={()=>void request('rebuild')}>重建图谱</button>
 <button disabled={busy||!graph.links} onClick={()=>{if(confirm('导出全部关系、出处和引文为明文 JSON？删除本机关系不会移除导出副本。'))void request('export')}}>导出 JSON</button>
 </div>
 <label className="search"><Icon name="search"/><input aria-label="搜索图谱" type="search" placeholder="搜索节点、关系或依据" value={query} onChange={e=>{focusNode(null);search(e.target.value)}}/></label>
 {node&&<button className="cite" onClick={resetFilter}>{node.join(' · ')} · {visible.length} 条关系<Icon name="close"/></button>}
 {!visible.length&&!busy&&<p>{graph.links?'没有匹配的关系。':'从原文与出处中选择「记入图谱」，或手动添加第一条关系。'}</p>}
 {visible.map(v=><article className="connection" key={v.id}>
 <div className="edge">{endpoint(v.leftType,v.left)}<span>{v.relation}<Icon name="arrow"/></span>{endpoint(v.rightType,v.right)}</div>
 <details><summary>{v.label}</summary><p>{v.quote}</p></details>
 <div className="actions"><button disabled={busy} onClick={()=>show(v)}><Icon name="pen"/>编辑</button>
 <button disabled={busy} onClick={()=>{if(confirm('删除这条关系和保存的依据？原书和已导出的副本会保留。'))void request('delete',v)}}><Icon name="trash"/>删除</button></div>
 </article>)}
 </>}
 </section>
}
type Evidence={quote:string,offset:number}
const lessonFields={goal:'学习目标',explanation:'课程讲解',question:'思考问题',review:'复习计划'}
type Revision=Record<keyof typeof lessonFields,string>
type Course=Revision&{title:string,label:string,fingerprint:string,outline:string[],completed:number[],version:number,
 exercises:(Evidence&{prompt:string,answer:string})[]}

type Segment={zh:string,scene:string,quote:string}
type MediaPlan={title:string,segments:Segment[],mp4:boolean}
const mediaLabels={h3:'本机 H3 场景',avatar:'预录数字人',narration:'预录旁白',mp4:'同时生成 MP4'}
type MediaOptions=Record<keyof typeof mediaLabels,boolean>

function MediaEditor({plan,back,top,save}:{plan:MediaPlan,back:()=>void,top:()=>void,
 save:(segments:Segment[],options:MediaOptions)=>void}){
 const [segments,setSegments]=useState(plan.segments),[selected,select]=useState(0)
 const [options,setOptions]=useState<MediaOptions>({h3:false,avatar:false,narration:false,mp4:false})
 const [review,setReview]=useState(false)
 const current=segments[selected]
 const keys=(Object.keys(mediaLabels) as (keyof MediaOptions)[]).filter(k=>k!=='mp4'||plan.mp4)
 const invalid=segments.findIndex(s=>!s.zh.trim()||!s.scene.trim()||/[\r\n]/.test(s.zh+s.scene))
 function update(field:'zh'|'scene',value:string){
  setSegments(segments.map((s,i)=>selected===i?{...s,[field]:value}:s))
 }
 function time(i:number){return i===6?'01:00':'00:'+i+'0'}
 return <div className="media-editor">
 <div className="graph-bar"><button onClick={back}>返回课堂</button><div className="spacer"/><small>6 段 · 60 秒</small></div>
 <h2>{plan.title}</h2>
 {review?<><h3>核对导出内容</h3>
 {segments.map((s,i)=><div className="media-cut" key={i}>
 <strong>{time(i)}</strong><div>{s.zh}<p>{s.scene}</p><details><summary>原文依据</summary>{s.quote}</details></div>
 </div>)}
 <h3>本机导出</h3>
 <div>{['图文课件','字幕',...keys.filter(k=>options[k]).map(k=>mediaLabels[k])].join(' · ')}</div>
 <p>保存到工作区 lessons/ 下的新文件夹，打开 index.html 播放。{options.mp4&&!options.narration&&'未选旁白，MP4 将为静音。'}请确认已复核六段内容并获授权。仅限本机教学，禁止再分发。已导出的副本无法自动撤回。关闭页面不会中止已确认的导出。</p>
 <div className="graph-bar"><button onClick={()=>{setReview(false);top()}}>返回修改</button><div className="spacer"/>
 <button className="new" onClick={()=>save(segments,options)}>确认导出</button></div></>:
 <><div className="media-track" role="group" aria-label="选择课件段落">
 {segments.map((_,i)=><button key={i} aria-label={'第 '+(i+1)+' 段'} aria-pressed={selected===i} className={selected===i?'active':''} onClick={()=>select(i)}>{i+1}</button>)}</div>
 <div className="media-preview"><small>{time(selected)} – {time(selected+1)} · 字幕预览</small>
 <div>{current.zh||'请输入讲稿'}</div></div>
 <label>中文讲稿 <small>{current.zh.length} / 42</small>
 <textarea aria-label="中文讲稿" rows={2} maxLength={42} value={current.zh} onChange={e=>update('zh',e.target.value)}/></label>
 <label>场景描述<textarea aria-label="场景描述" rows={2} maxLength={300} value={current.scene} onChange={e=>update('scene',e.target.value)}/></label>
 <blockquote>{current.quote}<cite>第 {selected+1} 段 · 原文依据</cite></blockquote>
 <h3>可选素材与格式</h3>
 <div className="media-options">{keys.map(k=><label key={k}><input type="checkbox" checked={options[k]} onChange={e=>setOptions({...options,[k]:e.target.checked})}/>{mediaLabels[k]}</label>)}</div>
 <p>默认导出图文课件和字幕。修改只用于本次导出。{!plan.mp4&&'当前环境无法生成 MP4。'}</p>
 {options.h3&&<p>将六段场景描述交给本机 H3 生成画面，可能耗时较长。</p>}
 {(options.avatar||options.narration)&&<p>仅使用工作区 .private/ 下已授权的 {[options.avatar&&'avatar.mp4',options.narration&&'narration.wav'].filter(Boolean).join(' 和 ')}，请先核对内容与时长。</p>}
 {invalid>=0&&<p className="error" role="alert">请检查第 {invalid+1} 段，讲稿和场景均需填写单行文字。</p>}
 <button className="new" disabled={invalid>=0} onClick={()=>{setReview(true);top()}}>核对导出<Icon name="arrow"/></button></>}
 </div>
}

function Classroom({close}:{close:()=>void}){
 const [course,setCourse]=useState<Course|null>(null),[draft,edit]=useState<Revision|null>(null)
 const [book,setBook]=useState(''),[chapter,setChapter]=useState('1')
 const [plan,setPlan]=useState<MediaPlan|null>(null)
 const [source,setSource]=useState({item:0,section:1})
 const [query,ask]=useState(''),[match,found]=useState<Evidence|null>(null)
 const [index,select]=useState(0),[answer,fill]=useState(''),[correct,mark]=useState<boolean|null>(null)
 const [busy,setBusy]=useState(false),[error,fail]=useState(''),[message,notify]=useState('')
 const panel=useRef<HTMLElement>(null)
 function top(){panel.current?.scrollTo(0,0);fail('');notify('')}
 function choose(i:number){select(i);fill('');mark(null);fail('');notify('')}
 function evidence(e:Evidence){
  return <blockquote>{e.quote}<cite>{course?.label} · 第 {e.offset+1} 字起</cite></blockquote>
 }
 async function request(op:'open'|'ask'|'edit'|'answer'|'reset'|'preview'|'export',origin=source,media?:MediaOptions&{segments:Segment[]}){
  if(busy)return
  fail('');notify('');setBusy(true)
  const ref={...origin,fingerprint:course?.fingerprint}
  const revision={op,...ref,version:course?.version}
  const body=op==='open'?{op,...origin}:op==='ask'?{op,...ref,query:query.trim()}:op==='preview'?revision:
   {...revision,confirmed:true,...(op==='edit'?draft:op==='answer'?{index,answer:answer.trim()}:op==='export'?media:{})}
  try{
   const res=await fetch(op==='preview'||op==='export'?'/api/media':'/api/classroom',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json',
    'X-Civenthra-Token':document.querySelector<HTMLMetaElement>('meta[name="token"]')!.content},body:JSON.stringify(body)})
   const data=await res.json()
   if(!res.ok)throw Error(data.error||'请重新打开章节核对进度。')
   if(op==='preview'){top();setPlan(data);return}
   if(op==='export'){top();setPlan(null);notify(data.summary);return}
   if(op==='ask'){found(data);return}
   setCourse(data)
   if(op==='answer'){mark(data.correct);return}
   top();edit(null)
   if(op==='edit'){notify('已保存课程修订');return}
   setSource(origin);ask('');found(null)
   const next=data.exercises.findIndex((_:unknown,i:number)=>!data.completed.includes(i))
   choose(Math.max(0,next))
   if(op==='reset')notify('已清除进度与修订')
  }catch(err){
   fail(err instanceof Error?err.message:'无法连接本机课堂，请重新打开章节。')
   panel.current?.scrollTo(0,0)
  }finally{setBusy(false)}
 }
 const exercise=course?.exercises[index]
 return <section className="panel knowledge classroom" ref={panel} aria-label="互动课堂">
 <header><Icon name="school"/><strong>互动课堂</strong><div className="spacer"/>
 <span>{plan?'一分钟课件':course?'已完成 '+course.completed.length+' / '+course.exercises.length:'本机离线'}</span>
 <button aria-label="关闭" onClick={close}><Icon name="close"/></button></header>
 {error&&<p className="error" role="alert">{error}</p>}
 {message&&<div role="status">{message}</div>}
 {busy&&plan&&<div role="status">正在导出课件，请稍候…</div>}
 <fieldset disabled={busy}>
 {!course?<><div className="class-start">
 <Icon name="school"/><h2>为什么我们会排队？</h2>
 <p>从日常观察读懂社会规范，再用原文填空检验理解。</p>
 <button className="new" onClick={()=>void request('open',{item:0,section:1})}>开始示例课<Icon name="arrow"/></button>
 </div>
 <form onSubmit={e=>{e.preventDefault();void request('open',{item:Number(book),section:Number(chapter)})}}>
 <h3>从我的书库学习</h3>
 <p>填写已入库并建立索引的书号和章节号。再次打开同一章即可续学。</p>
 <div className="class-row"><label>书号<input type="number" min="1" required placeholder="例如 12" value={book} onChange={e=>setBook(e.target.value)}/></label>
 <label>章节号<input type="number" min="1" required value={chapter} onChange={e=>setChapter(e.target.value)}/></label></div>
 <button className="new" type="submit">打开章节</button></form></>:plan?
 <MediaEditor plan={plan} back={()=>{setPlan(null);top()}} top={top}
 save={(segments,options)=>{top();void request('export',source,{segments,...options})}}/>:draft?
 <form onSubmit={e=>{e.preventDefault();void request('edit')}}>
 <h2>编辑课程</h2>
 {(Object.keys(lessonFields) as (keyof Revision)[]).map(k=><label key={k}>{lessonFields[k]}
 <textarea aria-label={lessonFields[k]} required rows={k==='explanation'?6:2} value={draft[k]} maxLength={k==='explanation'?4000:500}
 onChange={e=>edit({...draft,[k]:e.target.value})}/></label>)}
 <p>确认后修订以明文保存在本机。原文、练习及依据保持不变。</p>
 <div className="graph-bar"><button type="button" onClick={()=>{edit(null);top()}}>取消</button>
 <button type="submit" className="new">确认保存</button></div></form>:
 <><div className="graph-bar"><button onClick={()=>{setCourse(null);top()}}>切换章节</button><div className="spacer"/>
 <button onClick={()=>{const {goal,question,explanation,review}=course;edit({goal,question,explanation,review});top()}}><Icon name="pen"/>编辑课程</button>
 <button className="active" onClick={()=>void request('preview')}>一分钟课件</button></div>
 <h2>{course.title}</h2><p>{course.label}</p>
 <h3>学习目标</h3><div>{course.goal}</div>
 <details><summary>课程大纲</summary><ol>{course.outline.map((s,i)=><li key={i}>{s}</li>)}</ol></details>
 <h3>课程讲解</h3><div>{course.explanation}</div>
 <h3>思考问题</h3><div>{course.question}</div>
 <form className="class-row" onSubmit={e=>{e.preventDefault();void request('ask')}}>
 <input aria-label="追问关键词" required maxLength={80} placeholder="在本章追问关键词" value={query} onChange={e=>{ask(e.target.value);found(null)}}/>
 <button className="new" type="submit" disabled={!query.trim()}>查原文</button></form>
 {match&&evidence(match)}
 {exercise&&<div className="class-quiz">
 <div className="graph-bar"><strong>原文填空</strong><div className="spacer"/>{course.exercises.map((_,i)=>
 <button key={i} aria-pressed={i===index} className={i===index?'active':''} aria-label={'第 '+(i+1)+' 题'}
 onClick={()=>choose(i)}>{course.completed.includes(i)?'✓ ':''}{i+1}</button>)}</div>
 <div>{exercise.prompt}</div>
 <form className="class-row" onSubmit={e=>{e.preventDefault();void request('answer')}}>
 <input required aria-label="填空答案" maxLength={500} placeholder="填写原文中的词句" value={answer} onChange={e=>{fill(e.target.value);mark(null)}}/>
 <button className="new" type="submit" disabled={!answer.trim()}>提交答案</button></form>
 <p>提交后仅在本机以明文记录答对的题号。</p>
 {correct!==null&&<div role="status">{correct?'回答正确':'请对照原文再试一次'}{evidence(exercise)}</div>}
 {index+1<course.exercises.length&&<button onClick={()=>choose(index+1)}>下一题<Icon name="arrow"/></button>}
 </div>}
 <h3>复习计划</h3><div>{course.review}</div>
 {course.version>0&&<button className="class-reset" onClick={()=>{if(confirm('清除本章的答题进度与课程修订？此操作无法撤销。'))void request('reset')}}>
 <Icon name="trash"/>清除进度与修订</button>}</>}
 </fieldset>
 </section>
}
const lifeTabs={journal:'日志',stock:'物资',tasks:'每日清单'}
type LifeTab=keyof typeof lifeTabs
type LifeData={
 notes?:{stamp:string,note:string,hasVideo:boolean}[]
 supplies?:{stamp:string,name:string,unit:string,amount:number,minimum:number}[]
 tasks?:{title:string,detail:string,done:boolean}[]
}
function today(){
 const d=new Date()
 return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10)
}
function LifePanel({close}:{close:()=>void}){
 const [tab,switchTab]=useState<LifeTab>('journal'),[day,setDay]=useState(today)
 const [data,show]=useState<LifeData>({}),[busy,setBusy]=useState(false),[error,fail]=useState('')
 const [term,search]=useState(''),[filter,setFilter]=useState(''),[note,write]=useState('')
 const serial=useRef(0)
 async function request(change?:Record<string,unknown>){
  const id=++serial.current
  fail('');setBusy(true)
  if(!change)show({})
  try{
   const result=await fetch('/api/life',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json',
    'X-Civenthra-Token':document.querySelector<HTMLMetaElement>('meta[name="token"]')!.content},
    body:JSON.stringify(change?{...change,confirmed:true}:{op:'list',tab,day,...(tab==='journal'?{term:filter}:{})})})
   const value=await result.json()
   if(!result.ok)throw Error(value.error||'请重新打开生活记录。')
   if(change&&'BroadcastChannel' in window){
    const channel=new BroadcastChannel('civenthra.life.changed')
    channel.postMessage(tab);channel.close()
   }
   if(id!==serial.current)return
   show(value)
   if(change?.op==='log'){write('');search('');setFilter('')}
  }catch(err){
   if(id===serial.current)fail(err instanceof Error?err.message:'请核对本机记录后重试。')
  }finally{if(id===serial.current)setBusy(false)}
 }
 useEffect(()=>{
  void request()
  const updates='BroadcastChannel' in window?new BroadcastChannel('civenthra.life.changed'):null
  if(updates)updates.onmessage=e=>{if(e.data===tab)void request()}
  return ()=>{serial.current++;updates?.close()}
 },[tab,day,filter])
 const stamp=(value:string)=>value.slice(0,16).replace('T',' ')
 return <section className="panel knowledge life" aria-label="生活记录">
 <header><Icon name="life"/><strong>生活记录</strong><div className="spacer"/>
 <button aria-label="关闭" onClick={close}><Icon name="close"/></button></header>
 <div className="life-tabs">{(Object.keys(lifeTabs) as LifeTab[]).map(k=>
 <button key={k} aria-pressed={tab===k} onClick={()=>switchTab(k)}>{lifeTabs[k]}</button>)}</div>
 <p>本机明文保存 · 不发送给模型</p>
 {error&&<div role="alert" className="error">{error}</div>}
 <fieldset disabled={busy}>
 {tab==='journal'?<>
 <form onSubmit={e=>{e.preventDefault();void request({op:'log',note:note.trim()})}}>
 <textarea aria-label="日志内容" required maxLength={4000} rows={4} placeholder="记录今天的变化、疑问和明天的计划…" value={note} onChange={e=>write(e.target.value)}/>
 <div className="class-row"><small>{note.length} / 4000</small><div className="spacer"/><button className="new" disabled={!note.trim()}>保存日志</button></div></form>
 <form className="class-row" onSubmit={e=>{e.preventDefault();if(term.trim()===filter)void request();else setFilter(term.trim())}}>
 <input aria-label="搜索日志" maxLength={100} placeholder="按关键词查找日志" value={term} onChange={e=>search(e.target.value)}/>
 <button><Icon name="search"/>搜索</button></form>
 {data.notes?.map((n,i)=><article key={i}><small>{stamp(n.stamp)}{n.hasVideo&&' · 已关联本机视频'}</small>
 <div className="life-note">{n.note}</div></article>)}
 {data.notes?.length===0&&<p>{filter?'没有匹配的日志。':'还没有日志。'}</p>}
 </>:tab==='stock'?<>
 <form onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget)
 void request({op:'count',name:f.get('name'),unit:f.get('unit'),amount:Number(f.get('amount')),minimum:Number(f.get('minimum'))})}}>
 <div className="class-row"><label>物资名称<input required name="name" maxLength={100} placeholder="如 饮用水"/></label>
 <label>单位<input required name="unit" maxLength={30} placeholder="如 瓶"/></label></div>
 <div className="class-row"><label>当前数量<input required type="number" name="amount" min="0" max="1000000000000" step="any"/></label>
 <label>提醒下限<input required type="number" name="minimum" min="0" max="1000000000000" step="any" defaultValue="0"/></label></div>
 <div className="class-row"><small>同名物资按单位分别盘点</small><div className="spacer"/><button className="new">记录盘点</button></div></form>
 {data.supplies?.map((s,i)=><article key={i}><div className="life-count"><strong>{s.name}</strong><b>{s.amount} {s.unit}</b></div>
 <small>{stamp(s.stamp)} · 下限 {s.minimum} {s.unit}</small>{s.amount<s.minimum&&<strong className="error">　低于下限</strong>}</article>)}
 {data.supplies?.length===0&&<p>还没有盘点记录。</p>}
 </>:<>
 <div className="class-row"><input type="date" aria-label="清单日期" value={day} onChange={e=>{if(e.target.value)setDay(e.target.value)}}/>
 <button onClick={()=>setDay(today())}>今天</button></div>
 {data.tasks&&<strong>已完成 {data.tasks.filter(t=>t.done).length} / {data.tasks.length}</strong>}
 {data.tasks?.map((task,index)=><label className="life-item" key={index}>
 <input type="checkbox" checked={task.done} onChange={e=>void request({op:'mark',day,index,done:e.target.checked})}/>
 <span>{task.title}<small>{task.detail}</small></span></label>)}
 </>}
 </fieldset></section>
}
function App(){
 const [locale,setLocale]=useState<Locale>(readLocale)
 const ui=translations[locale]
 const modes={demo:ui.demo,library:ui.library,local:ui.local,tools:ui.tools,roles:ui.roles}
 const [dark,setDark]=useState(()=>matchMedia('(prefers-color-scheme: dark)').matches)
 const [side,setSide]=useState(()=>innerWidth>820),[panel,setPanel]=useState<'settings'|'sources'|'classroom'|'life'|'memory'|''>('')
 const [mode,setMode]=useState<Mode>('demo'),[model,setModel]=useState('local'),[port,setPort]=useState('8080')
 const [selected,setSelected]=useState<Role[]>(roleOrder),[source,setSource]=useState('demo'),[budget,setBudget]=useState(4)
 const [history,setHistory]=useState<History[]>(readSaved),[filter,setFilter]=useState(''),[turns,setTurns]=useState<Turn[]>([])
 const [q,setQ]=useState(''),[busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[carry,setCarry]=useState(false)
 const [attachment,attach]=useState({name:'',text:''}),[review,setReview]=useState<Draft|null>(null)
 const [refs,setRefs]=useState<Source[]>([]),[active,setActive]=useState(''),[drag,setDrag]=useState(false)
 const input=useRef<HTMLTextAreaElement>(null),file=useRef<HTMLInputElement>(null),messages=useRef<HTMLDivElement>(null)
 const current=useRef<AbortController|null>(null),composing=useRef(false),topic=useRef(''),offset=useRef(0),generation=useRef(0)
 const tail=useRef<Source[]>([]),modal=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const el=input.current!;el.style.height='auto';el.style.height=Math.min(180,el.scrollHeight)+'px'},[q,locale])
 useEffect(()=>{const el=messages.current;if(el)el.scrollTop=el.scrollHeight},[turns])
 useEffect(()=>{if(review)modal.current?.showModal();else modal.current?.close()},[review])
 useEffect(()=>{if(!notice)return;const t=setTimeout(()=>setNotice(''),4500);return()=>clearTimeout(t)},[notice])
 useEffect(()=>{document.documentElement.lang=locale;document.title=ui.title},[locale,ui])
 function changeLanguage(value:string){
  if(value!=='zh-CN'&&value!=='en')return
  setLocale(value);setNotice('')
  if(mode==='demo'){topic.current='';offset.current=0}
  try{localStorage.setItem('civ.locale',value)}catch{/* Continue in memory when storage is disabled. */}
 }
 function cancel(){
  if(current.current){current.current.abort();setTurns(list=>list.map((v,i)=>i===list.length-1?{...v,error:ui.stopped}:v))}
  current.current=null;setBusy(false)
 }
 function forget(){
  generation.current++;setReview(null);setCarry(false);tail.current=[];topic.current='';offset.current=0
  attach({name:'',text:''});setRefs([])
 }
 function reset(saved?:History){
  cancel();forget();setActive(saved?.id||'');setPanel('');setQ('')
  setTurns(saved?saved.questions.map(question=>({q:question,a:"",saved:true,refs:[],mode})):[])
  if(innerWidth<=820)setSide(false)
  input.current?.focus()
 }
 function switchMode(next:Mode){
  if(next===mode){if(innerWidth<=820)setSide(false);return}
  forget();setNotice('');setMode(next);setPanel(next==='local'?'settings':'')
  if(innerWidth<=820)setSide(false)
 }
 function persist(list:History[]){
  try{sessionStorage.setItem('civ.questions',JSON.stringify(list));setHistory(list);return true}
  catch{setNotice(ui.noStorage);return false}
 }
 function save(){
  if(!turns.length)return
  const title=prompt(ui.savePrompt,turns[0].q.slice(0,20))?.trim()
  if(!title)return
  const id=active||crypto.randomUUID()
  if(persist([{id,title,questions:turns.map(t=>t.q)},...history.filter(h=>h.id!==id)])){setActive(id);setNotice(ui.saved)}
 }
 async function loadFile(f?:File){
  if(!f||busy||review)return
  if(!/\.(txt|md)$/i.test(f.name)||f.size>24000)return setNotice(ui.fileType)
  switchMode('local')
  const version=++generation.current
  try{
   const text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())
   if(version!==generation.current)return
   if(!text.trim()||text.includes('\0')||text.length>6000)throw Error()
   attach({name:f.name,text});setNotice(ui.attached)
  }catch{setNotice(ui.fileSize)}
 }
 async function task(question:string,ticket?:string,confirmed?:boolean){
  const reading=mode==='roles'
  if(current.current)return
  const controller=new AbortController()
  current.current=controller;setBusy(true);if(!ticket)setQ('')
  const old=ticket?turns.slice(0,-1):turns
  const previous=ticket?turns[turns.length-1]:undefined
  const t:Turn={q:question,a:confirmed?ui.running:'',refs:previous?.refs||[],reading:previous?.reading,mode}
  const body=ticket?{ticket,confirmed}:reading?{question,source,roles:selected,budget,model:model.trim(),port:Number(port)}:{question}
  setTurns([...old,t])
  try{
   const r=await fetch(reading?'/api/roles':'/api/tools',{method:'POST',headers:{'Content-Type':'application/json',
    'X-Civenthra-Token':document.querySelector<HTMLMetaElement>('meta[name="token"]')!.content},
    body:JSON.stringify(body),signal:controller.signal})
   const data=await r.json()
   t.a=data.summary||'';t.ticket=data.ticket;t.error=data.error
   if(reading&&r.ok){
    t.refs=data.sources
    t.reading={...data,model:previous?.reading?.model??model.trim(),port:previous?.reading?.port??String(Number(port))}
   }
  }catch{
   t.a='';t.error=ui.disconnected
  }finally{
   if(current.current===controller){setTurns([...old,{...t}]);current.current=null;setBusy(false)}
  }
 }
 function submit(){
  if(!q.trim()||busy||review||pending)return
  if(mode==='tools'||mode==='roles')return void task(q.trim())
  const draft={mode,question:q.trim(),model:model.trim(),port,history:carry?tail.current.slice(-3):[],
    attachment:attachment.text,topic:topic.current,offset:offset.current}
  if(mode==='local')setReview(draft)
  else void send(draft)
 }
 async function send(d:Draft){
  const controller=new AbortController()
  current.current=controller;setBusy(true);setQ('');setReview(null);generation.current++
  const t:Turn={q:d.question,a:'',refs:[],mode:d.mode}
  const old=turns
  function update(){if(current.current===controller)setTurns([...old,{...t}])}
  update()
  try{
   const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json',
    'X-Civenthra-Token':document.querySelector<HTMLMetaElement>('meta[name="token"]')!.content},
    body:JSON.stringify({...d,locale,confirmed:d.mode==='local'}),signal:controller.signal})
   if(!r.ok||!r.body)throw Error(ui.configError)
   const reader=r.body.pipeThrough(new TextDecoderStream()).getReader()
   let buf='',done=false
   while(!done){
    const chunk=await reader.read()
    if(current.current!==controller)return
    if(chunk.done)break
    buf+=chunk.value
    const lines=buf.split('\n');buf=lines.pop()!
    for(const line of lines){
     if(!line.trim())continue
     const e=JSON.parse(line)
     if(e.error)throw Error(e.error)
     if(e.text)t.a+=e.text
     if(e.sources){
      t.refs=e.sources
      offset.current=e.offset||0
      topic.current=e.topic||d.question
     }
     if(e.done)done=true
    }
    update()
   }
   if(!done)throw Error(ui.incomplete)
   if(d.mode==='local'&&carry&&!d.attachment)tail.current=[...d.history,[d.question,t.a] as Source].slice(-3)
   if(d.attachment){attach({name:'',text:''});tail.current=[]}
   if(!t.a&&!t.refs.length)t.a=ui.noMatches
  }catch(err){
   if(controller.signal.aborted)return
   t.error=err instanceof Error?err.message:ui.failed
  }finally{

   if(current.current===controller){update();current.current=null;setBusy(false)}
  }
 }
 const home=!turns.length
 const last=turns.at(-1)
 const pending=mode==='roles'&&!!last?.reading&&!!last.ticket
 useEffect(()=>{
  if(!pending)return
  const reveal=()=>{const el=messages.current;if(el)el.scrollTop=el.scrollHeight}
  window.addEventListener('resize',reveal)
  return ()=>window.removeEventListener('resize',reveal)
 },[pending])
 const taskBusy=busy&&(mode==='tools'||mode==='roles')
 return <div className={'app '+(dark?'dark ':'')+(side?'expanded ':'')+(home?'home':'')}
 onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={e=>{if(e.relatedTarget===null)setDrag(false)}}
 onDrop={e=>{e.preventDefault();setDrag(false);void loadFile(e.dataTransfer.files[0])}}>
 {side&&<><button className="scrim" aria-label={ui.closeSidebar} onClick={()=>setSide(false)}/>
 <aside>
 <div className="brand"><Planet/>{ui.brand}<button title={ui.collapse} onClick={()=>setSide(false)}><Icon name="side"/></button></div>
 <button className="new" onClick={()=>reset()}><Icon name="pen"/>{ui.newChat}<kbd>＋</kbd></button>
 <label className="search"><Icon name="search"/><input aria-label={ui.search} placeholder={ui.searchHint} value={filter} onChange={e=>setFilter(e.target.value)}/></label>
 <small>{ui.workspace}</small>
 {(['demo','library','local','tools','roles'] as Mode[]).map((m,i)=><button key={m} disabled={busy} className={'nav '+(mode===m?'active':'')} onClick={()=>switchMode(m)}>
 <Icon name={(['chat','book','chip','tune','team'] as SymbolName[])[i]}/>{modes[m]}{mode===m&&<i/>}</button>)}
 <button className={'nav '+(panel==='classroom'?'active':'')} onClick={()=>{setPanel('classroom');if(innerWidth<=820)setSide(false)}}><Icon name="school"/>{ui.classroom}</button>
 <button className={'nav '+(panel==='memory'?'active':'')} onClick={()=>{setRefs([]);setPanel('memory');if(innerWidth<=820)setSide(false)}}><Icon name="graph"/>{ui.graph}</button>
 <button className={'nav '+(panel==='life'?'active':'')} onClick={()=>{setPanel('life');if(innerWidth<=820)setSide(false)}}><Icon name="life"/>{ui.life}</button>
 <small>{ui.questions}</small>
 <div className="history">{history.filter(h=>h.title.toLowerCase().includes(filter.toLowerCase())).map(h=><div className={active===h.id?'active':''} key={h.id}>
 <button onClick={()=>reset(h)}>{h.title}</button><button title={ui.delete} onClick={()=>{if(confirm(ui.deletePrompt)&&persist(history.filter(x=>x.id!==h.id))&&active===h.id)reset()}}><Icon name="trash"/></button></div>)}
 {!history.length&&<p>{ui.cleared}</p>}</div>
 <button className="nav" onClick={()=>{setPanel('settings');if(innerWidth<=820)setSide(false)}}><Icon name="tune"/>{ui.settings}</button>
 <div className="foot">CIVENTHRA <span>v2.0.0-rc.2</span></div></aside></>}
 <main>
 <header>{!side&&<button title={ui.openSidebar} onClick={()=>setSide(true)}><Icon name="side"/></button>}
 <strong>{home?ui.newTitle:turns[0].q}</strong><div className="spacer"/>
 <select className="language" aria-label="Language / 语言" value={locale} disabled={busy||!!review} onChange={e=>changeLanguage(e.target.value)}>
 <option value="zh-CN" lang="zh-CN">中文</option><option value="en" lang="en">English (preview)</option>
 </select>
 <span className="badge"><i/>{mode==='local'?ui.loopback:mode==='roles'||mode==='tools'?ui.perRequest:ui.offline}</span>
 {!home&&<button title={ui.save} disabled={busy} onClick={save}><Icon name="save"/></button>}
 <button title={ui.theme} onClick={()=>setDark(!dark)}><Icon name={dark?'sun':'moon'}/></button>
 <button title={ui.settings} onClick={()=>setPanel(panel==='settings'?'':'settings')}><Icon name="tune"/></button>
 </header>
 {home?<><Terrain/><div className="hero"><div className="mark"><Planet/></div><h1>{mode==='roles'?ui.readTitle:ui.welcome}</h1>
 <p>{mode==='roles'?ui.readHint:mode==='tools'?ui.toolsHint:mode==='demo'?ui.demoHint:mode==='library'?ui.libraryHint:ui.localHint}</p></div></>:
 <section className="thread" ref={messages}>{turns.map((t,i)=><article key={i}>
 <div className="question">{t.q}</div>
 <div className="by"><Planet/>{t.mode==='roles'?ui.roles:t.mode==='tools'?(t.ticket&&i===turns.length-1&&mode==='tools'?ui.expires:ui.tools):t.mode==='local'?ui.unverified:t.mode==='demo'?ui.original:ui.passage}</div>
 {t.saved?<p>{ui.savedOnly}</p>:t.mode==='local'?<Markdown text={t.a}/>:t.mode!=='roles'&&t.a&&<p>{t.a}</p>}
 {t.ticket&&t.mode==='tools'&&i===turns.length-1&&mode==='tools'&&!busy&&<div className="tools">
 <button onClick={()=>void task(t.q,t.ticket,false)}>{ui.cancel}</button>
 <button className="new" onClick={()=>void task(t.q,t.ticket,true)}>{ui.execute}</button></div>}
 {t.refs.map(([label,text],j)=><div key={j}><p>{text}</p><button className="cite" onClick={()=>{setRefs([[label,text]]);setPanel('sources')}}><Icon name="book"/>{label}<Icon name="arrow"/></button></div>)}
 {t.reading?.results.map(r=><div className="role-output" key={r.role}><strong>{roleNames[r.role]}</strong><p>{r.text}</p></div>)}
 {t.mode==='roles'&&<div className="reading" aria-live="polite">
 {t.reading&&<div className="reading-meta"><strong>已调用 {t.reading.used} / {t.reading.budget} 次</strong>
 <span>127.0.0.1:{t.reading.port} · {t.reading.model}</span></div>}
 {t.a&&<p className={t.reading?.status==='conflict'?'error':''}>{t.a}</p>}
 {pending&&i===turns.length-1&&t.reading?.next&&!busy&&<>
 <p>发送问题和上方原文{t.reading.handoff?.length?'，附上'+t.reading.handoff.map(r=>roleNames[r]).join('、')+'的结果':''}。请仅使用可信本机服务。</p>
 <div className="tools">
 <button onClick={()=>void task(t.q,t.ticket,false)}>取消研读</button>
 <button className="new" onClick={()=>void task(t.q,t.ticket,true)}>{t.reading.status==='retry'?'重试':'确认'}{roleNames[t.reading.next]}</button>
 </div></>}
 </div>}
 {busy&&i===turns.length-1&&<span className="pulse">●</span>}
 {t.error&&<p className="error">{t.error}</p>}
 {!busy&&<div className="actions"><button title={ui.copy} onClick={async()=>{try{await navigator.clipboard.writeText(t.saved?t.q:t.reading?.results.map(r=>roleNames[r.role]+'\n'+r.text).join('\n\n')||t.a||t.refs.map(x=>x.join('\n')).join('\n'));setNotice(ui.copied)}catch{setNotice(ui.copyHint)}}}><Icon name="copy"/></button>
 <button onClick={()=>{setQ(t.q);input.current?.focus()}}>{ui.edit}</button></div>}
 </article>)}</section>}
 <div className="dock">
 <div className="compose">
 {mode==='roles'&&!pending&&<div className="role-options">
 <div role="group" aria-label="研读角色">{roleOrder.map(r=><button key={r} aria-pressed={selected.includes(r)}
 disabled={busy||selected.length===1&&selected.includes(r)}
 onClick={()=>setSelected(roleOrder.filter(v=>v===r?!selected.includes(v):selected.includes(v)))}>{roleNames[r]}</button>)}</div>
 <label className="mode">{source==='demo'?'示例':ui.library}<Icon name="down"/>
 <select aria-label="研读来源" value={source} disabled={busy} onChange={e=>setSource(e.target.value)}>
 <option value="demo">示例</option><option value="library">{ui.library}</option></select></label>
 <label className="mode">上限 {budget} 次<Icon name="down"/>
 <select aria-label="调用上限" value={budget} disabled={busy} onChange={e=>setBudget(Number(e.target.value))}>
 {[1,2,3,4].map(n=><option key={n} value={n}>{n} 次</option>)}</select></label>
 </div>}
 {attachment.name&&<button className="cite" onClick={()=>attach({name:'',text:''})}><Icon name="file"/>{attachment.name}<Icon name="close"/></button>}
 <textarea rows={2} aria-label={ui.ask} disabled={pending} placeholder={pending?'请先确认或取消当前研读。':mode==='roles'?(source==='demo'?'试试「排队为什么是一种社会规范？」':'输入书库研读问题…'):mode==='tools'?'搜索书库 月球、翻译 #1 或导出译文 #1…':mode==='local'?ui.localPrompt:mode==='demo'?ui.demoPrompt:ui.libraryPrompt}
 value={q} ref={input} maxLength={1000} onChange={e=>setQ(e.target.value)}
 onCompositionStart={()=>composing.current=true} onCompositionEnd={()=>composing.current=false}
 onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing&&!composing.current&&e.keyCode!==229){e.preventDefault();submit()}}}/>
 <div className="tools">
 <input hidden type="file" accept=".txt,.md" ref={file} onChange={e=>{void loadFile(e.target.files?.[0]);e.target.value=''}}/>
 {mode!=='roles'&&<button title={ui.attach} disabled={busy} onClick={()=>file.current?.click()}><Icon name="plus"/></button>}
 <label className="mode"><Icon name={mode==='roles'?'team':mode==='local'?'chip':'book'}/>{modes[mode]}<Icon name="down"/>
 <select aria-label={ui.mode} disabled={busy} value={mode} onChange={e=>switchMode(e.target.value as Mode)}>{Object.entries(modes).map(([key,v])=><option key={key} value={key}>{v}</option>)}</select></label>
 <div className="spacer"/><button className="send" disabled={pending||(busy?taskBusy:!q.trim())} aria-label={busy?(taskBusy?ui.processing:ui.stop):ui.send} onClick={busy?cancel:submit}><Icon name={busy?'stop':'up'}/></button>
 </div></div>
 {home&&mode==='roles'&&source==='demo'&&<div className="examples"><button onClick={()=>{setQ(translations['zh-CN'].social);input.current?.focus()}}>{translations['zh-CN'].social}<Icon name="arrow"/></button></div>}
 {home&&mode==='tools'&&<div className="examples">{['搜索书库 月球','翻译 #1','导出原文 #1','采集目录 光学'].map(v=><button key={v} onClick={()=>{setQ(v);input.current?.focus()}}>{v}<Icon name="arrow"/></button>)}</div>}
 {home&&mode==='demo'&&<div className="examples">{[ui.socialLabel,ui.clinicLabel,ui.cuttingLabel].map((label,i)=><button key={i} onClick={()=>{setQ([ui.social,ui.clinic,ui.cutting][i]);input.current?.focus()}}>{label}<Icon name="arrow"/></button>)}</div>}
 </div>
 <footer>{mode==='roles'?ui.readPrivacy:mode==='tools'?ui.toolsPrivacy:mode==='local'?ui.localPrivacy:ui.privacy}　·　{ui.newline}</footer>
 </main>
 {panel==='life'?<LifePanel close={()=>setPanel('')}/>:panel==='classroom'?<Classroom close={()=>setPanel('')}/>:panel==='memory'?<MemoryPanel source={refs[0]} close={()=>{setRefs([]);setPanel('')}}/>:panel&&<section className="panel"><header><strong>{panel==='settings'?ui.settings:ui.sources}</strong><div className="spacer"/><button aria-label={ui.close} onClick={()=>setPanel('')}><Icon name="close"/></button></header>
 {panel==='sources'?refs.map(([label,text],i)=><article key={i}><h3>{label}</h3><p>{text}</p><button className="cite" onClick={()=>{setRefs([[label,text]]);setPanel('memory')}}><Icon name="graph"/>{ui.addGraph}</button></article>):<fieldset disabled={busy}>
 <small>{ui.endpoint}</small>
 <label>{ui.modelId}<input value={model} maxLength={128} onChange={e=>{setModel(e.target.value);tail.current=[];setCarry(false)}}/></label>
 <label>{ui.port}<input value={port} inputMode="numeric" onChange={e=>{setPort(e.target.value);tail.current=[];setCarry(false)}}/></label>
 {mode!=='roles'&&<label><input type="checkbox" checked={carry} onChange={e=>{tail.current=[];setCarry(e.target.checked)}}/> {ui.carry}</label>}
 <p>{ui.contextHint}</p>
 {mode==='roles'?<><p>{ui.readingSettings}</p><button className="new" onClick={()=>setPanel('')}>{ui.back}</button></>:<button className="new" onClick={()=>{switchMode('local');setPanel('')}}>{ui.useLocal}</button>}</fieldset>}</section>}
 {drag&&<div className="drop">{ui.drop}</div>}
 {notice&&<div className="toast" role="status">{notice}</div>}
 <dialog ref={modal} onCancel={()=>setReview(null)}>{review&&<><h2>{ui.review}</h2>
 <p>127.0.0.1:{review.port} · {review.model}　{ui.warning}</p>
 <pre>{[...review.history.flat(),review.question,review.attachment].filter(Boolean).join('\n\n')}</pre>
 <div className="tools"><button onClick={()=>setReview(null)}>{ui.cancel}</button><button className="new" onClick={()=>void send(review)}>{ui.once}</button></div></>}</dialog>
 </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
