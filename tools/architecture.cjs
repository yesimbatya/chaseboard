const fs=require('fs')
let svg='', defs=''
const W='#fbfcff',I='#e4ecff',IC='#cfddff',IL='#b5c9fa',B='#7396e6', M='#4f70ca',D='#274bb1', N='#1c368d', K='#142f72',W2='#f2f6ff',Q='#204bd4', O='#ff733e',OH='#e95423',G='#88a8f6',L='#c6d6ff'
const f=v=>Math.round(v*10)/10
const P=(x,y,z=0)=>[342+x-y,239+.442*(x+y)-z]
const pt=p=>p.map(f).join(' ')
const path=(p,c='none',s='',w=.7,attrs='')=>svg+='<path d="M'+p.map(pt).join('L')+(c==='none'?'':'Z')+'" fill="'+c+'"'+(s?' stroke="'+s+'" stroke-width="'+w+'"':'')+(attrs?' '+attrs:'')+'/>'
const ln=(p,s,w=.7,a='')=>path(p,'none',s,w,a)
const set=(attrs,func)=>{svg+='<g '+attrs+'>';func();svg+='</g>'}
function def(id,func){let temp=svg; svg='';set('id="cb-'+id+'"',func);defs+=svg;svg=temp}
function use(id,x=0,y=0,k=1){svg+='<use href="#cb-'+id+'" xlink:href="#cb-'+id+'" transform="translate('+pt([x,y])+')'+(k!==1?'scale('+k+')':'')+'"/>'}
function rect(x,y,w,h,c,s='',sw=.6){svg+='<rect x="'+f(x)+'" y="'+f(y)+'" width="'+f(w)+'" height="'+f(h)+'" fill="'+c+'"'+(s?' stroke="'+s+'" stroke-width="'+sw+'"':'')+'/>'}
function circle(x,y,r,c,s='',sw=.6){svg+='<circle cx="'+f(x)+'" cy="'+f(y)+'" r="'+r+'" fill="'+c+'"'+(s?' stroke="'+s+'" stroke-width="'+sw+'"':'')+'/>'}
function solid(x,y,w,d,z,c,s='',sw=.6){path([P(x,y,z),P(x+w,y,z),P(x+w,y+d,z),P(x,y+d,z)],c,s,sw)}
function box(x,y,w,d,z,h,top=W,left=I,right=B,edge='',sw=.6){
 if(h!==0) {
 path([P(x,y+d,z),P(x+w,y+d,z),P(x+w,y+d,z+h),P(x,y+d,z+h)],left,edge,sw)
 path([P(x+w,y+d,z),P(x+w,y,z),P(x+w,y,z+h),P(x+w,y+d,z+h)],right,edge,sw)
 }
 if(top)solid(x,y,w,d,z+h,top,edge,sw)
}
const line=(p,s,w,a)=>ln(p.map(x=>P(...x)),s,w,a)
function face(dir,x,y,z,func){let [u,v]=P(x,y,z); set('transform="matrix('+dir+' .442 0 -1 '+f(u)+' '+f(v)+')"',func)}
function fence(x,y,z,length,side,H=6,col=K,rail=1.15,step=8){
 face(side,x,y,z,()=>{
 const n=Math.ceil(length/step)
 for(let i=0;i<=n;i++)ln([[length*i/n,0],[length*i/n,H]],col,.76)
 ln([[0,H*.43],[length,H*.43]],col,.5)
 ln([[0,H],[length,H]],col,rail)
 })
}
function win(len,H,step=11, dark=false,tall=false){
 const count=Math.round(len/step),s=len/count
 for(let i=0;i<count;i++){
 let x=i*s
 rect(x+1,0,s-2,H,dark?N:D)
 rect(x+1.1,.1,s-3,H-1.5,dark?M:B)
 path([[x+1,.3],[x+s-1,.3],[x+s-1,H*.40],[x+1,H*.74]],dark?D:IL)
 if(i%2===0)rect(x+1,.3,1,H-1,dark?B:I)
 if(s>11)rect(x+1+.5*s,.3,1,H-1,dark?K:Q)
 if(!tall)rect(x+.8,H*.20,s-1.2,.75,dark?K:N)
 }
}
function latticeYard(){
 defs+='<radialGradient id="cb-vignette"><stop offset=".54" stop-color="#eef2ff" stop-opacity="0"/><stop offset=".91" stop-color="#eef2ff"/><stop offset="1" stop-color="#eef2ff"/></radialGradient>'
 defs+='<radialGradient id="cb-wash" cx=".48" cy=".65" r=".6"><stop stop-color="#c9d8ff"/><stop offset="1" stop-color="#eef2ff"/></radialGradient>'
 rect(0,0,720,540,'url(#cb-wash)')
 for(let i=-50;i<42;i++){
   ln([[0,220+i*16.8],[720,220+i*16.8+318.24]],'#99afe2',i%5?.46:.68)
   ln([[0,220+i*16.8],[720,220+i*16.8-318.24]],'#99afe2',i%5?.46:.68)
 }
 rect(0,0,720,540,'url(#cb-vignette)')
 const ticks=(x,y,scale=1,c='#7793d6')=>{ln([[x-4*scale,y],[x+4*scale,y]],c,.8);ln([[x,y-4*scale],[x,y+4*scale]],c,.8)}
 for(const [x,y,k] of [[79,190,1.2],[109,81,.8],[485,458,.8],[608,245,1.2],[334,32,.8],[649,319,.6],[81,398,.7],[225,473,.66]])ticks(x,y,k)
 const dash='stroke-dasharray="3 5"'
 ln([[150,149],[150,396]],'#7394d1',.65,dash);ln([[602,147],[602,411]],'#7394d1',.65,dash)
 ln([[92,172],[278,90],[411,149]],'#89a1d8',.9,dash)
 ln([[53,401],[369,541]],'#81a1e2',.8,dash)
 ln([[393,538],[660,420]],'#81a1e2',.8,dash)
 for(const [a,b] of [[P(-15,-16),P(-15,305)],[P(310,-16),P(310,305)],[P(-14,287),P(308,287)]]){
   ln([a,b],'#7394d1',.8)
 }
 for(const [x,y] of [[-15,18],[310,18],[-15,287],[310,287],[136,287],[310,160],[-15,211]]){let [a,b]=P(x,y);ln([[a,b-8],[a,b+8]],M,.8);ln([[a-5,b+2.2],[a+5,b-2.2]],M,1.2)}
}
function site(){
 solid(9,0,297,264,-7,'#b6cafa')
 box(0,0,282,263,-6,6,I,'#b3c6fa','#8da8ea',D,.75)
 solid(0,0,282,263,.1,'#d5e2ff')
 solid(11,12,246,229,.1,'#edf3ff')
 for(let t=0;t<280;t+=17)line([[t,230,.2],[t,244,.2]],IL,.42)
 for(let t=0;t<240;t+=17)line([[245,t,.2],[259,t,.2]],IL,.42)
 for(let t=0;t<264;t+=23) line([[t,254,.2],[t+12,254,.2]],W,1.7)
 for(let t=0;t<246;t+=23) line([[271,t,.2],[271,t+12,.2]],W,1.7)
 box(11,11,245,231,.3,2.2,W2,L,B,B,.65)
 for(let t=15;t<246;t+=13.5)line([[t,221,2.6],[t,242,2.6]],L,.6)
 for(let t=15;t<224;t+=12)line([[234,t,2.6],[256,t,2.6]],L,.6)
 solid(25,56,225,171,2.8,L)
 path([[80,185],[216,186],[257,130],[281,125],[281,209],[240,224],[133,207]].map(a=>P(...a,2.9)),'#c1d3ff')
 box(18,18,103,52,2.7,2.4,IL,IC,B)
 for(let t=22;t<109;t+=10){box(t,23,6,42,5,2,I,W,B)}
}
function treeModel(id,fol=[W,B,D,N]){
 def(id,()=>{
  path([[0,0],[11,1.8],[25,-3],[14,-6],[3,-4]],'#95afe7')
  ln([[0,0],[0,-28]],K,1.8)
  ln([[-.2,-6],[5,-11]],D,.85)
  const branch=(x,y,r)=>{
    const rel=ps=>ps.map(([u,v])=>[x+u*r,y+v*r])
    path(rel([[-1,.08],[-.75,-.68],[-.15,-1.59],[.56,-1.09],[.96,-.13],[.76,.49],[.15,.82],[-.67,.53]]),fol[2],K,.45)
    path(rel([[-1,.08],[-.75,-.68],[-.15,-1.59],[.13,-.3],[-.24,.37],[-.66,.51]]),fol[1])
    path(rel([[-.75,-.68],[-.15,-1.59],[-.07,-.45],[-1,.08]]),fol[0])
    path(rel([[.13,-.3],[.96,-.13],[.76,.49],[.15,.82],[-.11,.63]]),fol[3])
    ln(rel([[-.02,.74],[.04,-.5]]),K,.52)
    ln(rel([[-.02,.46],[-.51,-.11]]),K,.52)
  }
  branch(0,-20,9); branch(5,-15,5.7); branch(-4,-13,4.9)
  ln([[0,-6],[.2,-18]],K,1.05)
 })
}
const tree=(x,y,z=2.7,k=1,id='tree')=>use(id,...P(x,y,z),k)
function planting(x,y,w,d,z,trees,scale=1){
 box(x,y,w,d,z,3,W,I,B,M,.55)
 solid(x+1.5,y+1.5,w-3,d-3,z+3,IC)
 for(let t=0;t<trees;t++){
 const pos=(t+.5)/trees;const a=x+(w>d?pos:.5)*w,b=y+(w>d?.5:pos)*d
 tree(a,b,z+3,scale*(t%3===1?.76:t%3===2?.92:1),t%3===2?'tree2':'tree')
 }
}
function jib(){
 let [u,v]=P(176,17,3)
 let top=70,offset=.064
 let y=x=>top+(u-x)*offset
 // Mast and back stays
 for(let side of [-1,1]){
 const a=u,b=u+side*8.5,ay=top+6,by=ay-3.65,color=side===-1?D:K
 ln([[b,by],[b,v-4]],color,1.85)
 for(let j=0;ay+14*j<v-9;j++){
 let z=14*j
 ln([[a,ay+z],[b,by+z],[a,ay+z+14]],color,1.2)
 }
 }
 ln([[u,top+6],[u,v]],Q,2.1)
 ln([[u-10,top+5],[u-10,v-4]],G,.7)
 // tower head
 let head=[u-3,25]
 ln([[113,y(113)-5],head,[613,y(613)-5]],N,.88)
 ln([[305,y(305)-9],head,[553,y(553)-7]],M,.83)
 ln([[u-11,top],head,[u+9,top]],D,2.2)
 for(let i=0;i<5;i++)ln([[u-4-i*1.48,32+i*7],[u-1+i*2,35+i*7]],N,.85)
 // suspended lift
 let x=428, hookY=112
 ln([[x-3,y(x)],[x-3,hookY],[x+3,hookY],[x+3,y(x)]],N,.9)
 path([[x-5,hookY-5],[x+5,hookY-5],[x+5,hookY],[x,hookY+5],[x-5,hookY]],O,K,.7)
 ln([[x,hookY+4],[x,hookY+8],[x+3,hookY+7]],K,1.2)
 ln([[x-26,hookY+38],[x,hookY+7],[x+26,hookY+14]],N,.8)
 set('transform="translate('+x+' '+(hookY+26)+') matrix(1 -.442 0 1 0 0)"',()=>{
 rect(-34,-4,68,8,IC,N,.8);rect(-34,-4,68,2,W,N,.5);rect(-34,2,68,2,M,N,.5)
 rect(-26,-5,3,10,O);rect(23,-5,3,10,O)
 })
 // triangulated truss
 let start=104,end=627,steps=37
 for(let i=0;i<steps;i++){
 let a=start+(end-start)*i/steps, b=a+(end-start)/steps
 let h=6+Math.min(1,i/3)*4
 ln([[a,y(a)],[a,y(a)-h],[(a+b)/2,y((a+b)/2)],[b,y(b)-h]],i%7===0?N:D,1.15)
 }
 path([[start,y(start)-5],[start+40,y(start+40)-10],[end,y(end)-10],[end-3,y(end)-12.5],[start+38,y(start+38)-12.5],[start-3,y(start)-8]],'#557de3',N,.75)
 ln([[start,y(start)],[end,y(end)]],K,2.55)
 ln([[start,y(start)-5],[start+40,y(start+40)-10],[end,y(end)-10]],K,1.55)
 rect(start-3,y(start)-8,5,9,O)
 rect(x-9,y(x)-2,18,5,Q,K,.75)
 rect(u-12,top-1,25,8,Q,N)
 rect(u-15,top+8,29,3,I,N)
 // cab and ballast
 path([[u-27,top+2],[u-11,top+2],[u-11,top+17],[u-23,top+17],[u-27,top+12]],'#fff',N,1.05)
 path([[u-26,top+4],[u-15,top+4],[u-15,top+12],[u-24,top+12],[u-26,top+10]],D)
 rect(u-29,top+1,19,3,O)
 for(let i=0;i<4;i++)rect(588+i*8,y(590+i*8)+1,7.5,15,IL,K,.9)
 rect(576,y(576)-5,48,6,Q,K)
 rect(553,y(553)-7,21,8,IC,N)
 circle(u-3,24,2.5,O)
}
function housing(name,tx,ty,w,d,n,dh,start,sb=0){
 const X=tx+w,Y=ty+d
 const floor=(level,index)=>{
 box(tx,ty,w,d,level,dh,'',W,'#97b4f3',D,.7)
 for(const side of [1,-1]){
 let seg=side===1?w:d
 let L1=side===1?(w>95?30:21):35, R1=side===1?26:24,mid=seg-L1-R1
 let U=side===1?tx:X,V=side===1?Y:ty
 const isShade=side===-1
 const wall=isShade?'#819fea':W
 face(side,U,V,level,()=>{
  // recessed middle window band
  let a=L1+3,Wmid=mid-6, c=side===1?3:4,bay=Wmid/c
  rect(L1,1,mid,dh-2,wall)
  for(let k=0;k<c;k++){
   let t=a+bay*k,ww=bay-3.5
   rect(t,3.2,ww,dh-6,isShade?K:N)
   rect(t+.6,3.4,ww-1.8,dh-7.6,isShade?D:B)
   path([[t+.5,3.5],[t+ww-1,3.5],[t+ww-1,dh*.31],[t+.5,dh*.66]],isShade?M:IL)
   rect(t+ww*.66,3.4,.85,dh-6.5,isShade?K:Q)
   rect(t-1,2.3,ww+2,1,isShade?D:B)
   rect(t+ww-.8,2.9,1.2,dh-5.7,isShade?IL:I)
  }
  // alternating balcony screens
  for(let [off,len] of [[0,L1],[seg-R1,R1]]){
   rect(off,1,len,dh-2,isShade?K:N)
   const num=Math.ceil((len-4)/9),pw=(len-4)/num
   for(let j=0;j<num;j++){
    let t=off+1.8+pw*j
    rect(t,2,pw-.9,dh-7,isShade?D:M)
    path([[t,4],[t+pw-.9,4],[t+pw-.9,dh*.33],[t,dh*.64]],isShade?M:B)
    rect(t,1,.75,dh-4,isShade?M:L)
   }
   rect(off+len-2.4,0,2.4,dh,wall)
   rect(off,0,1.6,dh,wall)
   rect(off,dh-3.2,len,2.6,isShade?N:K)
  }
 })
 for(const [left,len] of [[0,L1],[seg-R1,R1]]){
 let xx=U+(side===1?left:0), yy=V+(side===-1?left:0)
 let x=side===1?xx:xx+5, y=side===-1?yy:yy+5
 let ext=left>0?5:0
 if(side===1)box(xx,yy,len+ext,5,level,2,W,I,G,M,.55)
 else box(xx,yy,5,len+ext,level,2,I,L,B,D,.55)
 face(side,x,y,level,()=>rect(0,2,len+ext,5.7,isShade?'#466fd1':'#a0bbff'))
 fence(x,y,level+2,len+ext,side,6.45,isShade?K:N,.95,6)
 if(left===0){
 if(side===1)fence(xx,yy,level+2,5,-1,6.45,N,1)
 else fence(xx,yy,level+2,5,1,6.45,N,1)
 }
 }
 }
 }
 def(name,()=>floor(start,0))
 for(let i=0;i<n;i++)use(name,0,-i*dh)
 let z=start+n*dh
 box(tx-.5,ty-.5,w+1,d+1,z-1,2,W,W,IL,D,.75)
 // corner canopies
 box(X-26,Y,31,5,z-1,2,W,W,IL,M,.7)
 box(X,Y-24,5,24,z-1,2,W,W,IL,M,.7)
 box(tx,Y,w>95?30:21,5,z-1,2,W,W,IL,M,.7)
 box(X,ty,5,35,z-1,2,W,W,IL,M,.7)
 solid(tx+1.5,ty+1.5,w-3,d-3,z+1.2,IC)
 if(sb){
 for(let i=0;i<6;i++)line([[tx+3+i*17,Y-sb,z+1.3],[tx+3+i*17,Y-1,z+1.3]],B,.6)
 for(let i=0;i<7;i++)line([[X-18,ty+5+i*17,z+1.3],[X-1,ty+5+i*17,z+1.3]],B,.6)
 }else{
 solid(tx+7,ty+7,w-15,d-15,z+1.5,I)
 box(tx+16,ty+19,w-36,d-46,z+2,2,W,I,M)
 box(tx+22,ty+23,29,29,z+4,9,W,I,B,D,.65)
 box(tx+31,ty+37,25,34,z+4,8,W2,IC,B,D,.65)
 for(let k=0;k<7;k++)line([[tx+36,ty+42+k*3,z+12.1],[tx+52,ty+42+k*3,z+12.1]],M,1.4)
 for(let j=0;j<3;j++){
 const x=tx+4+j*16, y=ty+d-23
 box(x,y,12,13,z+1.8,4,W2,W,B,M,.65)
 let [a,b]=P(x+6,y+6,z+6.1)
 svg+='<ellipse cx="'+f(a)+'" cy="'+f(b)+'" rx="5" ry="2.5" fill="'+M+'"/>'
 }
 for(let i=0;i<4;i++){
 const a=X-15,b=ty+11+i*18
 box(a,b,12,13,z+2,2,W2,W,B,M,.65)
 solid(a+1,b+1,10,11,z+4.2,M)
 }
 }
 box(tx,Y-2.4,w,2.4,z+1,2.8,W,W,B,M,.6)
 box(X-2.4,ty,2.4,d-2.4,z+1,2.8,W,W,B,M,.6)
}
function tower(){
 const x=28,y=85,w=111,d=128
 box(x,y,w,d,3,24,'',IL,M,N)
 face(1,x,y+d,4,()=>win(111,22,10,false,true))
 face(-1,x+w,y,4,()=>win(128,22,10,true,true))
 for(let t=0;t<112;t+=27)box(x+t,y+d,3,1.5,3,24,W,I,B)
 for(let t=0;t<126;t+=24)box(x+w,y+t,1.5,3,3,24,W,L,M)
 box(x-1,y-1,w+2,d+2,24,3,W2,I,M,N,.6)
 box(x+38,y+d,33,8,20,2.2,W,I,M,N)
 box(x+45,y+d,20,4,3,1.3,W,I,B)
 face(1,x+44,y+d+.4,4.3,()=>{rect(0,0,22,15.7,D,N,.6);for(let i=0;i<2;i++){rect(i*10+1,1,9.5,12,I);rect(i*10+1.6,1,8.4,11.8,M)}rect(10.5,4,1,5,W)})
 box(x+45,y+d+4,20,3,3,.6,W,I,B)
 housing('floor',x,y,w,d,5,23,27,17)
 housing('pent',x+6,y+8,w-20,d-25,2,23,142)
 planting(x+29,201,21,8,143,2,.48)
 planting(130,175,7,27,143,3,.49)
 fence(x+51,213,145,55,1,5,M,.7)
}
function structure(){
 const x=143,y=48,w=95,d=112,z=3,H=24
 box(x,y,w,d,z,H*2,'',W,IL,D,.6)
 for(let h=0;h<2;h++){
  let bottom=z+h*H
  face(1,x,y+d,bottom+1,()=>win(w,H-2,10,false,true))
  face(-1,x+w,y,bottom+1,()=>win(d,H-2,10,true,true))
  if(h)box(x-1,y-1,w+2,d+2,bottom-1,2,'',W,B,D,.75)
 }
 let X=x+w,Y=y+d,t=z+H*2
 const slab=(b)=>{
 box(x-1,y-1,w+2,d+2,b-1.5,3,'#dae6ff',W,B,D,.75)
 for(let a=5;a<95;a+=19){
 line([[x+a,y,b+1.55],[x+a,Y,b+1.55]],IL,.5)
 }
 for(let a=5;a<110;a+=17){line([[x,y+a,b+1.55],[X,y+a,b+1.55]],IL,.5)}
 }
 function floor(b,cap){
 slab(b)
 let h=cap?10:H
 if(!cap){solid(x+2,y+2,w-7,d-7,b+1.59,'#849fed');
 face(1,x,y+1,b+2,()=>rect(0,0,w,22,'#6b8ee3'));
 face(-1,x+1,y,b+2,()=>rect(0,0,d,22,'#5276cd')); }
 for(let u=0;u<5;u++)for(let v=0;v<5;v++){
   const A=x+u*22.4,Bb=y+v*26.6
   if(u===1&&v===1) {
     box(A-1,Bb-1,37,36,b+1.5,cap?16:H,W,cap?IC:B,cap?M:D,D,.55)
     if(cap){
       solid(A+2,Bb+1,32,30,b+17.7,B)
       box(A+3,Bb+2,31,28,b+17.7,1.4,I,L,B)
       for(let k=0;k<6;k++)line([[A+3+k*5,Bb+5,b+19.5],[A+3+k*5,Bb+5,b+25]],D,.6)
     }
     continue
   }
   if((u===2&&v===2)||(u===1&&v===2)||(u===2&&v===1))continue
   if(cap&&v>=3&&u>=2)continue
   const hp=cap?h*(v<2?1.1:.62):h-1.7
   solid(A,Bb,Math.min(16,X-A),5,b+1.66,IL)
   box(A,Bb,4.5,4.5,b+1.7,hp,W,cap||u===4||v===4?W:IC,cap||u===4||v===4?B:M,D,.6)
   if(cap){
    for(let k=0;k<2;k++)line([[A+1.2+2.2*k,Bb+2.4,b+hp+1.7],[A+1.2+2.2*k,Bb+2.4,b+hp+7.1]],N,.65)
   }
 }
 fence(x-1,Y+.7,b+1.6,w+2,1,5.7,cap?O:Q,1.25,12)
 fence(X+.6,y-1,b+1.6,d+2,-1,5.7,cap?O:Q,1.25,12)
 }
 def('unbuilt',()=>floor(t,false))
 for(let h=0;h<3;h++)use('unbuilt',0,-H*h)
 floor(t+H*3,true)
 for(let n=0;n<4;n++)box(197,135,29,7,t+H*3+2+n*1.8,1.8,I,W,N,B,.45)
 // blue site hoist
 let x0=240,y0=77
 for(let l=0;l<2;l++)box(x0,y0+17*l,3,2,3,125,W,M,N)
 for(let h=0;h<10;h++){
 let b=h*12+3
 line([[x0+3,y0+1,b],[x0+3,y0+18,b+12]],D,.85)
 line([[x0+3,y0+18,b],[x0+3,y0+1,b+12]],B,.8)
 }
 box(x0,y0-1,9,21,46,15,W,D,Q,N,.65)
 face(-1,x0+9,y0,46,()=>{rect(0,2,18,10,O,N);for(let t=0;t<17;t+=4)rect(t+1,5,2,5,OH)})
}
function courtyard(){
 let x=143,y=162,w=61,d=52
 box(x,y,w,d,3,41,W,IL,B,N,.75)
 for(let floor=0;floor<2;floor++){
 let z=3+floor*21
 face(1,x,y+d,z+1,()=>win(w,18,9,false,true))
 face(-1,x+w,y,z+1,()=>win(d,18,9,true,true))
 }
 for(let i=0;i<6;i++)box(x+i*11.6,y+d,2.6,2.2,3,41,W,W,M,D,.48)
 box(x-1,y-1,w+3,d+4,42,2.8,W,W,B,N,.75)
 solid(x+3,y+3,w-6,d-6,45,IC)
 planting(x+6,y+4,43,9,45,3,.61)
 planting(x+41,y+23,12,20,45,2,.56)
 box(x+15,y+27,21,6,45,3,I,W,M)
 fence(x,y+d+3,45,w+1,1,6.2,N,.9,8)
 fence(x+w+2,y,45,d+2,-1,6.2,N,.9,8)
 box(135,223,14,5,3,3,IC,W,B)
}
function streetscape(){
 planting(27,221,28,11,2.5,2,.93)
 planting(118,222,31,11,2.5,3,.9)
 planting(187,220,29,10,2.5,2,1.06)
 planting(241,121,10,69,2.5,3,.93)
 for(const b of [181,199,217]){
 const x=231
 box(x,b,3,3,3,1,W,I,M)
 let [u,v]=P(x+1.5,b+1.5,4)
 path([[u-2,v],[u,v-7],[u+2,v]],O)
 ln([[u-.9,v-3.2],[u+.9,v-3.2]],W,1.2)
 }
 // slatted bench
 box(83,230,18,4,3,2.5,'#96b6fe',B,D)
 box(159,228,18,4,3,2.5,'#96b6fe',B,D)
}
function master(){
 treeModel('tree',[I,'#9bbcff','#4e80f1','#2855c1'])
 treeModel('tree2',[L,'#87ace8',M,N])
 latticeYard();site()
 planting(14,83,10,102,2.5,5,.98)
 planting(222,17,22,12,3,2,.99)
 jib();tower();structure();courtyard();streetscape()
}
function finish(file,view){
 let body='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="'+view+'" fill="none" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><defs>'+defs+'</defs>'+svg+'</svg>'
 fs.writeFileSync(require('path').join(__dirname,'..','static',(file==='artwork'?'buildings':file)+'.svg'),body);svg='';defs=''
}
master();finish('artwork','0 0 720 540')
function mini(id){
 const p=(x,y,z)=>[24+x-y,25+.44*(x+y)-z]
 const b=(x,y,w,d,z,h,t=W,l=I,r=B,s=D,sw=1.05)=>{
  path([p(x,y+d,z),p(x+w,y+d,z),p(x+w,y+d,z+h),p(x,y+d,z+h)],l,s,sw)
  path([p(x+w,y+d,z),p(x+w,y,z),p(x+w,y,z+h),p(x+w,y+d,z+h)],r,s,sw)
  path([p(x,y,z+h),p(x+w,y,z+h),p(x+w,y+d,z+h),p(x,y+d,z+h)],t,s,sw)
 }
 const band=(x,y,w,d,z,h=2,l=B,r=M)=>{
   path([p(x+1,y+d,z),p(x+w-1,y+d,z),p(x+w-1,y+d,z+h),p(x+1,y+d,z+h)],l)
   path([p(x+w,y+1,z),p(x+w,y+d-1,z),p(x+w,y+d-1,z+h),p(x+w,y+1,z+h)],r)
 }
 const vertical=(x,y,w,d,z,h,c,step=4,sw=1.45)=>{
  for(let i=0;i<c;i++){
   ln([p(x+2+i*step,y+d,z),p(x+2+i*step,y+d,z+h)],Q,sw)
   ln([p(x+w,y+2+i*step,z),p(x+w,y+2+i*step,z+h)],N,sw)
  }
 }
 path([p(-1,-1,0),p(21,-1,0),p(21,21,0),p(-1,21,0)],'#dce7ff')
 switch(id){
 case 0:
  b(1,4,14,14,0,20,W,I,G)
  for(let i=0;i<4;i++)band(1,4,14,14,3+i*4,2.8,B,D)
  b(3,6,10,10,20,4,W,IC,B)
  b(14,11,6,8,0,8,W,I,IL)
  band(14,11,6,8,2,4,M,Q)
  ln([p(2,18,3),p(2,18,19)],W,1.2)
  ln([p(13.5,18,3),p(13.5,18,19)],W,1.2)
  break
 case 1:
  for(let n=0;n<2;n++){
   const x=1+n*9,y=2,d=16
   b(x,y,9,d,0,11,W,I,M)
   path([p(x,y+d,11),p(x+4.5,y+d,16.5),p(x+9,y+d,11)],W,D,.9)
   path([p(x,y,11),p(x+4.5,y,16.5),p(x+4.5,y+d,16.5),p(x,y+d,11)],IC,D,1)
   path([p(x+4.5,y,16.5),p(x+9,y,11),p(x+9,y+d,11),p(x+4.5,y+d,16.5)],B,D,1)
   for(let i=0;i<2;i++){
    let a=x+2.3+i*4.5
    ln([p(a,y+d,8.8),p(a,y+d,6.2)],M,2)
    ln([p(a,y+d,4.2),p(a,y+d,.6)],i===0?IL:Q,2.1)
   }
  }
  for(let c=0;c<4;c++)for(let n=0;n<2;n++)ln([p(19,4+c*4,2+5*n),p(19,4+c*4,4+5*n)],N,1.75)
  break
 case 2:
  b(1,9,10,10,0,14,W,IL,B)
  for(let t=0;t<3;t++)band(1,9,10,10,2+4*t,2,W,D)
  b(6,1,12,12,0,24,W,L,M)
  vertical(6,1,12,12,1,21,3,4,1.55)
  for(let t=0;t<3;t++)band(6,1,12,12,4+6*t,1.35,W,G)
  b(9,4,6,6,24,3,W,I,G)
  b(12,13,8,6,0,8,W,I,B)
  band(12,13,8,6,1,5,B,Q)
  break
 case 3:
  for(let n=0;n<4;n++){
   let x=1,y=2,w=18-n*3,d=17-n*2,h=5*n
   b(x,y,w,d,h,5,W,I,B)
   band(x,y,w,d,h+1.4,2.5,B,Q)
   for(let k=1;k<=Math.ceil(w/5)-1;k++)ln([p(x+4.9*k,y+d,h+1.4),p(x+4.9*k,y+d,h+4)],W,1.2)
  }
  break
 case 4:
  ln([[34,28],[34,7],[31,3],[30,8],[30,28]],M,1.5)
  ln([[9,10],[31,3],[41,7],[9,10]],M,1)
  ln([[8,10],[42,7]],Q,2)
  ln([[16,9],[16,15]],Q,1.2)
  circle(16,15.5,1.6,O)
  for(let n=0;n<3;n++){
   b(1,3,16,15,n*5,1.5,W,IC,M,D,.85)
   if(n!==2){
    for(let t=0;t<3;t++){
     ln([p(2+t*7,18,n*5+1.5),p(2+t*7,18,n*5+5)],M,1.5)
     ln([p(17,3+t*5,n*5+1.5),p(17,3+t*5,n*5+5)],D,1.5)
    }
   }
  }
  b(4,6,6,5,11.5,3,W,IC,B)
  break
 }
 finish('mini'+id,'0 0 48 48')
}
for(let i=0;i<5;i++)mini(i)
