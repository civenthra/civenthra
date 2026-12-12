"""Render a portable bilingual lesson without any network dependencies."""

import json
import re


def render(lesson: dict) -> str:
    """Render a prepared lesson. Only explicitly attached local media may play."""
    for item, key, ext in [
        (lesson, "avatar", "mp4"),
        (lesson, "narration", "wav"),
        *((segment, "video", "mp4") for segment in lesson["segments"]),
    ]:
        name = item.get(key)
        if name is not None and (
            not isinstance(name, str)
            or not re.fullmatch(r"[\w-][\w.-]*\." + ext, name, re.IGNORECASE)
        ):
            raise ValueError(f"Expected a local {ext} filename for {key}")
    data = json.dumps(lesson, allow_nan=False).replace("<", r"\u003c").replace(">", r"\u003e")
    return _PAGE.replace("@LESSON@", data)


_PAGE = """<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src 'self' file:; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>文明穹顶 · Civenthra</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101620;color:#f7f5ee;font:16px/1.55 system-ui,sans-serif;
color-scheme:dark;overflow-wrap:anywhere}main{width:min(960px,94%);margin:2rem auto}
header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{font-weight:700;letter-spacing:.14em;font-size:.77rem;color:#a6e2d6}
h1{font-size:clamp(1.65rem,4vw,2.6rem);margin:1.2rem 0 0;line-height:1.3}
#english{display:block;color:#c5cfdd;font-weight:400;margin:.25rem 0 1.4rem}
article{background:#1b2637;border-radius:20px;overflow:hidden}
.stage{position:relative;isolation:isolate;min-height:clamp(330px,46vw,445px);display:flex;align-items:end;
background:linear-gradient(#193654,#477b89 60%,#192434);padding:clamp(18px,4vw,40px)}
svg,video,.shade{position:absolute;inset:0;width:100%;height:100%;z-index:-1;object-fit:cover}
.shade{background:linear-gradient(transparent,#0c142490 42%,#101827 100%)}
#avatar{inset:15px 15px auto auto;width:min(22%,130px);height:auto;max-height:138px;border-radius:12px}
.caption{margin-top:145px;text-shadow:0 2px 5px #000}
#zh{font-size:clamp(1.23rem,3vw,1.95rem);font-weight:650;line-height:1.55}
#en{font-size:clamp(1rem,2vw,1.25rem);color:#dfebf6;margin-top:.55rem}
nav{padding:16px 4% 20px}input{width:100%;height:26px;accent-color:#94e4cf;margin:0 0 8px}
button,select{font:inherit;font-size:.9rem;border:1px solid #51627c;background:#243348;color:inherit;
padding:.6rem .9rem;border-radius:10px;cursor:pointer;min-height:44px;max-width:100%}
button:hover,select:hover{border-color:#94e4cf}#play{background:#94e4cf;color:#12282e;font-weight:bold}
output{font-variant-numeric:tabular-nums}#notice{color:#ffcb91}#scene,details{color:#b9c8d9;margin-top:1rem}
summary{cursor:pointer}details{border-top:1px solid #344152;padding:1rem 0;font-size:.9rem}
@media(max-width:520px){main{margin:1rem auto}.row{gap:8px}select{width:100%}button{padding:.55rem}}
h1,#zh,#en{text-wrap:balance}
</style></head>
<body><main>
<header><span>◉ CIVENTHRA · 文明穹顶</span><span>60s / OFFLINE</span></header>
<h1 id="subject"></h1><span id="english" lang="en"></span>
<article>
<div class="stage">
<svg viewBox="0 0 900 420" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<defs><pattern id="sky" width="143" height="83" patternUnits="userSpaceOnUse">
<circle cx="18" cy="32" r="1" fill="#fffffa"/><circle cx="96" cy="68" r="1.5" fill="#bbdfeb"/>
</pattern></defs>
<path fill="url(#sky)" d="M0 0H900V420H0Z"/>
<circle cx="487" cy="129" r="82" fill="#ffbc83"/>
<g fill="none" stroke="#ffedc7" opacity=".7" transform="rotate(-18 487 129)">
<ellipse cx="487" cy="129" rx="207" ry="33"/><ellipse cx="487" cy="129" rx="220" ry="38"/>
<circle cx="267" cy="129" r="6" fill="#fbf0ce"/></g>
<path d="M0 112L194 197 341 134 422 198 560 176 694 110 900 234V420H0Z" fill="#376273"/>
<path d="M0 225L262 158 423 235 524 219 638 253 900 166V420H0Z" fill="#223d54"/>
</svg>
<video id="video" muted playsinline loop hidden></video><div class="shade"></div>
<video id="avatar" muted playsinline loop hidden></video>
<div class="caption"><div id="zh"></div><div id="en" lang="en"></div></div></div>
<nav aria-label="播放控制 / Playback">
<input id="seek" type="range" min="0" max="60" step=".1" value="0" aria-label="进度 / Seek">
<div class="row"><button id="play"></button><button id="restart">↺ 重播 / Replay</button>
<output id="time"></output>
<select aria-label="本地配音 / Local audio" id="voice"><option value="">静音 / Silent</option>
<option value="zh">本机朗读 / 中文</option><option value="en">Local voice / English</option></select>
</div><div id="notice" role="status"></div></nav></article>
<audio id="audio"></audio>
<div id="scene"></div>
<details><summary>查阅原著 / Source</summary><blockquote id="quote"></blockquote><p id="book"></p><p id="url"></p><code id="hash"></code></details>
</main>
<script>
"use strict";
const lesson = @LESSON@;
const el = id => document.getElementById(id);
const {source,segments} = lesson;
const voice=el("voice"), audio=el("audio"), seek=el("seek"), synth=window.speechSynthesis;
const put=(id,text)=>{el(id).textContent=text};
put("subject",lesson.subject);
put("english",lesson.subject_en);
put("book",[source.title,source.author,source.section].filter(Boolean).join(" · "));
put("url",source.url || "");
put("hash",source.sha256 ? "SHA-256 "+source.sha256 : "");
let t=0, origin=0, running=false, index=-1, frame=0;
function attach(media,path){
    media.hidden=true;
    media.pause();
    if(!path){media.removeAttribute("src");media.load();return}
    media.onerror=()=>{media.hidden=true;put("notice","媒体无法加载 / Media unavailable: "+path)};
    media.src=path;
}
if(lesson.avatar) attach(el("avatar"),lesson.avatar);
if(lesson.narration){
    attach(audio,lesson.narration);
    voice.add(new Option("录音 / Recording","wav"));
}
function sync(media,offset,enabled=true){
    if(!media.hasAttribute("src") || media.error) return;
    if(!enabled){media.pause();return}
    media.currentTime=media.loop && media.duration ? offset%media.duration : offset;
    if(running) media.play().catch(error=>{
        if(error.name!=="AbortError") put("notice","媒体无法播放 / Cannot play media");
    });
    else media.pause();
}
for(const media of [el("avatar"),el("video")]){
    media.onloadeddata=()=>{media.hidden=false};
    media.onloadedmetadata=()=>sync(media,media===el("video") ? t-segments[index].start : t);
}
function speak(segment){
    synth?.cancel();
    const lang=voice.value;
    if(!running || !["zh","en"].includes(lang)) return;
    const local=synth?.getVoices().find(v=>v.localService && v.lang.split("-")[0]===lang);
    if(!local){put("notice","没有可用的本机语音 / Local voice unavailable");return}
    const speech=new SpeechSynthesisUtterance(segment[lang]);
    speech.voice=local;
    speech.lang=local.lang;
    synth.speak(speech);
}
function update(force=false){
    const next=segments.findIndex(s=>t<s.end);
    const i=next<0 ? segments.length-1 : next;
    const segment=segments[i], changed=index!==i;
    if(changed){
        index=i;
        put("quote",segment.quote || "");
        put("zh",segment.zh);put("en",segment.en);
        put("scene",(i+1)+" / "+segments.length+" · "+segment.scene);
        attach(el("video"),segment.video);
    }
    if(force || changed){
        sync(el("video"),t-segment.start);
        sync(el("avatar"),t);
        sync(audio,t,voice.value==="wav");
        speak(segment);
        put("play",running ? "Ⅱ 暂停 / Pause" : "▶ 播放 / Play");
    }
    seek.value=t;
    put("time",t>=60 ? "01:00 / 01:00" : "00:"+String(Math.floor(t)).padStart(2,"0")+" / 01:00");
}
function tick(){
    t=Math.min(60,(performance.now()-origin)/1000);
    if(t>=60){running=false;update(true);return}
    update();
    frame=requestAnimationFrame(tick);
}
function setTime(seconds,play){
    cancelAnimationFrame(frame);
    running=play && seconds<60;
    t=seconds;
    origin=performance.now()-t*1000;
    update(true);
    if(running) frame=requestAnimationFrame(tick);
}
el("play").onclick=()=>setTime(t>=60 ? 0 : t,!running);
el("restart").onclick=()=>setTime(0,true);
seek.oninput=()=>setTime(Number(seek.value),running);
voice.onchange=()=>{put("notice","");update(true)};
window.onpagehide=()=>setTime(t,false);
update(true);
</script></body></html>
"""
