"use strict";
const send = text => window.webkit.messageHandlers.qa.postMessage(text);
let nextStep;
window.continueCheck = () => nextStep?.();
const snap = name => new Promise(ok => {nextStep=ok;send(name);});
window.addEventListener("error", e=>send("FAIL JS "+e.message+" "+e.lineno));
window.addEventListener("unhandledrejection", e=>send("FAIL promise "+e.reason));
const trace=(what,v=document.querySelector('video'))=>{
 if(!v)return;
 send(['TRACE',what,Math.round(performance.now()),document.visibilityState,v.paused?'paused':'running',v.seeking?'seeking':'ready',v.readyState,v.currentTime.toFixed(4),v.ended?1:0,v.error?.code??0,document.querySelector('.carousel .quiet')?.textContent||'-'].join(' '));
};
const movieInfo={title:"Around the bay",url:"/api/desktop/film/film-a",sha256:"a".repeat(64),carousel:true};
const fake={system:"mac",name:"Filmmaker",named:true,studio:"Studio",footage:{folders:[],clips:6,looking:false},agent:{using:"local",agents:[]},linked:[],phone:{},paused:false,films:[{code:"film-a",stage:"ready",film:movieInfo}],version:"1.2.2"};
const actions=[];
const testSlides=Array.from({length:3},(_,n)=>({start:n,middle:n+.5,end:n+1}));
const videoSrc=Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype,"src");
Object.defineProperty(HTMLVideoElement.prototype,"src",{
  get(){return this.dataset.source??"";},
  set(url){this.dataset.source=url;this.muted=true;videoSrc.set.call(this,testFilm);}
});
window.fetch=async (path,settings={})=>{
  if(path!=="/api/desktop")throw Error("Unexpected request");
  if(!settings.body) return new Response(JSON.stringify(fake));
  const obj=JSON.parse(settings.body);
  actions.push(obj);
  if(obj.version!==movieInfo.sha256)return new Response(JSON.stringify({error:"There’s a newer version."}),{status:409});
  if(obj.action==="carousel")return new Response(JSON.stringify({selection:"c".repeat(64),slides:testSlides}));
  if(obj.action==="save-carousel")return new Response(JSON.stringify({ok:true,count:obj.formats.length}));
  throw Error("Unexpected action");
};
const test = (yes,where)=>{if(!yes)throw Error(where)};
const paint=()=>new Promise(resolve=>setTimeout(resolve,28));
const until=async(check,what)=>{
 const end=performance.now()+4800;
 while(!check()){ if(performance.now()>end){trace("timeout");throw Error("timeout at "+what)}await paint()}
};
const buttons=()=>Array.from(document.querySelectorAll(".film button")).filter(b=>b.getClientRects().length>0);
const named=title=>buttons().find(b=>b.textContent===title);
const press=async title=>{await until(()=>named(title)&&!named(title).disabled,"enabled "+title);const b=named(title);b.click();await paint()};
const widthTest=()=>test(document.documentElement.scrollWidth<=innerWidth+1,"horizontal overflow");
document.addEventListener("DOMContentLoaded",async()=>{
 try {
   await until(()=>named("Make carousel")&&document.querySelector("video")?.readyState>0,"ready");
   const video=document.querySelector("video");
   const settle=async t=>await until(()=>!video.seeking&&video.paused&&Math.abs(video.currentTime-t)<.024,"position "+t);
   video.currentTime=1.25;
   await settle(1.25);
   await press("Make carousel");
   await until(()=>document.querySelector(".carousel select"),"picker");
   const pick=document.querySelector(".carousel select");
   const choose=n=>{pick.value=String(n);pick.dispatchEvent(new Event("change"));};
   test(pick.value==="1"&&!video.controls&&!video.loop&&!named("I like it"),"active shot or controls");
   const photo=named("Photo");
   photo.focus();
   for (const n of [0,2]) {
     choose(n);photo.click();
     test(!photo.disabled&&photo.getAttribute("aria-pressed")==="true"&&!named("Play slide"),"immediate photo "+n);
     test(document.activeElement===photo,"photo lost keyboard focus");
   }
   await settle(2.5);choose(0);await settle(.5);
   test(photo.getAttribute("aria-pressed")==="true","first still lost");
   choose(1);await settle(1.5);
   test(document.querySelector(".carousel [role=status]").textContent==="2 photos · 1 video in film order","selection summary");
   test(document.querySelectorAll("video").length===1&&document.querySelector("video")===video,"player replaced");
   widthTest();await snap("snap:wide");
   for (const type of ['playing','pause','seeking','seeked','ended','waiting','stalled','timeupdate','play','error'])video.addEventListener(type,()=>trace(type,video));
   document.addEventListener('visibilitychange',()=>trace('visibility',video));
   trace('before',video);
   const watch=setInterval(()=>trace('sample',video),350);
   await press("Play slide");

   await until(()=>!video.paused&&video.currentTime>=1&&video.currentTime<2,"playing only the shot");
   send("moving");
   await settle(1.5);clearInterval(watch);trace("returned",video);
   await press("Save slides");

   await until(()=>named("Show in Finder"),"reveal");
   const saved=actions.at(-1);
   test(saved.formats.join()==="photo,video,photo"&&saved.version===movieInfo.sha256&&saved.selection==="c".repeat(64),"save changed order");
   await press("Photo");test(!!named("Save slides"),"new selection still says saved");
   await press("Video");test(!!named("Show in Finder"),"reopen unavailable");
   await press("Done");await settle(1.25);
   test(video.controls&&video.loop&&document.activeElement===named("Make carousel"),"focus or player lost");
   await press("Make carousel");await until(()=>named("Save slides"),"second open");
   movieInfo.sha256="b".repeat(64);await refresh();
   test(video.src.endsWith("a".repeat(64)),"stale movie replaced");
   await press("Save slides");
   await until(()=>document.querySelector(".carousel [role=alert]")?.textContent.includes("newer version"),"stale response");
   await snap("compact");
   await until(()=>innerWidth===375&&matchMedia("(prefers-color-scheme: dark)").matches,"compact dark");
   await paint();widthTest();document.querySelector(".carousel").scrollIntoView({block:"end"});await paint();await snap("snap:compact");
   await press("Done");
   await until(()=>document.querySelector("video").src.endsWith("b".repeat(64)),"latest film");
   test(actions.filter(a=>a.action==="save-carousel").length===2,"duplicate action");
   send("PASS");
 } catch(e) {send("FAIL "+e.message+" "+e.stack?.slice(0,390))}
});
