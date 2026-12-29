if (APPLE_PLAYER) {
(async () => {
  if(window._sbLibraryCheck)return;
  window._sbLibraryCheck=true;
  const ui=window.sessionStorage;
  const stage=()=>ui.getItem('tour')||'make';
  const set=phase=>ui.setItem('tour',phase);
  const $=sel=>document.querySelector(sel);
  const pause=ms=>new Promise(r=>setTimeout(r,ms));
  const visible=b=>b&&b.offsetWidth&&b.offsetHeight&&!b.disabled;
  const report=value=>window.pywebview.api.result(value);
  const until=async (f,sec=30)=>{
    const end=performance.now()+1000*sec;
    do{const result=f();if(result)return result;await pause(130)}while(performance.now()<end);
    throw Error('timeout');
  };
  const tap=async(sel,phase)=>{
    const control=await until(()=>{let b=typeof sel==="string"?$(sel):sel();return visible(b)&&b});
    control.scrollIntoView({block:"center"});set(phase);control.click();
  };
  try {
    if(stage()==="make"){
      await until(()=>location.pathname==='/make'&&!location.hash.includes("entry=")&&document.body.dataset.ready!==undefined);
      ui.setItem('opened',String(Date.now()));
      return await tap('a[href="/#library"]','library');
    }
    if(stage()==="library"){
      await tap(()=>Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==="Footage"&&visible(b)),'footage');
      const input=await until(()=>$('.fs-clips input[type=search]'));
      input.value='Camera-';
      input.dispatchEvent(new Event('input',{bubbles:true}));
      const first=await until(()=>[...document.querySelectorAll('.fs-matches .fs-tile')].find(t=>visible(t)&&t.querySelector('img')?.naturalWidth&&t.textContent.includes("Camera-")));
      first.click();
      await until(()=>$('.fs-matches .fs-tile[aria-pressed=true]'));
      ui.setItem('tourPick',first.dataset.key);
      await tap('[data-all-footage]','across');
      return;
    }
    if(stage()==="across"){
      await until(()=>$('#ft-query')?.value==='Camera-'&&$('#ft-list button img')?.naturalWidth);
      if(location.href.includes('Camera-')||location.href.includes(ui.getItem('tourPick')))throw Error('target');
      const video=await until(()=>$('#ft-detail video'));
      video.muted=true;
      await until(()=>video.readyState>=1 && video.duration>.18 && video.currentSrc,40);
      const t=Math.min(.30,video.duration/2);
      video.currentTime=t;
      await until(()=>!video.seeking&&video.readyState>=2&&Math.abs(video.currentTime-t)<.13&&video.videoWidth>0,40);
      const part=await fetch(video.currentSrc,{headers:{Range:'bytes=0-31'}});
      if(part.status!==206 || !part.headers.get('Content-Range')?.startsWith('bytes 0-31/') || (await part.arrayBuffer()).byteLength!==32)throw Error('playback');
      if(document.documentElement.scrollWidth>innerWidth+2)throw Error("overflow");
      if(typeof captureScreen==='function')await captureScreen('04-footage');
      ui.setItem('tourSeek','yes');
      return await tap('#ft-back-to-work','resumed');
    }
    if(stage()==="resumed"){
      const restored=await until(()=>$('.fs-matches .fs-tile[aria-pressed=true]'));
      if(restored.dataset.key!==ui.getItem('tourPick')||$('.fs-clips input[type=search]')?.value!=='Camera-'||location.hash!=='#library/footage'||ui.getItem('tourSeek')!=='yes')throw Error('target');
      if(!/1 selected/.test($('[data-footage=picked]').textContent)||location.search.includes("resumeFootage"))throw Error('target');
      if(typeof captureScreen==='function')await captureScreen('05-resumed');
      ui.setItem('tourVerified','yes');
      restored.click();
      await until(()=>!$('.fs-matches .fs-tile[aria-pressed=true]'));
      const input=$('.fs-clips input[type=search]'); input.value='';
      input.dispatchEvent(new Event('input',{bubbles:true}));
      await until(()=>!$('.fs-clips input[type=search]').value);
      const filter = await until(()=>$('[data-footage=filter][data-key="SUBJECT"]'));
      await until(()=>[...filter.querySelectorAll("img")].every(img=>img.complete&&img.naturalWidth));
      if(!visible(filter))await tap('[data-footage=expand]','footage');
      await tap('[data-footage=filter][data-key="SUBJECT"]','group');
      const chosen=$('.fs-subject:has([aria-pressed=true])');
      if(!chosen)throw Error('group');
      const tiles=await until(()=>{let list=[...document.querySelectorAll('.fs-matches .fs-tile')];return list.length>=3&&list});
      await until(()=>tiles.every(t=>t.querySelector('img')?.naturalWidth>0&&t.querySelector('.fs-time')));
      const action=chosen.querySelector('[data-footage=subject]');
      const s=getComputedStyle(action);
      const css=(name)=>getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      if(action.offsetHeight<44 || action.scrollWidth>action.clientWidth+1 || document.documentElement.scrollWidth>innerWidth+1)throw Error('overflow');
      if(s.color===s.backgroundColor||!css('--studio-action'))throw Error('target');
      ui.setItem('group',JSON.stringify({tiles:tiles.length,ctah:action.offsetHeight,color:s.color,background:s.backgroundColor,
        count:Number(action.innerText.match(/[0-9]+/)[0]),found:Date.now()-Number(ui.getItem('opened'))}));
      ui.setItem('requestTime' ,String(Date.now()));
      return await tap(()=>action,'render');
    }
    if(stage()==='render'){
      const job=new URL(location.href).searchParams.get('job');
      if(job)ui.setItem('job',job);
      const movie=await until(()=>{
        if($('#empty [data-act=retry]'))throw Error("render");
        const el=$('#movie');return el?.readyState>=1 && visible($('#overlay')) && el;
      },450);
      const details=JSON.parse(ui.getItem('group'));
      details.elapsed=Date.now()-Number(ui.getItem("requestTime"));
      const url=new URL(movie.currentSrc);
      if(url.origin!==location.origin||!/^\/media\/cut-room\/[0-9a-f]{18}\/movie\.mp4$/.test(url.pathname))throw Error("render");
      if(!movie.paused)await until(()=>movie.ended,45);
      await until(()=>movie.readyState>=2,20);
      const select=$('#tl-sound'),speaker=$('.tl-listen span').getBoundingClientRect();
      const css=getComputedStyle(select),rect=select.getBoundingClientRect();
      if(css.appearance!=='none'||rect.height<44||rect.left+parseFloat(css.paddingLeft)<=speaker.right||rect.right>innerWidth)throw Error('overflow');
      details.speakerGap=rect.left+parseFloat(css.paddingLeft)-speaker.right;
      details.listenWidth=rect.width;
      // Let the native player's initial autoplay statistics settle after it ends.
      await pause(1500);
      const plays=[];
      for(let n=1;n<=2;n++){
        const q=movie.getVideoPlaybackQuality(),samples=[];
        let id;
        const record=(t,m)=>{samples.push([m.mediaTime,m.presentedFrames,Math.round(t)]);id=movie.requestVideoFrameCallback(record)};
        let end=false;
        movie.addEventListener("ended",()=>{end=true;movie.cancelVideoFrameCallback(id)},{once:true});
        id=movie.requestVideoFrameCallback(record);
        await tap('#overlay','replay'+n);
        await until(()=>!movie.paused&&movie.currentTime>0.1,10);
        await until(()=>end,50);
        await pause(1500);
        const finished=movie.getVideoPlaybackQuality();
        if(movie.currentSrc!==url.href||movie.playbackRate!==1||Math.abs(movie.currentTime-movie.duration)>.07||samples.length<2)throw Error('playback');
        plays.push({seconds:movie.duration,end:movie.currentTime,width:movie.videoWidth,height:movie.videoHeight,frames:finished.totalVideoFrames-q.totalVideoFrames,
          dropped:finished.droppedVideoFrames-q.droppedVideoFrames,callbacks:samples.length,first:samples[0][0],last:samples.at(-1)[0]});
      }
      report({ok:true,returned:ui.getItem("tourVerified")==="yes",job:ui.getItem("job"),id:url.pathname.split('/')[3],plays,...details});
      return;
    }
    throw Error("page");
  }catch(e){
    report({ok:false,step:stage(),reason:["target","timeout","group","render","overflow","playback","page"].includes(e.message)?e.message:"unavailable"});
  }
})();
} else {
(async () => {
  if(window._sbLibraryCheck)return;
  window._sbLibraryCheck=true;
  const ui=window.sessionStorage;
  const stage=()=>ui.getItem('tour')||'make';
  const set=phase=>ui.setItem('tour',phase);
  const $=sel=>document.querySelector(sel);
  const pause=ms=>new Promise(r=>setTimeout(r,ms));
  const visible=b=>b&&b.offsetWidth&&b.offsetHeight&&!b.disabled;
  const report=value=>window.pywebview.api.result(value);
  const until=async (f,sec=30)=>{
    const end=performance.now()+1000*sec;
    do{const result=f();if(result)return result;await pause(130)}while(performance.now()<end);
    throw Error('timeout');
  };
  const tap=async(sel,phase)=>{
    const control=await until(()=>{let b=typeof sel==="string"?$(sel):sel();return visible(b)&&b});
    control.scrollIntoView({block:"center"});set(phase);control.click();
  };
  const stateInfo={};
  const shot=async name=>{
    await document.fonts.ready;
    await pause(550);
    await window.pywebview.api.screenshot(name);
  };
  const sample=()=>{
    const movie=$("#movie");
    Object.assign(stateInfo,{source:Boolean(movie?.getAttribute("src")),saved:new URL(location.href).searchParams.has('id'),
      network:movie?.networkState,ready:movie?.readyState,width:innerWidth,height:innerHeight,
      overlay:Boolean(visible($("#overlay"))),play:Boolean(visible($("#play"))),video:Boolean(visible(movie)),
      h264:!!movie?.canPlayType('video/mp4; codecs="avc1.42E01E"'),
      aac:!!movie?.canPlayType('audio/mp4; codecs="mp4a.40.2"'),vp9:!!movie?.canPlayType('video/webm; codecs="vp9"'),
      code:['DEMUXER_ERROR_COULD_NOT_OPEN','DEMUXER_ERROR_NO_SUPPORTED_STREAMS','PIPELINE_ERROR_DECODE','MEDIA_ELEMENT_ERROR','PIPELINE_ERROR_NETWORK','DECODER_ERROR_NOT_SUPPORTED','DEMUXER_ERROR_COULD_NOT_PARSE','MEDIA_ERR_SRC_NOT_SUPPORTED'].findIndex(v=>movie?.error?.message?.includes(v)),
      error:movie?.error?.code||0,ended:Boolean(movie?.ended),paused:Boolean(movie?.paused),videoHidden:Boolean(movie?.hidden),
      current:Number(movie?.currentTime||0),seconds:Number(movie?.duration||0),ms:Date.now()-Number(ui.getItem('requestTime'))});
    return stateInfo;
  };
  try {
    if(stage()==="make"){
      await until(()=>location.pathname==='/make'&&!location.hash.includes("entry=")&&document.body.dataset.ready!==undefined);
      ui.setItem('opened',String(Date.now()));
      return await tap('a[href="/#library"]','library');
    }
    if(stage()==="library"){
      await tap(()=>Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==="Footage"&&visible(b)),'footage');
      const input=await until(()=>$('.fs-clips input[type=search]'));
      input.value='Camera-';
      input.dispatchEvent(new Event('input',{bubbles:true}));
      const first=await until(()=>[...document.querySelectorAll('.fs-matches .fs-tile')].find(t=>visible(t)&&t.querySelector('img')?.naturalWidth&&t.textContent.includes("Camera-")));
      first.click();
      await until(()=>$('.fs-matches .fs-tile[aria-pressed=true]'));
      ui.setItem('tourPick',first.dataset.key);
      await tap('[data-all-footage]','across');
      return;
    }
    if(stage()==="across"){
      await until(()=>$('#ft-query')?.value==='Camera-'&&$('#ft-list button img')?.naturalWidth);
      if(location.href.includes('Camera-')||location.href.includes(ui.getItem('tourPick')))throw Error('target');
      const video=await until(()=>$('#ft-detail video'));
      video.muted=true;
      await until(()=>video.readyState>=1 && video.duration>.18 && video.currentSrc,40);
      const t=Math.min(.30,video.duration/2);
      video.currentTime=t;
      await until(()=>!video.seeking&&video.readyState>=2&&Math.abs(video.currentTime-t)<.13&&video.videoWidth>0,40);
      const part=await fetch(video.currentSrc,{headers:{Range:'bytes=0-31'}});
      if(part.status!==206 || !part.headers.get('Content-Range')?.startsWith('bytes 0-31/') || (await part.arrayBuffer()).byteLength!==32)throw Error('playback');
      if(document.documentElement.scrollWidth>innerWidth+2)throw Error("overflow");
      await shot('06-search');
      ui.setItem('tourSeek','yes');
      return await tap('#ft-back-to-work','resumed');
    }
    if(stage()==="resumed"){
      const restored=await until(()=>$('.fs-matches .fs-tile[aria-pressed=true]'));
      if(restored.dataset.key!==ui.getItem('tourPick')||$('.fs-clips input[type=search]')?.value!=='Camera-'||location.hash!=='#library/footage'||ui.getItem('tourSeek')!=='yes')throw Error('target');
      if(!/1 selected/.test($('[data-footage=picked]').textContent)||location.search.includes("resumeFootage"))throw Error('target');
      await shot('07-restored');
      ui.setItem('tourVerified','yes');
      restored.click();
      await until(()=>!$('.fs-matches .fs-tile[aria-pressed=true]'));
      const input=$('.fs-clips input[type=search]'); input.value='';
      input.dispatchEvent(new Event('input',{bubbles:true}));
      await until(()=>!$('.fs-clips input[type=search]').value);
      const filter = await until(()=>$('[data-footage=filter][data-key="SUBJECT"]'));
      if(!visible(filter))await tap('[data-footage=expand]','footage');
      await until(()=>[...filter.querySelectorAll("img")].every(img=>img.complete&&img.naturalWidth));
      await shot('01-topics');
      await tap('[data-footage=filter][data-key="SUBJECT"]','group');
      const chosen=$('.fs-subject:has([aria-pressed=true])');
      if(!chosen)throw Error('group');
      const tiles=await until(()=>{let list=[...document.querySelectorAll('.fs-matches .fs-tile')];return list.length>=3&&list});
      await until(()=>tiles.every(t=>t.querySelector('img')?.naturalWidth>0&&t.querySelector('.fs-time')));
      const action=chosen.querySelector('[data-footage=subject]');
      const s=getComputedStyle(action);
      const css=(name)=>getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      if(action.offsetHeight<44 || action.scrollWidth>action.clientWidth+1 || document.documentElement.scrollWidth>innerWidth+1)throw Error('overflow');
      if(s.color===s.backgroundColor||!css('--studio-action'))throw Error('target');
      ui.setItem('group',JSON.stringify({tiles:tiles.length,ctah:action.offsetHeight,color:s.color,background:s.backgroundColor,
        count:Number(action.innerText.match(/[0-9]+/)[0]),found:Date.now()-Number(ui.getItem('opened'))}));
      await shot('02-coastline');
      ui.setItem('requestTime',String(Date.now()));
      return await tap(()=>action,'render');
    }
    if(stage()==='render'){
      const job=new URL(location.href).searchParams.get('job');
      if(job)ui.setItem('job',job);
      const due=Date.now()+450000;
      while(Date.now()<due){
        if(!job||!/^[0-9a-f]{18}$/.test(job))throw Error("render");
        const response=await fetch('/api/cut-room?brand=california&segments=1&status=1&job='+job);
        stateInfo.statusCode=response.status;
        const data=await response.json();
        const status=data.job;
        stateInfo.status=["queued","running","done","error","failed"].indexOf(status?.state);
        stateInfo.step=status?.completedSteps||0;
        if(status?.state==="done")break;
        if(!["running","queued"].includes(status?.state))throw Error("render");
        await pause(1400);
      }
      stateInfo.readyMs=Date.now()-Number(ui.getItem('requestTime'));
      if(stateInfo.status!==2)throw Error("timeout");
      const media=await until(()=>$("#movie")?.getAttribute("src"),24);
      const target=new URL(media,location.href);
      if(target.origin!==location.origin||!/^\/media\/cut-room\/[0-9a-f]{18}\/movie\.mp4$/.test(target.pathname))throw Error("render");
      const seek=await fetch(target,{headers:{Range:"bytes=0-31"}});
      stateInfo.range=seek.status;
      stateInfo.mp4=seek.headers.get("Content-Type")?.includes("video/mp4")===true;
      stateInfo.ftyp=new TextDecoder().decode((await seek.arrayBuffer()).slice(4,8))==="ftyp";
      stateInfo.seek=seek.headers.get('Content-Range')?.startsWith('bytes 0-31/')===true;
      const movie=await until(()=>{
        if($('#empty [data-act=retry]'))throw Error("render");
        const v=$("#movie");
        if(v?.error)throw Error("playback");
        return v?.getAttribute("src") && visible($("#play")) && v;
      },24);
      await until(()=>movie.readyState>=1||movie.error,18);
      if(movie.error)throw Error("playback");
      sample();
      const details=JSON.parse(ui.getItem('group'));
      details.elapsed=Date.now()-Number(ui.getItem("requestTime"));
      const url=new URL(movie.currentSrc);
      if(url.origin!==location.origin||!/^\/media\/cut-room\/[0-9a-f]{18}\/movie\.mp4$/.test(url.pathname))throw Error("render");
      if(!movie.paused)await until(()=>movie.ended,45);
      const select=$("#tl-sound"),button=select.getBoundingClientRect(),speaker=$(".tl-listen span").getBoundingClientRect();
      stateInfo.widthOK=button.height>=44&&getComputedStyle(select).appearance==="none"&&
          (innerWidth<=760||button.left+parseFloat(getComputedStyle(select).paddingLeft)>speaker.right);
      if(!stateInfo.widthOK)throw Error("overflow");
      const plays=[];
      for(let n=1;n<=2;n++){
        const q=movie.getVideoPlaybackQuality(),samples=[];
        let id;
        const record=(t,m)=>{samples.push([m.mediaTime,m.presentedFrames,Math.round(t)]);id=movie.requestVideoFrameCallback(record)};
        let end=false;
        movie.addEventListener("ended",()=>{end=true;movie.cancelVideoFrameCallback(id)},{once:true});
        id=movie.requestVideoFrameCallback(record);
        await tap('#play','replay'+n);
        await until(()=>!movie.paused&&movie.currentTime>0.1,10);
        await until(()=>end,50);
        await pause(1500);
        const finished=movie.getVideoPlaybackQuality();
        if(movie.currentSrc!==url.href||movie.playbackRate!==1||Math.abs(movie.currentTime-movie.duration)>.07||samples.length<2)throw Error('playback');
        plays.push({seconds:movie.duration,end:movie.currentTime,width:movie.videoWidth,height:movie.videoHeight,frames:finished.totalVideoFrames-q.totalVideoFrames,
          dropped:finished.droppedVideoFrames-q.droppedVideoFrames,callbacks:samples.length,first:samples[0][0],last:samples.at(-1)[0]});
      }
      await shot('03-film');
      await tap('[data-act=edit-film]','edit');
      await until(()=>!document.body.classList.contains('tl-reviewing')&&visible($('.tl-done')));
      const choices=()=>Array.from(document.querySelectorAll('#scenes button[data-act=scene]'));
      await until(()=>choices().length>=2);
      const first=choices().findIndex(b=>b.getAttribute('aria-current')==='step');
      if(first<0)throw Error('group');
      const next=first===1?0:1;
      await tap(()=>choices()[next],'select');
      await until(()=>choices()[next]?.getAttribute('aria-current')==='step');
      details.timelineShots=choices().length;
      details.changedSelection=true;
      await shot('04-editor');
      await tap('.tl-done','review');
      await until(()=>document.body.classList.contains('tl-reviewing')&&visible($('#tl-keep')));
      if($('#tl-keep').innerText.trim()!=='Keep in Watch')throw Error('target');
      await tap('#tl-keep','watch');
      await until(()=>$('#tl-keep').innerText.trim()==='In Watch'&&$('#tl-keep').disabled,35);
      await shot('05-watch');
      details.confirmedKeep=true;
      report({ok:true,returned:ui.getItem("tourVerified")==="yes",stateInfo:sample(),job:ui.getItem("job"),id:url.pathname.split('/')[3],plays,...details});
      return;
    }
    throw Error("page");
  }catch(e){
    report({ok:false,stateInfo:sample(),step:stage(),reason:["target","timeout","group","render","overflow","playback","page"].includes(e.message)?e.message:"unavailable"});
  }
})()
;
}
