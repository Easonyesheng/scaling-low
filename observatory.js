(() => {
  'use strict';
  const section=document.querySelector('#forecasts.observatory');
  if(!section)return;
  const $=s=>section.querySelector(s);
  const enzh=(a,b)=>document.documentElement.lang.startsWith('zh')?b:a;
  const name=a=>enzh(...a);
  const opts={
    all:['All','全部'],compute:['Compute & energy','算力与能源'],capability:['Model capabilities','模型能力'],
    economy:['Economy','经济与投资'],work:['Jobs & pay','就业与薪酬'],adoption:['AI adoption','使用与普及'],
    software:['Software','软件开发'],science:['Research','科研与出版'],education:['Education','教育'],
    institutions:['Law & services','法律与公共服务'],health:['Health','医疗健康'],culture:['Culture','文化娱乐'],
    attention:['Web & attention','网络流量与搜索'],
  };
  const units={
    '%' : '%', 'billion USD annualized':'十亿美元，折年率','billion USD':'十亿美元','trillion':'万亿','index':'指数',
    'jobs':'岗位','views':'浏览量','papers':'论文数','million users':'百万用户','yottaFLOP':'YFLOP','GW':'GW',
    'pp':'百分点','hours':'小时','students':'在读学生','million buyers':'百万买家','NT$ billion':'十亿新台币',
    'complaints':'件投诉','openings':'个空缺','people':'人','submissions':'投稿','per day':'每日','questions':'提问',
    'drugs':'种新药','rides per week':'每周行程','billion downloads':'十亿次下载','USD / 1,000 tasks':'美元／千任务',
    'USD per metric ton':'美元／公吨','of 7':'项（共七项）','H100 equivalents':'H100 等效','decisions':'项裁决',
    'domains':'域名','robots':'台','degrees':'个学位','records':'条记录','preprints':'预印本',
    'points':'分','apps':'款应用','games':'款游戏','pushes':'推送次数','packages':'软件包',
  };
  const NS='http://www.w3.org/2000/svg', chartStart=2022*12+10+.95;
  const toMonth=s=>Number(s.slice(0,4))*12+Number(s.slice(5,7))-1;
  const step={M:1,Q:3,Y:12};
  const byId=new Map();
  const stage=$('#obs-stage'), figure=$('#obs-figure'), source=$('#obs-source-note');
  let all=[], visible=[], selected, yearWindow=0, group='all', query='', limit=24, width=0, selection=null, failed=false;
  const initially=new URL(location.href).searchParams.get('metric');
  const datePattern=/^(?:18|19|20)[0-9]{2}-(0[1-9]|1[0-2])$/;
  const title=c=>name(c.title);
  const unit=c=>enzh(c.unit,units[c.unit]||c.unit);
  const flags={partial:['Partial period','周期未完'],preliminary:['Preliminary','初值'],estimate:['Estimate','估算'],proxy:['Proxy','代理指标'],forecast:['Source forecast','来源方预测'],projection:['Source projection','来源方外推'],snapshot:['Interim snapshot','临时快照'],revised:['Revised','修订值'],reported:['Reported','已发布']};
  const formatFlag=k=>flags[k]?name(flags[k]):'';
  function el(parent,tag,attrs={},value){
    const e=parent.namespaceURI===NS||tag==='svg'?document.createElementNS(NS,tag):document.createElement(tag);
    for(const [k,v] of Object.entries(attrs))if(v!==null)e.setAttribute(k,String(v));
    if(value!==undefined)e.textContent=value;
    parent.append(e);return e;
  }
  function link(parent,label,url){
    try{const u=new URL(url);if(u.protocol==='https:'&&!u.username&&!u.password)return el(parent,'a',{href:u.href},label);}catch{}
  }
  function value(n,axis=false){
    const max=axis?1:Math.abs(n)<10?2:Math.abs(n)<100?2:1;
    return new Intl.NumberFormat(enzh('en-US','zh-CN'),{
      maximumFractionDigits:max,notation:Math.abs(n)>=10000?'compact':'standard'
    }).format(n);
  }
  function period(d,c){
    if(c.frequency==='Y')return d.slice(0,4);
    if(c.frequency==='Q')return d.slice(0,4)+' Q'+(Math.floor((Number(d.slice(5))-1)/3)+1);
    return d;
  }
  function annotation(c){
    const warnings={
      claims:['Public claims, not official prize decisions.','公开证明主张，不等于官方认定。'],
      survey:['Published survey expectations, not later realized growth and not our forecast.','这是调查中的预期，不是后来实值，也不是本站预测。'],
      estimate:['Includes provider estimates; do not treat every reading as directly measured.','含来源方估算，不代表每项都是直接实测。'],
      compiled:['Collected from dated disclosures or market observations.','记录来自特定日期披露或市场观测。'],
    };
    return c.character&&warnings[c.character]?name(warnings[c.character]):'';
  }
  function prepare(c){
    if(!c.id||byId.has(c.id)||!opts[c.group]||c.group==='all'||!Array.isArray(c.points)||c.points.length<2)throw Error('bad chart');
    let prev=0;
    for(const p of c.points){
      const m=toMonth(p[0]);
      if(!datePattern.test(p[0])||!Number.isFinite(p[1])||m<=prev)throw Error('bad periods');
      prev=m;
    }
    return {...c,points:c.points.map(([d,v,k])=>({d,v,k,m:toMonth(d)})),breaks:new Set(c.breaks||[])};
  }
  function windowed(c){
    if(!yearWindow)return c.points;
    return c.points.filter(p=>p.m>=c.points.at(-1).m-yearWindow*12);
  }
  function hasBreak(a,b,c){
    if(c.breaks.has(b.d))return true;
    return c.style!=='step'&&b.m-a.m>1.6*(step[c.frequency]||1);
  }
  function draw(parent,c,rows,mini){
    const W=mini?172:Math.round(Math.max(300,Math.min(1180,width||780))), H=mini?54:W<550?232:315;
    const L=mini?2:W<550?47:70, R=W-(mini?2:16), T=mini?4:28, B=H-(mini?4:29);
    const selectedRows=rows.length>1?rows:c.points.slice(-2);
    const endpoint=selectedRows.at(-1),start=selectedRows[0];
    const usableLog=c.log&&selectedRows.every(p=>p.v>0);
    const scaled=v=>usableLog?Math.log10(v):v;
    const vs=selectedRows.map(p=>scaled(p.v));
    for(const p of selectedRows){const b=c.intervals?.[p.d];if(b&&!mini&&b.every(v=>!usableLog||v>0))vs.push(...b.map(scaled));}
    const min=Math.min(...vs),max=Math.max(...vs),gap=Math.max(max-min,Math.abs(max)*.06,.01);
    const lo=min-gap*.09,hi=max+gap*.1;
    const x=m=>L+(m-start.m)*(R-L)/Math.max(1,endpoint.m-start.m);
    const y=v=>B-(scaled(v)-lo)*(B-T)/(hi-lo);
    const svg=el(parent,'svg',{viewBox:[0,0,W,H].join(' '),class:mini?'obs-spark':'obs-svg',role:mini?null:'img','aria-hidden':mini?'true':null,'aria-label':mini?null:title(c)+' · '+unit(c)});
    if(!mini){
      const Hticks=4;
      for(let i=0;i<Hticks;i++){
        let n=lo+(hi-lo)*i/(Hticks-1), v=usableLog?10**n:n, py=y(v);
        el(svg,'line',{x1:L,x2:R,y1:py,y2:py,class:'obs-linegrid'});
        el(svg,'text',{x:L-7,y:py+4,'text-anchor':'end',class:'obs-axis'},value(v,true));
      }
      const char=chartStart;
      if(char>start.m&&char<endpoint.m){
        const mid=x(char), textX=Math.max(L+64, Math.min(R-5,mid-5));
        el(svg,'line',{x1:mid,x2:mid,y1:T-5,y2:B,class:'obs-marker'});
        el(svg,'text',{x:textX,y:T-10,'text-anchor':'end',class:'obs-axis'},'ChatGPT');
      }
      const n=endpoint.m-start.m;
      const dates=[start,...(n>48&&W>500?[selectedRows[Math.floor(selectedRows.length*.32)],selectedRows[Math.floor(selectedRows.length*.65)]]:[]),endpoint];
      for(const [i,p] of dates.entries())el(svg,'text',{x:x(p.m),y:H-9,'text-anchor':i===0?'start':i===dates.length-1?'end':'middle',class:'obs-axis'},period(p.d,c));
      for(const p of selectedRows){
        const interval=c.intervals?.[p.d];
        if(interval&&interval.every(v=>!usableLog||v>0))el(svg,'line',{x1:x(p.m),x2:x(p.m),y1:y(interval[0]),y2:y(interval[1]),class:'obs-error'});
      }
    }
    const coords=p=>x(p.m).toFixed(2)+','+y(p.v).toFixed(2);
    let solid='',dashed='';
    for(let i=0;i<selectedRows.length;i++){
      const b=selectedRows[i],a=selectedRows[i-1];
      if(!a||hasBreak(a,b,c)){
        if(i>0||selectedRows.length===1)el(svg,'circle',{cx:x(b.m),cy:y(b.v),r:mini?1:2,class:'obs-point'});
        continue;
      }
      const segment=c.style==='step'?'M'+coords(a)+' H'+x(b.m).toFixed(2)+' V'+y(b.v).toFixed(2):'M'+coords(a)+' L'+coords(b);
      if((b.k&&b.k!=='reported'&&b.k!=='revised')||(a.k&&a.k!=='reported'&&a.k!=='revised'))dashed+=segment;
      else solid+=segment;
    }
    if(solid)el(svg,'path',{d:solid,class:'obs-trace'});
    if(dashed)el(svg,'path',{d:dashed,class:'obs-uncertain'});
    el(svg,'circle',{cx:x(endpoint.m),cy:y(endpoint.v),r:mini?2:4,class:'obs-point'});
    if(mini)return;
    const guide=el(svg,'line',{x1:0,x2:0,y1:T,y2:B,class:'obs-guide'});
    const marker=el(svg,'circle',{cx:0,cy:0,r:4,class:'obs-focus'});
    const read=$('#obs-period-readout');
    function set(index){
      const p=selectedRows[index]; if(!p)return;
      selection=p.d;
      guide.setAttribute('x1',x(p.m));guide.setAttribute('x2',x(p.m));
      marker.setAttribute('cx',x(p.m));marker.setAttribute('cy',y(p.v));
      const flag=formatFlag(p.k), bound=c.intervals?.[p.d];
      read.textContent=period(p.d,c)+'   ·   '+value(p.v)+' '+unit(c)+(flag?'   ·   '+flag:'')+(bound?'   ·   '+value(bound[0])+'–'+value(bound[1]):'');
      scrub.value=String(index);
      scrub.setAttribute('aria-valuetext',read.textContent);
    }
    const scrub=$('#obs-period');
    scrub.max=selectedRows.length-1;
    scrub.oninput=()=>set(Number(scrub.value));
    const index=selectedRows.findIndex(p=>p.d===selection);
    set(index>=0?index:selectedRows.length-1);
    svg.addEventListener('pointermove',e=>{
      if(e.pointerType==='touch')return;
      const rect=svg.getBoundingClientRect(), pos=(e.clientX-rect.left)*W/rect.width;
      let lo=0,hi=selectedRows.length-1;
      while(hi-lo>1){let i=(hi+lo)>>1; if(x(selectedRows[i].m)<pos)lo=i;else hi=i;}
      const i=Math.abs(x(selectedRows[lo].m)-pos)<Math.abs(x(selectedRows[hi].m)-pos)?lo:hi;
      if (selection!==selectedRows[i].d)set(i);
    });
  }
  function updatePlot(){
    if(!selected||stage.hidden)return;
    const c=selected;
    figure.replaceChildren();
    draw(figure,c,windowed(c),false);
  }
  function control(){
    const controls=$('#obs-plot-controls');controls.replaceChildren();
    const range=el(controls,'div',{class:'obs-toggles',role:'group','aria-label':enzh('Visible time range','显示时段')});
    for(const [n,en,zh] of [[0,'Full history','全部历史'],[5,'Last 5 years','近五年'],[3,'Last 3 years','近三年']]){
      const b=el(range,'button',{type:'button','aria-pressed':yearWindow===n,'data-window':n},enzh(en,zh));
      b.onclick=()=>{yearWindow=n;selection=null;control();updatePlot(); const focus=controls.querySelector('[data-window="'+n+'"]');if(document.activeElement===document.body)focus.focus({preventScroll:true});};
    }
    const wrap=el(controls,'label',{class:'obs-scrub',for:'obs-period'});
    el(wrap,'span',{},enzh('Inspect period','查看时点'));el(wrap,'input',{type:'range',id:'obs-period',min:0,max:0,value:0,step:1});
  }
  function stageRender(){
    stage.hidden=!selected;
    if(!selected)return;
    const c=selected,p=c.points.at(-1);
    $('#obs-series-title').textContent=title(c);
    const frequency={M:enzh('Monthly','月度'),Q:enzh('Quarterly','季度'),Y:enzh('Annual','年度')}[c.frequency];
    $('#obs-series-meta').textContent=name(opts[c.group])+' / '+(frequency||c.periodLabel)+(c.log?enzh(' / log scale',' / 对数坐标'):'');
    const reading=$('#obs-series-reading');reading.replaceChildren();
    el(reading,'b',{},value(p.v));
    el(reading,'span',{},unit(c)+' · '+period(p.d,c)+(formatFlag(p.k)?' · '+formatFlag(p.k):''));
    source.replaceChildren();
    if(annotation(c))el(source,'p',{},annotation(c));
    if(c.id==='pdf74')el(source,'p',{},enzh('U.S. private construction, current dollars at a seasonally adjusted annual rate; excludes IT equipment.','美国私人建设，现价季调折年率，不含 IT 设备。'));
    if(c.id==='ophnfb')el(source,'p',{},enzh('BLS nonfarm business output per hour, index 2017 = 100.','BLS 非农商业每小时产出，2017 = 100。'));
    if(c.id==='null_hire')el(source,'p',{},enzh('BLS JOLTS hires as a share of nonfarm employment, not job postings.','BLS JOLTS 非农新入职人数占就业人数比例，不是职位发布量。'));
    const credit=el(source,'p',{class:'obs-credits'});
    link(credit,c.publisher,c.source);
    if(c.reference)link(credit,enzh('Data / method','源数据或方法'),c.reference);
    if(c.credit)link(credit,'Epoch AI · CC BY',c.credit);
    if(c.directFrom)el(source,'p',{},enzh('From '+c.directFrom+', readings were cross-checked with the original provider.','自 '+c.directFrom+' 起，数据与原始发布方核对。'));
    const provenance=el(source,'p',{class:'obs-provenance'});
    el(provenance,'span',{},enzh('Historical compilation: ','历史数据整理参考：'));
    link(provenance,'Singularity Index · Will DePue','https://singularity-index.org/?chart='+encodeURIComponent(c.id));
    el(provenance,'span',{},enzh(' · Redrawn by Scaling Low. Annotated estimates, partial periods and methodology breaks are not treated as observations for our forecast.',' · 由 Scaling Low 重绘。标有估算或未完周期的点不作为本站预测的实测输入。'));
    control();updatePlot();
  }
  function subjects(){
    const root=$('#obs-subjects');root.replaceChildren();
    for(const [id,label] of Object.entries(opts)){
      const b=el(root,'button',{type:'button','aria-pressed':id===group,'data-subject':id},name(label));
      b.onclick=()=>{group=id;limit=24;subjects();filter(); const n=root.querySelector('[data-subject="'+id+'"]');n.focus({preventScroll:true});};
    }
  }
  function choose(c, navigate=false){
    selected=c;selection=null;
    if(navigate){
      const url=new URL(location.href);url.searchParams.set('metric',c.id);url.hash='forecasts';
      history.replaceState(null,'',url);
    }
    stageRender();
    renderGallery();
    if(navigate){stage.setAttribute('tabindex','-1');stage.focus({preventScroll:true});stage.scrollIntoView({block:'nearest',behavior:'instant'});}
  }
  function renderGallery(){
    const grid=$('#obs-grid');grid.replaceChildren();
    for(const c of visible.slice(0,limit)){
      const b=el(grid,'button',{class:'obs-card',type:'button','aria-pressed':selected?.id===c.id,'data-metric':c.id});
      const p=c.points.at(-1),top=el(b,'span',{class:'obs-card-top'});
      el(top,'span',{},name(opts[c.group]));
      el(top,'span',{},period(p.d,c));
      el(b,'span',{class:'obs-card-title'},title(c));
      const mid=el(b,'span',{class:'obs-card-mid'});
      draw(mid,c,c.points,true);
      el(mid,'b',{},value(p.v));
      b.onclick=()=>choose(c,true);
    }
    const n=$('#obs-more');n.hidden=visible.length<=limit;
    n.textContent=enzh('Show more charts','查看更多图表')+' ('+Math.max(0,visible.length-limit)+')';
    $('#obs-status').textContent=visible.length?enzh(visible.length+' of '+all.length+' charts',all.length+' 张中找到 '+visible.length+' 张'):enzh('No charts match. Try another term or subject.','没有匹配的图表，试试别的词或主题。');
  }
  function filter(){
    const terms=query.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
    visible=all.filter(c=>(group==='all'||c.group===group)&&terms.every(t=>(c.title.join(' ')+' '+opts[c.group].join(' ')+' '+c.publisher).toLocaleLowerCase().includes(t)));
    if(!visible.length){selected=null;stageRender();renderGallery();return;}
    if(!visible.includes(selected))choose(visible[0]); else renderGallery();
  }
  $('#obs-search').addEventListener('input',event=>{query=event.target.value;limit=24;filter();});
  $('#obs-more').onclick=()=>{const before=limit;limit+=24;renderGallery(); if($('#obs-more').hidden)$('#obs-grid').children[before]?.focus({preventScroll:true});};
  new MutationObserver(()=>{if(all.length){subjects();stageRender();renderGallery();}else if(failed)showError();}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
  new ResizeObserver(entries=>{const w=Math.floor(entries[0].contentRect.width);if(w&&w!==width){width=w;updatePlot();}}).observe(figure);
  function showError(){$('#obs-status').textContent=enzh('The chart library could not load. The forecast and its original data links above are still available.','图表库暂未加载；本站预测与上方原始数据链接仍可查看。');}
  fetch('./atlas-data/observatory.json?v=1',{cache:'no-cache'}).then(r=>{
    if(!r.ok)throw Error('missing catalog');return r.json();
  }).then(db=>{
    if(db.schema!==1||!Array.isArray(db.charts)||db.charts.length<100)throw Error('bad catalog');
    all=db.charts.map(c=>{const ready=prepare(c);byId.set(c.id,ready);return ready;});
    $('#obs-inventory').textContent=all.length;
    $('#obs-subjects').hidden=$('#obs-search-wrap').hidden=false;
    subjects();
    visible=all;
    choose(byId.get(initially)||all[0]);
  }).catch(()=>{failed=true;all=[];showError();});
})();