"use strict";
const el = id => document.getElementById(id);
const model = JSON.parse(el("payload").textContent);
const canvas = el("canvas");
const gl = canvas.getContext("webgl2", {antialias:true});
const groups = [...new Set(model.parts.map(item => item.node))];
const labels = {
  timeline:["Timed motion","時間指定の動作"], footprint:["Floor contact · X ↑","接地と支持領域　X ↑"],
  mass:["Mass center","重心投影"], pressure:["Pressure estimate","推定圧力中心"],
  margin:["Margin","余裕"], drift:["Foot drift","接地中のずれ"],
  estimate:["Point-mass estimate on level ground. Pressure excludes the two endpoints.","圧力中心は水平床での質点近似。両端のフレームは計算対象外です。"],
  heading:["Assembly inspection","組み付け確認"],
  pose:["Motion from rest","基準姿勢からの動作"],
  play:["Play","再生"], pause:["Stop","停止"], all:["All groups","すべての部品"],
  group:["Rigid group","可動グループ"], solo:["Isolate","単独表示"], pin:["Click a part to show its pivot in orange.","部品をクリックすると、支点がオレンジ色で表示されます。"],
  section:["Section view","断面の確認"], clip:["Clipping only affects this view. Orange surfaces face inward.","表示だけを切り取ります。オレンジ色は面の裏側です。"],
  off:["No cut","切断なし"], x:["Across length · X","前後方向 · X"], y:["Across width · Y","左右方向 · Y"], z:["Across height · Z","上下方向 · Z"],
  hint:["Drag to rotate   ·   Shift + drag to pan   ·   Scroll to zoom","ドラッグで回転　 Shift ＋ ドラッグで移動　 ホイールで拡大"],
  iso:["Overview","斜め"], front:["Front","正面"], left:["Left","左"], back:["Rear","背面"], right:["Right","右"], top:["Top","上面"],
  zoomIn:["Zoom in","拡大"], zoomOut:["Zoom out","縮小"], frame:["Pose step","動作の段階"], depth:["Cut depth","切断位置"],
  ok:["No issues at this step","この姿勢で問題の検出なし"], fail:["Check highlighted groups","強調部品を確認"],
  note:["Checks cover the saved geometry and sampled positions. Only listed attachments are tested for separation.","保存した形状と離散姿勢で検査しています。離れすぎの検査は指定した接続部が対象です。"],
  still:["Checked the saved geometry at rest.","基準姿勢の保存形状を検査しています。"],
  offline:["WebGL 2 is unavailable. Showing a still render.","WebGL 2 が利用できないため静止画を表示しています。"],
  support:["Root offset","接地補正"], conflict:["Overlap","めり込み"], gap:["Gap","すき間"], shape:["Shell","形状"],
  explode:["Exploded view","分解表示"], restore:["Reset","戻す"],
  spacing:["Display offsets only. Gaps and warnings describe the assembled pose.","表示だけを離しています。隙間と警告は組み付けた姿勢の値です。"],
  unmounted:["No path to anchor","基準部品に未接続"],
  mates:["Interface gaps · mm","接続部のすき間 · mm"]
};
const cameras = {iso:[39,16],front:[0,0],left:[90,0],back:[180,0],right:[-90,0],top:[0,90]};
let lang=model.lang, frame=model.rest, pose=0, step=0, solo=false, focus=-1, mode="iso", timer=0;
let az=39, elevation=16, zoom=1, pan=[0,0], center=[0,0,0], spans=[1,1], radius=1, lo, hi;
const text = key => labels[key==="pose" && model.bounds?"timeline":key][lang==="ja"?1:0];
const fmt = x => x.toLocaleString("en-US");
const selected = () => focus<0 ? null : model.nodes[focus];
const value = () => model.poses[pose]?.frames[step] || model.rest;
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const add = (a,b) => a.map((v,i)=>v+b[i]);
const sub = (a,b) => a.map((v,i)=>v-b[i]);
const scale = (v,k) => v.map(x=>x*k);
const radians = x => x*Math.PI/180;
function axes(){
  const a=radians(az),e=radians(elevation);
  const x=Math.cos(a),z=-Math.sin(a),c=Math.cos(e),s=Math.sin(e);
  return [[z,0,-x],[-x*s,c,-z*s],[x*c,s,z*c]];
}
function fill(select,items){
  select.replaceChildren(...items.map(([key,name])=>new Option(name,key)));
}
function language(){
  document.documentElement.lang=lang;
  el("lang").textContent=lang==="ja"?"EN":"日本語";
  document.querySelectorAll("[data-t]").forEach(node=>node.textContent=text(node.dataset.t));
  el("stats").textContent=lang==="ja"
    ? groups.length+" グループ　/　"+fmt(model.triangles)+" 三角形"
    : groups.length+" groups  /  "+fmt(model.triangles)+" triangles";
  for (const [key,label] of [["plus","zoomIn"],["minus","zoomOut"],["time","frame"],["cut","depth"],["canvas","heading"]]){
    el(key).setAttribute("aria-label",text(label));
  }
  for(const button of el("cameras").children) button.textContent=text(button.dataset.view);
  const plane=el("plane").value||"off";
  fill(el("plane"),["off","x","y","z"].map(key=>[key,text(key)]));
  el("plane").value=plane;
  fill(el("group"),[[-1,text("all")],...groups.map(i=>[i,model.nodes[i]])]);
  el("group").value=focus;
  el("play").textContent=text(timer?"pause":"play");
}
let floorScale;
function footprint(row){
  el("support").hidden=!row;
  if(!row)return;
  const svg=el("floor");
  svg.replaceChildren();
  if(!floorScale){
    const u=[Infinity,-Infinity],v=[Infinity,-Infinity];
    for(const sample of model.poses[pose].frames){
      for(const [x,y] of sample.balance.hull_cm){
        u[0]=Math.min(u[0],x);u[1]=Math.max(u[1],x);
        v[0]=Math.min(v[0],y);v[1]=Math.max(v[1],y);
      }
    }
    const k=Math.min(112/Math.max(.001,u[1]-u[0]),236/Math.max(.001,v[1]-v[0]));
    floorScale=([x,y])=>[130+k*(y-(v[0]+v[1])/2),68-k*(x-(u[0]+u[1])/2)];
  }
  function plot(name,attrs){
    const node=document.createElementNS("http://www.w3.org/2000/svg",name);
    for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);
    svg.append(node);
  }
  const shape=(path,fill,stroke)=>plot("polygon",{points:path.map(p=>floorScale(p).join(",")).join(" "),fill,stroke});
  shape(row.hull_cm,"#d8e8e4","#568f86");
  for(const patch of Object.values(row.patches_cm))shape(patch,"#a1cfc3","#235b51");
  if(row.pressure){
    const [x,y]=floorScale(row.pressure.xy_cm);
    plot("rect",{x:x-5,y:y-5,width:10,height:10,fill:"#176b9c"});
  }
  const [cx,cy]=floorScale(row.center_cm);
  plot("circle",{cx,cy,r:3.8,fill:"#a54323",stroke:"white"});
  const pressure=row.pressure?row.pressure.margin_cm.toFixed(2):"—";
  el("supportValues").textContent=[
    row.contacts.join(" + "),
    text("margin")+"   "+row.margin_cm.toFixed(2)+" / "+pressure+" cm",
    text("drift")+"   "+Math.max(...Object.values(row.drift_mm)).toFixed(3)+" mm"
  ].join("\n");
}
function messages(){
  footprint(frame.balance);
  const bad=new Set(model.issues);
  const lines=model.issues.map(n=>text("shape")+"  "+n);
  for(const [a,b,volume] of frame.overlaps_mm3){
    bad.add(a); bad.add(b);
    lines.push(text("conflict")+"  "+a+" / "+b+"  "+volume+" mm³");
  }
  for(const n of frame.unmounted||[]){
    bad.add(n);
    lines.push(text("unmounted")+"  "+n);
  }
  for(const {pair,gap_mm} of frame.detached){
    pair.forEach(n=>bad.add(n));
    lines.push(text("gap")+"  "+pair.join(" / ")+"  "+gap_mm+" mm");
  }
  el("status").classList.toggle("bad",bad.size>0);
  el("status").textContent=text(bad.size?"fail":"ok");
  el("details").textContent=lines.join("　")||text(model.poses.length?"note":"still");
  const gauges=model.sleeves.map(n=>n+"   "+frame.travel_cm[n].toFixed(2)+" cm");
  if(frame.root_lift_cm!==undefined) gauges.push(text("support")+"   "+frame.root_lift_cm.toFixed(2)+" cm");
  el("travel").hidden=!gauges.length;
  el("travel").textContent=gauges.join("\n");
  const limit=model.limits[selected()];
  el("range").textContent=limit?limit.range.join(" … ")+(limit.type==="hinge"?"°":" cm"):"";
  const gaps=[];
  model.links.forEach(([a,b],i)=>{
    if(a===selected()||b===selected()) gaps.push((a===selected()?b:a)+"   "+frame.gaps_mm[i].toFixed(3));
  });
  el("gaps").hidden=!gaps.length;
  el("gaps").textContent=[text("mates"),...gaps].join("\n");
  return bad;
}

const vertex=`#version 300 es
layout(location=0) in vec3 pos;
layout(location=1) in vec3 normal;
uniform mat4 world;
uniform vec3 center,right,up,eye,extent;
uniform vec2 shift;
out vec3 normalWS;
out vec3 pointWS;
void main(){
  pointWS=(world*vec4(pos,1.)).xyz;
  vec3 p=pointWS-center;
  vec3 view=vec3(dot(right,p),dot(up,p),-dot(eye,p))*extent;
  gl_Position=vec4(view.xy+shift,view.z,1.);
  normalWS=mat3(world)*normal;
}`;
const fragment=`#version 300 es
precision highp float;
in vec3 normalWS;
in vec3 pointWS;
uniform vec3 eye,right,up,base,glow,pick;
uniform vec4 plane;
uniform float metal,rough,tint;
out vec4 color;
void main(){
  if(dot(pointWS,plane.xyz)>plane.w) discard;
  if(any(greaterThan(pick,vec3(0.)))){color=vec4(pick,1.);return;}
  vec3 n=normalize(normalWS);
  vec3 h=normalize(eye*.53-right*.55+up*.75+vec3(0.,.65,0.));
  vec3 r=reflect(-eye,n);
  float sky=.5+.5*n.y;
  float fill=max(0.,dot(n,normalize(eye+right*.9)));
  float light=.17+.31*sky+.55*max(0.,dot(n,h))+.15*fill;
  float rim=pow(max(0.,1.-abs(dot(n,eye))),3.);
  float strip=pow(max(0.,dot(r,h)),mix(120.,7.,rough));
  float edge=pow(max(0.,dot(r,normalize(right+up*.7-eye*.5))),12.);
  vec3 f0=mix(vec3(.045),base,metal);
  vec3 rgb=base*light*(1.-.5*metal)+glow+f0*(strip*1.6+edge+.26*metal*sky)+rim*vec3(.035,.052,.069);
  rgb=mix(rgb,vec3(.00,.56,.4)*light,tint>0.?tint:0.);
  if(tint<0.) rgb=mix(rgb,vec3(1.,.04,.015),.72);
  if(!gl_FrontFacing) rgb=vec3(.96,.27,.05)*(.45+.55*abs(dot(n,h)));
  color=vec4(pow(max(rgb,vec3(0.)),vec3(1./2.2)),1.);
}`;
function shader(type,source){
  const s=gl.createShader(type);
  gl.shaderSource(s,source);
  gl.compileShader(s);
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
  return s;
}
const uniforms={};
function setup(){
  const p=gl.createProgram();
  gl.attachShader(p,shader(gl.VERTEX_SHADER,vertex));
  gl.attachShader(p,shader(gl.FRAGMENT_SHADER,fragment));
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
  gl.useProgram(p);
  for(const name of "world center eye up right extent shift base glow plane metal rough tint pick".split(" ")){
    uniforms[name]=gl.getUniformLocation(p,name);
  }
  const bytes=Uint8Array.from(atob(model.binary),c=>c.charCodeAt(0));
  model.binary=null;
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.enableVertexAttribArray(1);
  gl.enable(gl.DEPTH_TEST);
  gl.disable(gl.DITHER);
  for(const p of model.parts) p.xyz=new Float32Array(bytes.buffer,p.start,p.vertices*6);
}
// Keep layout offsets separate from the sampled poses, checks and GLB.
const offsets=new Map();
let spread=0;
function arrangement(){
  const bounds=new Map();
  for(const part of model.parts){
    if(!bounds.has(part.node))bounds.set(part.node,[[Infinity,Infinity,Infinity],[-Infinity,-Infinity,-Infinity]]);
    const [a,b]=bounds.get(part.node);
    for(let j=0;j<part.xyz.length;j+=6)for(let i=0;i<3;i++){
      const value=part.xyz[j+i];
      a[i]=Math.min(a[i],value);b[i]=Math.max(b[i],value);
    }
  }
  const origin=scale(add(lo,hi),.5);
  for(const [node,[a,b]] of bounds){
    const p=add(scale(add(a,b),.5),model.rest.matrices[node].slice(12,15));
    const delta=sub(p,origin);
    // Expand the spacing between nearby centers as well as distant groups.
    const distance=Math.hypot(...delta);
    offsets.set(node,scale(delta,distance>0?1+radius*.13/distance:0));
  }
}
function displayed(node){
  const m=frame.matrices[node];
  if(!spread||solo)return m;
  const v=offsets.get(node),shifted=m.slice();
  for(let k=0;k<3;k++)shifted[12+k]+=spread*v[k];
  return shifted;
}
function visible(item){return !solo||focus===item.node}
function fit(){
  // Fit to the actual vertices. A long thin part seen end-on should fill the viewport.
  const [right,up,eye]=axes();
  lo=[Infinity,Infinity,Infinity];
  hi=lo.map(v=>-v);
  let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
  for(const p of model.parts){
    if(!visible(p)) continue;
    const m=displayed(p.node),v=p.xyz;
    for(let j=0;j<v.length;j+=6){
      const a=v[j],b=v[j+1],c=v[j+2];
      const x=m[0]*a+m[4]*b+m[8]*c+m[12];
      const y=m[1]*a+m[5]*b+m[9]*c+m[13];
      const z=m[2]*a+m[6]*b+m[10]*c+m[14];
      lo[0]=Math.min(lo[0],x);hi[0]=Math.max(hi[0],x);
      lo[1]=Math.min(lo[1],y);hi[1]=Math.max(hi[1],y);
      lo[2]=Math.min(lo[2],z);hi[2]=Math.max(hi[2],z);
      const u=x*right[0]+z*right[2],v2=x*up[0]+y*up[1]+z*up[2];
      xmin=Math.min(u,xmin);xmax=Math.max(u,xmax);
      ymin=Math.min(v2,ymin);ymax=Math.max(v2,ymax);
    }
  }
  if(model.bounds&&!solo&&!spread){
    [lo,hi]=model.bounds;
    for(let i=0;i<8;i++){
      const p=[0,1,2].map(j=>i&(1<<j)?hi[j]:lo[j]);
      const u=dot(p,right),v=dot(p,up);
      xmin=Math.min(u,xmin);xmax=Math.max(u,xmax);
      ymin=Math.min(v,ymin);ymax=Math.max(v,ymax);
    }
  }
  spans=[xmax-xmin,ymax-ymin];
  radius=Math.hypot(...sub(hi,lo));
  center=add(add(scale(right,(xmin+xmax)/2),scale(up,(ymin+ymax)/2)),
             scale(eye,dot(scale(add(lo,hi),.5),eye)));
  pan=[0,0]; zoom=1;
}
function draw(picking=false){
  const w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h) return;
  const dpr=Math.min(devicePixelRatio||1,2);
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  }
  gl.viewport(0,0,canvas.width,canvas.height);
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  const [right,up,eye]=axes();
  const s=zoom*Math.min((w-64)/spans[0],(h-148)/spans[1]);
  const u=uniforms,shift=[pan[0]*2/w,-pan[1]*2/h];
  gl.uniform3fv(u.center,center);
  gl.uniform3fv(u.right,right);
  gl.uniform3fv(u.up,up);
  gl.uniform3fv(u.eye,eye);
  gl.uniform3f(u.extent,2*s/w,2*s/h,1/(4*radius));
  gl.uniform2fv(u.shift,shift);
  const plane=[0,0,0,1],dir=el("plane").value;
  if(dir!=="off"){
    const k={x:0,y:2,z:1}[dir],sign=k===2?-1:1,t=Number(el("cut").value)/100;
    plane[k]=sign;
    plane[3]=sign>0?lo[k]+t*(hi[k]-lo[k]):-hi[k]+t*(hi[k]-lo[k]);
    gl.disable(gl.CULL_FACE);
  }else gl.enable(gl.CULL_FACE);
  gl.uniform4fv(u.plane,plane);
  const bad=messages();
  for(const part of model.parts){
    if(!visible(part)) continue;
    gl.uniformMatrix4fv(u.world,false,displayed(part.node));
    gl.uniform3fv(u.base,part.rgb);
    gl.uniform3fv(u.glow,part.emission);
    gl.uniform1f(u.metal,part.metal);
    gl.uniform1f(u.rough,part.rough);
    const issue=bad.has(model.nodes[part.node]);
    const id=picking?part.node+1:0;
    gl.uniform3f(u.pick,(id&255)/255,((id>>8)&255)/255,((id>>16)&255)/255);
    gl.uniform1f(u.tint,issue?-1:(!solo&&focus===part.node ? .45 : 0));
    gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,part.start);
    gl.vertexAttribPointer(1,3,gl.FLOAT,false,24,part.start+12);
    gl.drawElements(gl.TRIANGLES,part.count,gl.UNSIGNED_INT,part.start+24*part.vertices);
  }
  const mark=el("pivot");
  mark.hidden=focus<0;
  const guide=el("guide");
  guide.style.display=focus>=0&&spread&&!solo?"block":"none";
  if(focus>=0){
    const point=sub(displayed(focus).slice(12,15),center);
    const x=w/2+dot(right,point)*s+pan[0],y=h/2-dot(up,point)*s+pan[1];
    mark.style.left=x+"px";mark.style.top=y+"px";
    if(spread&&!solo){
      const delta=scale(offsets.get(focus),spread);
      const a=x-dot(right,delta)*s,b=y+dot(up,delta)*s;
      const [line,circle]=guide.children;
      line.setAttribute("x1",a);line.setAttribute("y1",b);
      line.setAttribute("x2",x);line.setAttribute("y2",y);
      circle.setAttribute("cx",a);circle.setAttribute("cy",b);
    }
  }
}
function pickPart(event){
  const box=canvas.getBoundingClientRect();
  const x=Math.floor((event.clientX-box.left)*canvas.width/box.width);
  const y=canvas.height-1-Math.floor((event.clientY-box.top)*canvas.height/box.height);
  const pixel=new Uint8Array(4);
  draw(true);
  gl.readPixels(x,y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
  const id=pixel[0]+256*pixel[1]+65536*pixel[2]-1;
  el("group").value=groups.includes(id)?id:-1;
  el("group").onchange();
}
function choose(key){
  mode=key;
  if(key) [az,elevation]=cameras[key];
  for(const node of el("cameras").children) node.classList.toggle("active",node.dataset.view===key);
  if(key){fit();draw()}
}
function stop(){
  clearInterval(timer);
  timer=0;el("play").textContent=text("play");
}
function go(index){
  const last=model.poses[pose].frames.length-1;
  step=index;frame=value();
  el("time").value=step;
  el("progress").textContent=step+" / "+last;
  if(solo) fit();
  draw();
}
function isolate(state){
  solo=state;
  el("explode").disabled=solo;
  el("spacing").hidden=solo||!spread;
  el("solo").classList.toggle("on",state);
  el("solo").setAttribute("aria-pressed",String(state));
  fit();draw();
}
function trials(){
  const box=el("trials");
  box.replaceChildren();
  model.poses.forEach((p,i)=>{
    if(p.joint!==selected())return;
    const b=document.createElement("button");
    b.textContent=p.name.slice(p.joint.length);
    b.onclick=()=>{stop();el("pose").value=pose=i;go(0);el("play").click()};
    box.append(b);
  });
  box.hidden=!box.childElementCount;
}
function magnify(k){
  zoom=Math.max(.2,Math.min(20,zoom*k));
  draw();
}
function interactions(){
  el("plus").onclick=()=>magnify(1.2);
  el("minus").onclick=()=>magnify(1/1.2);
  canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.001))};
  let drag;
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    drag=[e.clientX,e.clientY,az,elevation,pan[0],pan[1],e.shiftKey||e.button===2];
  };
  canvas.oncontextmenu=e=>e.preventDefault();
  canvas.onpointermove=e=>{
    if(!drag||!canvas.hasPointerCapture(e.pointerId)) return;
    const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
    if(drag[6]) pan=[drag[4]+dx,drag[5]+dy];
    else{
      az=drag[2]-.4*dx;
      elevation=Math.max(-90,Math.min(90,drag[3]+.4*dy));
      if(mode) choose(null);
    }
    draw();
  };
  canvas.onlostpointercapture=()=>drag=null;
  canvas.onpointerup=e=>{
    if(groups.length>1&&drag&&!drag[6]&&Math.hypot(e.clientX-drag[0],e.clientY-drag[1])<4) pickPart(e);
  };
  el("pose").onchange=()=>{stop();pose=Number(el("pose").value);go(0)};
  el("time").oninput=()=>{stop();go(Number(el("time").value))};
  el("play").onclick=()=>{
    if(timer){stop();return}
    const end=model.poses[pose].frames.length-1;
    if(step===end) go(0);
    el("play").textContent=text("pause");
    const rate=model.poses[pose].fps,from=step,start=performance.now();
    timer=setInterval(()=>{
      const next=rate?Math.floor((performance.now()-start)*rate/1000)+from:step+1;
      if(next>step)go(Math.min(next,end));
      if(step===end)stop();
    },rate?1000/rate:Math.max(36,1500/end));
  };
  el("explode").oninput=()=>{
    spread=Number(el("explode").value)/100;
    el("spread").textContent=el("explode").value+"%";
    el("restore").disabled=!spread;
    el("spacing").hidden=solo||!spread;
    fit();draw();
  };
  el("restore").onclick=()=>{el("explode").value=0;el("explode").oninput()};
  el("solo").onclick=()=>isolate(!solo);
  el("group").onchange=()=>{
    focus=Number(el("group").value);
    el("solo").disabled=focus<0;
    trials();
    if(solo) isolate(focus>=0); else draw();
  };
  el("plane").onchange=()=>{
    el("sliceRow").hidden=el("plane").value==="off";
    el("percent").textContent=el("cut").value+"%";draw();
  };
  el("cut").oninput=el("plane").onchange;
  new ResizeObserver(()=>draw()).observe(canvas);
}
function still(){
  stop();
  for(const selector of ["#motion","#cameras",".tools","#pick","#slice","#hint","#canvas","#pivot"])
    document.querySelector(selector).hidden=true;
  el("poster").src="data:image/png;base64,"+model.preview;
  el("poster").hidden=el("unsupported").hidden=false;
  el("guide").style.display="none";
  frame=model.rest;messages();
}
function start(){
  document.title=model.title+" · ForgeMesh";
  el("title").textContent=model.title;
  for(const key in cameras){
    const button=document.createElement("button");
    button.dataset.view=key;
    button.onclick=()=>choose(key);
    el("cameras").append(button);
  }
  language();
  el("lang").onclick=()=>{
    lang=lang==="en"?"ja":"en";
    language();messages();
  };
  if(!gl){still();return}
  setup();
  el("pick").hidden=groups.length===1;
  el("solo").disabled=true;
  if(model.poses.length){
    el("motion").hidden=false;
    fill(el("pose"),model.poses.map((p,i)=>[i,p.name]));
    el("time").max=model.poses[0].frames.length-1;
    el("progress").textContent="0 / "+el("time").max;
  }
  choose(mode);
  if(groups.length>1)arrangement();
  interactions();
  canvas.addEventListener("webglcontextlost",still);
}
start();
