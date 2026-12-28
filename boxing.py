"""Accueil de Rabais Flash QC."""
def hero(search, count, day):
    lead = f'{count:,}'.replace(',', ' ') + ' rabais triés au Québec'
    art = '<a class="leaqc" href="/offres-du-jour/"><img fetchpriority="high" src="/lea-rabais-flash.jpg" width="2172" height="724" alt="Léa de Rabais Flash Québec — Pour offrir ou te gâter. Voir les offres du jour"></a>'
    search = search.replace('Trouve-moi un deal','Rechercher').replace('Ex. : casque Sony, LEGO sous 50 $, cadeau pour elle','Produit, marque ou budget…')
    return (art, f'<a class="proof" href="#top5">✓ {lead}</a>' + search, "", "Des aubaines Amazon triées au Québec")

def selection(products, card, clearance_url):
    items = ''.join(card(x).replace('Voir le deal 👉','Voir sur Amazon').replace('<li ',f'<li data-off="{int(x.get("pct") or 0)}" ',1) for x in products)
    return f"""<section id="top5" class="topbox" aria-label="Notre sélection">
<div class="pickhead"><h2>Nos meilleures aubaines</h2><a href="/recherche/">Tous les rabais →</a></div>
<div id="quick" hidden role="group" aria-label="Filtrer notre sélection">
<button data-key="all" aria-pressed="true">Tous</button><button data-key="25">Moins de 25 $</button><button data-key="50">Moins de 50 $</button><button data-key="half">50 % et plus</button></div>
<ul class="deals" id="picks" aria-label="Aubaines en vedette">{items}</ul>
<div id="carousel-controls" role="group" aria-label="Défilement des aubaines" hidden>
<button id="prevpick" aria-controls="picks" aria-label="Aubaine précédente">←</button>
<button id="playpick" aria-controls="picks">Pause</button>
<button id="nextpick" aria-controls="picks" aria-label="Aubaine suivante">→</button></div>
<p class="partner"><a href="{clearance_url}" target="_blank" rel="sponsored nofollow noopener">Chercher « Liquidation de stocks » sur Amazon.ca →</a></p>
<p class="partner">Liens affiliés · Vérifie le prix et la livraison sur Amazon.ca.</p>
</section>""" + FILTER

FILTER = """<script>
(()=>{
 const list=document.querySelector('#picks'),bar=document.querySelector('#quick');
 const controls=document.querySelector('#carousel-controls'),toggle=document.querySelector('#playpick');
 const rows=Array.from(list.children),motion=matchMedia('(prefers-reduced-motion: reduce)');
 const matches=(row,key)=>key==='all'||(key==='half'?Number(row.dataset.off)>=50:Number(row.dataset.price)<Number(key));
 let paused=motion.matches, over=false, timer, visible=false;
 function schedule(){
   clearTimeout(timer);
   toggle.textContent=paused?'Reprendre':'Pause';
   if(paused||over||document.hidden||!visible||controls.hidden)return;
   timer=setTimeout(()=>{move(1);schedule()},3600);
 }
 function move(dir){
   const active=rows.filter(x=>!x.hidden),max=list.scrollWidth-list.clientWidth;
   if(active.length<2||max<2)return;
   const step=active[1].offsetLeft-active[0].offsetLeft;
   const wrap=dir>0?list.scrollLeft>=max-2:list.scrollLeft<=2;
   const left=wrap?(dir>0?0:max):list.scrollLeft+dir*step;
   list.scrollTo({left,behavior:wrap||motion.matches?'instant':'smooth'});
 }
 function refresh(){
   controls.hidden=list.scrollWidth<=list.clientWidth+1;
   schedule();
 }
 function pause(){paused=true;schedule()}
 for(const btn of bar.children){
   btn.hidden=!rows.some(row=>matches(row,btn.dataset.key));
   btn.onclick=()=>{
     for(const row of rows)row.hidden=!matches(row,btn.dataset.key);
     for(const b of bar.children)b.setAttribute('aria-pressed',b===btn);
     list.scrollLeft=0;refresh();
   };
 }
 document.querySelector('#prevpick').onclick=()=>{pause();move(-1)};
 document.querySelector('#nextpick').onclick=()=>{pause();move(1)};
 toggle.onclick=()=>{paused=!paused;schedule()};
 list.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'){over=true;schedule()}});
 list.addEventListener('pointerleave',()=>{over=false;schedule()});
 list.addEventListener('pointerdown',pause,{passive:true});
 list.addEventListener('focusin',pause);
 list.addEventListener('wheel',e=>{if(e.deltaX)pause()},{passive:true});
 document.addEventListener('visibilitychange',schedule);
 motion.addEventListener('change',pause);
 new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;schedule()},{threshold:0.3}).observe(list);
 new ResizeObserver(refresh).observe(list);
 bar.hidden=false;refresh();
})();
</script>"""

CSS = """
body{background:#f7f9fc;color:#111b2e}
body header.home{background:#081324!important;padding:0!important}
header.home .wrap{padding-top:60px;isolation:isolate;background:radial-gradient(ellipse at bottom,#174779,transparent 74%)}
header.home .logo{position:absolute;top:0;left:18px;margin:0;line-height:50px;font:bold italic 22px/50px Arial,sans-serif;letter-spacing:-1px}
header.home .logo svg{vertical-align:middle}
header.home .logo b{color:#ffd31b;font-weight:900}
.home .parcels{position:absolute;top:50px;left:0;width:100%;height:148px;z-index:-1;background:radial-gradient(#ffffff88 1px, transparent 1.5px) 0 0/77px 61px,radial-gradient(#fff9 1px, transparent 2px) 31px 14px/101px 79px;border-top:1px solid #ffffff25}
body header.home h1{display:table;position:relative;max-width:none;margin:0 auto!important;color:white!important;font:italic 1000 clamp(38px,6vw,72px)/1 Arial,sans-serif;letter-spacing:-.05em;text-shadow:0 3px 0 #96021b;transform:rotate(-2deg);padding:3px .55em}
.home h1:before{content:"";position:absolute;inset:0;background:#e30822;z-index:-1;clip-path:polygon(4% 6%,100% 0,96% 28%,99% 25%,94% 86%,97% 91%,0 100%,4% 75%,1% 77%,6% 14%,1% 16%)}
.home .proof{display:table;position:relative;background:#ffda15;color:#0a1320;font:bold italic clamp(15px,2vw,23px)/1.2 Arial,sans-serif;margin:-2px auto 14px;padding:6px 18px;transform:rotate(-2deg);text-decoration:none;border-radius:3px}
.home .upd{position:absolute;right:18px;top:0;margin:0;line-height:50px;color:#dde6f4;font-size:14px}
body header.home .rq{position:relative;max-width:830px;margin:0 auto;padding:6px;background:white;border:0;border-radius:17px;box-shadow:0 3px 16px #001b441a}
header.home{box-shadow:inset 0 -30px #f7f9fc}
.home .rq-t{display:none}
.home .rq #rq-f{flex-wrap:nowrap;gap:4px}
.home .rq #rq-q{flex:1;padding:10px;border:none}
.home .rq #rq-f button{width:auto;padding:10px 18px;background:#cf001b;color:white;box-shadow:none}
.home .rq-ch{margin:8px 3px 2px}
.home .rq-ch button{background:#f5f7fb;border:1px solid #dde3ed;color:#132238}
.home .rq-ch.mk>span:first-child{display:none}
.home #rq-r{padding:8px;color:#101c30}
main.wrap nav{background:#f7f9fc;border-bottom:1px solid #dee4ed}
main.wrap nav a,#quick button,#carousel-controls button{background:white;color:#101c30;border:1px solid #d9dfea;font:bold 14px Arial,sans-serif;padding:9px 14px;border-radius:999px;cursor:pointer}
main.wrap nav a[aria-current],#quick button[aria-pressed=true]{background:#ffda15;border-color:#ffda15}
#top5{margin:14px 0;padding:0}
.pickhead{display:flex;align-items:center;justify-content:space-between;gap:6px}
.pickhead h2{font:italic 900 clamp(19px,3vw,30px)/1.1 Arial,sans-serif;letter-spacing:-.05em;color:#101b30;margin:0}
.pickhead h2:before{content:"";display:inline-block;width:.44em;height:.8em;transform:skew(-17deg);background:#ed1025;margin-right:.35em}
.pickhead a{color:#bd0019;font-weight:bold}
#quick:not([hidden]){display:flex;gap:6px;overflow:auto;margin:12px 0}
#quick button{white-space:nowrap}
#picks{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin:0}
#picks .deal{border-color:#dfe4ed;gap:6px;overflow:hidden}
#picks [hidden]{display:none}
#picks .pic{aspect-ratio:1.2}
#picks .pic b{left:0;top:0;transform:rotate(-5deg);background:#dc001c;color:white;border-radius:20px;padding:4px 8px;font:bold 16px Arial}
#picks .badges{display:none}
#picks h3{color:#101c30;font:bold 15px/1.25 Arial,sans-serif;overflow-wrap:anywhere;-webkit-line-clamp:2}
#picks .px{margin-top:auto}
#picks .px b{background:#ffe03c;padding:2px 5px;border-radius:6px;color:#111;font-size:20px}
#picks .go,.home #rq-l .go{background:#d1001b;color:white;box-shadow:none;border-radius:24px;font:bold 14px/1.3 Arial,sans-serif;padding:12px 2px}
#picks .go:hover{background:#9b0015}

.partner{text-align:center;font-size:14px;color:#465771;margin:8px 0}
@media(max-width:999px){#picks{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:699px){
#picks{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
#picks .deal{padding:8px}
.home .parcels{width:110%;left:-5%;height:104px;top:42px}
header.home .wrap{overflow:hidden;padding:50px 10px 0}
header.home .logo{font-size:16px;left:10px;line-height:42px}
.home .upd{font-size:11px;right:10px;line-height:42px}
.home .proof{font-size:clamp(13px,3.7vw,17px);padding:6px 8px;margin-bottom:10px}
.home .rq #rq-f button{font-size:15px;padding:10px}
.home .rq #rq-q{padding:8px 4px;font-size:16px}
.home .rq-ch{margin:6px 0 0}
.home .rq-ch button{padding:4px 9px;font-size:14px}
main.wrap{padding:0 10px}main.wrap nav{margin:0 -10px;padding:6px 10px!important}
.pickhead a{font-size:13px;white-space:nowrap}
#quick button{font-size:13px;padding:9px 8px}
#picks .go{font-size:13px}
}
"""

CSS += """
.home .upd{display:block}
main.wrap nav{flex-wrap:nowrap;overflow-x:auto;justify-content:start;scrollbar-width:thin}
@media(min-width:1000px){
main.wrap nav{gap:4px}
main.wrap nav a{padding:7px 7px;font-size:13px}
#picks .pic{aspect-ratio:1.4}
#picks .px s{font-size:12px}
#picks .px{gap:3px}
#picks .px b{font-size:18px}
#picks .deal{padding:8px}
.home .rq-ch{margin-top:4px}
.home .rq-ch button{padding:4px 10px}
}
@media(max-width:699px){
main.wrap .bud{margin:10px -10px;padding:0 10px}
main.wrap .btg{grid-template-columns:repeat(2,minmax(0,1fr))}
main.wrap .bt{min-width:0;white-space:normal;overflow-wrap:anywhere}
main.wrap .bt span{white-space:normal}
}
@media(max-width:365px){
.home .upd{display:none}
.pickhead a{font-size:12px}
#picks .px b{font-size:17px}
}
"""

CSS += """
#picks{grid-template-columns:none;grid-auto-flow:column;grid-auto-columns:calc((100% - 50px)/6);overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;padding:4px 0}
#picks::-webkit-scrollbar{display:none}
#picks .deal{scroll-snap-align:start}
#picks .deal:focus-within{outline:3px solid #184ba3;outline-offset:-3px}
#carousel-controls:not([hidden]){display:flex;gap:10px;justify-content:center;align-items:center;margin:10px 0}
#carousel-controls button{min-width:44px;min-height:42px;font-size:18px}
#carousel-controls #playpick{font-size:14px;min-width:114px}
#carousel-controls button:hover{background:#ffda15}
@media(max-width:999px){#picks{grid-auto-columns:calc((100% - 20px)/3)}}
@media(max-width:699px){#picks{grid-auto-columns:calc((100% - 8px)/2)}}
"""

CSS += """
body header.home .wrap{padding:0 0 8px!important;background:#081324;max-width:1080px}
body header.home .logo{display:none!important}
body header.home h1{position:absolute!important;clip-path:inset(50%);width:1px;height:1px;overflow:hidden;padding:0!important}
.home .leaqc,.home .leaqc img{display:block;width:100%;height:auto;margin:0 auto}
.home .leaqc{max-width:870px}
body header.home .proof,body header.home .upd{position:static;display:inline-block!important;color:white;background:none;font:600 clamp(11px,1.5vw,15px)/1.3 Arial,sans-serif;transform:none;margin:7px 4px;padding:0}
body header.home .proof{color:#ffda15}
body header.home .rq{width:calc(100% - 18px);box-sizing:border-box}
.sportlead{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:12px 0;background:linear-gradient(115deg,#07182e,#153b64);border-left:6px solid #ffda15;border-radius:12px;padding:13px 18px;text-decoration:none;color:white!important;font:italic 900 clamp(18px,3vw,28px)/1.12 Arial,sans-serif}
.sportlead small{display:block;color:#ffdf48;font:700 13px/1.5 Arial,sans-serif}
.sportlead strong{background:#d50920;color:white;font:700 clamp(13px,2vw,18px)/1.2 Arial,sans-serif;border-radius:30px;padding:10px 14px;white-space:nowrap}
.sportlead:hover strong{background:#ffda15;color:#081324}
@media(max-width:520px){.sportlead{padding:9px}.sportlead strong{padding:9px}.home .upd{font-size:10px!important}}
"""
