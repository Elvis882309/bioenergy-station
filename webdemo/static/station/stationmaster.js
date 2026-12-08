(()=>{
  const toggle=$("realism"), seed=$("realismSeed"), desk=$("masterDesk");
  const notice=$("masterNotice"),close=$("masterClose"),bar=desk.querySelector(".masterBar");
  function show(open){
    desk.hidden=!open;notice.hidden=open;notice.setAttribute("aria-expanded",String(open));
    if(open){stop();close.focus({preventScroll:true});}else notice.focus({preventScroll:true});
  }
  notice.onclick=()=>show(true);close.onclick=()=>show(false);
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!desk.hidden&&document.body.dataset.module==="station"&&!document.querySelector("dialog[open]"))show(false);});
  let drag;
  function place(x,y){desk.style.left=Math.max(0,Math.min(x,innerWidth-desk.offsetWidth))+"px";desk.style.top=Math.max(0,Math.min(y,innerHeight-desk.offsetHeight))+"px";desk.style.bottom="auto";}
  bar.onpointerdown=e=>{if(innerWidth<=760||e.target.closest("button")||e.button!==0)return;const r=desk.getBoundingClientRect();drag=[e.clientX-r.left,e.clientY-r.top];bar.setPointerCapture(e.pointerId);};
  bar.onpointermove=e=>{if(drag)place(e.clientX-drag[0],e.clientY-drag[1]);};
  bar.onlostpointercapture=()=>{drag=null;};
  window.addEventListener("resize",()=>{if(innerWidth<=760)for(const k of ["left","top","bottom"])desk.style[k]="";else if(!desk.hidden&&desk.style.left){const r=desk.getBoundingClientRect();place(r.left,r.top);}});

  /* ---------- virtual avatar: the tracking robot from the earlier project ---------- */
  const robot=(()=>{
    const stage=$("robotStage"),tilt=$("robotTilt"),canvas=$("robotEyes"),moodEl=$("robotMood"),sayEl=$("robotSay");
    if(!stage||!tilt||!canvas||!moodEl||!sayEl)return null;
    const g=canvas.getContext("2d");
    const EYES=[[0.26962,0.46202],[0.67221,0.45890]],RADIUS=0.05355;
    const state={mood:"idle",gx:0,gy:0,tx:0,ty:0};
    const LABEL={idle:"待命",thinking:"思考中",speaking:"回答中",warn:"留意趋势",alert:"提前预警"};
    let prev=performance.now();
    function size(){
      const dpr=Math.min(devicePixelRatio||1,2),w=stage.clientWidth||112,h=stage.clientHeight||99;
      const cw=Math.round(w*dpr),ch=Math.round(h*dpr);
      if(canvas.width!==cw||canvas.height!==ch){canvas.width=cw;canvas.height=ch;}
    }
    function mood(name,text){
      if(!name)return;
      state.mood=name;stage.dataset.mood=name;moodEl.textContent=LABEL[name]||name;
      if(text)sayEl.textContent=text;
    }
    function colors(){
      if(state.mood==="alert")return["#FFB0A0","rgba(255,170,150,.9)"];
      if(state.mood==="warn")return["#E3C47E","rgba(255,225,160,.9)"];
      if(state.mood==="thinking")return["#8CEBFF","rgba(150,240,255,.9)"];
      return["#8CEBFF","rgba(170,245,255,.9)"];
    }
    function frame(now){
      const dt=Math.max(1,Math.min(60,now-prev));prev=now;
      const k=1-Math.exp(-dt/110);
      state.gx+=(state.tx-state.gx)*k;state.gy+=(state.ty-state.gy)*k;
      let gx=state.gx,gy=state.gy;
      const t=now/1000;
      if(state.mood==="thinking"){gx=Math.sin(t*2.2)*0.55;gy=-0.3+Math.sin(t*1.5)*0.2;}
      else if(state.mood==="alert"){gy=-0.12;}
      else if(state.mood==="speaking"){gy=Math.sin(t*3.4)*0.18;}
      size();
      if(g&&canvas.width){
        const W=canvas.width,H=canvas.height,pupR=RADIUS*W,[ring,glow]=colors();
        g.clearRect(0,0,W,H);
        for(const [ex,ey] of EYES){
          const px=ex*W+gx*W*0.028,py=ey*H+gy*H*0.030;
          g.save();g.shadowColor=glow;g.shadowBlur=W*0.03;
          g.fillStyle=ring;g.beginPath();g.arc(px,py,pupR*1.24,0,7);g.fill();
          g.shadowBlur=0;g.fillStyle="#08202E";g.beginPath();g.arc(px,py,pupR,0,7);g.fill();
          g.fillStyle="rgba(200,250,255,.9)";g.beginPath();g.arc(px-pupR*.34,py-pupR*.38,pupR*.24,0,7);g.fill();
          g.restore();
        }
      }
      tilt.style.transform=`translate(${state.gx*2}px,${state.gy*2}px) rotate(${state.gx*2.2}deg)`;
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
    window.addEventListener("pointermove",e=>{
      const r=stage.getBoundingClientRect();
      state.tx=Math.max(-1,Math.min(1,(e.clientX-(r.left+r.width/2))/(r.width/2)));
      state.ty=Math.max(-1,Math.min(1,(e.clientY-(r.top+r.height/2))/(r.height/2)));
    },{passive:true});
    return {mood,stage};
  })();

  let run=null, watch=null, answering=false, cloud=false, localModel=false, settings={};
  let history=[];
  const label={risk:"低 pH 预警",watch:"酸化趋势提醒",quiet:"未触发场景预警",unknown:"趋势证据不足"};
  const signed=(n,d)=>Number.isFinite(n)?(n>0?"+":"")+fmt(n,d):"未知";
  const rand=()=>seed.value=crypto.getRandomValues(new Uint32Array(1))[0]>>>1;
  rand(); $("reroll").onclick=()=>{rand();edit();};
  toggle.onchange=()=>{$("seedRow").hidden=!toggle.checked;};

  /* ---------- language-model connection (one-time, stored on the backend) ---------- */
  const modeText=()=>cloud?"云端问答 · "+(settings.model||"DeepSeek")+" · 提问时发送问题、仿真摘要与最近对话"
    :localModel?"本机模型问答 · 提问时只发送到本机模型"
    :"规则问答 · 未连接语言模型，可在下方一次性连接 DeepSeek";
  function applySettings(info){
    settings=info||{};cloud=Boolean(info&&info.configured);localModel=Boolean(info&&info.local_model);
    $("masterMode").textContent=modeText();
    if($("smConn")){
      $("smConn").textContent=cloud?"已连接 · "+(settings.model||"DeepSeek")+(settings.key_hint?"（密钥 "+settings.key_hint+"）":""):"未连接 DeepSeek";
      $("smConn").dataset.state=cloud?"ok":"off";
    }
    if($("smModel")&&!$("smModel").dataset.touched&&settings.model)$("smModel").value=settings.model;
    if($("smBase")&&!$("smBase").dataset.touched&&settings.base_url)$("smBase").value=settings.base_url;
    if(robot)robot.mood("idle",cloud?"DeepSeek 已连接 · "+(settings.model||"deepseek-flash")+"，可以随时提问。":"规则问答就绪，可离线使用。");
  }
  async function loadSettings(){
    try{
      const r=await fetch("/api/stationmaster/settings",{cache:"no-store"});
      if(!r.ok)throw Error();
      applySettings(await r.json());
    }catch{
      cloud=false;localModel=false;
      if($("masterSetup"))$("masterSetup").hidden=true;
      $("masterMode").textContent="规则问答 · 当前为静态演示，未连接本机服务";
    }
  }
  loadSettings();
  if($("smSave")){
    $("smSave").onclick=async()=>{
      const key=$("smKey").value.trim();
      const model=($("smModel").value||"deepseek-flash").trim();
      const base=($("smBase").value||"https://api.deepseek.com").trim();
      const msg=$("smMsg");
      if(!key){msg.textContent="请粘贴 DeepSeek API Key（只需一次）。";return;}
      $("smSave").disabled=true;msg.textContent="正在验证密钥并保存到本机…";
      try{
        const r=await fetch("/api/stationmaster/settings",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({api_key:key,model,base_url:base})});
        const data=await r.json().catch(()=>({}));
        if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"保存失败");
        applySettings(data);$("smKey").value="";
        msg.textContent="已连接并保存到本机；以后打开自动使用，无需再填。";
      }catch(e){msg.textContent="未保存："+e.message;}
      finally{$("smSave").disabled=false;}
    };
    $("smModel").oninput=()=>{$("smModel").dataset.touched="1";};
    $("smBase").oninput=()=>{$("smBase").dataset.touched="1";};
  }
  if($("smClear")){
    $("smClear").onclick=async()=>{
      if(!confirm("清除本机保存的 DeepSeek 密钥？环境变量中的密钥不受影响。"))return;
      const msg=$("smMsg");
      try{
        const r=await fetch("/api/stationmaster/settings",{method:"DELETE"});
        const data=await r.json().catch(()=>({}));
        if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"清除失败");
        applySettings(data);$("smKey").value="";
        msg.textContent=data.configured?"已清除本机文件；当前仍由环境变量提供密钥。":"已清除。站长回到规则问答。";
      }catch(e){msg.textContent="清除失败："+e.message;}
    };
  }

  stationMeta.then(m=>{
    const live=Boolean(m.stationmaster?.feed_pulses);
    toggle.dataset.ready=live?"yes":"no";toggle.disabled=!live||busy;
    $("realismHint").textContent=live?"每次偏差为总进料率的 ±2–5%，持续 1 天。同一种子可复算。":"当前服务没有实时扰动求解；已存记录仍可判读。";
    localModel=localModel||Boolean(m.stationmaster?.local_model);
    $("masterMode").textContent=modeText();
  }).catch(()=>{$("realismHint").textContent="未连接实时求解服务。";});

  const point=()=>watch?.history[frame];
  const events=()=>current.trace.events.filter(e=>e.t<=point().day);
  const eventText=e=>e.kind==="feed_pulse"?"第 "+fmt(e.t,1)+"–"+fmt(e.end,1)+" 天进料 "+signed(e.percent,0)+"%（"+fmt(e.total_m3_d,2)+" m³/d）":
    e.kind==="temp_step"?"第 "+fmt(e.t,1)+" 天温度阶跃 "+signed(e.delta_c,1)+" °C":"第 "+fmt(e.t,1)+" 天："+e.kind;
  function evidence(p){
    return "方案 "+current.id+" · 第 "+fmt(p.day,2)+" 天：pH "+fmt(p.ph,3)+"；四酸合计 "+fmt(p.acids,3)+" kg COD/m³。"+
      (p.dp===null?"暂无可比的一日前 pH。":"较 "+fmt(p.span,2)+" 天前，pH "+signed(p.dp,3)+"，四酸 "+signed(p.da,3)+" kg COD/m³。");
  }
  function advice(p){
    if(p.level==="risk" || p.level==="watch")return "请查看本次预警的 72 小时分支结果：各组从同一罐内状态计算，不会改写进料。";
    if(p.level==="unknown")return "先移到一天后的记录，检查是否已有足够数据。";
    return "当前没有触发阈值。可保持原配方，比较有无扰动时的 pH、四酸和产气。";
  }
  const set=(id,s)=>{if($(id).textContent!==s)$(id).textContent=s;};
  function refresh(){
    if(!current)return;
    if(run!==current){run=current;watch=acidWatch(run.trace);}
    const p=point(), recent=events().at(-1), alertIndex=watch.episodes[p.count-1];
    set("masterLevel",label[p.level]);$("masterLevel").dataset.level=p.level;
    set("masterEvidence",evidence(p));
    set("masterPrompt",p.level==="risk"||p.level==="watch"?advice(p)+" 值班提问：四酸和 pH 的变化方向一致吗？":
      recent?"值班提问："+eventText(recent)+"。事件前后，四酸和 pH 是同时变化的吗？":
      "值班提问：同配方下，进料微扰会不会改变 pH 与四酸的趋势？");
    set("masterEvents",(current.config.realism_seed===undefined?"标准模式":"拟真种子 "+current.config.realism_seed)+" · 截至游标："+(events().map(eventText).join("；")||"暂无已发生事件。"));
    $("masterJump").hidden=alertIndex===undefined;
    if(alertIndex!==undefined)set("masterJump","定位最近预警 · 第 "+fmt(run.trace.t[alertIndex],2)+" 天");
    const alarm=p.level==="risk"||p.level==="watch";
    notice.dataset.level=alarm?p.level:"";
    const title="站长 · "+(alarm?label[p.level]:p.count?"已记录 "+p.count+" 次提醒":"值班观察");
    if(notice.textContent!==title)notice.textContent=title;
    if(recoveryRun!==run){recoveryRun=run;reports=new Map();manual=null;}
    const index=manual?.frame===frame?frame:alertIndex;
    $("masterTrial").disabled=!run.trace.branch_id;
    $("masterForecast").disabled=!run.trace.branch_id;
    if(index!==undefined)trialAt(index);else set("trialResult","当前游标之前没有酸化预警。");
    if(robot&&!answering&&robot.stage.dataset.mood!=="thinking"&&robot.stage.dataset.mood!=="speaking"){
      robot.mood(p.level==="risk"?"alert":p.level==="watch"?"warn":"idle");
    }
  }
  window.addEventListener("station-frame",refresh);
  let reports=new Map(),recoveryRun=null,manual=null;
  async function trialAt(index){
    const cache=reports,source=run, stamp="方案 "+run.id+" · 第 "+fmt(run.trace.t[index],2)+" 天";
    if(!run.trace.branch_id){set("trialResult","缺少实时模型状态，无法推演补救措施。");return;}
    if(cache.has(index)){set("trialResult",cache.get(index));return;}
    cache.set(index,stamp+" · 正在计算四种进料量的 72 小时结果…");set("trialResult",cache.get(index));
    try{
      const res=await fetch("/api/stationmaster/trial",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({run_id:source.trace.branch_id,index})});
      const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"推演失败");
      if(!Array.isArray(data.trials))throw Error("请连接新版实时服务");
      const pick=data.trials[data.chosen];
      const lead=pick?(pick.factor===1?"模型支持维持原进料。":"建议模拟料量："+feedText(pick.feed)+"。")+" 72 小时少处理 "+fmt(pick.deferred,2)+" m³。":
        "四档均未满足恢复条件。没有经本模型验证的补救料量；建议复核进料台账、实测 pH 和挥发酸／碱度，再由工艺负责人判定。";
      cache.set(index,stamp+" 起 72 小时 · "+lead+"\n各组固定该时刻温度，不追加扰动，以台账进料为 100%。\n"+
        data.trials.map(v=>Math.round(100*v.factor)+"%：期末 pH "+fmt(v.ph,3)+"，四酸 "+fmt(v.acids,3)+" kg COD/m³").join("\n")+
        "\n场景筛选：末 24 小时记录 pH 均 ≥ 6.5、末值不低于该日起点、四酸不净增。取达标档中处理量最高者。");
    }catch(e){cache.set(index,stamp+" · 补救推演未完成："+e.message+"。没有可采用的建议。");}
    if(run===source)refresh();
  }
  $("masterTrial").onclick=()=>{
    if(!current)return;stop();manual={frame};reports.delete(frame);refresh();
  };
  $("masterJump").onclick=()=>{stop();const i=watch.episodes[point().count-1];if(i!==undefined)setFrame(i);};

  /* ---------- predictive warning and pre-emptive correction ---------- */
  function hideBanner(){
    const banner=$("forecastBanner");
    if(banner)banner.hidden=true;
  }
  $("forecastBannerClose").onclick=hideBanner;
  function renderForecast(data){
    const f=data.forecast||{}, rem=data.remediation;
    const lines=[];
    lines.push("【现在】第 "+fmt(data.now.day,2)+" 天：pH "+fmt(data.now.ph,3)+"；四酸合计 "+fmt(data.now.acids,3)+" kg COD/m³。");
    if(f.warning){
      const kind=f.warning.kind==="risk"?"低 pH 预警":"酸化趋势提醒";
      const absDay=data.now.day+f.warning.day;
      lines.push("【预测】约 "+fmt(f.warning.day,1)+" 天后（模型第 "+fmt(absDay,1)+" 天）出现"+kind+"（pH "+fmt(f.warning.ph,3)+"，四酸 "+fmt(f.warning.acids,3)+"）。窗口最低 pH "+fmt(f.min_ph,3)+"（从现在起第 "+fmt(f.min_ph_day,1)+" 天）。");
    }else{
      lines.push("【预测】未来 "+data.horizon_days+" 天（模型第 "+fmt(data.now.day,1)+"–"+fmt(data.now.day+data.horizon_days,1)+" 天）未预测到酸化预警；窗口最低 pH "+fmt(f.min_ph,3)+"（从现在起第 "+fmt(f.min_ph_day,1)+" 天）。");
    }
    if(rem){
      lines.push("【提前补救】现在把进料降到约 "+Math.round(rem.feed_factor*100)+"%；"+
        (rem.latest_start_day===null?"需立即启动。":"最晚第 "+fmt(rem.latest_start_day,2)+" 天启动。")+
        "预计本窗口少处理约 "+fmt(rem.deferred_m3,1)+" m³，可避开该预警。");
      lines.push("建议配方："+rem.feed.map(x=>feedName(x.substrate_id)+" "+fmt(x.q,1)).join("、")+" m³/d。");
      const banner=$("forecastBanner");
      if(banner){
        $("forecastBannerTitle").textContent="提前预警";
        $("forecastBannerText").textContent="模型预测约 "+fmt(f.warning.day,1)+" 天后（模型第 "+fmt(data.now.day+f.warning.day,1)+" 天）可能出现"+
          (f.warning.kind==="risk"?"低 pH 预警":"酸化趋势提醒")+"；建议现在把进料降到约 "+
          Math.round(rem.feed_factor*100)+"%，"+(rem.latest_start_day===null?"立即启动":"最晚第 "+fmt(rem.latest_start_day,1)+" 天启动")+
          "，可在跌破阈值前完成补救。";
        banner.dataset.level=f.warning.kind==="risk"?"risk":"warn";
        banner.hidden=false;
      }
    }else if(f.warning){
      lines.push("【提前补救】即使立即把进料降到 50% 仍未能完全避开预警；建议立即减量或停料，并核实实测 pH、挥发酸／碱度与进料台账。");
      const banner=$("forecastBanner");
      if(banner){
        $("forecastBannerTitle").textContent="提前预警";
        $("forecastBannerText").textContent="模型预测到酸化风险，但 50% 减量仍不足；建议立即减量或停料，并核实现场数据。";
        banner.dataset.level="risk";
        banner.hidden=false;
      }
    }else{
      hideBanner();
    }
    const pert=data.perturbation&&data.perturbation.feed_factor!==1?
      "前 "+data.perturbation.days+" 天进料 ×"+data.perturbation.feed_factor:"无额外扰动";
    lines.push("【口径】从选中时刻的罐内状态出发，固定温度与配方，按 "+pert+" 向后推演；建议为模拟建议，需现场核实。");
    set("forecastResult",lines.join("\n"));
    $("forecastResult").dataset.level=f.warning?"warn":"";
    if(robot){
      if(f.warning)robot.mood(f.warning.kind==="risk"?"alert":"warn",rem?"发现未来预警：建议提前减量。":"预测到风险，但 50% 减量仍不足，建议立即核实。");
      else robot.mood("idle","未来窗口未预测到酸化预警。");
    }
  }
  $("masterForecast").onclick=async()=>{
    if(!current||!current.trace.branch_id){set("forecastResult","缺少实时模型状态，请先运行本方案。");return;}
    const horizon=Number($("forecastHorizon").value)||7;
    const factor=Number($("forecastPerturb").value)||1;
    const button=$("masterForecast");button.disabled=true;
    if(robot)robot.mood("thinking","正在向后推演未来风险…");
    set("forecastResult","正在从第 "+fmt(point().day,2)+" 天的罐内状态向后推演 "+horizon+" 天…");
    try{
      const res=await fetch("/api/stationmaster/forecast",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({run_id:current.trace.branch_id,index:frame,horizon_days:horizon,feed_factor:factor,perturb_days:factor===1?0:1})});
      const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"预测失败");
      renderForecast(data);
    }catch(e){set("forecastResult","提前预警推演未完成："+e.message);hideBanner();}
    finally{button.disabled=false;}
  };
  function feedText(feed){return feed.map(f=>feedName(f.substrate_id)+" "+fmt(f.q,1)).join("、")+" m³/d";}
  const moduleName=()=>({station:"试验站沙盘",trace:"三通道分步",engine:"环形求解引擎",system:"工艺网络",calibration:"参数标定",estimation:"状态估计",dashboard:"原仪表盘"})[document.body.dataset.module]||"试验站沙盘";

  /* ---------- grounded station context sent with every question ---------- */
  function context(){
    const lines=[];
    lines.push("【运行环境】本机实时后端（模型仿真，非公开预计算记录）；当前页面："+moduleName()+"。");
    const draft=[config().feed.map(f=>feedName(f.substrate_id)+" "+fmt(f.q,1)).join("、")+" m³/d",
      "温度 "+$("temp").value+" °C","窗口 "+$("days").value+" 天","液相 "+$("liq").value+" m³",
      "气相 "+$("head").value+" m³","kLa "+$("kla").value+" d⁻¹",
      $("eventCase").checked?"第 10 天降温 5 °C":"无温度事件",
      $("realism").checked&&$("realismSeed").value?"拟真扰动种子 "+$("realismSeed").value:"标准模式（无扰动）"].join("；");
    lines.push("【当前草稿 · 只是输入，不代表结果】"+draft+"。");
    lines.push(checkedDraft?"【进料预检】已用 ADM1 复算当前草稿：\n"+preflight.textContent:"【进料预检】当前草稿尚未预检（需在进料罐点「站长检查进料量」）。");
    if(!current){lines.push("【已运行方案】尚无已完成的运行记录。");return lines.join("\n").slice(0,6000);}
    lines.push("【已运行方案 "+current.id+"】配方："+feedText(current.config.feed)+"；设定温度 "+current.config.temperature_c+" °C；窗口 "+current.config.duration+" 天；求解耗时 "+fmt(current.trace.elapsed_s,3)+" s，"+current.trace.n_raw_steps+" 个接受步，保留 "+current.trace.n_steps+" 帧。");
    const p=point();
    lines.push("【当前游标】第 "+fmt(p.day,2)+" 天（游标时刻读数）：pH "+fmt(p.ph,3)+"；四酸合计 "+fmt(p.acids,3)+" kg COD/m³；"+(p.dp===null?"暂无可比的一日前记录。":"较 "+fmt(p.span,2)+" 天前 pH "+signed(p.dp,3)+"、四酸 "+signed(p.da,3)+"。"));
    lines.push("【规则判读】"+label[p.level]+"。依据："+evidence(p)+" 建议："+advice(p));
    const evs=events().slice(-6).map(eventText).join("；");
    lines.push("【事件】"+(evs||"截至游标暂无已发生事件")+"。");
    lines.push("【游标读数】产气 "+fmt(current.trace.gas[frame],2)+" m³/d；甲烷气量占比 "+$("methane").textContent+"；读数区："+$("record").textContent+"；状态："+$("status").textContent+"。");
    if(baseline)lines.push("【基线对照】基线方案 "+baseline.id+" 全窗平均产气 "+fmt(baseline.stats.avg,2)+" m³/d；本轮 "+fmt(current.stats.avg,2)+" m³/d；差值 "+signed(current.stats.avg-baseline.stats.avg,2)+" m³/d。");
    else lines.push("【基线对照】本轮为首次运行，已存为基线。");
    const trial=$("trialResult").textContent.trim();
    if(trial)lines.push("【补救推演】"+trial.slice(0,1200));
    const forecast=$("forecastResult").textContent.trim();
    if(forecast)lines.push("【提前预警】"+forecast.slice(0,900));
    lines.push("【资料口径】四酸合计=戊酸+丁酸+丙酸+乙酸（kg COD/m³），不等于 VFA/TAC；低 pH 阈值 6.5；趋势参考约一日前。");
    return lines.join("\n").slice(0,6000);
  }

  /* ---------- rule fallback (works with no network) ---------- */
  function local(q){
    const has=current&&watch;
    if(/怎么用|开始|第一次|新手|怎么玩|介绍|能做什么|你是谁/.test(q))
      return "我是试验站站长：帮你看进料预检、游标读数、酸化预警和补救推演。常用问法：「有什么风险？」「这次扰动是什么？」「下一轮怎么调？」"+(has?"":' 现在还没有运行记录，先锁定配方运行，或在进料罐点「站长检查进料量」。');
    if(/进料前|预检|料量合适|能否进料/.test(q))return checkedDraft?preflight.textContent:"请在进料罐点击「站长检查进料量」，先复算当前草稿。";
    if(/记录|来源|预计算|公开版|实时/.test(q))return "本页是本机实时后端，数据来自 ADM1 模型现场求解，不是公开版的预计算记录；两者共用同一套模型。";
    if(/模型|算法|ADM1|怎么算|求解/.test(q))return "模型是 PyADM1ODE 的 ADM1da（41 个状态量），默认用 scipy BDF 积分；页面数值都是模型仿真，不是实测。";
    if(has && /补救|措施|对策|怎么调|建议|减料|恢复/.test(q))return evidence(point())+" "+$("trialResult").textContent;
    if(/提前|预测|会不会|预警|风险预警|未来/.test(q) && has){
      const fc=$("forecastResult").textContent.trim();
      return fc?fc:"可在站长浮窗里点「预测风险并给出提前补救」，从当前罐内状态向后推演并给出减量建议。";
    }
    if(/草稿|配方|温度|进料率/.test(q) && !/怎么调|建议|风险/.test(q))
      return context().split("\n").slice(1,3).join("\n");
    if(/拟真|扰动|种子/.test(q))return "拟真模式在少数控制周期按相同比例改变三种原料进料率，随后恢复。种子相同且其他条件相同可复算。"+(current?$("masterEvents").textContent:"尚无运行记录。");
    if(/碱度|TAC/i.test(q))return "单罐轨迹提供四酸的 COD 浓度合计，这不是 VFA/TAC。这里没有可供判读的碱度比值。";
    if(/水解|产甲烷|阶段/.test(q))return "水解把大分子转成可利用的小分子；产酸和产乙酸提供中间产物；产甲烷过程利用乙酸或氢等底物。各过程相互耦合，可在罐内观察切换相关状态。";
    if(!has)return "还没有已完成的仿真。先锁定配方运行，我才能引用这次实验的 pH、四酸和产气记录。";
    const p=point();
    if(/风险|酸|pH|稳定|趋势|依据|原因|为什么|建议|对策|怎么调|下一轮/i.test(q))return label[p.level]+"。"+evidence(p)+" "+advice(p);
    if(/产气|甲烷|气量/.test(q))return "第 "+fmt(p.day,2)+" 天，模型产气速率 "+fmt(current.trace.gas[frame],2)+" m³/d，甲烷占比 "+$("methane").textContent+"。这是游标时刻读数，累计量请看方案对比。";
    if(/对比|基线/.test(q))return baseline?"基线是方案 "+baseline.id+"，当前是方案 "+current.id+"。可在方案对比中检查进料、窗口、累计产气和最低 pH。":"当前是第一份运行方案，已作为基线。";
    return "本机规则问答暂不能判读这个问题。可以问本轮进料、扰动、pH 趋势、产气、预检、补救或下一轮对照条件。";
  }

  function message(who,s,cls){
    const row=document.createElement("p");row.textContent=who+"："+s;if(cls)row.className=cls;
    const log=$("masterChat");log.append(row);log.scrollTop=log.scrollHeight;return row;
  }
  async function ask(q){
    q=q.trim();if(!q||answering)return;
    stop();const stamp=current?"方案 "+current.id+" · "+fmt(point().day,2)+" d":"未运行";
    const reference=context(), fallback=local(q);
    message("你 · "+stamp,q);$("masterQuestion").value="";
    let answer=fallback, source="站长 · 规则判读";
    if(cloud){
      answering=true;const button=$("masterForm").querySelector("button");button.disabled=true;
      if(robot)robot.mood("thinking","正在结合现场资料思考…");
      const pending=message("站长 · "+(settings.model||"DeepSeek"),"正在结合当前配方、游标读数和预警记录思考…","pending");
      try{
        const r=await fetch("/api/stationmaster",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({question:q,context:reference,history:history.slice(-4)})});
        const data=await r.json().catch(()=>({}));
        if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"站长服务暂不可用");
        answer=String(data.answer||"").trim()||fallback;
        source="站长 · "+(data.model||settings.model||"DeepSeek");
        pending.remove();
        if(robot){
          robot.mood("speaking","回答已生成，可以继续追问。");
          setTimeout(()=>{if(robot&&robot.stage.dataset.mood==="speaking")robot.mood("idle");},6500);
        }
      }catch(e){
        pending.remove();
        answer=fallback+"\n\n（DeepSeek 暂不可用："+e.message+" 可在「连接 DeepSeek」里检查密钥、模型或网络；以上为规则判读。）";
        source="站长 · 规则判读";
        if(robot)robot.mood("warn","云端暂不可用，先按规则判读。");
      }finally{answering=false;button.disabled=false;}
    }
    message(source+" · "+stamp,answer);
    history.push({q:q,a:answer});history=history.slice(-4);
  }
  $("masterForm").onsubmit=e=>{e.preventDefault();ask($("masterQuestion").value);};
  $("masterQuick").onclick=e=>{if(e.target.tagName==="BUTTON")ask(e.target.textContent);};
})();
