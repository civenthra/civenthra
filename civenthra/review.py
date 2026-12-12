"""A private, standalone browser view of one local collection export."""
from __future__ import annotations

import json
from pathlib import Path

from .collect import CollectionError

MAX_ROWS = 5000
MAX_BYTES = 16 * 1024 * 1024


def write_review(input_jsonl: Path, output: Path, *, lang="zh-CN") -> int:
    """Embed the original lines, never reconstructing a record from display fields."""
    if lang not in ("zh-CN", "en"):
        raise CollectionError("review language must be zh-CN or en")
    lines = []
    with Path(input_jsonl).open("rb") as stream:
        for n, raw in enumerate(iter(lambda: stream.readline(MAX_BYTES + 1), b""), 1):
            if stream.tell() > MAX_BYTES or len(lines) >= MAX_ROWS:
                raise CollectionError("review limit 5000 lines or 16 MiB; use export --limit and --after-id")
            if not raw.strip():
                continue
            try:
                line = raw.decode("utf-8-sig" if n == 1 else "utf-8").rstrip("\r\n")
                entry = json.loads(line)
                record = entry["record"]
                if not all(isinstance(record[k], str) for k in ("source", "uid", "title")):
                    raise ValueError
                if not isinstance(entry["state"], str):
                    raise ValueError
                lines.append(line)
            except (ValueError, TypeError, KeyError, RecursionError) as exc:
                raise CollectionError(f"invalid review export at line {n}") from exc
    if not lines:
        raise CollectionError("empty review export")
    # Data are JSON strings in a non-executable element. No HTML parsing of input.
    data = json.dumps(lines, ensure_ascii=True).replace("<", r"\u003c").replace(">", r"\u003e")
    page = _HTML.replace("@LANG@", lang).replace("@LINES@", data)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    return len(lines)


_HTML = r"""<!doctype html>
<html lang="@LANG@"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Civenthra · Review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f5f0;color:#182e29;font:15px/1.55 system-ui,sans-serif}
main,header{max-width:1360px;margin:auto;padding:20px 4%}header,nav,footer,.line{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header,footer,.line{justify-content:space-between}header{border-bottom:1px solid #cdd7d0}
strong{font-size:19px;letter-spacing:.08em}h1{font-size:clamp(26px,4vw,40px);margin:0;letter-spacing:-.035em}
h2{margin:10px 0;font-size:21px;line-height:1.35}p,small,dt{color:#47655b}p{margin:8px 0 24px}
button,input,select{font:inherit;color:inherit;border:1px solid #adbbb3;background:white;border-radius:8px;padding:9px 13px}
button{cursor:pointer;font-weight:600}button:hover:enabled{border-color:#135c4b;background:#e7f5e9}
button:disabled{opacity:.5;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #bc6819;outline-offset:2px}
#save,#save:hover:enabled{background:#125946;color:white;border:0;padding:12px 18px}
input[type=search]{flex:1;min-width:170px}input[type=checkbox]{width:20px;height:20px;accent-color:#125946}
label{display:flex;gap:7px;align-items:center}section{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(260px,1fr);gap:20px;margin-top:18px}
article,aside{background:white;border:1px solid #d8dfda;border-radius:14px;min-width:0;overflow-wrap:anywhere}
aside{padding:22px;align-self:start;position:sticky;top:12px;max-height:88vh;overflow:auto}
.row{display:flex;align-items:center;gap:10px;border-top:1px solid #e3e8e2;padding:11px 16px}
.row.active{background:#e9f4eb;box-shadow:inset 4px 0 #197158}
.row button{text-align:left;flex:1;min-width:0;overflow-wrap:anywhere;border:0;background:none;padding:5px}
.row small{display:block;font-weight:400;margin-top:4px}.warn{color:#874704;background:#fff2d8;padding:3px 8px;border-radius:6px}
footer,.pad{padding:13px 16px}footer{border-top:1px solid #d8dfda}
dt{font-size:13px;font-weight:600;margin-top:16px}dd{margin:3px 0;white-space:pre-wrap}pre{white-space:pre-wrap;font-size:13px;word-break:break-word}
summary{cursor:pointer;font-weight:600}#count{font-variant-numeric:tabular-nums}
@media(max-width:760px){section{grid-template-columns:1fr}aside{position:static;max-height:none}nav{gap:8px}.row{padding:9px}select{max-width:100%}}
</style></head><body>
<header><strong>CIVENTHRA</strong><small id="local"></small><button id="language"></button></header>
<main><div class="line"><h1 id="heading"></h1><button id="save"></button></div><p id="note"></p>
<nav><select id="state"></select><input id="search" type="search"><select id="source"></select><select id="filter"></select></nav>
<section><article>
<div class="line pad"><label><input type="checkbox" id="all"><span id="choose"></span></label>
<span id="count" role="status"></span><button id="clear"></button></div>
<div id="rows"></div><footer><button id="prev"></button><span id="page"></span><button id="next"></button></footer>
</article><aside id="details" tabindex="-1"></aside></section>
</main>
<script type="application/json" id="lines">@LINES@</script>
<script>
'use strict';
const $=id=>document.getElementById(id), lines=JSON.parse($('lines').textContent), entries=lines.map(s=>JSON.parse(s));
const selected=new Set(), size=20;
let zh=document.documentElement.lang==='zh-CN', page=0, current=-1;
const t=(cn,en)=>zh?cn:en;
const status=k=>({ready:t('待下载复核','Review for download'),downloaded:t('待入库复核','Review for admission')})[k]||k;
const source=k=>({ia:'Internet Archive',openalex:'OpenAlex'})[k]||k;
const flags=e=>Array.isArray(e.quality?.flags)?e.quality.flags:[];
const alternatives=e=>Array.isArray(e.alternatives)?e.alternatives:[];
function host(r){try{return new URL(r.download_url).hostname}catch{return ''}}
function node(tag,text){const el=document.createElement(tag);el.textContent=text;return el}
function options(id,label,values){
  const menu=$(id),value=menu.value;
  menu.setAttribute('aria-label',label); menu.replaceChildren();
  for(const [key,name] of values)menu.add(new Option(name,key));
  if(values.some(([key])=>key===value))menu.value=value;
}
function labels(){
  document.documentElement.lang=zh?'zh-CN':'en';
  document.title=$('heading').textContent=t('书库复核','Collection review');
  $('local').textContent=t('本机离线 · 私有清单','OFFLINE · PRIVATE EXPORT');
  $('language').textContent=zh?'English':'简体中文';
  $('note').textContent=t('逐项检查版本、来源与授权。导出只保存选择，仍需在命令行确认。页面含本地数据，请勿分享。','Check each edition, source and permission. Export saves a selection only. Confirm separately in the CLI. Keep this page private.');
  $('choose').textContent=t('选择本页','Select page'); $('clear').textContent=t('清空选择','Clear');
  $('search').placeholder=t('搜索书名、作者、主题或主机','Search title, author, topic or host');
  $('search').setAttribute('aria-label',$('search').placeholder);
  $('prev').textContent=t('上一页','Previous'); $('next').textContent=t('下一页','Next');
  const states=[...new Set(entries.map(e=>e.state))].sort((a,b)=>Number(eligible(b))-Number(eligible(a)));
  options('state',t('状态','State'),states.map(k=>[k,status(k)]));
  options('source',t('来源','Source'),[['',t('全部来源','All sources')],...[...new Set(entries.map(e=>e.record.source))].map(k=>[k,source(k)])]);
  options('filter',t('筛选','Filter'),[['',t('全部条目','All items')],['flag',t('质量提示','Quality flags')],['alt',t('有备选','Alternatives')],['picked',t('已选择','Selected')]]);
}
function eligible(state){return state==='ready'||state==='downloaded'}
function inspect(i){
  const panel=$('details');panel.replaceChildren();
  if(i<0){panel.append(node('h2',t('无匹配记录','No matching items')));return}
  const e=entries[i],r=e.record,dl=node('dl','');
  panel.append(node('small',source(r.source)+' / '+r.uid),node('h2',r.title),dl);
  function field(key,val){if(val)dl.append(node('dt',key),node('dd',val))}
  field(t('作者 · 年份','Author · Year'),[r.author,r.year].filter(Boolean).join(' · '));
  field('DOI',r.doi);field(t('授权提示','License hint'),r.license);
  field(t('证据地址','Evidence URL'),e.evidence_url||r.landing_url);
  field(t('下载主机','Download host'),host(r));field(t('下载地址','Download URL'),r.download_url);
  field(t('文件','File'),e.path);field('SHA-256',e.sha256);
  field(t('质量提示','Quality flags'),flags(e).join(' · '));field(t('错误','Error'),e.error);
  field(t('备选数量','Alternatives'),String(alternatives(e).length));
  for(const alt of alternatives(e))field(t('备选 · 仅预览','Alternative · preview only'),JSON.stringify(alt,null,2));
  const raw=node('details','');raw.append(node('summary',t('完整记录','Full record')),node('pre',JSON.stringify(e,null,2)));panel.append(raw);
}
const index=entries.map(e=>JSON.stringify([e.record,e.topics,e.quality]).toLowerCase());
function render(){
  const q=$('search').value.trim().toLowerCase(),s=$('source').value,f=$('filter').value,k=$('state').value;
  const ids=[];
  entries.forEach((e,i)=>{
    if(e.state!==k||(s&&e.record.source!==s)||!index[i].includes(q))return;
    if((f==='flag'&&!flags(e).length)||(f==='alt'&&!alternatives(e).length)||(f==='picked'&&!selected.has(i)))return;
    ids.push(i);
  });
  const pages=Math.max(1,Math.ceil(ids.length/size));page=Math.min(page,pages-1);
  const visible=ids.slice(page*size,(page+1)*size);
  if(!visible.includes(current))current=visible[0]??-1;
  $('page').textContent=(page+1)+' / '+pages;
  $('prev').disabled=!page;$('next').disabled=page+1===pages;
  $('rows').replaceChildren();
  function counts(){
    const total=visible.filter(i=>selected.has(i)).length;
    $('all').disabled=!eligible(k)||!visible.length;
    $('all').checked=total>0&&total===visible.length;
    $('all').indeterminate=total>0&&total<visible.length;
    $('save').disabled=$('clear').disabled=!selected.size;
    $('count').textContent=ids.length+t(' 条匹配',' matches');
    $('save').textContent=t('导出所选','Export selection')+' · '+selected.size;
  }
  $('all').onchange=()=>{for(const i of visible)$('all').checked?selected.add(i):selected.delete(i);render()};
  for(const i of visible){
    const e=entries[i],r=e.record,box=node('input',''),row=node('div',''),btn=node('button',r.title);
    row.className='row'+(i===current?' active':'');
    box.type='checkbox';box.disabled=!eligible(k);box.checked=selected.has(i);box.setAttribute('aria-label',t('选择 ','Select ')+r.title);
    box.onchange=()=>{box.checked?selected.add(i):selected.delete(i);if(f==='picked')render();else counts()};
    btn.append(node('small',[r.author,r.year,source(r.source),host(r),alternatives(e).length?t('备选 ','Alternatives ')+alternatives(e).length:''].filter(Boolean).join(' · ')));
    btn.onclick=()=>{current=i;for(const item of $('rows').children)item.classList.toggle('active',item===row);inspect(i);$('details').focus()};
    row.append(box,btn);
    if(flags(e).length){const mark=node('small',t('提示 ','Flags ')+flags(e).length);mark.className='warn';row.append(mark)}
    $('rows').append(row);
  }
  counts();inspect(current);
}
$('language').onclick=()=>{zh=!zh;labels();render()};
$('clear').onclick=()=>{selected.clear();render()};
$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};
for(const id of ['search','filter','source','state'])$(id).oninput=()=>{if(id==='state')selected.clear();page=0;render()};
$('save').onclick=()=>{
  const k=$('state').value;
  if(!eligible(k)||!selected.size)return;
  const parts=lines.filter((_,i)=>selected.has(i)&&entries[i].state===k);
  const url=URL.createObjectURL(new Blob([parts.join('\n')+'\n'],{type:'application/x-ndjson'}));
  const link=node('a','');link.href=url;link.download=k+'-selection.jsonl';link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
};
labels();render();
</script>
</body></html>
"""
