(async () => {
  const root = document.querySelector('#studio');
  const ai=document.querySelector('#recommend');
  for(const button of [ai]) if(button) button.onclick=async()=>{
    button.disabled=true;
    const note=document.querySelector('#advice');
    note.textContent='Reviewing design…';
    try{
      const body=new URLSearchParams({brief:document.querySelector("#brief").value,
        reference:document.querySelector('#reference')?.checked?'yes':'no'});
      const response=await fetch(button.dataset.url,{body,method:'POST',headers:{'X-CSRF-Token':button.dataset.token}});
      const r=await response.json();
      if(!response.ok) throw Error(r.error);
      if(button===ai){
        const card=document.querySelector('#proposalCard').content.firstElementChild.cloneNode(true);
        card.querySelector('h3').textContent=r.source+' · '+r.name;
        if(root) showFormat(r);
        card.querySelector('p').textContent=r.reason;
        card.querySelector('img').src='data:image/jpeg;base64,'+r.image;
        card.querySelector('small').textContent=r.check.detail;
        card.querySelector('[name=proposal]').value=r.proposal;
        card.querySelector('form').onsubmit=()=>{
          if(root&&!confirm('Replace the design and clear saved and unsaved layers?')) return false;
          dirty=false;
        };
        const format=card.querySelector('.formatOnly');
        if(format) format.onclick=()=>{showFormat(r);$('applyFormat').click();root.scrollIntoView();};
        document.querySelector('#proposalList').prepend(card);
        note.textContent='Preview only. Use the complete design or keep your artwork and try its typography.';
        return;
      }
    }catch(err){note.textContent=err.message;}finally{button.disabled=false;}
  };
  let dirty=false;
  if (!root) return;
  const $ = id => root.querySelector('#'+id);
  const fields = [...root.querySelectorAll('[data-key]')];
  const field = key => fields.find(f => f.dataset.key === key);
  const status = (message, warn=false) => {
    $('review').textContent = message;
    $('review').classList.toggle('warn',warn);
  };
  let layers, selected=0, timer, revision=0, active=field('text');
  let recommendation,defaults;
  function showFormat(r){
    recommendation=r.layers;
    const sample=r.layers.find(l=>l.role==='name')||r.layers[0];
    $('formatSummary').textContent=r.source+' · '+r.reason+' Name: '+sample.font+', '+sample.size+', '+sample.align+', '+sample.color+'.';
  }
  $('suggestFormat').onclick=async()=>{
    const b=$('suggestFormat');
    b.disabled=true;
    $('formatSummary').textContent='Reviewing your typography brief…';
    try{
      const brief=$('formatBrief').value.trim()||document.querySelector('#brief').value;
      const response=await fetch(ai.dataset.url,{method:'POST',headers:{'X-CSRF-Token':ai.dataset.token},
        body:new URLSearchParams({brief,reference:'yes'})});
      const r=await response.json();
      if(!response.ok) throw Error(r.error);
      showFormat(r);
    }catch(err){$('formatSummary').textContent=err.message;}
    finally{b.disabled=false;}
  };
  $('applyFormat').onclick=()=>{
    if(!layers||!recommendation) return;
    record();
    layers.forEach(l=>{
      if(l.kind!=='text') return;
      const example=recommendation.find(o=>o.role&&o.role===l.role)||
        recommendation[l.text?.includes('{name}')?0:1];
      for(const k of ['font','size','spacing','color','align']) l[k]=example[k];
      l.effect='Plain';
    });
    refresh();
  };
  const undo=[], redo=[];
  const current = () => layers[selected];
  const state = () => structuredClone({layers, selected});
  function record(){
    undo.push(state());
    if(undo.length>40) undo.shift();
    redo.length=0;
    dirty=true;
  }
  function restore(from,to){
    if(!from.length) return;
    to.push(state());
    ({layers,selected}=from.pop());
    dirty=true;
    refresh();
  }
  async function request(payload){
    const response = await fetch(root.dataset.url,payload ? {
      method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':root.dataset.token},
      body:JSON.stringify(payload)
    } : {});
    if(!response.headers.get('content-type')?.includes('application/json')) throw Error('Refresh the page and check your sign-in.');
    const data=await response.json();
    if(!response.ok) throw Error(data.error);
    return data;
  }
  function payload(save=false){return {layers,index:Number($('recipient').value),save};}
  const coords=[...root.querySelectorAll('[data-geo]')];
  function syncCoords(){
    coords.forEach(f=>{
      f.value=+(100*current()[f.dataset.geo]).toFixed(2);
      f.disabled=!!current().locked;
    });
  }
  function proof(){
    syncCoords();
    $('fixInk').hidden=true;
    const rev=++revision;
    clearTimeout(timer);
    status('Rendering preview…');
    timer=setTimeout(async()=>{
      try{
        const result=await request(payload());
        if(rev!==revision) return;
        $('proof').src='data:image/jpeg;base64,'+result.image;
        $('fixInk').hidden=!Object.keys(result.fixes).length;
        $('fixInk').onclick=()=>{
          record();
          for(const [i,color] of Object.entries(result.fixes)) layers[i].color=color;
          refresh();
        };
        status(result.check.detail,!result.check.ok);
      }catch(e){if(rev===revision) status(e.message,true);}
    },550);
    $('undo').disabled=!undo.length;
    $('redo').disabled=!redo.length;
  }
  function position(el,l){
    Object.assign(el.style,{left:l.x*100+'%',top:l.y*100+'%',width:l.w*100+'%',height:l.h*100+'%'});
  }
  function select(i){
    selected=i;
    const l=current();
    $('handles').replaceChildren();
    $('layers').replaceChildren();
    layers.forEach((item,j)=>{
      const box=document.createElement('div');
      if(j===i){
        box.className='selected';
        box.append(document.createElement('i'));
      }
      position(box,item);
      box.onpointerdown=e=>drag(e,j);
      $('handles').append(box);
      $('layers').add(new Option((j+1)+' · '+(item.text?.slice(0,26)||item.kind),j));
    });
    syncCoords();
    $('duplicate').disabled=['id','qr'].includes(l.kind);
    $('pin').textContent=l.locked?'Unlock position':'Lock position';
    $('centerX').disabled=!!l.locked;
    $('layers').value=i;
    $('copyFields').hidden=l.kind!=='text';
    fields.forEach(f=>{
      const key=f.dataset.key;
      f.parentElement.hidden=l.kind==='qr'||(l.kind==='image'&&key!=='angle');
      f.value=l[key]??(key==='effect'?'Plain':'');
    });
    $('removeLayer').disabled=l.kind==='id';
    $('addQR').disabled=layers.some(x=>x.kind==='qr');
    $('frontLayer').disabled=i===layers.length-1;
    $('backLayer').disabled=i===0;
  }
  function refresh(){select(selected);proof();}
  const clamp=(v,min,max)=>Math.max(min,Math.min(v,max));
  function drag(e,i){
    e.preventDefault();
    if(!e.isPrimary) return;
    const resize=e.target.tagName==='I';
    select(i);
    if(current().locked) return;
    const holder=$('handles'), box=holder.children[i], rect=holder.getBoundingClientRect();
    const l=current(), start={...l};
    holder.setPointerCapture(e.pointerId);
    let moved=false;
    holder.onpointermove=ev=>{
      if(!moved){record();moved=true;holder.classList.add('dragging');}
      const dx=(ev.clientX-e.clientX)/rect.width,dy=(ev.clientY-e.clientY)/rect.height;
      if(resize){
        l.w=clamp(start.w+dx,.02,1-start.x);
        l.h=clamp(start.h+dy,.02,1-start.y);
      }else{
        l.x=clamp(start.x+dx,0,1-l.w);
        l.y=clamp(start.y+dy,0,1-l.h);
        if(Math.abs(l.x+l.w/2-.5)<.009) l.x=(1-l.w)/2;
        if(Math.abs(l.y+l.h/2-.5)<.009) l.y=(1-l.h)/2;
      }
      position(box,l);
    };
    holder.onlostpointercapture=()=>{
      holder.onpointermove=null;
      holder.classList.remove('dragging');
      if(moved) proof();
    };
  }
  try{
    const data=await request();
    layers=data.layers;
    const prefs=$('formatAdvice').dataset;
    const size=prefs.font==='Script'?64:52;
    defaults=structuredClone(data.auto);
    defaults[0].font=prefs.font;
    defaults[0].size=size;
    defaults[1].font=prefs.body;
    defaults[1].size=19;
    showFormat({source:'Instant suggestion',layers:defaults,
      reason:prefs.font+' at '+size+' for the name, '+prefs.body+' at 19 for the citation. Keep the name dominant and use '+defaults[0].color+' for contrast.'});
    data.fonts.forEach(f=>field('font').add(new Option(f,f)));
    data.names.forEach((n,i)=>$('recipient').add(new Option(n,i)));
    if(data.names.length) $('recipient').value='0';
    $('recipient').onchange=proof;
    $('layers').onchange=e=>select(Number(e.target.value));
    fields.forEach(f=>{
      if(f.tagName==='TEXTAREA') f.onfocus=()=>active=f;
      f.oninput=()=>{
        record();
        current()[f.dataset.key]=f.type==='number'?Number(f.value):f.value;
        if(f.dataset.key==='text') $('layers').options[selected].textContent=(selected+1)+' · '+f.value.slice(0,26);
        proof();
      };
    });
    root.querySelectorAll('[data-field]').forEach(b=>b.onclick=()=>{
      active.setRangeText('{'+b.dataset.field+'}',active.selectionStart,active.selectionEnd,'end');
      active.focus(); active.oninput();
    });
    $('undo').onclick=()=>restore(undo,redo);
    $('redo').onclick=()=>restore(redo,undo);
    $('clean').onclick=()=>{
      $('handles').hidden=!$('handles').hidden;
      $('clean').textContent=$('handles').hidden?'Show guides':'Hide guides';
    };
    function replace(items){
      record(); layers=structuredClone(items);selected=0;refresh();
    }
    root.querySelectorAll('[data-preset]').forEach(button=>button.onclick=()=>{
      record();
      layers.forEach(l=>{
        if(l.kind!=='text') return;
        const name=l.role==='name'||l.text?.trim()==='{name}';
        if(name){
          l.font=button.dataset.name;
          l.size=l.font==='Script'?68:51;
        }else if(!l.role||['body','intro','details'].includes(l.role)){
          l.font=button.dataset.body;
          l.spacing=1.25;
          l.size=l.font==='Classic'?21:18;
        }else if(l.role==='event'){
          l.font=button.dataset.body+' bold';
        }
        if(l.role==='heading') l.font=['Atlas','Meridian'].includes(button.dataset.preset)?'Modern bold':'Classic';
        if(l.role==='event'||name||l.role==='body'||!l.role) l.color=data.auto[name||l.role==='event'?0:1].color;
      });
      refresh();
    });
    coords.forEach(f=>f.onchange=()=>{
      record();
      const k=f.dataset.geo,l=current(),dim=k==='w'||k==='h';
      l[k]=clamp(Number(f.value)/100,dim ? .02 : 0,1-l[{x:'w',y:'h',w:'x',h:'y'}[k]]);
      refresh();
    });
    $('duplicate').onclick=()=>{
      const l=structuredClone(current());
      l.y=Math.min(1-l.h,l.y+.055);
      delete l.role;
      l.locked=false;
      add(l);
    };
    $('pin').onclick=()=>{record();current().locked=!current().locked;refresh();};
    $('centerX').onclick=()=>{record();current().x=(1-current().w)/2;refresh();};
    $('resetType').onclick=()=>{
      record();
      layers.forEach(l=>{
        const original=data.auto.find(o=>o.role&&o.role===l.role);
        if(!original||l.kind!=='text') return;
        for(const key of ['color','font','spacing','align','size']) l[key]=original[key];
        l.effect='Plain';
      });
      refresh();
    };
    $('autoLayout').onclick=()=>replace(data.auto);
    function add(item){
      if(layers.length>=24) return status('Maximum of 24 layers.',true);
      record();selected=layers.push(item)-1;refresh();
    }
    $('addText').onclick=()=>add({...data.auto[1],text:'New text',winner:'',x:.25,y:.22,w:.5,h:.1});
    $('addQR').onclick=()=>add({...data.auto[3]});
    $('removeLayer').onclick=()=>{record();layers.splice(selected,1);selected=Math.max(0,selected-1);refresh();};
    function move(delta){
      record();
      const [l]=layers.splice(selected,1);
      selected+=delta;layers.splice(selected,0,l);refresh();
    }
    $('frontLayer').onclick=()=>move(1);
    $('backLayer').onclick=()=>move(-1);
    $('addImage').onclick=()=>$('picture').click();
    $('picture').onchange=async e=>{
      const file=e.target.files[0];e.target.value='';
      if(!file) return;
      try{
        if(!['image/jpeg','image/png'].includes(file.type)) throw Error('Use PNG or JPEG.');
        const img=await createImageBitmap(file);
        const canvas=document.createElement('canvas');
        const ratio=Math.min(1,1200/Math.max(img.width,img.height));
        canvas.width=Math.max(1,Math.round(img.width*ratio));canvas.height=Math.max(1,Math.round(img.height*ratio));
        canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
        img.close();
        const src=canvas.toDataURL();
        if(src.length>2000000) throw Error('Choose a smaller image.');
        add({kind:'image',x:.4,y:.7,w:.2,h:.15,angle:0,src});
      }catch(err){status(err.message,true);}
    };
    $('exportLayout').onclick=()=>{
      const link=document.createElement('a');
      link.download='certificate-template.json';
      link.href=URL.createObjectURL(new Blob([JSON.stringify(layers)],{type:'application/json'}));
      link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    };
    $('importLayout').onclick=()=>$('templateFile').click();
    $('templateFile').onchange=async e=>{
      const file=e.target.files[0];e.target.value='';
      if(!file) return;
      try{
        if(file.size>8000000) throw Error('Template exceeds 8 MB.');
        const items=JSON.parse(await file.text());
        await request({...payload(),layers:items});
        replace(items);
      }catch(err){status(err.message,true);}
    };
    $('storeLayout').onclick=async()=>{
      $('storeLayout').disabled=true;
      const snapshot=JSON.stringify(layers);
      try{
        await request(payload(true));
        if(snapshot===JSON.stringify(layers)){
          dirty=false;
          location.hash='placement';location.reload();
        }else status('Newer edits are still unsaved.',true);
      }catch(e){status(e.message,true);}
      finally{$('storeLayout').disabled=false;}
    };
    window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
    refresh();
  }catch(e){status(e.message,true);}
})();
