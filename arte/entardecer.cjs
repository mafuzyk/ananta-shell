// SPDX-FileCopyrightText: 2026 Mafu
// SPDX-License-Identifier: GPL-3.0-or-later
// Arte original da Ananta. Execute com Node e @napi-rs/canvas 0.1.80.
// O plano de fundo e a folhagem usam a mesma grade em 16:9.
const { createCanvas, Path2D }=require("@napi-rs/canvas")
const { writeFileSync }=require("node:fs")
const W=1920,H=1080, horizon=700, scale=+process.argv[2] || 1.5
const pi=Math.PI, {sin,cos,max,min,exp,pow,abs}=Math
let seed=245084
function rand(a=0,b=1){seed=(1664525*seed+1013904223)>>>0;return a+(b-a)*(seed/4294967296)}
const choose=a=>a[Math.floor(rand(0,a.length))]
function sheet(){const c=createCanvas(W*scale,H*scale),g=c.getContext("2d");g.scale(scale,scale);return g}
let ctx=sheet()
function stops(g,colors){colors.forEach(([n,c])=>g.addColorStop(n,c)); return g}
function linear(top,bottom,colors){return stops(ctx.createLinearGradient(0,top,0,bottom),colors)}
function draw(col,path){ctx.fillStyle=col;ctx.fill(new Path2D(path))}
function oval(x,y,w,h,c,a=0){ctx.fillStyle=c;ctx.beginPath();ctx.ellipse(x,y,w,h,a,0,pi*2);ctx.fill()}
function glow(x,y,w,h,colors){ctx.save();ctx.translate(x,y);ctx.scale(w,h);ctx.fillStyle=stops(ctx.createRadialGradient(0,0,0,0,0,1),colors);ctx.fillRect(-1,-1,2,2);ctx.restore()}
function line(x,y,X,Y,c,w){ctx.strokeStyle=c;ctx.lineWidth=w;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(X,Y);ctx.stroke()}
function taper(x,y,X,Y,w,t,c){let a=Math.atan2(Y-y,X-x),u=sin(a),v=cos(a)
    ctx.fillStyle=c;ctx.beginPath();ctx.moveTo(x-u*w,y+v*w);ctx.lineTo(X-u*t,Y+v*t);ctx.lineTo(X+u*t,Y-v*t);ctx.lineTo(x+u*w,y-v*w);ctx.closePath();ctx.fill()}
function sky(){
    ctx.fillStyle=linear(0,horizon,[[0,"#100d25"],[.34,"#331b48"],[.63,"#813761"],[.81,"#ee6880"],[.94,"#ffa774"],[1,"#fff1b5"]]);ctx.fillRect(0,0,W,H)
    glow(968,740,1030,555,[[0,"#ffeda6ed"],[.21,"#ffc098be"],[.47,"#ff5b8c52"],[1,"#ff558200"]])
    glow(472,160,750,440,[[0,"#592b562a"],[1,"#a5347a00"]])
    glow(1910,517,830,622,[[0,"#541b56ce"],[1,"#84235700"]])
    for(let i=0;i<740;i++){
        const x=rand(0,W),y=rand(0,505),w=pow(rand(),5)*1.16+.23
        ctx.globalAlpha=rand(.29,.89)*(1-y/555)*(abs(x-960)<206?.36:1)
        oval(x,y,w,w,choose(["#ffffed","#ffbfaf","#d4b5f6"]))
        if(w>1.36) {line(x,y-4.3,x,y+4.3,"#ffdfd79a",.6);line(x-3.1,y,x+3.1,y,"#ffdfd79a",.68)}
    }
    ctx.globalAlpha=1
    for(let i=0;i<57;i++) {
        const x=rand(-65,W+65),y=rand(190,656),w=rand(48,488)*(y/685),h=rand(1,12)*(y/630)
        if (abs(x-960)<310 && y<503) continue
        ctx.save();ctx.translate(x,y);ctx.scale(x>960?-1:1,1);ctx.rotate(rand(-.01,.076))
        ctx.globalAlpha=rand(.1,.53)
        const hue=choose(["#5c274a57","#ef609081","#ff997c89","#ffd6a992"])
        draw(hue,`M ${-w*.5} 0 Q ${-w*.2} ${-h*1.4} ${w*.1} ${-h} L ${w*.03} ${-h*.6} Q ${w*.18} ${-h*.76} ${w*.5} 0 Q ${w*.1} ${h*.13} ${-w*.5} 0Z`)
        taper(w*-.4,h*.25,w*.2,h*.2,.2,rand(.2,1.7),hue)
        ctx.restore()
    }
    // Faixas de nuvens com bordas iluminadas.
    for(const p of [
        "M-60 199 Q27 228 142 266 C248 271 263 309 354 308 Q441 311 545 355 Q385 337 314 338 L433 358 Q255 326 73 338 L-40 327Z",
        "M1960 189 C1830 197 1739 286 1581 280 Q1520 285 1489 302 Q1380 296 1270 335 C1492 304 1540 355 1781 327 Q1696 359 1551 363 Q1798 365 1942 313Z",
        "M-22 435 C180 421 207 472 472 481 L415 485 Q517 486 688 531 Q489 496 322 507 L-25 531 Z",
        "M1925 312 Q1744 394 1502 409 L1576 413 Q1419 429 1310 477 Q1484 436 1557 446 Q1742 410 1763 424 L1936 371Z",
        "M1478 517 Q1313 542 1239 540 Q1191 545 1156 553 Q1321 548 1395 544 Z"
    ]){
        ctx.save();ctx.translate(-7,4);draw("#ff91822b",p);ctx.restore()
        draw(linear(230,560,[[0,"#3316337e"],[.55,"#85305b80"],[1,"#e7506d68"]]),p)
    }
}
function ridge(knots,rough,steps=8){
    function split(x,y,X,Y,s,d){
        if (d<=0 || X-x<1.2) {points.push([x,y]);return}
        const u=rand(.37,.63),m=x+(X-x)*u,n=y+(Y-y)*u+rand(-s,s)
        split(x,y,m,n,s*.55,d-1);split(m,n,X,Y,s*.55,d-1)
    }
    let points=[]
    for(let i=1;i<knots.length;i++){
        const [x,y]=knots[i-1],[X,Y]=knots[i]
        split(x,y,X,Y,rough*min(1,(X-x)/114),steps)
    }
    return points.concat([knots.at(-1)])
}
function pine(x,y,h,ink){
    const w=h*rand(.09,.21),t=rand(-.073,.078)*h
    taper(x,y,x+t,y-h,h*.023,.25,ink)
    for(let k=0;k<15;k++) {
        const u=rand(.014,.82),x0=x+t*(1-u),y0=y-h*(1-u)
        for(let side=-1;side<=1;side+=2){
            const len=w*side*(.16+u)*rand(.7,1.2)
            taper(x0,y0,x0+len,y0+abs(len)*rand(.38,.93),h*(.024+u*.033),0,ink)
        }
    }
}
function peak(knots,bottom,fill,rough,trees=0,c=""){
    const points=ridge(knots,rough)
    ctx.fillStyle=fill;ctx.beginPath();ctx.moveTo(points[0][0],bottom)
    for(const [x,y] of points)ctx.lineTo(x,y)
    ctx.lineTo(points.at(-1)[0],bottom);ctx.closePath();ctx.fill()
    if (trees) for(let i=0;i<points.length;i+=2) {
        const [x,y]=points[i];if(y<bottom-1 && rand()<.61) pine(x,y+2,2+pow(rand(),3)*trees,c||fill)
    }
}
function lamp(x,y,size=1){
    glow(x,y,6*size,6*size,[[0,"#ffd294ed"],[.29,"#ff8a4d7f"],[1,"#fb473800"]])
    oval(x,y,1.2*size,.78*size,"#ffdfaa")
}
function hill(){
    peak([[-16,380],[483,524],[626,571],[717,555],[867,620],[914,638],[951,654],[1045,619],[1105,588],[1170,603],[1248,547],[1326,525],[1392,537],[1638,410],[1980,400]],701,linear(450,708,[[0,"#943355"],[.71,"#d86475"],[1,"#ffb081"]]),24)
    peak([[-8,440],[117,366],[258,472],[292,454],[393,500],[486,485],[554,524],[620,550],[713,608],[760,604],[946,674],[1041,658],[1119,660],[1342,569],[1470,563],[1611,410],[1900,292],[1930,290]],701,linear(442,704,[[0,"#632653"],[.81,"#b94868"],[1,"#f89080"]]),18)
    peak([[-10,371],[182,420],[250,481],[373,544],[495,578],[550,556],[728,641],[781,634],[895,678],[1000,695],[1195,651],[1236,602],[1290,606],[1407,520],[1618,472],[1710,400],[1940,308]],701,linear(470,701,[[0,"#451d47"],[.8,"#94305c"],[1,"#dc6473"]]),15,6)
    glow(988,682,524,102,[[0,"#ffdc9eca"],[.27,"#ffbb968d"],[1,"#ffba8800"]])
    const mid=linear(440,710,[[0,"#35143c"],[.79,"#66204c"],[1,"#bb4565"]])
    peak([[-10,464],[133,407],[255,480],[332,562],[465,600],[527,619],[691,660],[781,672],[851,696],[934,701]],701,mid,14,17)
    peak([[1043,701],[1121,691],[1215,676],[1354,607],[1470,594],[1589,555],[1813,422],[1960,354]],701,mid,14,12)
    for(let i=0;i<86;i++){
        const x=choose([rand(513,803),rand(1201,1612)])
        lamp(x,rand(681,696),rand(.41,1.1))
    }
    glow(951,694,615,46,[[0,"#ffd790f2"],[.36,"#ff9b7477"],[1,"#ffa05200"]])
    // Margens cobertas de névoa.
    peak([[-23,439],[42,430],[213,584],[366,616],[476,661],[561,679],[638,696],[758,700]],701,linear(450,703,[[0,"#271333"],[1,"#5b1a42"]]),8,28)
    peak([[1265,701],[1297,689],[1417,655],[1493,641],[1596,539],[1684,532],[1813,474],[1950,331]],701,linear(412,703,[[0,"#1e1029"],[1,"#481638"]]),17,32)
    for (let i=0;i<106;i++){let x=rand(1487,1871);pine(x,659-(x-1491)*.34,rand(23,82),"#351030")}
}

function shrine(){
    ctx.save();ctx.translate(1443,672)
    const ink="#311029",shadow="#200f26"
    taper(0,-191,0,0,.75,4.2,ink)
    for(let t=0;t<8;t++) {let r=2+t*.4;oval(0,-182+5*t,r,1,ink)}
    oval(0,-154,5,5,ink)
    for(let level=0;level<3;level++){
        ctx.save()
        ctx.translate(0,-122+level*43)
        let f=1+level*.19
        ctx.scale(f,f)
        ctx.fillStyle=ink
        ctx.fillRect(-24,0,48,45)
        for(let i=0;i<9;i++) {
            ctx.fillStyle=choose(["#d64c43","#ff9a53","#87313e","#842c43"])
            ctx.fillRect(i*5-21.5,7,3.8,6)
        }
        ctx.fillStyle=shadow
        ctx.fillRect(-28,17,56,3)
        for(let side of [-1,1]) {
            ctx.save()
            ctx.scale(side,1)
            taper(21,0,21,26,1.2,1,shadow)
            taper(0,-19,37,1,4,1,ink)
            draw(ink,"M-2 -16 Q15 -8 42 -6 Q52 -6 54 -14 Q54 -6 48 -3 L33 5 L26 12 L0 10 Z")
            draw(shadow,"M-1 -21 Q26 -6 51 -8 Q40 0 12 0 L-1 1 Z")
            draw("#942b46","M0 -21 Q17 -10 41 -8 Q21 -9 0 -18 Z")
            taper(28,6,36,-3,2,.4,shadow)
            taper(0,13,34,13,1,1,ink)
            for(let j=0;j<9;j++)line(j*4,12,j*4,17,ink,.92)
            lamp(34,8,1.1)
            ctx.restore()
        }
        ctx.restore()
    }
    ctx.restore()
    peak([[1288,700],[1318,682],[1360,675],[1402,648],[1516,626],[1611,611],[1718,585],[1956,504]],701,linear(535,705,[[0,"#24102c"],[1,"#3e1432"]]),7,23)
    for(let x=1340;x<1522;x+=rand(5,15))lamp(x,661+cos(x*.032)*6+rand(-4,4),rand(.3,1.6))
    for(let x=562;x<698;x+=rand(3,17))lamp(x,688+sin(x*.044)*4,rand(.2,1.1))
    // Pássaros sobre a água.
    for(let i=0;i<19;i++){
        let x=470+i*15+rand(-17,17),y=468+(i-11)**2*.22+rand(-24,22)
        let s=rand(.17,.7)
        ctx.save();ctx.translate(x,y);ctx.rotate(rand(-.5,.42));ctx.scale(s,s)
        draw("#381830","M-20 -5 Q-5 -5 0 2 Q6 -4 17 -3 Q5 -2 1 6 Q-7 -3 -20 -5")
        ctx.restore()
    }
}
function water(){
    // Reflexo das montanhas sobre ondas de várias frequências.
    const width=ctx.canvas.width, h=Math.round(horizon*scale), sea=ctx.canvas.height-h
    const land=ctx.getImageData(0,h-sea,width,sea).data
    const dest=ctx.createImageData(width,sea),data=dest.data
    for(let y=0;y<sea;y++){
        const depth=y/sea,off=rand(-1,1)*depth*69
        for(let x=0;x<width;x++){
            let a=sin(.07*y+.015*x),b=sin(.182*y-.006*x),c=sin(y*.94+.016*x+3*a)
            let i=max(0,min(sea-1,Math.floor(sea-1-y+(1+depth*24)*(a*.4+b*.8+1.5*c)+rand(-2,2))))
            let j=max(0,min(width-1,Math.floor(x+off+(3+depth*64)*(a+b*.2+c*.78)+rand(-2,2))))
            const p=(y*width+x)*4,q=(i*width+j)*4
            const fade=.875/(1+depth*1.6),ripple=(a+b+c*.6)*3.5
            data[p]=land[q]*fade+12+ripple
            data[p+1]=land[q+1]*fade+5
            data[p+2]=land[q+2]*fade+19
            data[p+3]=255
        }
    }
    ctx.putImageData(dest,0,h)
    for(let i=0;i<1940;i++){
        let y=rand(0,H-horizon),t=1-y/(H-horizon),x=rand(0,W)
        ctx.globalAlpha=rand(.023,.27)*(.4+.6*t)
        let w=rand(2,47)*(1.35-t*.72)
        taper(x-w,y+horizon,x+w,y+horizon,.15,(1-t)*1.6+.15,choose(["#ff7a9a","#190b24","#1a101f","#ffaf83"]))
    }
    ctx.globalAlpha=1
    for(let i=0;i<435;i++) {
        const y=pow(rand(),1.75)*315,x=rand(-1,1)*(45+rand(0,y))
        ctx.globalAlpha=rand(.075,.72)*(1-y/359)*(1-abs(x)/(60+y))
        line(958+x-8,700+y,973+x+rand(2,29),700+y,choose(["#fff1a5","#ffa778","#ffd89c"]),rand(.4,1.5))
    }
    ctx.globalAlpha=1
    ctx.fillStyle=linear(773,1080,[[0,"#190b2100"],[1,"#0e0b22de"]])
    ctx.fillRect(0,773,W,310)
}
function boat(x,y,s) {
    ctx.save();ctx.translate(x,y);ctx.scale(s,s)
    draw("#210f27","M-64 -9 Q-12 2 65 -11 Q55 0 40 2 L-36 3 Q-54 2 -64 -9Z")
    draw("#39142b","M-20 -4 Q-14 -27 14 -23 Q29 -20 31 -3Z")
    draw("#28102a","M-2 -4 Q-2 -19 8 -23 Q19 -23 17 -2Z")
    line(-47,-7,-49,-36,"#31172a",1.5)
    line(-50,-35,-37,-33,"#301431",1.5)
    line(-40,-32,-40,-24,"#300c29",1)
    lamp(-40,-25,3.5)
    line(41,-11,49,-29,"#231432",1.4)
    taper(41,-6,42,-29,5,1.4,"#23142a")
    oval(42,-28,2.8,3.2,"#211327")
    taper(51,-29,63,10,.6,1,"#201321")
    line(-50,4,63,5,"#340e288a",2)
    for(let k=0;k<14;k++)oval(-39+rand(-4,4),9+k*2,rand(2,5),.4,"#ff9d6799")
    ctx.restore()
}
function bank() {
    const c="#140d23",d="#1b0e26"
    peak([[-9,454],[85,623],[196,698],[315,729],[454,732],[514,765],[568,773],[578,789],[716,814],[533,847],[443,889],[685,975],[756,1080],[805,1110]],1108,linear(566,1000,[[0,"#29122f"],[1,"#130c20"]]),18)
    peak([[1227,1084],[1346,992],[1436,962],[1390,898],[1587,811],[1650,745],[1718,715],[1872,610],[1958,542]],1104,d,19)
    peak([[-45,681],[92,736],[184,857],[313,890],[411,945],[774,1082]],1108,c,15)
    peak([[1301,1095],[1563,947],[1612,887],[1698,837],[1823,814],[1938,725]],1109,c,22)
    for(let i=0;i<260;i++) {
        let x=rand(0,442),q=1-x/440
        pine(x,731+rand(0,34),rand(21,171)*q+5,"#25112e")
    }
    for(let i=0;i<172;i++) {
        let x=rand(1670,1950),q=(x-1670)/280
        pine(x,766-rand(-17,31),rand(11,279)*q+22,"#180c26")
    }
    for(let i=0;i<3400;i++) {
        const side=choose([1,-1]), u=rand(0,744)
        let x=side>0?u:W-u,y=760+u*.486+rand(-10,180)+37*cos(x*.02)
        if(y>1197)continue
        const dx=rand(-32,46),dy=rand(4,100)
        taper(x,y,x+dx,y-dy,rand(.4,2),0,choose([c,c,c,c,d,d,d,"#341231","#46163a"]))
        if(i%17===2){
            for(let j=0;j<12;j++)oval(x+dx+rand(-11,11),y-dy+rand(-10,11),rand(.8,2.9),rand(.5,1.9),choose(["#8a2545","#b4476c","#581837","#361329"]),rand(-3,3))
        }
    }
    for(let i=0;i<81;i++) {
        const x=choose([rand(45,582),rand(1409,1880)]),y=rand(749,H+50)
        if(abs(960-x)>675 || y>927)lamp(x,y,rand(.4,1.2))
    }
}
function grain(c,k) {
    const data=c.getImageData(0,0,c.canvas.width,c.canvas.height)
    const p=data.data
    for(let i=0;i<p.length;i+=4){
        if(!p[i+3])continue
        let d=(rand()+rand()-1)*k
        p[i]+=d;p[i+1]+=d;p[i+2]+=d
    }
    c.putImageData(data,0,0)
}
sky();hill();shrine();water();boat(1128,770,.67);bank()
grain(ctx,6)
writeFileSync("entardecer.webp",ctx.canvas.toBuffer("image/webp",94))

// Folhagem pintada em um plano separado, para a entrada da cena.
ctx=sheet()
function petals(x,y,r,tone) {
    const [shade,middle,edge]=tone
    for(let i=0;i<Math.floor(r*1.56);i++){
        let a=rand(0,2*pi),l=pow(rand(),.52)*r
        let w=rand(1.5,7),p=x+cos(a)*l,q=y+sin(a)*l*.67
        oval(p,q,w*1.22,w*.68,choose([shade,shade,middle]),rand(0,pi))
    }
    for(let i=0;i<Math.floor(r*.8);i++){
        let a=rand(0,pi),l=rand(.34,1.35)*r
        let w=rand(1.2,5.9),p=x+cos(a)*l,q=y+sin(a)*l*.66
        for(let k=0;k<3;k++){
            let angle=a+k*pi*.71
            oval(p+w*.8*cos(angle),q+w*.8*sin(angle),w,w*.52,choose([edge,middle,middle]),angle)
        }
        if(rand()<.29) oval(p,q,w*.28,w*.33,"#ffb092")
    }
}
function branch(x,y,angle,length,w,n,tone) {
    let m=Math.ceil(rand(3,6))
    for(let j=0;j<m;j++){
        let a=angle+rand(-.3,.3),l=length*rand(.45,1.44)/m
        let xx=x+cos(a)*l,yy=y+sin(a)*l
        const size=w*(1-.63*j/m), s=size*.9
        taper(x,y,xx,yy,size,s,"#170a21")
        oval(x,y,size,size,"#170a21")
        if(size>=4) taper(x,y+size*.94,xx,yy+s*.94,size*.053,.28,"#6d2545")
        if (j<m-1 && j>0 && n>1 && rand()>.45) branch(xx,yy,a+choose([-1,1])*rand(.55,1.27),length*.41,size*.32,n-2,tone)
        if (n<2 && rand()>.62)petals(xx,yy,rand(4.6,15.4),tone)
        x=xx;y=yy;angle=a
    }
    if(n>0) {
        branch(x,y,angle+rand(.15,.67),length*rand(.49,.81),w*.53,n-1,tone)
        branch(x,y,angle-rand(.18,.69),length*rand(.54,.83),w*.56,n-1,tone)
    } else petals(x,y,rand(6,18),tone)
}
const dark=["#240c2a","#450e32","#ad3356"],bright=["#4f1338","#9c2754","#ef7384"],purple=["#190e2b","#34122e","#962a51"]
branch(-47,264,-.57,220,17,5,purple)
branch(45,-49,.14,265,12,4,dark)
branch(-35,97,.3,134,13,5,bright)
branch(1973,1067,-2.37,189,11,4,bright)
branch(1917,964,-2.24,152,11,4,dark)
for(let i=0;i<103;i++){
    const x=rand(0,597),y=rand(-5,346-x*.28)
    if(y<0)continue
    oval(x,y,rand(.8,4.5),rand(.51,1.97),choose(["#e56384","#b73866","#a53871","#7c265e"]),rand(-pi*.92,pi))
}
grain(ctx,6)
writeFileSync("cerejeira.webp",ctx.canvas.toBuffer("image/webp",94))
