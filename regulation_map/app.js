'use strict';
(() => {
  const D = window.REGULATION_MAP;
  const $ = id => document.getElementById(id);
  if (!D) { $('detail').textContent = '데이터가 없습니다. python3 regulation_map/build.py를 먼저 실행해주세요.'; return; }
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const MP = window.MapPriority;
  const departmentChoices = MP.organizationalChoices(D.departments);
  const dutyOwner = () => state.duty.owner_department || state.department;
  const ownerSource = () => D.departments.find(x=>x.id===dutyOwner().id) || {};
  // Overseas-office groups use the office name as both division and first path step.
  // Annex 5 groups are categories of one office, not departments.
  const unit = d => d.division==='해외사무소'?'구분':'부서';
  const trail = parts => parts.filter((part,i)=>i===0 || part!==parts[i-1]).join(' / ');
  const priority = id => MP.priority(state.duty.links,id);
  const basisLabel = link => ({direct_component:'특정 행위의 직접 근거',related_principle:'관련 원칙',common_procedure:'공통 처리 절차'}[link?.relation_basis] || '');
  const badge = p => `<span class="priority-badge ${esc(p.level)}">${esc(p.label)}</span>`;
  const regs = new Map(D.regulations.map(r => [r.id, r]));
  const lawMap = window.createLawMap(D.law_map, regs, expand, selectLaw);
  function lawAction(id) {
    const count = lawMap.count(id);
    return count ? `<button class="outline-button law-action" data-law-reg="${esc(id)}">상위법령 지도 · ${count}종 ↗</button>` : '';
  }
  const adjacent = id => D.relations.filter(e => e.from === id || e.to === id);
  const state = {department: null, duty: null, focus: null, selected: null, selectedLaw: null, page: 0, list: window.matchMedia('(max-width:720px)').matches, zoom: null, scrollPending: true, viewPref: null};
  const narrow = () => window.matchMedia('(max-width:1200px)').matches;
  // 1 SVG unit = 1 CSS px at 100%. The automatic scale fits the width only while
  // node titles stay at least ~13px; otherwise the map scrolls and can be dragged.
  const READABLE_ZOOM=0.92, MAX_ZOOM=2;
  const ALIO=/^https:\/\/www\.alio\.go\.kr\//;
  function officialLinks(r) {
    const o=r?.official||{},page=ALIO.test(o.page_url||'')?o.page_url:ALIO.test(o.list_url||'')?o.list_url:'',file=ALIO.test(o.file_url||'')?o.file_url:'';
    if(!page && !file) return '<p class="official-line">공식 원문 링크 정보가 없습니다. ALIO에서 규정명으로 확인하세요.</p>';
    return `<p class="official-line">공식 원문: ${page?`<a href="${esc(page)}" target="_blank" rel="noopener noreferrer">${o.page_url?'ALIO 게시 페이지':'ALIO 규정 목록'} ↗</a>`:''}${page&&file?' · ':''}${file?`<a href="${esc(file)}" target="_blank" rel="noopener noreferrer">원본 파일 ↗</a>`:''}<br><span>판본 ${esc(o.revision || r.revision)} · 저장소 수집 ${esc(o.collected_at || '기록 없음')}</span></p>`;
  }
  // Design kit: KOICA Blue for the first reading step, Medium Gray otherwise.
  const color = label => label==='먼저 확인'?'#0A46A5':'#67717C';
  function saveState() {
    const q = new URLSearchParams({department:state.department.id,duty:state.duty.id});
    if (state.focus) q.set('regulation',state.focus);
    history.replaceState(null,'','#'+q.toString());
  }
  let departmentResults=[], departmentActive=-1, departmentComposing=false;
  function closeDepartmentSearch() {
    $('department-results').hidden=true;
    $('department-search').setAttribute('aria-expanded','false');
    $('department-search').removeAttribute('aria-activedescendant');
    if(state.department) {
      $('department-search').value=state.department.name;
      $('department-search-status').textContent=`${state.department.name} 선택됨`;
    }
  }
  function highlightDepartment(index, scroll=false) {
    departmentActive=index;
    const rows=$('department-results').querySelectorAll('[role="option"]');
    rows.forEach((row,i)=>row.setAttribute('aria-selected',String(i===index)));
    if(index>=0 && rows[index]) {
      $('department-search').setAttribute('aria-activedescendant',rows[index].id);
      if(scroll) rows[index].scrollIntoView({block:'nearest'});
    } else $('department-search').removeAttribute('aria-activedescendant');
  }
  function openDepartmentSearch(query, preferCurrent=false) {
    departmentResults=MP.departmentMatches(departmentChoices,query);
    $('department-results').innerHTML=departmentResults.length?departmentResults.map((d,i)=>`<div id="department-option-${i}" role="option" aria-selected="false" data-department-index="${i}"><strong>${esc(d.name)}</strong><small>${esc(d.aggregate?`${d.division} / 하위 ${d.children.length}개 ${unit(d)} 업무 모아보기`:trail([d.division,...d.path.slice(0,-1)]))}</small></div>`).join(''):'<p class="department-empty">일치하는 부서가 없습니다.</p>';
    $('department-results').hidden=false;
    $('department-search').setAttribute('aria-expanded','true');
    $('department-search-status').textContent=departmentResults.length?`${departmentResults.length}개 부서 · ↑↓ 이동, Enter 선택`:'검색 결과가 없습니다. 다른 부서명이나 본부명을 입력하세요.';
    const selected=preferCurrent?departmentResults.findIndex(d=>d.id===state.department?.id):-1;
    highlightDepartment(departmentResults.length?Math.max(0,selected):-1,preferCurrent);
  }
  function commitDepartment(index) {
    const match=departmentResults[index];
    if(match) selectDepartment(match.id);
  }
  function selectDepartment(id, dutyId) {
    const department = departmentChoices.find(d=>d.id===id);
    if (!department) return;
    state.department=department;
    closeDepartmentSearch();
    state.duty=MP.departmentSelection(department,dutyId);
    state.focus=null;state.selectedLaw=null;state.selected=null;state.page=0;$('priority-filter').value='all';
    $('department-path').textContent=trail([department.division,...department.path])+(department.aggregate?` · 하위 ${department.children.length}개 ${unit(department)} 업무`:'');
    $('duty-count').textContent=department.duties.length;
    renderDuties();resetZoom();render();showDuty();saveState();
  }
  function renderDuties() {
    $('department-overview').textContent=`${state.department.name} 전체 규정 지도`;
    $('department-overview').setAttribute('aria-pressed',String(!!state.duty.overview));
    $('duty-heading-label').textContent=state.duty.overview?'업무로 좁혀보기':'담당업무 선택';
    let previousOwner=null;
    $('duties').innerHTML=state.department.duties.map(d=>{
      const owner=d.owner_department,heading=owner && owner.id!==previousOwner?`<h2 class="duty-group-label">${esc(owner.name)}</h2>`:'';
      previousOwner=owner?.id;
      return `${heading}<button class="duty ${state.duty.id===d.id?'active':''}" data-duty="${esc(d.id)}" aria-pressed="${state.duty.id===d.id}" ${owner?`aria-label="${esc(owner.name)} · ${esc(d.number)} ${esc(d.title)}"`:''}><span class="duty-number">${esc(d.number.padStart(2,'0'))}</span><span>${esc(d.title)}${d.shared?'<span class="shared">지역부서 공통업무</span>':''}<span class="review-status ${d.links.length?'has-review':''}">${d.review.status==='stale'?'원문 변경 · 재검토 필요':d.links.length?(d.review.direct_mapping_status==='not_established'?'관련·공통 연결 ':'내용 연결 ')+d.links.length+'종':d.review.status==='no_direct_basis'?'직접 관계 미확정':'미검토'}</span></span></button>`;
    }).join('');
  }
  function graphData() {
    const filter=$('priority-filter').value;
    if (state.focus) {
      const result=MP.referencePage(D.relations,state.duty.links,state.focus,filter,state.page);
      state.page=result.page;
      return {center:state.focus,...result,edges:MP.visibleReferences(D.relations,[state.focus,...result.nodes],state.selected||state.focus)};
    }
    const ids=state.duty.links.map(r=>r.source),nodes=MP.ordered(state.duty.links,ids,filter);
    const edges=MP.visibleReferences(D.relations,nodes,state.selected);
    if ($('show-reviewed').checked) nodes.forEach(id=>edges.push({from:'@duty',to:id,kind:'reviewed'}));
    return {center:'@duty',nodes,edges,total:ids.length,matched:nodes.length};
  }
  function svg(tag, attrs={}, text) {
    const el=document.createElementNS('http://www.w3.org/2000/svg',tag);
    Object.entries(attrs).forEach(([k,v])=>el.setAttribute(k,v));
    if (text!==undefined) el.textContent=text;
    return el;
  }
  function lines(text,max=15) {
    const parts=[];let current='';
    for (const c of text) {current+=c;if(current.length>=max){parts.push(current);current='';}}
    if(current)parts.push(current);
    return parts.length>3?[parts[0],parts[1],parts.slice(2).join('').slice(0,max-1)+'…']:parts;
  }
  function renderLawLayer(layout,viewport) {
    for (const edge of layout.edges) {
      const a=layout.positions.get(edge.from), b=layout.lawPositions.get(edge.to);
      const start=a.x+a.w/2, end=b.x-b.w/2, mid=(start+end)/2;
      const path=svg('path',{d:`M ${start} ${a.y} C ${mid} ${a.y} ${mid} ${b.y} ${end} ${b.y}`,
        class:'law-edge'+(state.selected===edge.from?' active':'')});
      const group=svg('g',{class:'law-connection',role:'button',tabindex:0,
        'data-reg':edge.from,'data-law':edge.to,'aria-label':edge.from+' → '+edge.to+' 연결 근거'});
      group.append(svg('path',{d:path.getAttribute('d'),class:'edge-hit'}),path,svg('title',{},edge.from+' → '+edge.to+' · 연결 근거 보기'));
      const openPair=()=>selectLaw(edge.to,edge.from);
      group.addEventListener('click',openPair);
      group.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openPair();}});
      viewport.append(group);
    }
    for (const [title,p] of layout.lawPositions) {
      const node=svg('g',{class:'node external-law'+(state.selectedLaw===title?' selected':''),'aria-pressed':String(state.selectedLaw===title),'data-law':title,role:'button',tabindex:0,
        transform:`translate(${p.x-p.w/2} ${p.y-p.h/2})`,'aria-label':'상위법령: '+title});
      node.append(svg('rect',{class:'node-box',width:p.w,height:p.h,rx:4}));
      const status=lawMap.lawLabel(title);
      node.append(svg('text',{x:13,y:23,class:'badge'},status));
      lines(title,Math.max(7,Math.floor((p.w-26)/15))).forEach((line,i)=>{
        node.append(svg('text',{x:13,y:45+17*i,class:'title'},line));
      });
      node.append(svg('title',{},title+' · '+status));
      const openLaw=()=>selectLaw(title,state.selected || state.focus);
      node.addEventListener('click',openLaw);
      node.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openLaw();}});
      viewport.append(node);
    }
  }
  function bindLawHighlights(viewport) {
    let hovered=null,focused=null;
    const nodes=Array.from(viewport.querySelectorAll('.node[data-law],.node[data-reg]'));
    const connections=Array.from(viewport.querySelectorAll('.law-connection'));
    function paint() {
      const current=hovered || focused, regs=new Set(), laws=new Set();
      for (const edge of connections) {
        const match=current && (!current.dataset.reg || current.dataset.reg===edge.dataset.reg)
          && (!current.dataset.law || current.dataset.law===edge.dataset.law);
        edge.classList.toggle('related',!!match);
        if (match) {regs.add(edge.dataset.reg);laws.add(edge.dataset.law);}
      }
      for (const node of nodes) node.classList.toggle('related',
        node.dataset.law ? laws.has(node.dataset.law) : regs.has(node.dataset.reg));
    }
    for (const target of [...nodes,...connections]) {
      target.addEventListener('pointerenter',()=>{hovered=target;paint();});
      target.addEventListener('pointerleave',()=>{hovered=null;paint();});
      target.addEventListener('focus',()=>{focused=target;paint();});
      target.addEventListener('blur',()=>{focused=null;paint();});
    }
  }
  function render() {
    const g=graphData();state.graph=g;
    const filteredEmpty=$('priority-filter').value!=='all' && g.total>0 && g.matched===0;
    $('filter-empty').hidden=!filteredEmpty;
    const mapped = MP.lawLayout(g.center,g.nodes,D.law_map?.mappings,$('map-summary').clientWidth || 640);
    const hasLaws = mapped.lawPositions.size > 0;
    const showLaws = hasLaws && $('show-laws').checked;
    // The map is the default so relationships are visible at a glance; phones
    // start with cards for duties without mapped laws.
    state.list=state.viewPref?state.viewPref==='list':!hasLaws && window.matchMedia('(max-width:720px)').matches;
    $('map-title').textContent=state.focus || state.duty.title;
    const owner=state.duty.overview?`${state.department.name} 전체`:dutyOwner().name;
    $('map-subtitle').textContent=state.focus
      ?`규정 참조 기준 · 연결 규정 ${g.total}종 · 확인 순서는 현재 업무 기준`
      :`${owner} · 업무 기준 · 관련 규정 ${g.total}종${state.duty.overview?` · ${state.department.duties.length}개 업무`:''}`;
    $('reset').textContent=state.duty.overview?'↶ 부서 전체 지도로':'↶ 업무 지도로';
    $('reset').hidden=!state.focus;
    $('show-reviewed').disabled=!!state.focus;
    const explicit=g.edges.filter(e=>e.kind==='explicit').length;
    // References are counted twice on purpose: lines inside the current view
    // (what the map can draw) and every reference the regulation has.
    const chosen=!state.focus && state.selected?state.selected:null;
    const allRefs=chosen?new Set(adjacent(chosen).map(e=>e.from===chosen?e.to:e.from)).size:0;
    const status=state.duty.review.status==='stale'?'재검토 필요':g.total?'일부 범위 검토':state.duty.review.status==='no_direct_basis'?'직접 관계 미확정':'미검토';
    const shown=g.nodes.length===g.total?`${g.total}종 표시`:`${g.total}종 중 ${g.nodes.length}종 표시`;
    let refs='';
    if(chosen) refs=allRefs?` · 선택 규정 참조: 현재 업무 범위 ${explicit}개`:' · 선택 규정: 추출된 규정 참조 없음';
    else if(state.focus && explicit) refs=state.list?` · 참조 관계 ${explicit}개 · 지도에서 확인`:` · 참조선 ${explicit}개 표시`;
    renderBasis();
    lawMap.preview(state.list ? state.selected || state.focus : null);
    $('map-summary').innerHTML=esc(state.focus?`연결 규정 ${g.matched===g.total?`${g.total}종`:`필터 결과 ${g.matched}종`} 중 ${g.nodes.length}종 표시${refs}`:`${shown} · ${status}${refs}`)
      +(chosen && allRefs?` <button class="text-button inline-action" data-expand="${esc(chosen)}">전체 참조 ${allRefs}종 보기 →</button>`:'');
    if (showLaws && !state.list) $('map-summary').append(` · 상위법령 ${mapped.lawPositions.size}종`);
    $('graph-hint').textContent=showLaws?'카드에 마우스를 올리면 연결된 문서가 강조됩니다. 보라색 선을 누르면 연결 근거를 확인할 수 있습니다.':state.focus?'선택한 규정의 참조만 표시합니다. 다른 연결은 노드를 선택해 확인하세요.'
      :chosen?(explicit?`선택한 규정과 현재 업무 범위 규정 사이의 참조선 ${explicit}개를 표시합니다.`:`현재 업무 범위에는 선택한 규정의 참조선이 없습니다.${allRefs?` 전체 참조 ${allRefs}종은 규정 참조 기준에서 볼 수 있습니다.`:''}`)
      :'규정을 선택하면 해당 규정의 참조선과 근거를 볼 수 있습니다.';
    $('neighbor-pager').hidden=!state.focus || g.pages<2;
    $('neighbor-page-label').textContent=state.focus?`${g.page+1} / ${g.pages} 페이지`:'';
    $('previous-neighbors').disabled=!state.focus || g.page===0;
    $('next-neighbors').disabled=!state.focus || g.page+1>=g.pages;
    const first=state.duty.links.find(link=>link.priority.level==='core');
    document.querySelector('.map-toolbar').hidden=state.list;
    document.querySelector('.map-bottom').hidden=state.list;
    $('laws-control').hidden=!hasLaws;
    $('reference-legend').hidden=!explicit;
    $('work-legend').hidden=!!state.focus;
    $('work-links-control').hidden=!!state.focus;
    const viewport=$('viewport');viewport.replaceChildren();
    let positions,width,height;
    if(showLaws) {
      ({positions,width,height}=mapped);
      const firstReg=positions.get(g.center),firstLaw=mapped.lawPositions.values().next().value;
      viewport.append(svg('text',{x:firstReg.x-firstReg.w/2,y:mapped.labelY,class:'band-label core'},'KOICA 내규'));
      viewport.append(svg('text',{x:firstLaw.x-firstLaw.w/2,y:mapped.labelY,class:'band-label law-label'},'상위법령 · '+mapped.lawPositions.size+'종'));
      renderLawLayer(mapped,viewport);
    } else if(!state.focus) {
      const layout=MP.dutyLayout(state.duty.links,g.nodes,{overview:!!state.duty.overview});
      ({positions,width,height}=layout);
      for(const band of layout.bands) {
        viewport.append(svg('line',{x1:band.x+20,y1:(band.labelY||62)+16,x2:band.x+band.width-20,y2:(band.labelY||62)+16,class:'column-rule'}));
        viewport.append(svg('text',{x:band.x+20,y:band.labelY||62,class:`band-label ${band.level}`},`${band.label} · ${band.count}종`));
      }
    } else {
      const many=g.nodes.length>8;
      width=many?1400:1100;height=many?900:720;
      positions=new Map([[g.center,{x:width/2,y:height/2,w:236,h:112}]]);
      g.nodes.forEach((id,i)=>{
        const angle=-Math.PI/2+i*2*Math.PI/Math.max(g.nodes.length,1),level=priority(id).level;
        const size=level==='core'?{w:236,h:112}:level==='conditional'?{w:184,h:94}:{w:204,h:98};
        positions.set(id,{x:width/2+Math.cos(angle)*(many?540:395),y:height/2+Math.sin(angle)*(many?350:265),...size});
      });
    }
    state.canvas={width,height,lawLayout:showLaws};
    $('map-svg').setAttribute('viewBox',`0 0 ${width} ${height}`);
    const connection=(from,to)=>{const a=positions.get(from),b=positions.get(to);const dx=b.x-a.x,dy=b.y-a.y;const ka=1/Math.max(Math.abs(dx)/(a.w/2+5),Math.abs(dy)/(a.h/2+5));const kb=1/Math.max(Math.abs(dx)/(b.w/2+5),Math.abs(dy)/(b.h/2+5));return `M ${a.x+dx*ka} ${a.y+dy*ka} L ${b.x-dx*kb} ${b.y-dy*kb}`;};
    g.edges.forEach(e=>{
      const group=svg('g',{class:'edge-group',role:'button',tabindex:0,'aria-label':e.kind==='explicit'?`${e.from} → ${e.to} 참조 근거`:`${e.to} 업무 내용 연결 근거`});
      let path=connection(e.from,e.to);
      if(showLaws) {
        const a=positions.get(e.from),b=positions.get(e.to);
        const start=a.x-a.w/2,end=b.x-b.w/2;
        const lane=e.kind==='reviewed'?8:(e.from===g.center?16:23);
        path=`M ${start} ${a.y} H ${lane} V ${b.y} H ${end-2}`;
      } else if(!state.focus && e.kind==='reviewed') {
        const a=positions.get(e.from),b=positions.get(e.to),spine=b.x-145;
        path=`M ${a.x} ${a.y+a.h/2+5} V 155 H ${spine} V ${b.y} H ${b.x-b.w/2-5}`;
      }
      if(!showLaws && e.kind==='explicit' && g.edges.some(other=>other.from===e.to && other.to===e.from)) {
        const a=positions.get(e.from),b=positions.get(e.to),length=Math.hypot(b.x-a.x,b.y-a.y);
        const midX=(a.x+b.x)/2-(b.y-a.y)*28/length,midY=(a.y+b.y)/2+(b.x-a.x)*28/length;
        path=path.replace(' L ',` Q ${midX} ${midY} `);
      }
      group.append(svg('path',{d:path,class:'edge-hit'}));
      group.append(svg('path',{d:path,class:`edge ${e.kind} ${e.kind==='reviewed'?priority(e.to).level:''} ${e.content_review?'content-reference':''} ${state.selected?(e.from===state.selected||e.to===state.selected?'emphasized':'dimmed'):''}`, ...(e.kind==='explicit'?{'marker-end':'url(#arrow)'}:{})}));
      group.append(svg('title',{},e.kind==='explicit'?`${e.from} → ${e.to}\n명시적 참조 · 근거 ${e.evidence.length}건`:(state.duty.links.find(l=>l.source===e.to)?.role || '업무 내용 연결')));
      const activate=()=>e.kind==='explicit'?showEdge(e):selectRegulation(e.to);
      group.addEventListener('click',activate);group.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();activate();}});viewport.append(group);
    });
    for (const [id,p] of positions) {
      const central=id===g.center, duty=id==='@duty', r=regs.get(id);
      const title=duty?state.duty.title:id,prio=duty?null:priority(id);
      const group=svg('g',{class:`node ${central?'central':''} ${duty?'':prio.level} ${state.selected===id?'selected':''} ${!state.focus&&!state.selected&&first?.source===id?'entry':''}`,transform:`translate(${p.x-p.w/2} ${p.y-p.h/2})`,tabindex:0,role:'button','aria-label':duty?(state.duty.overview?'선택한 부서: ':'선택한 업무: ')+title:'규정: '+title});
      if (showLaws && !duty) group.dataset.reg=id;
      group.append(svg('rect',{width:p.w,height:p.h,rx:4,class:'node-box'}));
      const category=duty?(state.duty.overview?'부서 전체':'업무'):prio.label;
      if(duty || state.focus || showLaws) {
        group.append(svg('text',{x:15,y:25,class:'badge',fill:central?'rgba(255,255,255,.82)':color(category)},category));
      }
      const titleLines=lines(title,showLaws?Math.max(7,Math.floor((p.w-30)/15)):p.w>=230?17:p.w<200?13:15);
      titleLines.forEach((l,i)=>group.append(svg('text',{x:15,y:(duty||state.focus||showLaws?45:34)+i*17,class:'title'},l)));
      if(titleLines.length<3 && (!showLaws || p.w>200)) group.append(svg('text',{x:15,y:p.h-13,class:'meta'},duty?(state.duty.overview?`${state.department.duties.length}개 업무`:dutyOwner().name):(state.duty.links.find(l=>l.source===id)?.role || `참조 연결 ${adjacent(id).length}개`)));
      group.append(svg('title',{},duty?title:`${title} · ${prio.label}\n${prio.reason}`));
      const activate=()=>{if(duty){state.selectedLaw=null;state.selected=null;showDuty();render();}else selectRegulation(id);};
      group.addEventListener('click',activate);group.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();activate();}});viewport.append(group);
    }
    if (showLaws) bindLawHighlights(viewport);
    $('list-view').innerHTML=g.nodes.length?g.nodes.map(id=>{const r=regs.get(id);const links=D.relations.filter(e=>e.kind==='explicit'&&(e.from===g.center&&e.to===id||e.to===g.center&&e.from===id));const desc=state.focus?(links.length>1?'중심 규정과 서로 참조':links[0]?.from===id?'이 규정이 중심 규정을 참조':'중심 규정이 이 규정을 참조'):(state.duty.links.find(l=>l.source===id)?.role || '내용 검토 연결');return `<button class="list-card priority-${priority(id).level} ${state.selected===id?'selected':''}" data-reg="${esc(id)}" ${state.selected===id?'aria-current="true"':''}><span>${badge(priority(id))}<small>${esc(r.category)} · ${esc(r.revision)}</small><strong>${esc(id)}</strong><small>${desc}</small>${basisLabel(state.duty.links.find(l=>l.source===id))?`<small class="relation-basis">${esc(basisLabel(state.duty.links.find(l=>l.source===id)))}</small>`:''}<small class="priority-reason">${esc(priority(id).reason)}</small></span><span>↗</span></button>`;}).join(''):filteredEmpty?'':`<p class="empty">${state.focus?'현재 추출된 규정 참조가 없습니다.':state.duty.review.status==='no_direct_basis'?'내부 규정을 검토했으나 직접 연결할 근거가 부족합니다. 오른쪽에서 연결 판단의 범위를 확인하세요.':'이 업무의 내용 연결은 아직 검토하지 않았거나 재검토가 필요합니다.'}</p>`;
    if(!g.nodes.length && !showLaws && !filteredEmpty) {const p=svg('text',state.focus?{x:width/2,y:height/2+110,'text-anchor':'middle',fill:'#67717C','font-size':14}:{x:35,y:240,fill:'#67717C','font-size':14},g.total?'선택한 순서에 해당하는 연결이 없습니다':state.focus?'추출된 규정 참조가 없습니다':state.duty.review.status==='no_direct_basis'?'직접 연결 판단이 아직 확정되지 않았습니다':'이 업무의 내용 연결은 검토 전입니다');viewport.append(p);}
    $('graph').hidden=state.list;$('list-view').hidden=!state.list;
    $('view-toggle').textContent=state.list?'지도로 보기':'목록으로 보기';$('view-toggle').setAttribute('aria-pressed',state.list);
    applyZoom();
    $('back-to-list').hidden=!(state.list && state.selected && narrow() && listCard(state.selected));
  }
  const scopeName=()=>state.duty.overview?`${state.department.name} 전체`:state.duty.title;
  function renderBasis() {
    const reference=!!state.focus;
    $('basis-duty').setAttribute('aria-pressed',String(!reference));
    $('basis-reference').setAttribute('aria-pressed',String(reference));
    $('basis-reference').disabled=!reference && !state.selected;
    $('basis-reference').title=reference?'':state.selected?`${state.selected}의 참조 관계 지도로 전환합니다`:'규정을 선택하거나 검색하면 전환할 수 있습니다';
    $('basis-note').textContent=reference
      ?`‘${state.focus}’ 중심: 이 규정이 참조하거나 이 규정을 참조하는 규정(원문 자동 추출)입니다. 업무 추천 목록이 아닙니다. 확인 순서는 현재 업무 기준(${scopeName()})이며, 이 업무에서 판단하지 않은 규정은 ‘순서 미평가’입니다.`
      :`${scopeName()}의 내용검토로 연결된 규정과 확인 순서입니다.`;
    $('priority-label').textContent=reference?'확인 순서(현재 업무 기준)':'확인 순서로 보기';
    $('priority-filter').options[0].textContent=reference?'현재 업무 순서: 전체':'확인 순서: 전체';
    $('duty-context').hidden=!reference;
    $('duty-context').textContent=reference?`지금은 ‘${state.focus}’ 규정 참조 기준으로 보고 있습니다. 아래 선택은 확인 순서의 기준으로만 쓰입니다.`:'';
  }
  function listCard(id) {return [...$('list-view').querySelectorAll('[data-reg]')].find(card=>card.dataset.reg===id);}
  function articleDetail(source, number) {
    const matches=regs.get(source)?.articles.filter(a=>a.article===number) || [];
    return matches.map(a=>`<details><summary>${esc(number)} 전문 확인</summary><pre>${esc(a.body)}</pre><button class="text-button" data-read-source="${esc(source)}" data-read-article="${esc(number)}">규정 전체에서 보기 ↗</button></details>`).join('');
  }
  function evidenceCards(evidence) {
    return evidence.map(e=>`<div class="evidence-card"><div class="citation">${esc(e.source)} ${esc(e.article)}<br>${esc(e.title)}</div><p>${esc(e.quote)}</p><div class="source-label">${esc(e.revision || regs.get(e.source)?.revision)}</div>${articleDetail(e.source,e.article)}</div>`).join('');
  }
  function delegationSection(ref) {
    const meta=D.meta.reviews.delegation_reference;
    if(!ref || !meta) return '';
    const who=r=>r.approvers.length?r.approvers.map(a=>a.role+(a.mark==='○'?'':' '+a.mark)).join(' · '):'표시 없음';
    const remarks=[...new Set(ref.rows.map(r=>r.remark_id).filter(Boolean))];
    const page=ALIO.test(meta.page_url||'')?meta.page_url:'';
    return `<h4>위임전결 참고 <span class="outdated-tag">${esc(meta.revision)} 기준 · 현행 아님</span></h4><p class="match-label ${esc(ref.match)}">${esc(ref.match_label)}</p><p class="detail-description">${esc(ref.note)}</p>${ref.rows.length?`<details class="more-relations"><summary>${ref.match==='related'?'가까운 항목':'별표 1-2 항목'} ${ref.rows.length}개 보기</summary><ul class="delegation-rows">${ref.rows.map(r=>`<li><small>${esc(r.work)} · ${esc(r.unit)}</small>${esc(r.detail)}<span>전결 ${esc(who(r))}${r.drafter?' · 기안 '+esc(r.drafter):''}</span></li>`).join('')}</ul>${remarks.map(k=>`<div class="evidence-card"><div class="citation">표 비고</div><p>${esc(meta.remarks[k])}</p></div>`).join('')}</details>`:''}<p class="source-label">${esc(meta.caveat)}${page?` <a href="${esc(page)}" target="_blank" rel="noopener noreferrer">ALIO 게시 페이지 ↗</a>`:''}</p>`;
  }
  function showDuty() {
    if(state.duty.overview){showDepartmentSummary();return;}
    const d=state.duty,r=d.review;
    document.querySelector('.inspector').scrollTop=0;
    $('detail').innerHTML=`<h3>${esc(d.title)}</h3>${state.department.aggregate?`<p class="source-label">${state.department.division==='해외사무소'?'구분':'담당부서'}: ${esc(dutyOwner().name)} · 산하 ${unit(state.department)} 업무 모음</p>`:''}<p class="detail-description">${esc(r.scope)}</p>${r.status==='stale'?`<div class="notice">원문이 검토 당시와 달라 ${r.stale_links}개 연결을 숨겼습니다. 재검토 후에 다시 표시합니다.</div>`:''}${d.links.length?'<p class="selection-prompt">규정을 선택하면 연결 이유·적용 조건·근거 조문을 확인할 수 있습니다.</p>':`<div class="notice">${r.status==='no_direct_basis'?'관련 내부 규정을 대조했으나 직접 연결할 근거가 부족합니다. 아래에 확인한 관계의 범위를 기록했습니다.':'미검토는 관련 규정이 없다는 뜻이 아닙니다. 검토하지 않은 연결을 추정해 표시하지 않습니다.'}</div>`}${r.searched_sources?.length?`<h4>확인한 관련 규정</h4><p class="detail-description">${r.searched_sources.map(esc).join('<br>')}</p>`:''}${delegationSection(d.delegation)}<h4>검토 범위</h4><p class="detail-description">${esc(r.reviewer || '내용 연결 미작성')}${r.reviewed_at?' · '+esc(r.reviewed_at):''}<br>${(r.gaps||[]).map(esc).join('<br>')}</p><details class="more-relations"><summary>업무분장 원문 확인</summary><div class="evidence-card"><div class="citation">${esc(ownerSource().citation || D.meta.citation)}<br>${esc(dutyOwner().id)} · ${esc(d.number)}번</div><p>${esc(d.text)}</p></div>${(ownerSource().notes||[]).map(n=>`<div class="evidence-card"><div class="citation">같은 구분의 공통 주석</div><p>${esc(n)}</p></div>`).join('')}${ownerSource().counterpart?`<div class="evidence-card"><div class="citation">${esc(ownerSource().counterpart.label)}</div><p>${esc(ownerSource().counterpart.text)}</p></div>`:''}</details><div class="source-label">${esc(D.meta.organization_revision)}<br>부서 단위 분장업무이며 개인별 담당 지정은 아닙니다.</div>${D.meta.notices.length?'<button class="text-button" data-info>시행일 예외 확인 ↗</button>':''}`;
  }
  function showDepartmentSummary() {
    const view=state.duty,c=view.coverage;
    document.querySelector('.inspector').scrollTop=0;
    $('detail').innerHTML=`<h3>${esc(state.department.name)} 전체</h3><p class="detail-description">부서에 속한 모든 업무의 규정 연결을 모았습니다. 여러 업무가 같은 규정을 참조하면 지도에는 하나로 표시합니다.</p><p class="selection-prompt">규정을 선택하면 연결된 담당 팀과 업무, 업무별 적용 조건·근거를 볼 수 있습니다.</p><h4>탐색 범위</h4><p class="detail-description">${c.total}개 업무 중 ${c.linked}개 업무에 검토된 연결이 있습니다.${state.department.aggregate?'<br>'+state.department.children.map(d=>esc(d.name)).join(' · '):''}</p>${c.stale||c.unreviewed?`<div class="notice">재검토 필요 ${c.stale}개 · 미검토 ${c.unreviewed}개 업무가 포함되어 있습니다. 해당 업무에서 제외된 연결을 자동 보충하지 않습니다.</div>`:''}<h4>확인 순서</h4><p class="detail-description">규정의 위치는 연결된 업무별 판단 중 가장 높은 단계를 따릅니다. 한 업무에서 먼저 확인하는 규정이라도 다른 업무에서는 조건부일 수 있습니다.</p><p class="source-label">산하 업무의 AI 내용검토 결과 모음 · 기관 검토 전<br>새로운 부서 소관·적용 의무를 판정한 결과가 아닙니다.</p>`;
  }
  function showOverviewRegulation(id,link,direct,otherCount) {
    const r=regs.get(id);
    $('detail').innerHTML=`<h3>${esc(id)}</h3><p class="revision">${esc(r.revision)}</p><button class="outline-button fulltext-button" data-read-source="${esc(id)}">규정 전문 보기 ↗</button>${officialLinks(r)}${lawAction(id)}<p class="detail-description">${link.team_count}개 담당부서의 ${link.associations.length}개 업무와 연결됩니다.</p><p class="source-label">${esc(link.priority.reason)}</p>${direct.map(e=>`<button class="outline-button reference-action" data-edge-from="${esc(e.from)}" data-edge-to="${esc(e.to)}">${e.from===state.focus?'중심 규정에서 참조한 근거':'중심 규정을 참조하는 근거'} 보기</button>`).join('')}${otherCount?`<button class="primary-button" data-expand="${esc(id)}">연결된 다른 규정 보기 (${otherCount}종) ↗</button>`:''}<h4>연결된 팀·업무와 근거</h4>${link.associations.map(a=>`<details class="overview-association"><summary><span>${esc(a.department_name)}</span><strong>${esc(a.number)}. ${esc(a.duty_title)}</strong></summary>${badge(a.link.priority)}${basisLabel(a.link)?`<p class="relation-basis">관계 구분: ${esc(basisLabel(a.link))}</p>`:''}<p class="detail-description">${esc(a.link.rationale)}</p><div class="condition"><strong>이 업무의 적용 조건</strong><p>${esc(a.link.condition)}</p></div><p class="source-label">${esc(a.review?.reviewer || 'AI 내용검토 · 기관 검토 전')} · ${esc(a.review?.reviewed_at || '')}</p><button class="outline-button reference-action" data-select-duty="${esc(a.duty_id)}">이 업무의 규정 지도로 이동 ↗</button>${evidenceCards(a.link.evidence || [])}</details>`).join('')}`;
  }
  function selectDuty(id) {
    const duty=state.department.duties.find(d=>d.id===id);
    if(!duty)return;
    state.duty=duty;state.focus=null;state.selectedLaw=null;state.selected=null;state.page=0;$('priority-filter').value='all';
    resetZoom();renderDuties();render();showDuty();saveState();
  }
  function revealResults() {
    const title=$('map-title');
    title.focus({preventScroll:true});
    title.scrollIntoView({block:'start'});
  }
  function revealDetail() {if(window.matchMedia('(max-width:1200px)').matches)document.querySelector('.inspector').scrollIntoView({behavior:'smooth',block:'start'});}
  function selectLaw(name, candidateReg) {
    const from=D.law_map.mappings[candidateReg]?.refs[name] ? candidateReg : null;
    state.selected=from;
    state.selectedLaw=name;
    render();
    const visible=new Set([state.graph.center,...state.graph.nodes]);
    lawMap.inspect(name,from,visible,reg=>{
      if (visible.has(reg)) selectRegulation(reg);
      else expand(reg);
    });
    document.querySelector('.inspector').scrollTop=0;
    revealDetail();
  }
  function selectRegulation(id) {state.selectedLaw=null;state.selected=id;showRegulation(id);render();revealDetail();}
  function backToDutyMap() {state.focus=null;state.selectedLaw=null;state.selected=null;state.page=0;$('priority-filter').value='all';resetZoom();render();showDuty();saveState();}
  function showRegulation(id) {
    document.querySelector('.inspector').scrollTop=0;
    const r=regs.get(id), all=adjacent(id), otherCount=new Set(all.map(e=>e.from===id?e.to:e.from)).size;
    const link=state.duty.links.find(x=>x.source===id);
    const direct=state.focus && state.focus!==id?all.filter(e=>e.from===state.focus || e.to===state.focus):[];
    if(state.duty.overview && link){showOverviewRegulation(id,link,direct,otherCount);return;}
    $('detail').innerHTML=`<h3>${esc(id)}</h3><span class="pill">${esc(link?.role || r.category)}</span><div class="revision">${esc(r.revision)}</div><button class="outline-button fulltext-button" data-read-source="${esc(id)}">규정 전문 보기 ↗</button>${officialLinks(r)}${lawAction(id)}${link?`${basisLabel(link)?`<p class="relation-basis">관계 구분: ${esc(basisLabel(link))}</p>`:''}<h4>업무와 연결되는 이유</h4><p class="detail-description">${esc(link.rationale)}</p><div class="condition"><strong>적용 조건</strong><p>${esc(link.condition)}</p></div><details class="more-relations"><summary>${esc(link.priority.label)} · 분류 이유</summary><p class="detail-description">${esc(link.priority.reason)}<br>업무별 읽기 순서이며 법적 효력의 우열을 뜻하지 않습니다.</p></details><div class="source-label">${esc(state.duty.review.reviewer)} · ${esc(state.duty.review.reviewed_at)}</div>`:'<p class="detail-description">선택한 업무와의 내용 연결은 미검토이며 확인 순서는 미평가입니다. 원문에 명시된 참조 관계를 탐색할 수 있습니다.</p>'}${direct.map(e=>`<button class="outline-button reference-action" data-edge-from="${esc(e.from)}" data-edge-to="${esc(e.to)}">${e.from===state.focus?'중심 규정에서 참조한 근거':'중심 규정을 참조하는 근거'} 보기</button>`).join('')}${otherCount?`<button class="primary-button" data-expand="${esc(id)}">연결된 다른 규정 보기 (${otherCount}종) ↗</button>`:'<p class="detail-description">현재 추출 방식으로 확인된 참조가 없습니다. 관계가 없다는 뜻은 아닙니다.</p>'}${link?`<h4>근거 조문</h4>${evidenceCards(link.evidence)}`:''}`;
  }
  function showEdge(e) {
    if(state.selectedLaw){state.selectedLaw=null;render();}
    document.querySelector('.inspector').scrollTop=0;
    const review=e.content_review;
    $('detail').innerHTML=`<div class="detail-kicker">${review?'규정 관계 내용검토':'규정명 참조 자동 추출 · 내용 미검토'}</div><h3>${esc(e.from)}</h3><button class="text-button" data-read-source="${esc(e.from)}">이 규정 전문 보기 ↗</button><p class="detail-description">↓ ${esc(review?.label || '참조합니다')}</p><h3>${esc(e.to)}</h3><button class="text-button" data-read-source="${esc(e.to)}">참조 대상 전문 보기 ↗</button>${!review?`<div class="source-label">참조 원문: ${esc(regs.get(e.from).revision)}<br>참조 대상: ${esc(regs.get(e.to).revision)}</div>`:''}${review?`<p class="detail-description">${esc(review.explanation)}</p><div class="source-label">${esc(review.reviewed_at)} · AI 내용검토, 기관 검토 전</div>${evidenceCards(review.evidence)}`:`<p class="detail-description">원문에 규정명이 명시되어 자동 추출한 참조입니다. 관계의 의미·적용 조건은 아직 내용 검토하지 않았습니다.</p>`}<details class="more-relations" ${review?'':'open'}><summary>자동 추출 참조 ${e.evidence.length}건 확인</summary>${e.evidence.map(v=>`<div class="evidence-card"><div class="citation">${esc(e.from)} ${esc(v.article)}<br>${esc(v.title)}</div><p>${esc(v.quote)}</p><div class="terms">대상: ${esc(e.to)} ${esc(v.target_article || '(규정명 참조)')}</div>${articleDetail(e.from,v.article)}</div>`).join('')}</details><button class="primary-button" data-expand="${esc(e.to)}">참조 대상 주변으로 이동 ↗</button><button class="outline-button" data-reg="${esc(e.from)}">출발 규정 살펴보기</button>`;
    revealDetail();
  }
  function expand(id) {if(!regs.has(id))return;$('priority-filter').value='all';state.focus=id;state.selectedLaw=null;state.selected=id;state.page=0;resetZoom();render();showRegulation(id);saveState();if(window.matchMedia('(max-width:1200px)').matches)document.querySelector('main').scrollIntoView({behavior:'smooth',block:'start'});}
  function fitZoom(both=false) {
    const graph=$('graph'),{width=1100,height=720}=state.canvas||{};
    if(!graph.clientWidth)return null;
    const x=(graph.clientWidth-2)/width;
    return both?Math.min(x,(graph.clientHeight-2)/height):x;
  }
  function readableZoom() {const fit=fitZoom();return fit===null?null:Math.min(1,Math.max(fit,READABLE_ZOOM));}
  function minZoom() {return Math.min(READABLE_ZOOM,fitZoom(true)||READABLE_ZOOM);}
  function applyZoom() {
    if(state.list)return;
    if(state.zoom===null) {const z=readableZoom();if(z===null)return;state.zoom=z;}
    const graph=$('graph'),{width=1100,height=720}=state.canvas||{};
    $('map-svg').style.width=Math.round(width*state.zoom)+'px';
    $('map-svg').style.height=Math.round(height*state.zoom)+'px';
    $('zoom-reset').textContent=Math.round(state.zoom*100)+'%';
    $('zoom-fit').setAttribute('aria-pressed',String(Math.abs(state.zoom-(fitZoom(true)||0))<.005));
    $('zoom-out').disabled=state.zoom<=minZoom()+.001;$('zoom-in').disabled=state.zoom>=MAX_ZOOM-.001;
    $('zoom-note').style.visibility=state.zoom<READABLE_ZOOM-.001?'visible':'hidden';
    if(state.scrollPending) {
      state.scrollPending=false;
      // A regulation-centred map opens on its centre; a duty map opens at the
      // starting node and first column.
      graph.scrollLeft=state.focus && !state.canvas.lawLayout?(width*state.zoom-graph.clientWidth)/2:0;
      graph.scrollTop=state.focus && !state.canvas.lawLayout?(height*state.zoom-graph.clientHeight)/2:0;
    }
  }
  function setZoom(next, anchor) {
    const graph=$('graph');
    if(state.zoom===null)applyZoom();
    const old=state.zoom||1,rect=graph.getBoundingClientRect();
    const ax=anchor?anchor.x-rect.left:graph.clientWidth/2,ay=anchor?anchor.y-rect.top:graph.clientHeight/2;
    const cx=(graph.scrollLeft+ax)/old,cy=(graph.scrollTop+ay)/old;
    state.zoom=Math.min(MAX_ZOOM,Math.max(minZoom(),next));
    applyZoom();
    graph.scrollLeft=cx*state.zoom-ax;graph.scrollTop=cy*state.zoom-ay;
  }
  function resetZoom() {state.zoom=null;state.scrollPending=true;}
  function info() {
    const r=D.meta.reviews;
    $('data-info').innerHTML=`<p class="notice">KOICA의 공식 서비스가 아닌 비공식 개인 제작 프로토타입입니다. 업무·규정 연결은 AI 내용검토이며 기관 검토를 거치지 않았습니다. 규정 원문과 적용 여부는 ALIO 공식 게시 페이지와 소관 부서에서 확인하세요.</p><p>${D.departments.filter(d=>d.division!=='해외사무소').length}개 부서와 해외사무소 · ${D.departments.reduce((n,d)=>n+d.duties.length,0)}개 업무 중 <strong>${r.reviewed_duties}개 업무에 내용 연결</strong>을 작성했습니다. ${r.limited_mapping_duties||0}개 업무에는 특정 행위·관련 원칙·공통 절차의 연결을 제시하며 업무 전체의 직접 근거는 미확정입니다. ${r.evidence_gap_duties||0}개 업무는 연결 판단 미확정, ${r.unreviewed_duties}개 업무는 미검토, ${r.stale_duties}개 업무는 원문 변경으로 재검토가 필요합니다.</p><h4>업무 → 규정: 작성한 내용검토</h4><p>업무분장과 목적·적용범위·관련 조문 전문을 읽고 규정의 역할, 연결 이유, 적용 조건을 작성했습니다. 단어 일치나 유사도 점수로 연결을 생성하지 않습니다. ${esc(r.reviewer)} · ${esc(r.reviewed_at)}. 부분 검토이며 기관의 공식 적용 판정은 아닙니다.</p><h4>규정 → 규정: 두 종류의 근거</h4><p>전체 ${D.relations.length}개 규정명 참조는 본칙에서 자동 추출했습니다. 그중 ${r.reviewed_relations}개 관계에는 조문을 읽고 작성한 관계 설명을 추가했습니다. 자동 추출만 된 관계와 내용검토 관계를 패널에서 구분합니다.</p><h4>무엇부터 확인하나요?</h4><p>먼저 확인: 선택한 업무를 직접 규율하는 기본 규정. 함께 확인: 실행 단계의 절차·기준. 해당할 때: 특정 사업요소나 수행방식의 분기입니다. 이유와 순서를 업무별로 작성했으며, 인용 건수·유사도 점수는 사용하지 않습니다. 조건부 규정도 해당 상황에서는 중요합니다. 규정 중심 화면에서 현재 업무의 판단이 없는 이웃은 순서 미평가입니다.</p>${r.delegation_reference?`<h4>위임전결 참고 (해외사무소)</h4><p>해외사무소 ${r.delegation_reference.referenced_duties}개 업무를 위임전결규정 별표 1-2의 전결권자·기안 주체(본사·사무소)와 대조했습니다. ${Object.entries(r.delegation_reference.match_counts).map(([k,n])=>esc(r.delegation_reference.match_labels[k])+' '+n+'개').join(', ')}. ${esc(r.delegation_reference.policy)} ${esc(r.delegation_reference.caveat)}</p>`:''}<h4>개정 시 재검토</h4><p>업무분장, 근거 규정 파일, 조문 본문의 해시를 검토 당시 값과 비교합니다. 원문이 바뀌면 영향을 받는 연결을 숨기고 재검토 필요로 표시합니다. 빌드는 검토 기록을 자동 갱신하지 않습니다. 규정 동기화 때 읽은 조문과 인용 조문의 본문이 그대로이면 개정 표기만 옮깁니다.</p><details><summary>실제로 읽은 조문 범위</summary>${r.reading_scope.map(s=>`<p><strong>${esc(s.source)}</strong> · ${esc(s.revision)}<br>${s.articles.map(esc).join(', ')}</p>`).join('')}</details><h4>데이터 기준</h4><p>최근 규정 반영일 ${esc(latestData||'기록 없음')}. ALIO 주간 동기화로 바뀐 규정이 저장소에 들어오면 이 사이트도 다시 배포됩니다. 내려받은 HTML은 받은 시점의 스냅샷입니다.</p><h4>범위와 한계</h4><p>${esc(D.meta.limits)}<br>별표 4 부서 업무분장과 별표 5의 해외사무소 업무분장을 기반으로 합니다. 48개 해외사무소는 업무분장이 같아 하나로 묶었습니다. 실시간 조회가 아닌 저장소 스냅샷입니다. 규정마다 ALIO 공식 게시 페이지·원본 파일 링크와 저장소 수집일을 함께 표시하며, 수집일 이후의 개정 여부는 공식 게시 페이지에서 확인할 수 있습니다. 미검토 영역은 업무마다 표시합니다.</p>${D.meta.notices.length?`<h4>업무분장 시행일 예외 — 원문</h4>${D.meta.notices.map(n=>`<p class="notice">${esc(n)}</p>`).join('')}`:''}`;
    $('info-dialog').showModal();
  }
  $('department-search').addEventListener('input',e=>openDepartmentSearch(e.target.value));
  $('department-search').addEventListener('focus',e=>{
    openDepartmentSearch(e.target.value===state.department?.name?'':e.target.value,true);
    e.target.select();
  });
  $('department-search').addEventListener('click',e=>{
    if($('department-results').hidden) openDepartmentSearch(e.target.value===state.department?.name?'':e.target.value,true);
  });
  $('department-search').addEventListener('compositionstart',()=>{departmentComposing=true;});
  $('department-search').addEventListener('compositionend',()=>{departmentComposing=false;});
  $('department-search').addEventListener('keydown',e=>{
    // The Enter used to finish a Korean IME syllable must not choose a department.
    if(e.isComposing || departmentComposing || e.keyCode===229) return;
    if(e.key==='Enter') {e.preventDefault();if(!$('department-results').hidden)commitDepartment(departmentActive);}
    else if(e.key==='Escape') {e.preventDefault();closeDepartmentSearch();}
    else if(e.key==='ArrowDown' || e.key==='ArrowUp') {
      e.preventDefault();
      if($('department-results').hidden) openDepartmentSearch(e.target.value===state.department?.name?'':e.target.value,true);
      else if(departmentResults.length) highlightDepartment(Math.max(0,Math.min(departmentResults.length-1,departmentActive+(e.key==='ArrowDown'?1:-1))),true);
    }
  });
  $('department-results').addEventListener('mousedown',e=>{if(e.target.closest('[role="option"]'))e.preventDefault();});
  $('department-results').addEventListener('click',e=>{const row=e.target.closest('[data-department-index]');if(row)commitDepartment(Number(row.dataset.departmentIndex));});
  document.querySelector('.department-picker').addEventListener('focusout',e=>{if(!e.currentTarget.contains(e.relatedTarget))closeDepartmentSearch();});
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('.department-picker'))closeDepartmentSearch();});
  $('department-overview').addEventListener('click',()=>{
    selectDepartment(state.department.id);
    if(window.matchMedia('(max-width:720px)').matches)revealResults();
  });
  $('duties').addEventListener('click',e=>{
    const b=e.target.closest('[data-duty]');
    if(!b)return;
    selectDuty(b.dataset.duty);
    if(window.matchMedia('(max-width:720px)').matches)revealResults();
  });
  document.addEventListener('click',e=>{
    const b=e.target.closest('button');
    if(b?.dataset.selectDuty){selectDuty(b.dataset.selectDuty);if(narrow())revealResults();}
    else if(b?.dataset.lawReg)lawMap.open('reg',b.dataset.lawReg);
    else if(b?.dataset.expand)expand(b.dataset.expand);
    else if(b?.dataset.reg)selectRegulation(b.dataset.reg);
    else if(b?.dataset.edgeFrom){const edge=D.relations.find(x=>x.from===b.dataset.edgeFrom&&x.to===b.dataset.edgeTo);if(edge)showEdge(edge);}
    else if(b?.hasAttribute('data-info'))info();
    if(!e.target.closest('.reg-search'))$('search-results').hidden=true;
  });
  $('regulation-search').addEventListener('input',e=>{
    const q=e.target.value.trim();if(!q){$('search-results').hidden=true;return;}
    const matches=lawMap.search(q).slice(0,20);
    $('search-results').innerHTML=matches.length?matches.map(({kind,name,label})=>`<button data-search-kind="${kind}" data-search-name="${esc(name)}">${esc(name)}<small>${esc(label)} · ${kind==='reg'?'참조 지도로 이동':'법령 상세로 이동'}</small></button>`).join(''):'<p class="empty">일치하는 이름이 없습니다.</p>';
    $('search-results').hidden=false;
  });
  $('search-results').addEventListener('click',e=>{
    const b=e.target.closest('[data-search-name]');
    if(!b)return;
    $('search-results').hidden=true;$('regulation-search').value='';
    if(b.dataset.searchKind==='reg')expand(b.dataset.searchName);
    else selectLaw(b.dataset.searchName,state.selected || state.focus);
  });
  $('regulation-search').addEventListener('keydown',e=>{if(e.key==='Escape')$('search-results').hidden=true;if(e.key==='ArrowDown'){$('search-results').querySelector('button')?.focus();e.preventDefault();}});
  $('open-laws').addEventListener('click',()=>{
    if (state.selectedLaw) {lawMap.open('law',state.selectedLaw);return;}
    const firstMapped=state.duty.links.find(link=>lawMap.count(link.source));
    lawMap.open('reg',state.selected || state.focus || firstMapped?.source || state.duty.links[0]?.source);
  });
  $('reset').addEventListener('click',backToDutyMap);
  $('basis-duty').addEventListener('click',()=>{if(state.focus)backToDutyMap();});
  $('basis-reference').addEventListener('click',()=>{if(!state.focus && state.selected)expand(state.selected);});
  $('back-to-list').addEventListener('click',()=>{
    const card=listCard(state.selected);
    if(!card){$('list-view').scrollIntoView({behavior:'smooth',block:'start'});return;}
    card.scrollIntoView({behavior:'smooth',block:'center'});
    card.focus({preventScroll:true});
  });
  $('show-laws').addEventListener('change',()=>{resetZoom();render();});
  $('show-reviewed').addEventListener('change',render);
  function applyPriorityFilter() {
    state.selectedLaw=null;state.selected=null;state.page=0;
    render();
    if(state.focus)showRegulation(state.focus);else showDuty();
  }
  $('priority-filter').addEventListener('change',applyPriorityFilter);
  $('clear-priority').addEventListener('click',()=>{
    $('priority-filter').value='all';
    applyPriorityFilter();
    $('priority-filter').focus({preventScroll:true});
  });
  for(const [id,step] of [['previous-neighbors',-1],['next-neighbors',1]]) $(id).addEventListener('click',()=>{state.page+=step;state.selectedLaw=null;state.selected=state.focus;render();showRegulation(state.focus);});
  $('view-toggle').addEventListener('click',()=>{state.viewPref=state.list?'map':'list';render();});
  $('zoom-in').addEventListener('click',()=>setZoom((state.zoom||1)*1.2));
  $('zoom-out').addEventListener('click',()=>setZoom((state.zoom||1)/1.2));
  $('zoom-reset').addEventListener('click',()=>setZoom(readableZoom()||1));
  $('zoom-fit').addEventListener('click',()=>{const z=fitZoom(true);if(z){state.zoom=z;applyZoom();$('graph').scrollLeft=0;$('graph').scrollTop=0;}});
  // Pinch on a trackpad arrives as ctrl+wheel; plain wheel and touch keep scrolling.
  $('graph').addEventListener('wheel',e=>{if(!(e.ctrlKey||e.metaKey))return;e.preventDefault();setZoom((state.zoom||1)*Math.exp(-e.deltaY*.01),{x:e.clientX,y:e.clientY});},{passive:false});
  // Mouse drag pans the scrollable map; touch uses native scrolling.
  let drag=null;
  $('map-svg').addEventListener('pointerdown',e=>{if(e.pointerType!=='mouse'||e.button!==0||e.target.closest('[role=button]'))return;drag={x:e.clientX,y:e.clientY,left:$('graph').scrollLeft,top:$('graph').scrollTop};$('map-svg').setPointerCapture(e.pointerId);});
  $('map-svg').addEventListener('pointermove',e=>{if(drag){$('graph').scrollLeft=drag.left-(e.clientX-drag.x);$('graph').scrollTop=drag.top-(e.clientY-drag.y);}});
  ['pointerup','pointercancel'].forEach(type=>$('map-svg').addEventListener(type,()=>{drag=null;}));
  $('about').addEventListener('click',info);$('close-info').addEventListener('click',()=>$('info-dialog').close());
  $('org-revision').textContent=D.meta.organization_revision;
  // The newest date any regulation text entered the repository.
  const latestData=D.regulations.reduce((latest,r)=>(r.official?.collected_at||'')>latest?r.official.collected_at:latest,'');
  // Only the published single-file build can hand itself over as a download;
  // the development page loads separate files and would not work on its own.
  if(document.querySelector('meta[name="regulation-map-bundle"]') && /^https?:$/.test(location.protocol)) {
    const link=$('download-html');
    link.href=location.pathname;
    link.download=`koica-regulation-map-${latestData||'snapshot'}.html`;
    link.title=`최근 규정 반영 ${latestData||'기록 없음'} 기준 한 파일(약 13MB). 인터넷 없이 열 수 있으며, 이후 개정은 이 사이트에서 다시 받아야 합니다.`;
    link.hidden=false;
  }
  $('review-coverage').textContent=`업무 연결 ${D.meta.reviews.reviewed_duties} · 관련·공통 관계 포함`;
  const defaultDepartment=D.departments.find(d=>d.name==='동남아시아1팀')||D.departments[0];
  // The address is the source of truth: opening, pasting or editing a hash in the
  // same tab re-reads department, duty and regulation. saveState() uses
  // replaceState, which does not fire hashchange, so there is no feedback loop.
  function applyHash() {
    const q=new URLSearchParams(location.hash.slice(1));
    const department=departmentChoices.find(d=>d.id===q.get('department'))||defaultDepartment;
    if($('regulation-reader').open)$('regulation-reader').close();
    if($('law-dialog').open)$('law-dialog').close();
    if($('info-dialog').open)$('info-dialog').close();
    selectDepartment(department.id,q.get('duty'));
    if(regs.has(q.get('regulation')))expand(q.get('regulation'));
  }
  window.addEventListener('hashchange',applyHash);
  window.addEventListener('resize',()=>{if(!state.list && state.zoom!==null)setZoom(state.zoom);});
  applyHash();
})();
