(() => {
  'use strict';
  const config = {
    construction: {step:1, suffix:['USD bn, annual rate','十亿美元，折年率'], decimals:1, relative:true, latestPreliminary:true},
    productivity: {step:3, suffix:['index, 2017 = 100','指数，2017 = 100'], decimals:1, relative:true},
    hiring: {step:1, suffix:['% of employment','占就业人数 %'], decimals:1, relative:false},
  };
  const keys = Object.keys(config);
  const yearMonth = /^(20[0-9]{2})-(0[1-9]|1[0-2])$/;
  const month = s => Number(s.slice(0,4))*12 + Number(s.slice(5,7))-1;
  const date = n => Math.floor(n/12)+'-'+String(n%12+1).padStart(2,'0');
  const startBacktest = month('2020-01');
  const launch = month('2022-11')+.95;
  const median = values => {
    const sorted = [...values].sort((a,b)=>a-b), i = Math.floor(sorted.length/2);
    return sorted.length%2 ? sorted[i] : (sorted[i-1]+sorted[i])/2;
  };
  const valid = p => Array.isArray(p) && p.length===2 && yearMonth.test(p[0]) && Number.isFinite(p[1]) && p[1]>0;
  function stats(data, key) {
    const {step,relative} = config[key];
    if (!Array.isArray(data) || data.length<48/step || !data.every(valid)) throw new Error('invalid series');
    const pts = data.map(([d,v])=>[month(d),v]), last = pts.at(-1);
    if (pts.some(([d],i)=>i>0 && ((d-pts[i-1][0])<step || (d-pts[i-1][0])%step!==0))) throw new Error('period order');
    const byDate = new Map(pts);
    function project(n,v) {
      const changes = [];
      for (let i=n-36+step;i<=n;i+=step) {
        const newer=byDate.get(i), older=byDate.get(i-12);
        if (newer!==undefined && older!==undefined) changes.push(relative ? newer/older-1 : newer-older);
      }
      if (changes.length < 24/step) return null;
      const m = median(changes);
      return Math.max(0, relative ? v*(1+m) : v+m);
    }
    const prediction = project(...last);
    if (!Number.isFinite(prediction)) throw new Error('insufficient windows');
    let n=0, trend=0, flat=0;
    for (const [d,v] of pts) {
      const outcome=byDate.get(d+12);
      if (d<startBacktest || outcome===undefined) continue;
      const predicted=project(d,v);
      if (predicted===null) continue;
      n++; trend+=Math.abs(outcome-predicted); flat+=Math.abs(outcome-v);
    }
    return {pts,last,prediction,backtest:n?{n,trend:trend/n,flat:flat/n}:null};
  }
  // Keep the numerical function testable without loading the page.
  if (typeof module==='object' && module.exports) {
    module.exports={stats,month,date};
    return;
  }
  const section=document.getElementById('forecasts');
  if (!section) return;
  const labels=() => document.documentElement.lang.startsWith('zh') ? 1 : 0;
  const sel=s=>section.querySelector(s);
  const status=sel('#signals-status');
  const checkbox=sel('#signals-forward');
  const ranges=[...section.querySelectorAll('[data-signal-years]')];
  let snapshot, series, years=5;
  const NS='http://www.w3.org/2000/svg';
  function el(parent,tag,attrs={},value) {
    const e = parent.namespaceURI===NS || tag==='svg'
      ? document.createElementNS(NS,tag) : document.createElement(tag);
    for (const [k,v] of Object.entries(attrs)) e.setAttribute(k,v);
    if (value!==undefined) e.textContent=value;
    parent.append(e);
    return e;
  }
  function numeric(n, decimals, l) {
    return new Intl.NumberFormat(l?'zh-CN':'en-US',{maximumFractionDigits:decimals,minimumFractionDigits:decimals}).format(n);
  }
  function render() {
    const l=labels(), forward=checkbox.checked;
    const t=(en,zh)=>l?zh:en;
    if (!series) {
      if (snapshot===false) status.textContent=t('The snapshot could not be loaded. Use the original source links below.','暂时无法加载数据快照，可打开下方原始来源。');
      return;
    }
    const formatDate=(d,step)=>{
      const s=date(d);
      return step===3 ? t(s.slice(0,4)+' Q'+(Math.floor(d%12/3)+1),s.slice(0,4)+' 年第 '+(Math.floor(d%12/3)+1)+' 季度') : s;
    };
    for (const key of keys) {
      const c=config[key], {pts,last,prediction,backtest}=series[key];
      const card=sel('[data-signal="'+key+'"]'), pane=card.querySelector('[data-signal-plot]');
      pane.hidden=false;
      pane.replaceChildren();
      el(pane,'p',{class:'signal-value'},numeric(last[1],c.decimals,l)+(key==='hiring'?'%':''));
      el(pane,'p',{class:'signal-fresh'},formatDate(last[0],c.step)+' · '+c.suffix[l]+(c.latestPreliminary?t(' · latest subject to revision',' · 最新值可能修订'):''));
      const visible=years?pts.filter(([d])=>d>=last[0]-years*12):pts;
      const minX=visible[0][0], maxX=last[0]+(forward?12:0);
      const values=visible.map(p=>p[1]);if(forward) values.push(prediction);
      const rawMin=Math.min(...values),rawMax=Math.max(...values), span=Math.max(rawMax-rawMin, Math.abs(rawMax)*.06,.01);
      const minY=Math.max(0,rawMin-span*.12),maxY=rawMax+span*.15;
      const x=d=>49+(d-minX)*279/(maxX-minX), y=v=>158-(v-minY)*124/(maxY-minY);
      const chartTitle=t('Published history','已发布的历史数据')+(forward?t(' and 12-month paths','及未来 12 个月情景'):'');
      const svg=el(pane,'svg',{class:'signal-svg',viewBox:'0 0 340 185',role:'img','aria-label':chartTitle});
      el(svg,'title',{},chartTitle);
      if(forward) el(svg,'rect',{x:x(last[0]),y:33,width:328-x(last[0]),height:126,fill:'#f3e4d8'});
      for(let i=0;i<4;i++){
        const v=minY+(maxY-minY)*i/3;
        el(svg,'line',{class:'axis-grid',x1:49,x2:328,y1:y(v),y2:y(v)});
        el(svg,'text',{x:43,y:y(v)+3,'text-anchor':'end'},numeric(v,key==='hiring'?1:0,l));
      }
      if (minX<launch && launch<last[0]) {
        const markX=x(launch);
        el(svg,'line',{class:'marker',x1:markX,x2:markX,y1:28,y2:158});
        el(svg,'text',{x:markX-3,y:23,'text-anchor':'end'},'ChatGPT');
      }
      const coordinates = point => x(point[0]).toFixed(2)+','+y(point[1]).toFixed(2);
      // Break paths at a missing reported period; do not invent an observed value.
      const path=visible.map((pt,i)=>(i && pt[0]-visible[i-1][0]===c.step?'L':'M')+coordinates(pt)).join(' ');
      el(svg,'path',{class:'real',d:path});
      if(forward) {
        el(svg,'path',{class:'trend',d:'M'+coordinates(last)+' L'+coordinates([maxX,prediction])});
        el(svg,'path',{class:'flat',d:'M'+coordinates(last)+' L'+coordinates([maxX,last[1]])});
        el(svg,'circle',{cx:x(maxX),cy:y(prediction),r:2.7,fill:'#a94622'});
      }
      el(svg,'circle',{cx:x(last[0]),cy:y(last[1]),r:2.8,fill:'#302435'});
      el(svg,'text',{x:49,y:177},date(minX).slice(0,4));
      if (forward) el(svg,'text',{x:x(last[0])-4,y:177,'text-anchor':'end'},date(last[0]).slice(0,4));
      el(svg,'text',{x:328,y:177,'text-anchor':'end'},date(maxX).slice(0,4));
      if (forward) {
        el(pane,'p',{class:'signal-summary'},t('12-month trend: ','12 个月趋势情景：')+numeric(prediction,c.decimals,l)+(key==='hiring'?'%':'')+' · '+formatDate(last[0]+12,c.step));
        if(backtest) {
          const unit=key==='hiring'?t(' pp',' 个百分点'):key==='construction'?t(' USD bn',' 十亿美元'):t(' index points',' 指数点');
          el(pane,'p',{class:'signal-backtest'},t('Backtest MAE, trend / no change: ','回测平均绝对误差，趋势／不变：')+numeric(backtest.trend,2,l)+' / '+numeric(backtest.flat,2,l)+unit+' · n='+backtest.n);
        }
      }
    }
    section.querySelectorAll('[data-forward-key]').forEach(node=>node.hidden=!forward);
    status.textContent=t('Snapshot checked ','快照核对日期：')+snapshot.asOf;
  }
  ranges.forEach(b=>b.addEventListener('click',()=>{
    years=Number(b.dataset.signalYears);
    ranges.forEach(a=>a.setAttribute('aria-pressed',String(a===b)));
    render();
  }));
  checkbox.addEventListener('change',render);
  new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
  const search = sel('#index-catalog-search');
  if(search){
    const groups=[...section.querySelectorAll('.signals-catalog-group')];
    const filter=()=>{
      const terms=search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      let matches=0;
      for(const group of groups){
        let groupCount=0;
        for(const row of group.querySelectorAll('li')){
          const text=(row.textContent+' '+group.dataset.group).toLowerCase();
          row.hidden=!terms.every(term=>text.includes(term));
          if(!row.hidden) groupCount++;
        }
        group.hidden=groupCount===0;
        matches+=groupCount;
      }
      sel('#index-catalog-count').textContent=labels() ? '共 '+matches+' 张图' : matches+' charts';
    };
    search.parentElement.hidden=false;
    search.addEventListener('input',filter);
    new MutationObserver(filter).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    filter();
  }
  fetch('./signals.json',{cache:'no-cache'}).then(r=>{
    if (!r.ok) throw new Error('missing snapshot');
    return r.json();
  }).then(data=>{
    if(data?.schemaVersion!==1 || !/^20[0-9]{2}-[0-9]{2}-[0-9]{2}$/.test(data.asOf)) throw new Error('bad snapshot');
    series=Object.fromEntries(keys.map(k=>[k,stats(data.series[k],k)]));
    snapshot=data;
    sel('#signals-controls').hidden=false;
    sel('#signals-legend').hidden=false;
    status.hidden=false;
    render();
  }).catch(()=>{
    snapshot=false;
    series=null;
    status.hidden=false;
    render();
  });
})();
