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
  const captureScreen=async name=>{
    await pause(380);
    window.sbCaptureComplete=false;
    window.webkit.messageHandlers.capture.postMessage(name);
    await until(()=>window.sbCaptureComplete,12);
  };
  try {
    if(stage()==="make"){
      await until(()=>location.pathname==='/make'&&!location.hash.includes("entry=")&&document.body.dataset.ready!==undefined);
      ui.setItem('opened',String(Date.now()));
      return await tap('a[href="/#library"]','library');
    }
    if(stage()==="library"){
      await tap(()=>Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()==="Footage"&&visible(b)),'footage');
      const filter = await until(()=>$('[data-footage=filter][data-key="SUBJECT"]'));
      await until(()=>[...filter.querySelectorAll("img")].every(img=>img.complete&&img.naturalWidth));
      await captureScreen('01-subjects');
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
      await captureScreen('02-selection');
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
      await captureScreen('03-player');
      report({ok:true,job:ui.getItem("job"),id:url.pathname.split('/')[3],plays,...details});
      return;
    }
    throw Error("page");
  }catch(e){
    report({ok:false,step:stage(),reason:["target","timeout","group","render","overflow","playback","page"].includes(e.message)?e.message:"unavailable"});
  }
})()
