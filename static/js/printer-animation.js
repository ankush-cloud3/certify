// Fade in the problem, solution and steps as they scroll into view.
if('IntersectionObserver' in window){
 const seen=new IntersectionObserver(list=>list.forEach(e=>{
  if(e.isIntersecting){e.target.classList.add('show');seen.unobserve(e.target);}
 }),{threshold:.4});
 document.querySelectorAll('.reveal').forEach(el=>{el.classList.add('wait');seen.observe(el);});
}
(async()=>{
 const canvas=document.querySelector('#printScene'),ctx=canvas.getContext('2d');
 const scene=canvas.parentElement,track=scene.parentElement;
 const motion=matchMedia('(prefers-reduced-motion: reduce)');
 const device=document.getElementById('pressStill'),sheet=document.getElementById('printSample');
 if(!device.complete||!sheet.complete)await new Promise(done=>window.addEventListener('load',done,{once:true}));
 if(!device.naturalWidth||!sheet.naturalWidth){track.classList.add('still');return;}
 const clamp=x=>Math.min(1,Math.max(0,x));
 const ease=x=>{x=clamp(x);return x*x*(3-2*x)};
 const mix=(a,b,t)=>a+(b-a)*t;
 let frame;
 function paint(){
   frame=0;
   const w=scene.clientWidth,h=scene.clientHeight,mobile=w<760;
   const dpr=Math.min(2,devicePixelRatio,2100/w);
   if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
     canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
   }
   ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
   const p=motion.matches?0:clamp(-track.getBoundingClientRect().top/(track.offsetHeight-h));
   const feed=ease(p/.63),lift=ease((p-.56)/.37),end=ease((p-.84)/.15);
   const size=Math.min(w*(mobile?.77:.46),h*(mobile?.46:.76));
   const x=mix(w*(mobile?.50:.731),w/2,ease(p/.55));
   const slot=mix(h*(mobile?.82:.72),h*.42,feed)-lift*h*.48;
   scene.style.setProperty('--intro',1-ease(p/.26));
   scene.style.setProperty('--end',end);
   scene.querySelector('.finish').hidden=end<.05;
   ctx.save();
   ctx.globalAlpha=1-lift;
   ctx.shadowColor='#4b1c2455';ctx.shadowOffsetY=18*dpr;ctx.shadowBlur=30*dpr;
   ctx.drawImage(device,x-size/2,slot-size*1050/device.naturalWidth,size,size*device.naturalHeight/device.naturalWidth);
   ctx.restore();
   const width=mix(size*.615,Math.min(w*(w>=900?.54:.89),h*1.03),lift);
   const height=width*sheet.naturalHeight/sheet.naturalWidth;
   const visible=mix(.21,1,feed),start=1-visible;
   const origin=mix(slot,h*.46-height/2,lift);
   // Project successive horizontal strips along the falling edge of the sheet.
   const y=t=>origin+height*(t-start)*(1-(1-lift)*.18*Math.exp(-5*(t-start)));
   const span=t=>width*(1+.066*(1-lift)*(t-start));
   const bottom=y(1);
   ctx.save();ctx.shadowColor='#3b171957';ctx.shadowBlur=(12+lift*32)*dpr;
   ctx.shadowOffsetY=(8+lift*14)*dpr;ctx.fillStyle='#fff9ea';
   ctx.fillRect(x-width/2,origin,width,bottom-origin);ctx.restore();
   const count=Math.ceil(visible*110);
   for(let i=0;i<count;i++){
     const a=start+visible*i/count,b=start+visible*(i+1)/count;
     ctx.drawImage(sheet,0,a*sheet.height,sheet.width,(b-a)*sheet.height,
        x-span(a)/2,y(a),span(a),y(b)-y(a)+.65);
   }
   const shade=ctx.createLinearGradient(0,origin,0,origin+height*.21);
   shade.addColorStop(0,'rgba(22,12,4,'+.78*(1-lift)+')');
   shade.addColorStop(.32,'rgba(20,10,4,'+.18*(1-lift)+')');shade.addColorStop(1,'transparent');
   ctx.beginPath();ctx.moveTo(x-width/2,origin);ctx.lineTo(x+width/2,origin);
   ctx.lineTo(x+span(1)/2,bottom);ctx.lineTo(x-span(1)/2,bottom);ctx.closePath();
   ctx.fillStyle=shade;ctx.fill();
   const sx=x+width*((p-.67)*6-1);
   const shine=ctx.createLinearGradient(sx,origin,sx+width*.34,origin+height*.15);
   shine.addColorStop(0,'transparent');shine.addColorStop(.5,'#ffffff64');shine.addColorStop(1,'transparent');
   ctx.fillStyle=shine;ctx.fill();
 }
 function queue(){if(!frame)frame=requestAnimationFrame(paint)}
 addEventListener('scroll',queue,{passive:true});addEventListener('resize',queue);
 motion.addEventListener('change',queue);paint();device.hidden=true;
})();
