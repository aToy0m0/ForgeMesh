"use strict";
const $ = id=>document.getElementById(id);
const pack = JSON.parse($("payload").textContent);
const {doc,tiles,presets} = pack;
const materials = doc.materials;
const primitives = doc.meshes[0].primitives;
const names = materials.map(m=>m.name);
const decode = str=>Uint8Array.from(atob(str), c=>c.charCodeAt(0));
const bytes = decode(pack.raw);
const styles = structuredClone(pack.styles);
const label = {
  finish:["Surface finish","材質の調整"], home:["Reset view","視点を戻す"],
  front:["Front","正面"],side:["Side","側面"],base:["Original","元の材質"],
  day:["Soft light","柔らかい光"],night:["Rim light","逆光"],warm:["Warm light","暖色光"],
  light:["Lighting","照明"],slot:["Material","材質"],color:["Color","色"],
  help:["Click to pick · Drag to rotate · Shift to pan · Scroll to zoom","クリックで選択　ドラッグで回転　Shift で移動　ホイールで拡大"],
  tris:["triangles","三角形"],reset:["Revert slot","この材質を戻す"],restore:["Revert all","すべて戻す"],
  solo:["Isolate","単独表示"],presets:["Finishes","仕上げ見本"],pattern:["Surface","模様"],
  metal:["Metallic","金属度"],rough:["Roughness","粗さ"],relief:["Normal strength","凹凸の強さ"],
  repeat:["UV scale","模様の倍率"],glb:["Save GLB","GLB を保存"],recipe:["Save recipe","設定を保存"],
  open:["Load settings","設定を開く"], badFile:["Choose a settings file saved for this model.","同じモデルの調整画面で保存した設定ファイルを選んでください。"],
  note:["Saves the complete model with current finishes. Lighting is for preview only.",
        "全体のモデルに現在の設定を反映して保存します。照明はプレビュー用です。"],
  noGPU:["Preview needs WebGL 2. You can still edit and export all slots.",
         "表示には WebGL 2 が必要です。材質の設定と保存はできます。"],
  titanium:["Titanium","チタン"],steel:["Steel","鋼"],gunmetal:["Gunmetal","ガンメタル"],
  aluminium:["Aluminium","アルミ"],bronze:["Bronze","青銅"],enamel:["Enamel","焼付塗装"],
  none:["Plain","なし"],satin:["Satin","半光沢"],brushed:["Brushed","ヘアライン"],
  cast:["Cast","鋳肌"],weathered:["Weathered","擦れ"]
};
let lang=pack.lang, selected=0, base=false, render=null;
const word = k=>label[k][lang==="ja"?1:0];
const ranges={metal:[0,1],rough:[0,1],relief:[0,2],repeat:[.05,20]};
function translate(){
  document.documentElement.lang=lang;
  $("lang").textContent=lang==="en"?"日本語":"EN";
  for(const e of document.querySelectorAll("[data-t]"))e.textContent=word(e.dataset.t);
  for(const e of document.querySelectorAll("[data-label]"))e.setAttribute("aria-label",word(e.dataset.label));
  $("meta").textContent=names.length+(lang==="en"?" materials":" 材質");
  $("stats").textContent=pack.count.toLocaleString()+" "+word("tris");
}
function offset(acc){
  const a=doc.accessors[acc];
  return (doc.bufferViews[a.bufferView].byteOffset||0)+(a.byteOffset||0);
}
function rgb(hex){
  return [0,2,4].map(i=>{
    const v=parseInt(hex.slice(i,i+2),16)/255;
    return v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4);
  });
}
function download(blob,ext){
  const a=document.createElement("a");
  a.download=doc.nodes[0].name.replace(/[^a-z0-9_-]+/gi,"_")+"_Finish."+ext;
  a.href=URL.createObjectURL(blob);
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
function saveMesh(){
  // Always start with the original buffer. A second download must not rescale UVs.
  const copy=structuredClone(doc);
  const data=bytes.slice(), chunks=[data], starts=new Map();
  let length=data.length;
  function addPattern(k){
    const start=starts.size*3;
    if(start===0){copy.images=[];copy.textures=[]}
    for(const [i,s] of tiles[k].entries()){
      const png=decode(s), pad=new Uint8Array((-png.length)&3);
      const name=k+"_"+["color","orm","normal"][i];
      copy.textures.push({source:copy.images.length,name});
      copy.images.push({name,bufferView:copy.bufferViews.length,mimeType:"image/png"});
      copy.bufferViews.push({buffer:0,byteOffset:length,byteLength:png.length});
      chunks.push(png,pad);
      length+=png.length+pad.length;
    }
    starts.set(k,start);
  }
  for(const [i,s] of styles.entries()){
    const m=copy.materials[i], p=m.pbrMetallicRoughness;
    p.baseColorFactor.splice(0,3,...rgb(s.color));
    p.metallicFactor=s.metal;
    p.roughnessFactor=s.rough;
    if(s.pattern==="none")continue;
    if(!starts.has(s.pattern))addPattern(s.pattern);
    const index=starts.get(s.pattern);
    p.baseColorTexture={index};
    p.metallicRoughnessTexture={index:index+1};
    m.normalTexture={index:index+2,scale:s.relief};
    const id=primitives.find(p=>p.material===i).attributes.TEXCOORD_0;
    const uv=new Float32Array(data.buffer,offset(id),doc.accessors[id].count*2);
    for(let j=0;j<uv.length;j++)uv[j]*=Math.fround(s.repeat);
  }
  copy.buffers[0].byteLength=length;
  const json=new TextEncoder().encode(JSON.stringify(copy));
  const spaces=new Uint8Array((-json.length)&3).fill(32), n=json.length+spaces.length;
  const header=new Uint32Array([0x46546c67,2,28+n+length,n,0x4e4f534a]);
  const binary=new Uint32Array([length,0x004e4942]);
  download(new Blob([header,json,spaces,binary,...chunks],{type:"model/gltf-binary"}),"glb");
}
function refresh(){
  const s=styles[selected];
  $("slot").selectedIndex=selected;
  $("map").value=s.pattern;
  $("color").value="#"+s.color;
  for(const k in ranges){
    $(k).value=s[k];
    $(k).disabled=s.pattern==="none"&&(k==="repeat"||k==="relief");
    $(k+"Val").textContent=s[k].toFixed(2);
  }
  $("base").classList.toggle("active",base);
  $("base").setAttribute("aria-pressed",String(base));
  if(render)render();
}
function edit(changes){
  base=false;
  Object.assign(styles[selected],changes);
  refresh();
}
function readStyles(obj){
  if(!obj||Object.keys(obj).length!==names.length)throw Error("material set");
  return names.map(name=>{
    const v=obj[name];
    if(!v||Object.keys(v).length!==6||typeof v.color!=="string"||
       !/^[a-f0-9]{6}$/i.test(v.color)||typeof v.pattern!=="string"||
       !(v.pattern==="none"||Object.hasOwn(tiles,v.pattern)))throw Error("finish");
    for(const [k,[min,max]] of Object.entries(ranges)){
      if(!Number.isFinite(v[k])||v[k]<min||v[k]>max)throw Error(k);
    }
    return v;
  });
}
function controls(){
  $("name").textContent=doc.nodes[0].name;
  $("lang").onclick=()=>{lang=lang==="en"?"ja":"en";translate()};
  for(const name of names)$("slot").add(new Option(name));
  $("slot").onchange=()=>{selected=$("slot").selectedIndex;refresh()};
  for(const k of ["none",...Object.keys(tiles)]){
    const o=new Option(k,k);
    o.dataset.t=k;
    $("map").add(o);
  }
  $("map").onchange=()=>edit({pattern:$("map").value});
  $("color").oninput=()=>edit({color:$("color").value.slice(1)});
  for(const [k,[min,max]] of Object.entries(ranges)){
    const row=document.createElement("label");
    row.className="field";
    row.htmlFor=k;
    const title=document.createElement("span"), out=document.createElement("output");
    title.dataset.t=k;
    out.id=k+"Val";
    row.append(title,out);
    const input=document.createElement("input");
    Object.assign(input,{type:"range",id:k,min,max,step:.01});
    input.oninput=()=>edit({[k]:Number(input.value)});
    $("ranges").append(row,input);
  }
  for(const [name,s] of Object.entries(presets)){
    const btn=document.createElement("button"), chip=document.createElement("i");
    chip.style.background="linear-gradient(130deg,#0005,#fff7 40%,#0003 68%,#fff1),#"+s.color;
    const text=document.createElement("span");
    text.dataset.t=name;
    btn.append(chip,text);
    btn.onclick=()=>edit(s);
    $("presets").append(btn);
  }
  $("base").onclick=()=>{base=!base;refresh()};
  $("reset").onclick=()=>edit(pack.styles[selected]);
  $("restore").onclick=()=>{styles.splice(0,styles.length,...structuredClone(pack.styles));base=false;refresh()};
  $("solo").onchange=refresh;
  $("open").onclick=()=>$("file").click();
  $("file").onchange=async e=>{
    const file=e.target.files[0];
    if(!file)return;
    try{
      if(file.size>4*1024*1024)throw Error("size");
      const data=readStyles(JSON.parse(await file.text()));
      styles.splice(0,styles.length,...data);
      base=false;
      $("msg").dataset.t="note";
      refresh();
    }catch{
      $("msg").dataset.t="badFile";
    }
    $("msg").textContent=word($("msg").dataset.t);
    e.target.value="";
  };
  $("recipe").onclick=()=>{
    const result=Object.fromEntries(styles.map((s,i)=>[names[i],s]));
    download(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}),"json");
  };
  $("glb").onclick=saveMesh;
  translate();
  refresh();
}

// Baked GLB coordinates are Y-up. Studio illumination never changes exported PBR values.
const vertex=`#version 300 es
layout(location=0) in vec3 pos;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 uv;
layout(location=3) in vec4 tan;
uniform vec3 middle, eye, rightward, upward;
uniform vec2 shift;
uniform vec3 scale;
out vec3 n;
out vec4 t;
out vec2 tile;
void main(){
  vec3 p=pos-middle;
  gl_Position=vec4(vec3(dot(p,rightward),dot(p,upward),-dot(p,eye))*scale+vec3(shift,0),1);
  n=normal;
  t=tan;
  tile=uv;
}`;
const fragment=`#version 300 es
precision highp float;
in vec3 n;
in vec4 t;
in vec2 tile;
uniform vec3 eye, baseColor, glow, idColor, rightward, upward;
uniform vec4 values;
uniform bool picking, mapped;
uniform int studio;
uniform sampler2D pigment, orm, relief;
out vec4 result;
float panel(vec3 r,vec3 dir,float width,float rough){
  float w=width+rough*rough*.28;
  return exp((dot(r,normalize(dir))-1.)/w)*width/w;
}
void main(){
  if(picking){result=vec4(idColor,1);return;}
  vec3 N=normalize(n), color=baseColor;
  float metal=values.x, rough=values.y;
  if(mapped){
    vec2 u=tile*values.w;
    color*=texture(pigment,u).rgb;
    vec3 channels=texture(orm,u).rgb;
    rough*=channels.g;
    metal*=channels.b;
    vec3 T=normalize(t.xyz-N*dot(N,t.xyz));
    vec3 normal=texture(relief,u).xyz*2.-1.;
    normal.xy*=values.z;
    N=normalize(mat3(T,sign(t.w)*cross(N,T),N)*normal);
  }
  vec3 R=reflect(-eye,N);
  vec3 r=vec3(dot(R,rightward),dot(R,upward),dot(R,eye));
  vec3 local=vec3(dot(N,rightward),dot(N,upward),dot(N,eye));
  vec3 key=studio==1?vec3(.35,.72,-.59):vec3(-.54,.72,.49);
  vec3 tint=studio==2?vec3(1.14,.95,.74):vec3(1.);
  float sky=smoothstep(-.64,.58,local.y);
  float diffuse=clamp(dot(local,normalize(key)),0.,1.);
  vec3 lit=vec3(.24,.255,.29)+.37*sky+tint*diffuse*1.05;
  vec3 env=mix(vec3(.15,.17,.2),vec3(.83,.88,1.),smoothstep(-.45,.78,r.y));
  env*=.54+.46*smoothstep(.05,.36,abs(r.y+.13));
  env+=tint*panel(r,key,.043,rough)*4.6;
  env+=vec3(.75,.87,1.)*panel(r,vec3(.82,.2,-.5),.014,rough)*3.7;
  env+=vec3(.86,.91,1.)*panel(r,vec3(-.84,.25,-.51),.028,rough)*2.5;
  env+=tint*panel(r,vec3(.14,-.61,.77),.025,rough)*.7;
  if(studio==1){lit*=.62;env*=1.25;}
  vec3 spec=mix(vec3(.04),color,metal);
  float f=pow(1.-clamp(dot(N,eye),0.,1.),5.)*(1.-.74*rough);
  spec=mix(spec,vec3(1.),f);
  vec3 linear=color*(1.-metal)*lit+spec*env*(1.-.34*rough)+glow;
  vec3 mappedColor=linear*(1.+linear*.16)/(1.+linear*.68);
  result=vec4(pow(max(mappedColor,vec3(0)),vec3(1./2.2)),1);
}`;
function program(gl){
  const p=gl.createProgram();
  for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
    const s=gl.createShader(type);
    gl.shaderSource(s,source);
    gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(p,s);
  }
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
  gl.useProgram(p);
  return p;
}
async function texture(gl,png,channel){
  const image=new Image();
  image.src="data:image/png;base64,"+png;
  await image.decode();
  const tx=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,tx);
  gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL,gl.NONE);
  gl.texImage2D(gl.TEXTURE_2D,0,channel===0?gl.SRGB8_ALPHA8:gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
  gl.generateMipmap(gl.TEXTURE_2D);
  return tx;
}
function geometry(gl){
  const buffer=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  gl.bufferData(gl.ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
  // WebGL reserves separate buffers for indices and attributes.
  const indices=gl.createBuffer();
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,bytes,gl.STATIC_DRAW);
  return primitives.map(p=>{
    const vao=gl.createVertexArray();
    gl.bindVertexArray(vao);
    const attr=["POSITION","NORMAL","TEXCOORD_0","TANGENT"];
    attr.forEach((name,i)=>{
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i,[3,3,2,4][i],gl.FLOAT,false,0,offset(p.attributes[name]));
    });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
    return {vao,i:p.material,count:doc.accessors[p.indices].count,start:offset(p.indices)};
  });
}

async function preview(){
  const canvas=$("view");
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true,premultipliedAlpha:false});
  if(!gl){
    $("failure").dataset.t="noGPU";
    $("failure").hidden=false;
    translate();
    return;
  }
  const prog=program(gl), parts=geometry(gl);
  const patterns=new Map();
  for(const [name,images] of Object.entries(tiles)){
    patterns.set(name,await Promise.all(images.map((png,i)=>texture(gl,png,i))));
  }
  const u=Object.fromEntries(Array.from({length:gl.getProgramParameter(prog,gl.ACTIVE_UNIFORMS)},(_,i)=>{
    const {name}=gl.getActiveUniform(prog,i);
    return [name,gl.getUniformLocation(prog,name)];
  }));
  ["pigment","orm","relief"].forEach((name,i)=>gl.uniform1i(u[name],i));
  const [lo,hi]=pack.bounds;
  const size=hi.map((x,i)=>x-lo[i]), radius=Math.hypot(...size)*.5;
  gl.uniform3fv(u.middle,lo.map((x,i)=>.5*(x+hi[i])));
  gl.enable(gl.DEPTH_TEST);
  gl.disable(gl.DITHER);
  let az=.52, el=.19, zoom=1, dx=0,dy=0;
  function draw(picking=false){
    const dpr=Math.min(window.devicePixelRatio||1,2.5);
    const w=Math.max(1,Math.round(canvas.clientWidth*dpr));
    const h=Math.max(1,Math.round(canvas.clientHeight*dpr));
    if(w!==canvas.width||h!==canvas.height){
      canvas.width=w;
      canvas.height=h;
    }
    gl.viewport(0,0,w,h);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const cs=Math.cos(az), sn=Math.sin(az), a=Math.cos(el), b=Math.sin(el);
    const side=size[0]*Math.abs(sn)+size[2]*Math.abs(cs);
    const tall=size[1]*a+(size[0]*Math.abs(cs)+size[2]*Math.abs(sn))*Math.abs(b);
    const k=zoom*Math.min(1.81*w/side,1.54*h/tall);
    gl.uniform3f(u.scale,k/w,k/h,.93/radius);
    gl.uniform2f(u.shift,dx,dy);
    gl.uniform3f(u.eye,a*cs,b,-a*sn);
    gl.uniform3f(u.rightward,-sn,0,-cs);
    gl.uniform3f(u.upward,-b*cs,a,b*sn);
    gl.uniform1i(u.picking,Number(picking));
    gl.uniform1i(u.studio,Number($("studio").value));
    for(const {vao,i,count,start} of parts){
      if($("solo").checked&&i!==selected)continue;
      const s=styles[i], m=materials[i], p=m.pbrMetallicRoughness;
      const tex=!base&&patterns.get(s.pattern);
      const key=i+1;
      gl.uniform3f(u.idColor,(key&255)/255,((key>>8)&255)/255,((key>>16)&255)/255);
      gl.uniform3fv(u.baseColor,base?p.baseColorFactor.slice(0,3):rgb(s.color));
      gl.uniform3fv(u.glow,m.emissiveFactor||[0,0,0]);
      gl.uniform4f(u.values,base?p.metallicFactor??1:s.metal,base?p.roughnessFactor??1:s.rough,s.relief,s.repeat);
      gl.uniform1i(u.mapped,tex?1:0);
      const set=tex||patterns.values().next().value;
      set.forEach((tx,j)=>{
        gl.activeTexture(gl.TEXTURE0+j);
        gl.bindTexture(gl.TEXTURE_2D,tx);
      });
      gl.bindVertexArray(vao);
      gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,start);
    }
  }
  function pick(e){
    const rect=canvas.getBoundingClientRect();
    const x=Math.floor((e.clientX-rect.left)*canvas.width/rect.width);
    const y=canvas.height-1-Math.floor((e.clientY-rect.top)*canvas.height/rect.height);
    const pixel=new Uint8Array(4);
    draw(true);
    gl.readPixels(x,y,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
    const index=pixel[0]+pixel[1]*256+pixel[2]*65536-1;
    if(pixel[3]===255&&styles[index])selected=index;
    refresh();
  }
  function view(x,y){
    az=x;el=y;dx=0;dy=0;zoom=1;draw();
  }
  $("home").onclick=()=>view(.52,.19);
  $("front").onclick=()=>view(0,0);
  $("side").onclick=()=>view(Math.PI/2,0);
  $("studio").onchange=()=>{
    $("stage").style.background=[
      "","radial-gradient(ellipse at 45% 35%,#405762,#162431 82%)",
      "radial-gradient(ellipse at 45% 35%,#fff9ed,#d8c9b2)"
    ][$("studio").selectedIndex];
    draw();
  };
  let pointer=null;
  canvas.onpointerdown=e=>{
    if(pointer)return;
    canvas.setPointerCapture(e.pointerId);
    pointer={id:e.pointerId,x:e.clientX,y:e.clientY,az,el,dx,dy,pan:e.shiftKey,drag:false};
  };
  canvas.onpointermove=e=>{
    if(!pointer||pointer.id!==e.pointerId)return;
    const x=e.clientX-pointer.x,y=e.clientY-pointer.y;
    if(!pointer.drag&&Math.hypot(x,y)<3)return;
    pointer.drag=true;
    if(pointer.pan){
      dx=pointer.dx+2*x/canvas.clientWidth;dy=pointer.dy-2*y/canvas.clientHeight;
    }else{
      az=pointer.az-x*.008;
      el=Math.max(-1.56,Math.min(1.56,pointer.el+y*.008));
    }
    draw();
  };
  canvas.onpointerup=e=>{
    if(pointer&&pointer.id===e.pointerId){
      if(!pointer.drag)pick(e);
      pointer=null;
    }
  };
  canvas.onpointercancel=()=>{pointer=null};
  canvas.onwheel=e=>{
    e.preventDefault();
    zoom=Math.min(15,Math.max(.25,zoom*Math.exp(-e.deltaY*.0013)));
    draw();
  };
  new ResizeObserver(()=>draw()).observe(canvas);
  render=draw;
  draw();
  canvas.dataset.ready="true";
}
controls();
preview().catch(err=>{
  $("failure").hidden=false;
  $("failure").textContent=String(err);
  console.error(err);
});
