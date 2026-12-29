(async () => {
  if (window.sbMeasured) return;
  window.sbMeasured = true;
  const $ = s => document.querySelector(s);
  const state = sessionStorage;
  const set = key => state.setItem("searchPhase", key);
  const stage = state.getItem("searchPhase") || "make";
  const next = () => new Promise(resolve => requestAnimationFrame(resolve));
  const ready = f => new Promise((resolve, reject) => {
    const end = performance.now() + 50000;
    function frame() {
      const value = f();
      if (value) resolve(value);
      else if (performance.now() > end) reject(new Error("timeout"));
      else requestAnimationFrame(frame);
    }
    frame();
  });
  const press = async (match, step) => {
    const el = await ready(() => {
      const e = typeof match === "string" ? $(match) : match();
      return e && e.offsetWidth && !e.disabled && e;
    });
    set(step); el.click();
  };
  const capture = async name => {
    if (!NEW_BUILD) return;
    await document.fonts.ready;
    await next(); await next();
    if (location.href.includes("entry=") || document.documentElement.scrollWidth > innerWidth + 2) throw new Error("screen");
    const ok = await window.pywebview.api.picture(name);
    if (ok !== true) throw new Error("picture");
  };
  const finish = async () => window.pywebview.api.result({ok:true, restored:NEW_BUILD,
    batch:JSON.parse(state.getItem("report")), width:innerWidth, height:innerHeight});
  let where = stage;
  try {
    if (stage === "make") {
      await ready(() => location.pathname==="/make" && !location.hash.includes("entry=") && document.body.dataset.ready !== undefined);
      await capture("make");
      await press('a[href="/#library"]', "library");
      return;
    }
    if (stage === "library") {
      if (NEW_BUILD) {
        await press(() => [...document.querySelectorAll("button")].find(b=>b.textContent.trim()==="Footage"&&b.offsetWidth), "select");
        const q = await ready(() => $(".fs-clips input[type=search]"));
        q.value="Beacon";q.dispatchEvent(new Event("input",{bubbles:true}));
        const tile = await ready(() => {
          const tiles = [...document.querySelectorAll(".fs-matches .fs-tile")];
          return tiles.length===3 && tiles.every(t=>t.querySelector("img")?.naturalWidth) && tiles.find(t=>t.textContent.includes("Beacon1"));
        });
        tile.click();
        await ready(() => tile.getAttribute("aria-pressed")==="true");
        state.setItem("selectedShot",tile.dataset.key);
        await capture("library");
        await press("[data-all-footage]", "search");
      } else {
        set("search"); location.assign("/footage");
      }
      return;
    }
    if (stage === "search") {
      const input = await ready(() => $("#ft-query"));
      const list = await ready(() => $("#ft-list"));
      const loaded = (count,needle) => {
        const images = [...list.querySelectorAll("img")];
        return !list.hasAttribute("aria-busy") && images.length===count && images.every(i=>i.complete && i.naturalWidth>0) && list.textContent.includes(needle);
      };
      const dispatch = (value,kind,data) => {
        input.value=value;
        input.dispatchEvent(new InputEvent("input",{inputType:kind,data,bubbles:true,composed:true}));
      };
      where="initial";
      await ready(() => list.querySelector("img")?.naturalWidth && !list.hasAttribute("aria-busy"));
      input.focus();
      if(input.value!=="Beacon")dispatch("Beacon","insertFromPaste","Beacon");
      await ready(() => loaded(3,"Beacon2"));
      let results = {};
      for (const mode of ["whole","letter"]) {
        where=mode;
        let times=[];
        for(let n=0;n<8;n++){
          const exact=n%2===0;
          const value=exact?"Beacon1":"Beacon";
          const start=performance.now();
          if(mode==="whole")dispatch(value,"insertFromPaste",value);
          else dispatch(value,exact?"insertText":"deleteContentBackward",exact?"1":null);
          await next();
          await ready(()=>loaded(exact?1:3,exact?"Beacon1":"Beacon2"));
          times.push(Number((performance.now()-start).toFixed(2)));
        }
        results[mode]={first:times[0],warm:times.slice(1)};
      }
      where="seek";
      const video=await ready(()=>$("#ft-detail video"));
      await ready(()=>video.readyState>=1 && video.duration>2);
      video.muted=true;video.currentTime=1.5;
      await ready(()=>!video.seeking && video.readyState>=2 && video.videoWidth>0 && Math.abs(video.currentTime-1.5)<0.1);
      results.seek=video.currentTime;
      input.blur();
      state.setItem("report",JSON.stringify(results));
      await capture("footage");
      if (NEW_BUILD) return await press("#ft-back-to-work","resumed");
      return await finish();
    }
    if(stage==="resumed" && NEW_BUILD) {
      const tile=await ready(()=>$(".fs-matches .fs-tile[aria-pressed=true]"));
      if(tile.dataset.key!==state.getItem("selectedShot")||$(".fs-clips input[type=search]")?.value!=="Beacon"||
        !/1 selected/.test($('[data-footage="picked"]').textContent))throw new Error("selection");
      await ready(()=>[...document.querySelectorAll(".fs-matches .fs-tile img")].filter(i=>i.naturalWidth).length===3);
      await capture("resumed");
      return await finish();
    }
    throw new Error("stage");
  } catch(e) {
    const type=["selection","stage","screen","picture","timeout"].includes(e.message)?e.message:"other";
    await window.pywebview.api.result({ok:false, step:where, reason:type});
  }
})();
