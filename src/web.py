"""Builds docs/index.html - the one-page TechnoFunda Watchlist dashboard.

The page has everything built in (no server needed): SP and DT lists with marks,
200 EMA position and Chart buttons, today's changes, and the full history.
It is rebuilt after every robot run, so the hosted page always shows the latest data.
"""
import json
import os

from telegram import chart_url

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "index.html")

FRAGMENT = r"""<title>TechnoFunda Watchlist</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@75..100,600..800&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap">
<style>
/* Layout: sticky ledger header -> summary strip -> 4 tabs (SP · DT · Today · History) -> stock rows */
:root{
  --bg:#F2F4F7; --surface:#FFFFFF; --ink:#152033; --muted:#5D6878; --line:#DDE2E9;
  --accent:#2C47B8; --accent-soft:#E6EBFA;
  --up:#16794A; --up-soft:#E3F3EA; --down:#BE3329; --down-soft:#FBE7E5; --warn:#9A6408; --warn-soft:#FBF0DA; --e10:#16A34A; --e20:#DC2626; --e50:#2563EB; --e200:#EA580C;
  --f-display:"Archivo","Arial Narrow",system-ui,sans-serif;
  --f-body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;
  --f-mono:"IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#0D131B; --surface:#151D28; --ink:#E5EAF1; --muted:#93A0B1; --line:#253142;
  --accent:#93A8FF; --accent-soft:#1E2A4D;
  --up:#4FC48D; --up-soft:#15301F; --down:#F1786C; --down-soft:#3A1A17; --warn:#E5B456; --warn-soft:#352813; --e10:#4ADE80; --e20:#F87171; --e50:#60A5FA; --e200:#FB923C;
  color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#0D131B; --surface:#151D28; --ink:#E5EAF1; --muted:#93A0B1; --line:#253142;
  --accent:#93A8FF; --accent-soft:#1E2A4D;
  --up:#4FC48D; --up-soft:#15301F; --down:#F1786C; --down-soft:#3A1A17; --warn:#E5B456; --warn-soft:#352813; --e10:#4ADE80; --e20:#F87171; --e50:#60A5FA; --e200:#FB923C;
  color-scheme:dark}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{background:var(--bg);color:var(--ink);font:15px/1.5 var(--f-body);margin:0}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--surface)}
.wrap{max-width:1040px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
header{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--surface);border-bottom:1px solid var(--line)}
.hrow{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:baseline;justify-content:space-between;padding-block:14px 10px}
h1{font:800 22px/1.1 var(--f-display);font-stretch:85%;letter-spacing:.01em;margin:0;text-transform:uppercase}
h1 span{color:var(--accent)}
.runline{color:var(--muted);font-size:12.5px;font-family:var(--f-mono)}
.tabs{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none}
/* Tasks tab (1 Dec 2026) */
.tk-sum{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 14px}.tk-sum span{font:600 13px var(--f-body);padding:4px 10px;border-radius:999px;background:var(--surface);border:1px solid var(--line)}
.tk-g{margin:18px 0 6px;font:700 12px var(--f-body);letter-spacing:.07em;text-transform:uppercase;color:var(--muted)}
.tk{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin-bottom:8px;display:grid;grid-template-columns:minmax(0,1.45fr) minmax(0,1.05fr) minmax(0,1.4fr) auto;gap:6px 16px;align-items:center}
.tk.late,.tk.fail{border-color:var(--down);background:var(--down-soft)}.tk.pend{border-color:var(--warn)}
.tk .tkr{display:flex;flex-direction:column;gap:6px;align-items:stretch}.tk .tkrun{font-size:12px;padding:4px 10px}
.tk b.n{font:700 14.5px var(--f-body)}.tk .lt .lb{display:inline-block;min-width:68px;font:700 10.5px var(--f-body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}.tk .lt small{color:var(--muted)}.tk .lt>div+div{margin-top:3px}.tk .w{font-size:12.5px;color:var(--muted)}.tk .lt{font:500 12.5px var(--f-mono)}
.tk .bars{grid-column:1/-1;display:flex;flex-direction:column;gap:3px}.tk .pb{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)}
.tk .pb i{flex:0 0 160px;height:6px;border-radius:3px;background:var(--line);position:relative;overflow:hidden}.tk .pb i u{position:absolute;inset:0 auto 0 0;background:var(--up)}
.tk .st{font:700 12px var(--f-body);padding:3px 10px;border-radius:999px;white-space:nowrap;text-align:center}
.st.ok{background:var(--up-soft);color:var(--up)}.st.run{background:var(--accent-soft);color:var(--accent)}.st.late,.st.fail{background:var(--down);color:#fff}
.st.pend{background:var(--warn-soft);color:var(--warn)}.st.idle{background:var(--bg);color:var(--muted);border:1px solid var(--line)}
@media(max-width:720px){.tk{grid-template-columns:minmax(0,1fr) auto}.tk .lt{grid-column:1/-1}}

.tab{appearance:none;border:0;background:none;color:var(--muted);font:600 14px var(--f-body);padding:10px 14px 12px;cursor:pointer;border-bottom:3px solid transparent;white-space:nowrap}
.tab[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--accent)}
.tab:focus-visible,button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.tab b{font:500 12px var(--f-mono);margin-left:6px;padding:1px 7px;border-radius:999px;background:var(--bg);color:var(--ink)}
.tab b.bad{background:var(--down);color:#fff}
main{padding-block:18px 56px}
.strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:18px}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.stat .k{font-size:11.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted)}
.stat .v{font:700 26px/1.2 var(--f-display);font-variant-numeric:tabular-nums}
.stat .v small{font:500 13px var(--f-body);color:var(--muted);margin-left:4px}
.tools{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.tools input{flex:1 1 220px;min-width:0}
input,select{font:15px var(--f-body);color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:9px 11px}
.list{display:flex;flex-direction:column;gap:8px}
.row{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,2.4fr) minmax(86px,.3fr) auto;gap:10px 16px;align-items:center}
.row .mk{min-width:0}.row .mk .top{font-size:11px}.row .mk .top b{font-size:12px}.row .mk .bar{height:6px}
.nmline{display:flex;align-items:baseline;gap:4px 10px;flex-wrap:wrap}
.nmline .px{font-size:14px;color:var(--ink);white-space:nowrap}
.row .meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}.meta .tgt{font-size:12px;white-space:nowrap}.meta .tgt b{font-family:var(--f-mono);font-weight:600}
.cat{appearance:none;display:block;width:100%;min-width:0;text-align:left;font:13px/1.4 var(--f-body);color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:6px 10px;cursor:pointer}
.cat:hover{border-color:var(--accent)}
.cat .ct{display:block;font:700 10.5px var(--f-body);letter-spacing:.07em;text-transform:uppercase;color:var(--accent);margin-bottom:2px}
.cat .cx{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.cat.none{cursor:default;color:var(--muted);font-style:italic}.cat.none:hover{border-color:var(--line)}
.cat.biz .ct{color:var(--ink)}.sun{display:inline-block;font:700 10.5px var(--f-mono);letter-spacing:0;padding:0 6px;border-radius:999px;margin-left:4px;background:var(--bg);border:1px solid var(--line);color:var(--muted)}
.sun.hi{background:var(--up-soft);color:var(--up);border-color:transparent}.sun.mid{background:var(--accent-soft);color:var(--accent);border-color:transparent}
.cat .sb{font-weight:600}
.explain{background:var(--surface);border:1px solid var(--line);border-radius:10px;margin:0 0 12px;padding:0 14px}
.explain summary{cursor:pointer;padding:10px 0;font:600 13.5px var(--f-body);color:var(--accent)}
.ex-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;padding:0 0 12px;font-size:13px;line-height:1.5}
.ex-grid p{margin:4px 0}.ex-grid ul{margin:4px 0;padding-left:18px}
@media(max-width:820px){.ex-grid{grid-template-columns:1fr}}
.rk{cursor:pointer;margin-left:8px;font-size:11px;padding:1px 8px}
.order.wide.two{width:min(980px,calc(100vw - 24px))}
.bizcat{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:16px}.bizcat>.cs{border-top:0;padding-top:0}
.bizcat>.cs+.cs{border-left:1px solid var(--line);padding-left:16px}.bizcat>div>.cs:first-child{border-top:0;padding-top:0}.bizcat>div+.cs{border-left:1px solid var(--line);padding-left:16px;border-top:0;padding-top:0}
@media(max-width:760px){.bizcat{grid-template-columns:1fr}.bizcat>.cs+.cs,.bizcat>div+.cs{border-left:0;padding-left:0;border-top:1px solid var(--line);padding-top:10px}}
.cs h5{margin:12px 0 4px;font:700 13px var(--f-body);color:var(--ink)}
.order .catbody .bizcat p.about{font-size:14px}
.sunl{margin:4px 0 0;padding-left:20px;font-size:12.5px;color:var(--muted)}.sunl li.me{color:var(--ink);font-weight:700}
.order .oh.cat{background:var(--accent)}
.order .oh .ohr{display:flex;align-items:center;gap:8px;flex-shrink:0}.secnav{display:flex;align-items:center;gap:6px}
.secnav .btn{padding:5px 10px;font-size:13px}.secnav .small{color:#fff;opacity:.9;white-space:nowrap}
@media(max-width:520px){.order .oh.cat{flex-wrap:wrap}.order .oh.cat h3{flex:1 1 100%}.order .oh .ohr{width:100%;justify-content:space-between}}
.sx-legend{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.sx-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:flex-end}.sx-tools select{max-width:100%;font-size:14px;padding:7px 10px}
.phs{display:inline-block;font-size:12px;line-height:1.5;padding:1px 8px;border-radius:999px;background:var(--bg);border:1px solid var(--line);white-space:nowrap}
.phs.m-good{background:var(--up-soft);border-color:transparent}.phs.m-bad{background:var(--down-soft);border-color:transparent}
.phs.m-imp{background:var(--accent-soft, #E6ECFB);border-color:transparent}.phs.m-weak{background:var(--warn-soft);border-color:transparent}
.sx-cycle{font-size:13px;margin:0 0 8px;padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:var(--surface);line-height:1.9}.ar{color:var(--muted);margin:0 2px}
button.phs{font:inherit;font-size:12.5px;color:var(--ink);cursor:pointer;padding:4px 10px}button.phs:hover{border-color:var(--accent)}
button.phs[aria-pressed="true"]{outline:2px solid var(--ink);outline-offset:1px;font-weight:600}.sx-legend{align-items:center}.sx-legend small{font-size:12px}
.sx-list{display:flex;flex-direction:column;gap:6px}
.sx{appearance:none;font:inherit;color:var(--ink);text-align:left;cursor:pointer;background:var(--surface);border:1px solid var(--line);border-radius:10px;
  padding:10px 12px;display:grid;grid-template-columns:minmax(0,1.5fr) repeat(5,minmax(60px,.45fr)) minmax(96px,.7fr);gap:6px 8px;align-items:center}
.sx:hover{border-color:var(--accent)}
.sx-n b{display:block;font-weight:600}.sx-n small{color:var(--muted);font-size:12px}
.sv{display:flex;flex-direction:column;align-items:flex-end;font:600 13.5px var(--f-mono);padding:3px 6px;border-radius:6px}
.sv small{font:500 10.5px var(--f-body);color:var(--muted)}.sv.sel{outline:1px solid var(--line)}.sv.beat,td.beat{background:var(--up-soft)}
.sx-p{display:flex;flex-direction:column;align-items:flex-end;gap:2px}.sx-p small{font-size:11.5px}
.secchart{height:240px;border:1px solid var(--line);border-radius:8px;overflow:hidden;position:relative}
.sx-key{display:flex;gap:14px;font-size:12.5px;color:var(--muted)}.sx-key i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:5px;vertical-align:middle}
#secbody{gap:10px}#secbody .tbl table{min-width:0;font-size:12.5px}#secbody .tbl td,#secbody .tbl th{padding:6px 6px}#secbody .tbl td,#secbody .tbl th{padding:6px 8px}#secbody .ra{text-align:right;white-space:nowrap}#secbody .tbl td:first-child{min-width:84px}
@media (max-width:520px){#secbody .tbl table{font-size:11px}#secbody .tbl td,#secbody .tbl th{padding:5px 3px}#secbody .tbl td:first-child{min-width:72px}#secbody .xc{font-size:10px;padding:0 4px}}
@media (max-width:720px){.sx{grid-template-columns:repeat(5,minmax(0,1fr));gap:6px 4px}.sx .sv{font-size:12px;padding:3px 3px}.sx-n{grid-column:1/-1}.sx-p{grid-column:1/-1;flex-direction:row;justify-content:space-between;align-items:center}}

.order.wide{width:min(560px,calc(100vw - 24px))}
.cs{border-top:1px solid var(--line);padding-top:10px}.cs:first-child{border-top:0;padding-top:0}
.cs h4{margin:0 0 6px;font:700 14px var(--f-body);color:var(--ink)}.cs h4 small{font-weight:500;color:var(--muted);margin-left:4px}
.cs .nv{display:flex;flex-wrap:wrap;gap:6px}.cs .nv span{font-size:13px;padding:3px 8px;border-radius:6px;background:var(--bg);border:1px solid var(--line)}
.cs .nv b{font-family:var(--f-mono);font-weight:600}
mark.g,.cs .nv span.g{background:var(--up-soft);color:var(--ink);border-color:transparent}mark.g{padding:0 2px;border-radius:3px}
.cs .nv span.r b{color:var(--down)}
.cs .pt{font:700 20px var(--f-mono)}.cs .how{font-size:12.5px;color:var(--muted);margin-top:2px}
.cat .cx mark.g{padding:0 1px}
.gd{margin-top:10px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg)}.gd h5{margin:0 0 6px;font:700 13px var(--f-body);color:var(--ink)}.gd h5 small{font-weight:500;color:var(--muted);margin-left:4px}
.gd .gl{display:grid;grid-template-columns:130px 1fr;gap:8px;font-size:13px;padding:3px 0;border-top:1px dashed var(--line)}.gd .gl:first-of-type{border-top:0}.gd .gk{color:var(--muted)}.gd .gk small{font-family:var(--f-mono);font-size:11px}
.gd b{font-family:var(--f-mono);font-weight:600}.gd b.up{color:var(--up)}.gd b.down{color:var(--down)}
.gd .gl.inc,.gd .gl.dec{border-top-color:transparent;border-radius:6px;padding:4px 6px;margin:2px -6px}.gd .gl.inc{background:var(--up-soft)}.gd .gl.dec{background:var(--down-soft)}
.gd .gl.inc .gk,.gd .gl.dec .gk{color:var(--ink)}
.ann{margin:0;padding:0;list-style:none;display:grid;gap:4px}.ann li{font-size:13px;padding:4px 6px;border-radius:6px;line-height:1.4}.ann li.nw{background:var(--warn-soft)}
.ann .ad{font:12px var(--f-mono);color:var(--muted)}.ann .ak{font-size:11.5px;font-weight:600;padding:1px 6px;border-radius:10px;background:var(--bg);border:1px solid var(--line)}.ann a{color:var(--ink)}
.nb{font-size:11px;font-weight:700;color:var(--warn);margin-left:4px}
.ranges .vz{display:inline-flex;gap:4px;margin-left:6px}.ranges .vz .rg{min-width:34px}
.gd .gwarn{margin-top:6px;font-size:12.5px;font-weight:600;color:var(--down)}
@media(max-width:520px){.gd .gl{grid-template-columns:1fr;gap:0}}
.order .catbody p{margin:0;font-size:15px;line-height:1.6}
.order .catbody p.src{font-size:12.5px;line-height:1.5}
.order .catbody .src{margin:0}
.order .catbody .src a{color:var(--accent)}
.row.dt{border-left:4px solid var(--down)}
.nm{font-weight:600;line-height:1.3}
.linkish{appearance:none;border:0;background:none;padding:0;color:var(--ink);font:inherit;font-weight:600;text-align:left;cursor:pointer}
.linkish:hover{color:var(--accent)}
.meta{color:var(--muted);font-size:12.5px;margin-top:2px}
.sym{font-family:var(--f-mono);font-size:12.5px;color:var(--ink)}
.chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}
.chip{font-size:11.5px;padding:1px 8px;border-radius:999px;background:var(--accent-soft);color:var(--accent);white-space:nowrap}
.num{font-family:var(--f-mono);font-variant-numeric:tabular-nums}
.px{font:500 15px var(--f-mono)}
.ema{font-size:12.5px;margin-top:2px}
.up{color:var(--up)}.down{color:var(--down)}.warn{color:var(--warn)}.mut{color:var(--muted)}
.mk{display:flex;flex-direction:column;gap:5px;min-width:0}
.mk .top{display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:var(--muted)}
.mk .top b{font:600 14px var(--f-mono);color:var(--ink);white-space:nowrap}
.bar{position:relative;height:8px;border-radius:4px;background:var(--bg);border:1px solid var(--line);overflow:hidden}
.bar i{position:absolute;inset:0 auto 0 0;background:var(--accent);border-radius:3px}
.bar.low i{background:var(--down)}
.bar u{position:absolute;top:-2px;bottom:-2px;width:2px;background:var(--ink);opacity:.55}
.acts{display:flex;flex-direction:column;gap:6px;align-items:flex-end}
.acts .r1,.acts .r2{display:flex;gap:6px}
.btn.buy,.btn.sell{color:#fff;font:800 13px var(--f-display);justify-content:center;letter-spacing:.02em}
.acts .btn.buy,.acts .btn.sell{width:32px;height:28px;padding:0;border-radius:7px}
.btn.buy{background:#15803D;border-color:#15803D}.btn.sell{background:#C62828;border-color:#C62828}
.btn.buy:hover{background:#166534}.btn.sell:hover{background:#B71C1C}
.pos{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:4px 18px;align-items:baseline;border-top:1px dashed var(--line);padding-top:8px;font-size:13px;color:var(--muted);cursor:pointer;
  background:none;border-left:0;border-right:0;border-bottom:0;text-align:left;font-family:inherit}
.pos b{font:600 13.5px var(--f-mono);color:var(--ink)}
.pos .pl{font:700 13.5px var(--f-mono)}
.pos .tag{font:700 11px var(--f-body);letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}
.pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-bottom:12px}
.order{position:fixed;z-index:26;left:50%;top:50%;transform:translate(-50%,-50%);width:min(420px,calc(100vw - 24px));max-height:calc(100vh - 24px);overflow:auto;
  background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:0 18px 50px rgba(0,0,0,.3)}
.order .oh{padding:14px 16px;color:#fff;display:flex;justify-content:space-between;align-items:center;gap:10px}
.order .oh.buy{background:#15803D}.order .oh.sell{background:#C62828}
.order .oh h3{margin:0;font:700 18px var(--f-display)}
.order .oh .x{background:rgba(255,255,255,.15);border-color:rgba(255,255,255,.35);color:#fff}
.order .ob{padding:14px 16px;display:flex;flex-direction:column;gap:12px}
.order .fr{display:grid;grid-template-columns:120px 1fr;gap:8px;align-items:center}
.order .fr label{font-size:13px;color:var(--muted)}
.order .seg{display:flex;gap:4px;flex-wrap:wrap}
.order .seg button{appearance:none;flex:1;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:8px;padding:7px 8px;font:600 13px var(--f-body);cursor:pointer}
.order .seg button[aria-pressed="true"]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.order .est{display:flex;justify-content:space-between;font-size:14px;border-top:1px solid var(--line);padding-top:10px}
.order .est b{font-family:var(--f-mono)}
.order .place{width:100%;justify-content:center;padding:11px;font-size:15px}
.order .place:disabled{opacity:.5;cursor:not-allowed}
.order .note{font-size:12.5px;color:var(--muted);margin:0}
.btn{display:inline-flex;align-items:center;gap:4px;font:600 13px var(--f-body);padding:7px 11px;border-radius:8px;text-decoration:none;border:1px solid var(--line);color:var(--ink);background:var(--surface);cursor:pointer;white-space:nowrap}
.btn.pri{background:var(--accent);border-color:var(--accent);color:var(--surface)}
details{grid-column:1/-1}
summary{cursor:pointer;color:var(--muted);font-size:12.5px;list-style:none}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸ ";}
details[open] summary::before{content:"▾ "}
.checks{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-top:8px}
.ck{display:flex;gap:8px;align-items:flex-start;font-size:13px;padding:7px 9px;border-radius:8px;background:var(--bg)}
.ck .ic{font-weight:700;width:16px;flex:none;text-align:center}
.ck .d{color:var(--muted);font-size:12px;font-family:var(--f-mono)}
.empty{background:var(--surface);border:1px dashed var(--line);border-radius:10px;padding:28px 16px;text-align:center;color:var(--muted)}
h2{font:700 15px var(--f-display);text-transform:uppercase;letter-spacing:.05em;margin:22px 0 8px;display:flex;gap:8px;align-items:center}
h2 .cnt{font:500 12px var(--f-mono);padding:1px 8px;border-radius:999px;background:var(--surface);border:1px solid var(--line)}
.ev{background:var(--surface);border:1px solid var(--line);border-radius:10px;display:flex;flex-direction:column}
.ev>div{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;padding:10px 14px;border-top:1px solid var(--line);align-items:center}
.ev>div:first-child{border-top:0}
.ev .why{grid-column:1/2;color:var(--muted);font-size:12.5px;font-family:var(--f-mono);overflow-wrap:anywhere}
.perf{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.l2{margin-top:12px}
.yrsplit{margin-bottom:8px;grid-template-columns:repeat(2,minmax(0,1fr))}.yrsplit .v{font-size:22px}
@media (max-width:520px){.yrsplit{grid-template-columns:1fr}}
tr.best td{background:var(--up-soft)}
tr.avg td{background:var(--bg)}
.st-note.mood.m-good{background:var(--up-soft)}.st-note.mood.m-bad{background:var(--down-soft)}
.capc{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:10px;background:var(--accent-soft);border-radius:8px;padding:10px}
.capc .k{font-size:11.5px;color:var(--muted)}.capc .v{font:700 17px var(--f-mono)}.capc .mut{font-size:11.5px}
@media (max-width:520px){.capc{grid-template-columns:1fr}}
.pcol{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px;min-width:0}
.ph2{font-weight:700;margin-bottom:8px}.ph2 .mut{font-weight:400;font-size:12.5px}
.kv small{font-size:12px}
.eq{width:100%;height:120px;margin-top:10px;display:block}
.eq polyline{fill:none;stroke-width:2;vector-effect:non-scaling-stroke}.eqU{stroke:var(--up)}.eqD{stroke:var(--down)}
.eq0{stroke:var(--line);stroke-width:1;vector-effect:non-scaling-stroke;stroke-dasharray:4 3}
.eqlab{display:flex;justify-content:space-between;font:11.5px var(--f-mono);color:var(--muted)}
.ready{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:4px;font-size:13.5px}
#v-strategy td.num{white-space:nowrap}
#v-strategy .ra{text-align:right}
.yrs{display:flex;flex-wrap:wrap;gap:6px}
.yrc{font:500 12.5px var(--f-mono);padding:3px 8px;border-radius:7px;border:1px solid var(--line)}
.yrc.pos{background:var(--up-soft);color:var(--up)}.yrc.neg{background:var(--down-soft);color:var(--down)}
details.bt{margin-top:10px}details.bt summary{cursor:pointer;font-weight:600;color:var(--accent)}
@media (max-width:820px){.perf{grid-template-columns:1fr}}
.st-head{display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:10px}
.st-note{background:var(--warn-soft);color:var(--ink);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:13.5px;margin-bottom:12px}
.st-form{display:flex !important;flex-direction:column;gap:10px;margin-bottom:12px}
.st-form .fr{display:flex;flex-direction:column;gap:4px}.st-form label{font-size:12.5px;color:var(--muted)}
.st-form input,.st-form select{width:100%;max-width:420px}
.st-acts{display:flex;gap:8px;flex-wrap:wrap}
.st-list{display:flex;flex-direction:column;gap:8px}
.st{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:10px 16px;align-items:center}
.st.on{border-left:4px solid var(--up)}
.st-name{font-weight:700;font-size:15.5px}
.st-state{margin-top:6px;font-size:13px;color:var(--muted);display:flex;gap:8px;align-items:center}
.st-btns{display:flex;gap:6px}
.sw{position:relative;width:52px;height:30px;flex:none;cursor:pointer}
.sw input{position:absolute;opacity:0;width:100%;height:100%;margin:0;cursor:pointer}
.sw span{position:absolute;inset:0;border-radius:999px;background:var(--line);transition:background .2s}
.sw span::after{content:"";position:absolute;top:3px;left:3px;width:24px;height:24px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.3);transition:transform .2s}
.sw input:checked+span{background:var(--up)}.sw input:checked+span::after{transform:translateX(22px)}
.sw input:focus-visible+span{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:720px){.st{grid-template-columns:minmax(0,1fr) auto}.st-btns{grid-column:1/-1}}
.pill{font:600 11px var(--f-body);letter-spacing:.04em;text-transform:uppercase;padding:2px 8px;border-radius:999px;white-space:nowrap}
.p-add{background:var(--up-soft);color:var(--up)}.p-dt{background:var(--down-soft);color:var(--down)}
.p-sp{background:var(--accent-soft);color:var(--accent)}.p-rem{background:var(--down-soft);color:var(--down)}
.p-warn{background:var(--warn-soft);color:var(--warn)}
.tbl{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;min-width:640px;font-size:13.5px}
th,td{text-align:left;padding:9px 12px;border-top:1px solid var(--line);vertical-align:top}
th{border-top:0;font-size:11.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);font-weight:600}
td.r{color:var(--muted);font-family:var(--f-mono);font-size:12.5px}
/* the chart library lays itself out with a table: keep the page's table style away from it */
.chartbox table,.secchart table{min-width:0;width:auto;border-collapse:separate;font-size:inherit}.chartbox td,.chartbox th,.secchart td,.secchart th{padding:0;border:0;vertical-align:initial}
.note{color:var(--muted);font-size:12.5px;margin-top:22px;max-width:70ch}
@media (max-width:720px){
  .row{grid-template-columns:minmax(0,1fr) auto}
  .row .cat{grid-column:1/-1;order:2}
  .row .cat.biz{order:1}
  .row .mk{grid-column:1/-1;order:3;width:25%;min-width:110px}
  .row .acts{grid-column:1/-1;order:4;flex-direction:row;align-items:center;justify-content:flex-start}
  .row .pricecol{text-align:right}
}
@media (prefers-reduced-motion:no-preference){.bar i{transition:width .4s ease}}
/* Stock viewer: opens inside the page (75% of a laptop screen), stock card on top, chart below */
.scrim{position:fixed;inset:0;z-index:20;background:rgba(10,14,20,.45)}
main.wide{max-width:max(1080px,80vw)}
.pcard{background:var(--surface);border:1px solid var(--line);border-radius:10px;margin-top:10px}
.pbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 12px;padding:0 8px;border-bottom:1px solid var(--line)}
.pcard .ptabs{margin-top:0;flex:0 1 auto;min-width:0}
.pn{display:flex;gap:6px;align-items:center;padding:6px 0;margin-left:auto}
.pn .cnt{font:500 12.5px var(--f-mono);color:var(--muted);min-width:70px;text-align:center;white-space:nowrap}
.pn .btn{padding:6px 10px;font-size:13px}
.codes{display:inline-flex;flex-wrap:wrap;gap:4px;vertical-align:middle}
.xc{font:600 11.5px var(--f-mono);padding:1px 6px;border-radius:5px;border:1px solid var(--line);color:var(--ink);background:var(--bg);white-space:nowrap}
.xc em{font-style:normal;color:var(--muted);font-weight:500;margin-right:3px}
@media (max-width:720px){.pn{width:100%;justify-content:space-between;border-top:1px solid var(--line)}.pcard .ptabs{width:100%}}
.ph{background:var(--surface);border-bottom:1px solid var(--line);padding:14px max(16px,env(safe-area-inset-right,0px)) 0 16px}
.ph-top{display:flex;gap:12px;align-items:flex-start;justify-content:space-between}
.ph h3{font:700 19px/1.2 var(--f-display);margin:0}
.ph .meta{margin-top:4px}
.x{appearance:none;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:8px;width:36px;height:36px;font-size:18px;cursor:pointer;flex:none}
.ph-stats{display:flex;flex-wrap:wrap;gap:6px 16px;margin:10px 0 4px;font-size:13px;color:var(--muted)}
.ph-stats b{color:var(--ink);font:600 14px var(--f-mono)}
.ptabs{display:flex;gap:2px;margin-top:6px;overflow-x:auto;scrollbar-width:none}
.ptabs::-webkit-scrollbar{display:none}
.ptabs .tab{padding:10px 12px 12px}
@media (max-width:420px){.tabs .tab{padding:10px 9px 12px}.tab b{margin-left:4px;padding:1px 5px}.ptabs .tab{padding:10px 8px 12px}}
.pb{padding:14px 16px 20px}
.ranges{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;align-items:center}
.rg{appearance:none;font:600 12.5px var(--f-body);padding:5px 10px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--muted);cursor:pointer}
.rg[aria-pressed="true"]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;color:var(--muted);margin-left:auto}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:middle;margin-right:5px}
.legend button{appearance:none;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:999px;padding:3px 9px;font:500 12px var(--f-body);cursor:pointer}
.legend button[aria-pressed="false"]{opacity:.45;text-decoration:line-through}
.ohlc{position:absolute;left:8px;top:6px;z-index:3;pointer-events:none;font:500 12.5px/1.45 var(--f-mono);color:var(--ink);
  background:color-mix(in srgb,var(--surface) 82%,transparent);padding:3px 8px;border-radius:6px;max-width:calc(100% - 90px)}
.ohlc .t{color:var(--muted);font-family:var(--f-body)}
.ohlc .t .cp{color:var(--ink);font:600 12.5px var(--f-mono)}
.ohlc em{font-style:normal;color:var(--muted);margin:0 2px 0 6px}
.ohlc em:first-child{margin-left:0}
.ohlc .u{color:var(--muted);font-family:var(--f-body);font-size:11.5px}
.chartbox{position:relative;height:clamp(360px,64vh,820px);background:var(--surface);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.kgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.kv{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.kv .k{font-size:11.5px;color:var(--muted)}
.kv .v{font:600 15px var(--f-mono);font-variant-numeric:tabular-nums}
.grp{font:700 12px var(--f-display);text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin:16px 0 6px}
.grp:first-child{margin-top:0}
.qt table{min-width:520px}
.qt td,.qt th{text-align:right;font-family:var(--f-mono);font-size:12.5px;white-space:nowrap}
.qt td:first-child,.qt th:first-child{text-align:left;font-family:var(--f-body)}
.tlinks{display:flex;flex-wrap:wrap;gap:6px;margin-left:auto}
.tlinks .btn{padding:5px 10px;font-size:12.5px}
@media (max-width:720px){.tlinks{margin-left:0;width:100%}.tlinks .lg{display:none}}
.plinks{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.src{color:var(--muted);font-size:12px;margin-top:10px}
/* Compact layout while a chart is open (laptop): everything fits on one screen */
@media (min-width:721px){
  body.viewing #note{display:none}
  body.viewing .hrow{padding-block:6px 2px}
  body.viewing h1{font-size:18px}
  body.viewing .tabs .tab{padding:5px 12px 7px}
  body.viewing main.wide{padding-block:8px 6px}
  body.viewing #p-row .row{padding:7px 12px;gap:6px 16px}
  body.viewing #p-row .acts{flex-direction:row;align-items:center}
  body.viewing .pcard{margin-top:6px}
  body.viewing .pcard .ptabs .tab{padding:7px 10px 8px}
  body.viewing .pn{padding:3px 0}
  body.viewing .pn .btn{padding:4px 9px}
  body.viewing .pb{padding:8px 12px 6px}
  body.viewing .ranges{margin-bottom:5px}
  body.viewing .rg,body.viewing .legend button{padding:3px 9px}
  body.viewing .tlinks .btn{padding:3px 9px}
  body.viewing .src{margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
}
@media (max-width:720px){.chartbox{height:clamp(320px,58vh,560px)}.pb{padding:12px 10px 16px}}
.aform{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px}
.aform input{width:130px}
.cmd{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px}
.cmd code{font:500 14px var(--f-mono);background:var(--surface);border:1px dashed var(--accent);color:var(--ink);padding:8px 10px;border-radius:8px;user-select:all;overflow-wrap:anywhere}
.ctx{position:fixed;z-index:30;min-width:250px;max-width:calc(100vw - 24px);background:var(--surface);border:1px solid var(--line);border-radius:10px;
  box-shadow:0 10px 30px rgba(0,0,0,.22);padding:6px;display:flex;flex-direction:column}
.ctx .hd{font:600 12px var(--f-mono);color:var(--muted);padding:6px 10px 4px}
.ctx button{appearance:none;border:0;background:none;color:var(--ink);text-align:left;font:500 14px var(--f-body);padding:9px 10px;border-radius:7px;cursor:pointer}
.ctx button:hover,.ctx button:focus-visible{background:var(--accent-soft);outline:none}
.toast{position:fixed;z-index:31;left:50%;transform:translateX(-50%);bottom:max(20px,env(safe-area-inset-bottom,0px));background:var(--ink);color:var(--surface);
  border-radius:10px;padding:10px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;max-width:calc(100vw - 32px);font-size:14px;box-shadow:0 8px 24px rgba(0,0,0,.25)}
.toast code{font:600 13px var(--f-mono)}
.toast a{color:var(--surface);font-weight:700}
.ev .btn{grid-column:2;justify-self:end}
.steps{margin:12px 0 0;padding-left:20px;color:var(--muted);font-size:13.5px;display:flex;flex-direction:column;gap:4px}

.cs.mg{margin-top:12px}.mgl{margin:4px 0 6px 18px;padding:0}.mgl li{margin:2px 0}.sun.lo{background:color-mix(in srgb,var(--down) 15%,transparent);color:var(--down)}
.mgv{margin:4px 0 6px}.mgr{display:flex;gap:8px;font-size:13px;line-height:1.4;padding:3px 0;border-top:1px dashed var(--line)}.mgk{flex:0 0 118px;color:var(--muted);white-space:nowrap}.mgp{font-size:11px;font-weight:500;margin-left:6px;letter-spacing:.5px}.mgd{margin-top:6px}.rbox{margin-top:6px;font-size:12px}.rbox summary{cursor:pointer;color:var(--accent,#3150d6)}
table.rtab{border-collapse:collapse;font-size:12px;width:100%}table.rtab td,table.rtab th{padding:4px 8px;border-top:1px solid var(--line);vertical-align:top;text-align:left}
table.rcmp th{position:sticky;top:0;background:var(--card,#fff);min-width:150px}table.rcmp tr.same td{color:var(--muted)}table.rs td{padding:6px 8px;border-top:1px solid var(--line);vertical-align:top}.mgt{font-size:12px;border-collapse:collapse}.mgt td{padding:1px 8px 1px 0}.mgw{font-size:12px;margin:3px 0}.mgd summary{cursor:pointer;color:var(--muted);font-size:12px}
</style>

<header><div class="wrap">
  <div class="hrow"><h1>TechnoFunda <span>Watchlist</span></h1><div class="runline" id="runline"></div></div>
  <nav class="tabs" role="tablist" aria-label="Lists">
    <button class="tab" role="tab" data-v="sp" id="t-sp">SP<b id="c-sp">0</b></button>
    <button class="tab" role="tab" data-v="dt" id="t-dt">DT<b id="c-dt">0</b></button>
    <button class="tab" role="tab" data-v="mr" id="t-mr" title="Monthly Removed – checked again every monthly review">MR<b id="c-mr">0</b></button>
    <button class="tab" role="tab" data-v="rs" id="t-rs" title="RS scanner – smallcaps stronger than the Smallcap 100 over 12 and 52 weeks, above 200 EMA">RS<b id="c-rs">0</b></button>
    <button class="tab" role="tab" data-v="today" id="t-today">Today<b id="c-today">0</b></button>
    <button class="tab" role="tab" data-v="history" id="t-history">History</button>
    <button class="tab" role="tab" data-v="alerts" id="t-alerts">Alerts<b id="c-alerts">0</b></button>
    <button class="tab" role="tab" data-v="strategy" id="t-strategy">Strategy<b id="c-strategy">0</b></button>
    <button class="tab" role="tab" data-v="sector" id="t-sector">Sector Rotation</button>
    <button class="tab" role="tab" data-v="tasks" id="t-tasks">Tasks<b id="c-tasks">…</b></button>
  </nav>
</div></header>

<main class="wrap">
  <section class="strip" id="strip" aria-label="Summary"></section>
  <section id="v-list">
    <div class="tools">
      <input id="q" type="search" placeholder="Search name, NSE or BSE code" aria-label="Search name or symbol">
      <select id="sort" aria-label="Sort by">
        <option value="rank" selected>Overall rank (best first)</option>
        <option value="marks">Highest marks</option>
        <option value="ema">Closest to EMA</option>
        <option value="new">Newest added</option>
        <option value="name">Name A–Z</option>
        <option value="sun">Sunrise sector score</option>
      </select>
    </div>
    <details class="explain" id="explain" open>
      <summary>📘 What do Overall rank, Marks and Sunrise sector score mean?</summary>
      <div class="ex-grid">
        <div><b>🏆 Overall rank (#12 · 85)</b>
          <p>One score out of <b>100</b> that ranks all SP + DT stocks together from best (#1) to weakest. Tap the chip on a stock to see its points.</p>
          <ul><li>Fundamental marks – <b>25</b></li><li>3-month RS (strength vs all BSE stocks) – <b>20</b></li>
            <li>Next quarter expected profit growth – <b>20</b> (40%+ = full)</li><li>Sunrise sector score – <b>20</b></li>
            <li>Chart setup – <b>15</b> (ready to buy = full; 0–25% above 200 EMA = 10)</li></ul>
          <p>When several buy signals come on the same day, the higher rank is bought first. SP and DT are ranked together in one rank (the details also show the place in its own list).</p></div>
        <div><b>📊 Marks (out of 13)</b>
          <p>The TechnoFunda fundamental check of the business, read from Screener:</p>
          <ul><li>Business (ROE &amp; ROCE trend) – <b>2</b></li><li>P&amp;L statement (sales &amp; profit growth, margins) – <b>3</b></li>
            <li>Balance sheet (debt, cash) – <b>1.5</b></li><li>Management (promoter, cash from operations) – <b>1</b></li>
            <li>Holding pattern (promoter / FII / DII) – <b>1.5</b></li><li>Future (TTM profit growth, PEG) – <b>2</b></li>
            <li>Sunrise sector – <b>2</b></li></ul>
          <p><b>Pass mark 5.9 / 13</b> – a new stock needs it to enter SP, and every stock needs it at the monthly review (1st of each
            month) to stay. The coloured bar shows the marks; its black line is the pass mark.</p></div>
        <div><b>☀ Sunrise sector score (out of 10)</b>
          <p>How strong the future of the stock's sector is: all 29 sectors ranked on how long the business can grow, industry
            growth, FII / DII / HNI money flow and government support. Rank 1 (Power &amp; energy transition) = <b>10</b>, rank 29
            (Textiles) = <b>0.3</b>. A stock is placed by what it really sells.</p>
          <p>Marks from it: score 7+ = <b>2</b>, above 4 = <b>1</b>, 4 or less = <b>0.5</b>. Re-ranked every 3 months. Tap the Business box
            of a stock for its sector and the full list.</p></div>
      </div>
    </details>
    <div class="list" id="list"></div>
  </section>
  <section id="v-today" hidden></section>
  <section id="v-alerts" hidden></section>
  <section id="v-strategy" hidden></section>
  <section id="v-sector" hidden></section>
  <section id="v-rs" hidden></section>
  <section id="v-tasks" hidden></section>

  <section class="viewer" id="panel" hidden aria-label="Stock chart and details">
    <div class="list" id="p-row"></div>
    <div class="pcard">
      <div class="pbar">
      <nav class="ptabs" role="tablist" aria-label="Stock details">
        <button class="tab" role="tab" data-p="chart">Chart</button>
        <button class="tab" role="tab" data-p="fund">Screener</button>
        <button class="tab" role="tab" data-p="marks">Marks</button>
        <button class="tab" role="tab" data-p="alert">🔔 Alert</button>
        <button class="tab" role="tab" data-p="pos">Position</button>
      </nav>
      <div class="pn"><button class="btn" id="p-close" title="Back to the list (Esc)">← Back to <span id="p-back">list</span></button>
        <button class="btn" id="p-prev" aria-label="Previous stock" title="Previous stock (← key)">◀ Prev</button><span class="cnt" id="p-count" aria-live="polite"></span><button class="btn" id="p-next" aria-label="Next stock" title="Next stock (→ key)">Next ▶</button></div>
      </div>
      <div class="pb" id="p-body"></div>
    </div>
  </section>
  <section id="v-history" hidden><div class="tbl"><table><thead><tr><th>Date</th><th>Stock</th><th>Change</th><th>Reason</th></tr></thead><tbody id="hist"></tbody></table></div></section>
  <p class="note" id="note"></p>
</main>

<div class="scrim" id="oscrim" hidden style="z-index:25"></div>
<div class="order" id="order" role="dialog" aria-modal="true" aria-labelledby="o-title" hidden></div>
<div class="ctx" id="ctx" role="menu" hidden></div>
<div class="toast" id="toast" role="status" hidden></div>
<div class="scrim" id="scrim" hidden></div>

<script>
const D = __DATA__;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = v => { const n = parseFloat(v); return isFinite(n) ? n : null; };
const FULL = D.cfg.full, PASS = D.cfg.pass_monthly;
const fmtINR = n => "₹" + n.toLocaleString("en-IN", {maximumFractionDigits: 2});

function marksOf(r){ const m = String(r.fund_result||"").match(/^([\d.]+)\s*\/\s*([\d.]+)/); return m ? +m[1] : null; }
// NSE symbol and BSE code (from the Screener page); before the robot reads them, the list symbol is shown
function codesHTML(r){
  const nse = r.nse || (/^\d+$/.test(r.symbol) ? "" : r.symbol), bse = r.bse || (/^\d+$/.test(r.symbol) ? r.symbol : "");
  return `<span class="codes">${nse ? `<span class="xc"><em>NSE</em>${esc(nse)}</span>` : ""}${bse ? `<span class="xc"><em>BSE</em>${esc(bse)}</span>` : ""}</span>`;
}
const emaN = r => String(r.ema_basis) === "20" ? 20 : 200;
function emaGap(r){ const c = num(r.last_close), e = num(r.ema200); return (c && e) ? (c - e) / e * 100 : null; }

// Catalyst box: Claude's catalyst note (data/catalysts.json) + the latest / previous quarter numbers and the
// expected price (both worked out here from the Screener quarterly results the robot saved)
const CAT = D.catalysts || {};
const ANN = D.ann || {};
const newAnn = (sym, k) => (ANN[sym] || []).filter(x => !(k && k.date) || x.d > k.date);
const hl = t => esc(t).replace(/==(.+?)==/g, '<mark class="g">$1</mark>');      // ==text== = highlighted
const pctTxt = v => v == null ? "—" : (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(Math.abs(v) >= 100 ? 0 : 1) + "%";
function qStats(f){
  const q = f && f.quarters; if (!q || !q.t || q.t.length < 2) return null;
  const half = +f.result_period_months === 6, back = half ? 2 : 4, n = q.t.length;
  const g = (a, b) => (a == null || b == null || b <= 0) ? null : (a - b) / b * 100;
  const one = i => { const j = i - back; if (i < 0) return null;
    const ok = j >= 0;
    return {t: q.t[i], vs: ok ? q.t[j] : "", sales: ok ? g(q.sales[i], q.sales[j]) : null, profit: ok ? g(q.profit[i], q.profit[j]) : null,
      lossToProfit: ok && q.profit[j] != null && q.profit[j] <= 0 && q.profit[i] > 0,
      eps: q.eps[i], epsg: ok ? g(q.eps[i], q.eps[j]) : null, opm: q.opm[i],
      opmch: ok && q.opm[i] != null && q.opm[j] != null ? q.opm[i] - q.opm[j] : null}; };
  return {half, last: one(n - 1), prev: one(n - 2), eps2: q.eps.slice(-2)};
}
// Price Target Expected by TTM PEG (rule of 11 Nov 2026), L = latest quarter EPS, P = previous quarter EPS:
//   PEG <= 0.5      : current P/E x (L x 4 + P x 2)
//   0.5 < PEG <= 1  : current P/E x (L x 4 + P x 1)
//   1 < PEG <= 3    : current P/E x (L x 4)
//   PEG > 3: Don't invest.  TTM profit growth below 20%: Don't invest - unless the latest quarter's profit growth
//   (vs the same quarter last year) is above 20%, then the PEG rule above applies (changed from 35% on 28 Dec 2026)
// Current P/E = Screener's P/E moved to today's price. Half-yearly results: each half-year EPS / 2 (quarter size).
const PT_RULES = {a: "(latest EPS × 4 + previous EPS × 2)", b: "(latest EPS × 4 + previous EPS × 1)", c: "(latest EPS × 4)"};
function priceTarget(r, f){
  const st = qStats(f); if (!st) return null;
  let [P, L] = st.eps2;
  if (L == null || P == null) return {why: "needs 2 results with EPS"};
  if (st.half) { L /= 2; P /= 2; }
  const c = num(r.last_close), pe0 = num(f.pe), px0 = num(f.price), g = num(f.profit_growth_ttm);
  if (!pe0 || pe0 <= 0) return {L, P, why: "no P/E (the company has losses)"};
  const pe = c && px0 ? pe0 * c / px0 : pe0;
  if (g == null) return {L, P, pe, why: "TTM profit growth not known"};
  const peg = g > 0 ? pe0 / g : null;                       // TTM PEG = P/E ÷ TTM profit growth (as in the marks)
  const q = num(f.profit_growth_qtr_yoy), qOk = q != null && q > 20;
  if (g < 20 && !qOk) return {L, P, pe, peg, g, q, avoid: true, slow: true};   // profit growth below 20%: Don't invest
  if (peg == null) return {L, P, pe, peg, g, q, avoid: true, noPeg: true};      // TTM profit not growing: no PEG
  if (peg > 3) return {L, P, pe, peg, g, q, avoid: true};
  const band = peg <= 0.5 ? "a" : peg <= 1 ? "b" : "c";
  const eps = band === "a" ? L * 4 + P * 2 : band === "b" ? L * 4 + P : L * 4;
  if (eps <= 0) return {L, P, pe, peg, g, band, why: "latest EPS is not positive"};
  const price = pe * eps;
  return {L, P, pe, peg, g, q, qSaved: g < 20, band, eps, price, up: c ? (price - c) / c * 100 : null};
}
// "Target ₹747 (+8.9%)" (or "Don't invest") next to the NSE / BSE codes - same rule as Price Target Expected
function tgtChip(r){
  const f = (D.fund || {})[r.symbol], pt = f && priceTarget(r, f);
  if (!pt) return "";
  if (pt.avoid) return `<span class="tgt down" title="${pt.slow ? "TTM profit growth " + pctTxt(pt.g) + " is below 20% and the latest quarter's profit growth is not above 20%" : pt.noPeg ? "TTM profit is not growing: no PEG" : "TTM PEG " + pt.peg.toFixed(2) + " is above 3"}">Target <b>Don't invest</b></span>`;
  if (!pt.price) return "";
  const up = pt.up;
  return `<span class="tgt ${up == null ? "" : up >= 0 ? "up" : "down"}" title="Price Target Expected: current P/E × ${PT_RULES[pt.band]} · TTM PEG ${pt.peg.toFixed(2)}">Target <b>${fmtINR(Math.round(pt.price))}</b>${up == null ? "" : ` (${pctTxt(up)})`}</span>`;
}
// Business Overview box (30 Nov 2026): Screener's "About" text, the sub-sector, and the sunrise-sector score
// (data/sunrise_sectors.json: rank 1 = 10/10 ... rank 10 = 1/10, not in the top 10 = 0/10)
const BIZ = D.biz || {};
const sunCls = s => s >= 7 ? "hi" : s >= 4 ? "mid" : "";
const sunTxt = s => (+s).toFixed(1).replace(/\.0$/, "");
function bizBox(r){
  const b = (BIZ.stocks || {})[r.symbol], f = (D.fund || {})[r.symbol], about = f && f.about;
  if (!b && !about) return `<div class="cat biz none">Business overview after the next robot run</div>`;
  const sc = b ? b.score || 0 : null;
  return `<button class="cat biz" data-cat="${esc(r.symbol)}" aria-label="Business overview and catalyst of ${esc(r.name || r.symbol)}">
    <span class="ct">Business${sc == null ? "" : ` <span class="sun ${sunCls(sc)}" title="${b.rank ? "Sunrise rank #" + b.rank + " of " + (BIZ.list || []).length + ": " + esc(b.name) + (b.by === "company" ? " (placed by what it sells)" : "") : "Sector not ranked yet"}">☀ ${sunTxt(sc)}/10</span>`}</span>
    <span class="cx">${b ? `<span class="sb">${esc(b.sub)}</span>${about ? " · " : ""}` : ""}${about ? esc(about) : ""}</span></button>`;
}
// Business quality (18 Dec 2026): D.bnote[CODE] = data/business.json ("Business notes" task: overview, segments, facts...),
// D.bzsc[CODE] = src/biz_score.py fixed checklist {total, parts{moat 0-3, runway 0-2, revenue 0-2, pricing 0-2, risks 0-1},
// why, sunrise, exposure_pct, sunrise_eff, stale}
const BZ_PARTS = [["moat", "Moat", 3], ["runway", "Growth runway", 2], ["revenue", "Revenue quality", 2], ["pricing", "Pricing power & model", 2], ["risks", "Risks", 1]];
const bzScore = sym => { const s = (D.bzsc || {})[sym]; return s && s.total != null ? s.total : null; };
function bizHTML(sym){
  const b = (BIZ.stocks || {})[sym], f = (D.fund || {})[sym] || {}, N = (D.bnote || {})[sym], S = (D.bzsc || {})[sym] || {};
  const X = (N && N.facts) || {}, B = (N && N.brief) || {}, P = S.parts || {}, Y = S.why || {};
  const sc = b ? b.score || 0 : null;
  const dots = (v, n) => { if (v == null) return "–"; let o = ""; for (let i = 1; i <= n; i++) o += v >= i ? "●" : v >= i - 0.5 ? "◐" : "○"; return o; };
  const list = (BIZ.list || []).map(s => `<li class="${b && b.rank === s.rank ? "me" : ""}" title="${esc(s.why)}">${esc(s.name)} — ${sunTxt(s.score)}/10</li>`).join("");
  const me = b && b.rank ? (BIZ.list || []).find(s => s.rank === b.rank) : null;
  const total = bzScore(sym);
  const partsLine = Object.keys(P).length ? `<span class="mut mgp">${BZ_PARTS.map(([k, l, n]) => `<span title="${esc(l)} ${P[k] == null ? "not scored yet" : P[k] + "/" + n}: ${esc((Y[k] || []).join(" · "))}">${l.split(" ")[0]} ${dots(P[k], n)}</span>`).join(" · ")}</span>` : "";
  const head = `Business Overview ${total != null ? `<span class="sun ${mgCls(total)}" title="Business quality: moat 0-3 + growth runway 0-2 + revenue quality 0-2 + pricing power & model 0-2 + risks 0-1 (fixed checklist)">🏭 ${esc(total)}/10</span>` : ""} ${partsLine}`;
  const about = N && N.overview ? N.overview : f.about;
  const row = (icon, label, txt) => txt ? `<div class="mgr"><span class="mgk">${icon} ${label}</span><span>${txt}</span></div>` : "";
  const firstWhy = k => esc(((Y[k] || [])[0] || "").replace(/^[-+]?[\d.]+:?\s*/, ""));
  const seg = (X.segments || []).filter(x => x && x.name);
  const segTbl = seg.length ? `<table class="mgt"><tr class="mut"><td>Segment / product</td><td>Share</td><td>Growth</td></tr>${seg.map(x => `<tr><td>${esc(x.name)}</td><td><b>${x.pct != null ? esc(x.pct) + "%" : "–"}</b></td><td>${x.growth != null ? `<span class="${x.growth >= 0 ? "up" : "down"}">${x.growth > 0 ? "+" : ""}${esc(x.growth)}%</span>` : "–"}</td></tr>`).join("")}</table>` : "";
  const geo = X.export_pct != null ? `Domestic ${100 - X.export_pct}% · Export ${X.export_pct}%` : "";
  const cust = [X.customer_type ? esc(X.customer_type) : "", X.top5_customers_pct != null ? `top 5 customers ${X.top5_customers_pct}%` : "", X.govt_pct ? `government ${X.govt_pct}%` : ""].filter(Boolean).join(" · ");
  const expo = S.exposure_pct != null && sc != null ? `<div class="pt">Sunrise exposure <b>${S.exposure_pct}%</b> of revenue → effective <b>${sunTxt(S.sunrise_eff)}/10</b> <span class="mut">(sector ${sunTxt(sc)}/10 × ${S.exposure_pct}%)</span></div>` : "";
  const robot = [["OPM avg / swing (yrs)", f.bz_opm_avg != null ? `${f.bz_opm_avg}% / ±${f.bz_opm_sd} (${f.bz_opm_years})` : null], ["Margin in FY22-23 cost spike", f.bz_pricing != null ? (f.bz_pricing > 0 ? "+" : "") + f.bz_pricing + " pts" : null],
    ["Years sales fell", f.bz_sales_down != null ? `${f.bz_sales_down} of ${f.bz_sales_years}` : null], ["Sales per ₹1 of plant", f.bz_asset_turn], ["Working capital days", f.working_capital_days]]
    .filter(x => x[1] != null).map(x => `<tr><td>${x[0]}</td><td><b>${esc(x[1])}</b></td></tr>`).join("");
  const how = Object.keys(P).length ? `<h5>How the business score was made (fixed checklist)</h5>${BZ_PARTS.map(([k, l, n]) => `<div class="mgw"><b>${l} ${P[k] == null ? "–" : P[k]}/${n}</b>${(Y[k] || []).length ? "<br>" + Y[k].map(esc).join("<br>") : ""}</div>`).join("")}` : "";
  const ul = (t, a) => (a || []).length ? `<h5>${t}</h5><ul class="mgl">${a.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  return `<div class="cs"><h4>${head}</h4>
    ${about ? `<p class="about">${esc(about)}</p>` : `<div class="mut">Company description appears after the robot reads its Screener page.</div>`}
    ${N ? `${row("🧩", "Revenue mix", segTbl ? "" : esc(B.mix || ""))}${segTbl}
      ${row("🌍", "Markets", [geo, cust].filter(Boolean).join(" · "))}
      ${row("🏰", "Moat", esc(B.moat || "") || firstWhy("moat"))}
      ${row("🚀", "Runway", esc(B.runway || "") || firstWhy("runway"))}
      ${row("📒", "Visibility", esc(B.visibility || "") || firstWhy("revenue"))}
      ${row("💲", "Pricing power", esc(B.pricing || "") || firstWhy("pricing"))}
      ${row((X.risks || []).length ? "⚠" : "✅", "Risks", esc((X.risks || []).slice(0, 2).join("; ")) || "No big risk found")}`
      : `<div class="mut">Business checklist not written yet – the "Business notes" task adds stocks twice a day.</div>`}
    ${b ? `<h5>Sub-sector</h5><div class="nv"><span>${esc(b.sector)} › <b>${esc(b.sub)}</b></span></div>
    <h5>Sunrise sector score</h5><div class="pt">${sunTxt(sc)}/10 <span class="sun ${sunCls(sc)}">${b.rank ? "rank #" + b.rank + " of " + (BIZ.list || []).length + " · " + esc(b.name) : "not ranked yet"}</span></div>${expo}
    ${b.by === "company" ? `<div class="how">Placed by what the company really sells: ${esc(b.why || "")}</div>` : ""}
    ${me ? `<div class="how">Why this rank: ${esc(me.why)}</div>` : ""}` : ""}
    <details class="mgd"><summary>Full business details</summary>
      ${how}
      ${robot ? `<h5>Numbers the robot reads from Screener</h5><table class="mgt">${robot}</table>` : ""}
      ${N && N.moat ? `<h5>Moat & competition</h5><p>${hl(N.moat)}</p>` : ""}
      ${(X.peers || []).length ? `<div class="how">Peers: ${esc(X.peers.join(", "))}${X.market_share_pct != null ? ` · market share ${esc(X.market_share_pct)}%` : ""}${X.market_rank != null ? ` · rank #${esc(X.market_rank)}` : ""}</div>` : ""}
      ${N && N.runway ? `<h5>Growth runway</h5><p>${hl(N.runway)}</p>` : ""}
      ${N && N.revenue_quality ? `<h5>Revenue quality & visibility</h5><p>${hl(N.revenue_quality)}</p>` : ""}
      ${ul("Tailwinds", X.tailwinds)}${ul("Risks", X.risks)}
      ${N ? `<div class="how">Written ${esc(N.date || "")}${S.stale && S.stale !== "no note" ? ` · <span class="mut">refresh due: ${esc(S.stale)}</span>` : ""}${(N.sources || []).length ? " · " + N.sources.slice(0, 6).map(x => `<a href="${esc(x[1])}" target="_blank" rel="noopener">${esc(x[0])}</a>`).join(" · ") : ""}. Not investment advice.</div>` : ""}
      ${list ? `<details><summary class="how">All ${(BIZ.list || []).length} sectors ranked (${esc(BIZ.as_of || "")})</summary><ol class="sunl">${list}</ol><div class="how">${esc(BIZ.how || "")}</div></details>` : ""}
    </details></div>`;
}
// Management (14 Dec 2026): written by Claude in data/management.json {CODE: {...}} (the "Management notes" scheduled task):
//   {verdict, promoters: [{name, role, note}], pledge, track, integrity, flags, walk_talk, walk, other_cos, other_count, date,
//    brief {track, capital, walk, integrity, accounts}, facts {...checklist facts...}, results_upto}.
// Score v2 (18 Dec 2026): D.mgsc[CODE] = src/mgmt_score.py fixed checklist {total, parts{capability 0-2, capital 0-2,
//   walk 0-2, integrity 0-3, accounts 0-1}, why{part: [reasons]}, provisional, stale}.
const mgCls = s => s >= 7 ? "hi" : s >= 4 ? "mid" : "lo";
const MG_PARTS = [["capability", "Capability", 2, "📈"], ["capital", "Capital allocation", 2, "💰"], ["walk", "Walk the talk", 2, "🎯"],
                  ["integrity", "Integrity & governance", 3, "🛡"], ["accounts", "Accounting quality", 1, "🧾"]];
function mgScore(sym){
  const s = (D.mgsc || {})[sym], m = (D.mgmt || {})[sym];
  if (s && s.total != null) return s.total;
  return m && m.score != null && !(s && s.parts) ? m.score : null;
}
function mgmtHTML(sym){
  const m = (D.mgmt || {})[sym], f = (D.fund || {})[sym] || {}, S = (D.mgsc || {})[sym] || {};
  const ph = num(f.promoter_holding), pc = num(f.promoter_change_1y);
  const holdTxt = ph == null ? "" : `Holding <b>${ph.toFixed(1)}%</b>${pc == null || Math.abs(pc) < 0.05 ? "" : ` <span class="${pc > 0 ? "up" : "down"}">${pc > 0 ? "▲" : "▼"}${Math.abs(pc).toFixed(1)}</span>`}`;
  const dots = (v, n) => { if (v == null) return "–"; let o = ""; for (let i = 1; i <= n; i++) o += v >= i ? "●" : v >= i - 0.5 ? "◐" : "○"; return o; };
  const P = S.parts || {}, Y = S.why || {};
  const partsLine = S.parts ? `<span class="mut mgp">${MG_PARTS.map(([k, l, n]) => `<span title="${esc(l)} ${P[k] == null ? "not scored yet" : P[k] + "/" + n}: ${esc((Y[k] || []).join(" · "))}">${l.split(" ")[0]} ${dots(P[k], n)}</span>`).join(" · ")}</span>` : "";
  const robotNums = () => {
    const it = [["Return on new capital (3y)", f.mg_inc_roce, "%"], ["ROCE now / 3y ago", f.roce != null ? f.roce + (f.mg_roce_3y_ago != null ? " / " + f.mg_roce_3y_ago : "") : null, "%"],
      ["Cash conversion CFO/profit (5y)", f.cfo_to_profit_5y, ""], ["Cash tax / tax expense (3y · last yr)", f.cash_tax_3y != null ? f.cash_tax_3y + (f.cash_tax_1y != null ? " · " + f.cash_tax_1y : "") : null, ""], ["Other income / profit before tax", f.mg_other_inc_pct, "%"],
      ["Capital work in progress", f.mg_cwip_pct, "%"], ["Dividend payout (3y avg)", f.mg_payout_3y, "%"],
      ["Debtor days now / 3y ago", f.debtor_days != null ? f.debtor_days + (f.mg_debtor_days_3y_ago != null ? " / " + f.mg_debtor_days_3y_ago : "") : null, ""],
      ["Promoter holding change 1y / 3y", pc != null ? pc + (f.mg_prom_change_3y != null ? " / " + f.mg_prom_change_3y : "") : null, " pts"]];
    const rows = it.filter(x => x[1] != null).map(x => `<tr><td>${x[0]}</td><td><b>${esc(x[1])}${x[2]}</b></td></tr>`).join("");
    return rows ? `<h5>Numbers the robot reads from Screener</h5><table class="mgt">${rows}</table>` : "";
  };
  const howScore = S.parts ? `<h5>How the score was made (fixed checklist)</h5>${MG_PARTS.map(([k, l, n]) => `<div class="mgw"><b>${l} ${P[k] == null ? "–" : P[k]}/${n}</b>${(Y[k] || []).length ? "<br>" + (Y[k] || []).map(esc).join("<br>") : ""}</div>`).join("")}` : "";
  const total = mgScore(sym);
  const head = `Management ${total != null ? `<span class="sun ${mgCls(total)}" title="Management score: capability 0-2 + capital allocation 0-2 + walk the talk 0-2 + integrity 0-3 + accounting 0-1 (fixed checklist)">👤 ${esc(total)}/10</span>` : ""}${S.provisional ? ` <span class="mut mgp" title="Scored partly from the older note format; the Management notes task will re-check it">provisional</span>` : ""} ${partsLine}`;
  if (!m) return `<div class="cs mg"><h4>${head}</h4>${holdTxt ? `<div class="mgr">${holdTxt}</div>` : ""}<div class="mut">Not written yet – the "Management notes" task adds stocks every day (walk the talk and integrity need it).</div>
    <details class="mgd"><summary>Robot part of the score</summary>${howScore}${robotNums()}</details></div>`;
  const short = (t, n = 110) => { t = String(t || "").replace(/==/g, ""); const s1 = t.split(/(?<=\.)\s/)[0]; return s1.length > n ? s1.slice(0, n - 1).replace(/\s+\S*$/, "") + "…" : s1; };
  const B = m.brief || {}, X = m.facts || {}, WR = X.walk_record || {};
  const W = {kept: "✅", partly: "🟡", missed: "⚠"}[m.walk] || "";
  const nW = (WR.kept || 0) + (WR.partly || 0) + (WR.missed || 0);
  const walkTxt = (nW ? `<b>kept ${WR.kept || 0} of ${nW}</b>${WR.partly ? ` (+${WR.partly} partly)` : ""} · ` : "") + esc(B.walk || short(m.walk_talk));
  const flags = m.flags || [], oc = m.other_cos || [], pr = m.promoters || [], bad = X.past_bad_cos || [], reg = X.regulatory || [];
  const nOther = m.other_count != null ? m.other_count : oc.length;
  const prTxt = pr.length ? `<b>${esc(pr[0].name)}</b>${pr[0].role ? ` (${esc(pr[0].role)})` : ""}${pr.length > 1 ? ` +${pr.length - 1}` : ""}` : "";
  const ocTxt = (oc.length ? oc.slice(0, 3).map(o => esc(o.name) + (o.listed && !/unlisted/i.test(o.listed) ? ` <span class="mut">(${esc(o.listed)})</span>` : "")).join(", ") + (nOther > 3 ? ` +${nOther - 3} more` : "") : "none found")
    + (bad.length ? ` · <span class="down">⚠ past failures: ${esc(bad.slice(0, 2).join("; "))}</span>` : m.facts ? ` · <span class="up">no failed past companies found</span>` : "");
  const row = (icon, label, txt) => txt ? `<div class="mgr"><span class="mgk">${icon} ${label}</span><span>${txt}</span></div>` : "";
  const firstWhy = k => esc(((Y[k] || [])[0] || "").replace(/^[-+]?[\d.]+:?\s*/, ""));
  const pledge = X.pledge_pct != null ? `${X.pledge_pct}%` : m.pledge;
  const stale = S.stale && S.stale !== "no note" ? ` · <span class="mut">refresh due: ${esc(S.stale)}</span>` : "";
  return `<div class="cs mg"><h4>${head}</h4>
    ${m.verdict ? `<p class="mgv">${hl(m.verdict)}</p>` : ""}
    ${row("👥", "Promoter", [prTxt, holdTxt, pledge ? `Pledge <b class="${/^0(\.0+)?\s*%|^nil|^none/i.test(pledge) ? "" : "down"}">${esc(short(pledge, 40))}</b>` : ""].filter(Boolean).join(" · "))}
    ${row("📈", "Capability", esc(B.track || short(m.track)))}
    ${row("💰", "Capital allocation", esc(B.capital || "") || firstWhy("capital"))}
    ${row(W || "🎯", "Walk the talk", walkTxt)}
    ${row(flags.length || reg.length ? "⚠" : "✅", "Integrity", flags.length ? `<span class="down">${flags.length} red flag${flags.length > 1 ? "s" : ""}: ${esc(flags.slice(0, 2).map(x => short(x, 60)).join("; "))}${flags.length > 2 ? ` +${flags.length - 2} more` : ""}</span>` : esc(B.integrity || "No red flags found"))}
    ${row("🧾", "Accounting", esc(B.accounts || "") || firstWhy("accounts"))}
    ${row("🏢", `Other cos (${nOther})`, ocTxt)}
    <details class="mgd"><summary>Full details</summary>
      ${howScore}
      ${robotNums()}
      ${pr.length ? `<h5>Promoters / key people</h5><ul class="mgl">${pr.map(p => `<li><b>${esc(p.name)}</b>${p.role ? ` – ${esc(p.role)}` : ""}${p.note ? `: ${hl(p.note)}` : ""}</li>`).join("")}</ul>` : ""}
      ${X.team ? `<div class="how">Team: <b>${esc(X.team)}</b> · successor: ${X.succession ? "yes" : "no"} · independent board: ${X.indep_board === false ? "no" : X.indep_board ? "yes" : "?"} · concalls: ${esc(X.concalls || "?")}</div>` : ""}
      ${m.track ? `<h5>Capability (track record)</h5><p>${hl(m.track)}</p>` : ""}
      ${m.capital ? `<h5>Capital allocation</h5><p>${hl(m.capital)}</p>` : ""}
      ${m.walk_talk ? `<h5>Walk the talk ${W}</h5><p>${hl(m.walk_talk)}</p>` : ""}
      ${(WR.items || []).length ? `<ul class="mgl">${WR.items.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${m.integrity ? `<h5>Integrity & governance</h5><p>${hl(m.integrity)}</p>` : ""}
      ${flags.length ? `<div class="how down">${flags.map(x => "⚠ " + esc(x)).join("<br>")}</div>` : ""}
      ${m.accounts ? `<h5>Accounting quality</h5><p>${hl(m.accounts)}</p>` : ""}
      ${oc.length ? `<h5>Promoter's other companies (${nOther})</h5><ul class="mgl">${oc.map(o => `<li>${esc(o.name)}${o.listed ? ` <span class="mut">(${esc(o.listed)})</span>` : ""}${o.note ? ` – ${esc(o.note)}` : ""}</li>`).join("")}</ul>` : ""}
      ${reg.length ? `<div class="how down">${reg.map(x => "⚖ " + esc(x)).join("<br>")}</div>` : ""}
      <div class="how">Written ${esc(m.date || "")}${stale}${(m.sources || []).length ? " · " + m.sources.slice(0, 6).map(x => `<a href="${esc(x[1])}" target="_blank" rel="noopener">${esc(x[0])}</a>`).join(" · ") : ""}. Not investment advice.</div>
    </details></div>`;
}
function catBox(r){
  const k = CAT[r.symbol], f = (D.fund || {})[r.symbol], st = qStats(f);
  // one box (1 Dec 2026): "Business ☀ score / Catalyst" - sub-sector + sunrise score, then the catalyst note
  const b = (BIZ.stocks || {})[r.symbol], sc = b ? b.score || 0 : null;
  const mo = (D.mgmt || {})[r.symbol];
  const mgv = mgScore(r.symbol);
  const mg = mgv != null ? ` <span class="sun ${mgCls(mgv)}" title="Management score – tap for details">👤 ${esc(mgv)}/10</span>` : "";
  const bzv = bzScore(r.symbol);
  const bz = bzv != null ? ` <span class="sun ${mgCls(bzv)}" title="Business quality score – tap for details">🏭 ${esc(bzv)}/10</span>` : "";
  const bizHead = `Business${bz}${sc == null ? "" : ` <span class="sun ${sunCls(sc)}" title="${b.rank ? "Sunrise rank #" + b.rank + " of " + (BIZ.list || []).length + ": " + esc(b.name) + (b.by === "company" ? " (placed by what it sells)" : "") : "Sector not ranked yet"}">☀ ${sunTxt(sc)}/10</span>`}${mg}`;
  const subTxt = b && b.sub ? `<span class="sb">${esc(b.sub)}</span> · ` : "";
  if (!(k && k.text) && !(st && st.last)) {
    const about = f && f.about;
    if (!b && !about) return `<div class="cat none">Business, catalyst and results not available yet</div>`;
    return `<button class="cat" data-cat="${esc(r.symbol)}" aria-label="Business and catalyst of ${esc(r.name || r.symbol)}">
      <span class="ct">${bizHead} / Catalyst · tap for details</span><span class="cx">${subTxt}${about ? esc(about) : "Catalyst not written yet"}</span></button>`;
  }
  const L = st && st.last;
  const body = k && k.text ? hl(k.text)
    : `Latest ${st.half ? "half-year" : "quarter"} (${esc(L.t)}): sales ${pctTxt(L.sales)} · profit ${L.lossToProfit ? "loss → profit" : pctTxt(L.profit)} · EPS ₹${esc(L.eps ?? "—")}`;
  return `<button class="cat" data-cat="${esc(r.symbol)}" aria-label="Business, catalyst, results and price target of ${esc(r.name || r.symbol)}">
    <span class="ct">${bizHead} / ${k && k.text ? "Catalyst" : "Results"}${ctScore(r.symbol) != null ? ` <span class="sun ${mgCls(ctScore(r.symbol))}" title="Catalyst score – tap for details">⚡ ${esc(ctScore(r.symbol))}/10</span>` : ""} · tap for details${newAnn(r.symbol, k).length ? ` <b class="nb">📢 ${newAnn(r.symbol, k).length} new</b>` : ""}</span><span class="cx">${subTxt}${body}</span></button>`;
}
// Management guidance (added 13 Nov 2026), written by Claude in data/catalysts.json as
//   "guide": {"rev": {"fy": "FY27", "cr": [lo, hi]} or {"fy", "pct": [lo, hi]}, "profit": {..., "kind": "PAT"|"EBITDA"},
//             "margin": {"fy", "kind": "EBITDA"|"PAT", "pct": [lo, hi]}, each may have "text"; "note": ""}
// Last year = the last full financial year (Apr-Mar) added up from the Screener quarterly results the robot saved.
function lastFY(f){
  const q = f && f.quarters; if (!q || !q.t) return null;
  const half = +f.result_period_months === 6;
  for (let i = q.t.length - 1; i >= 0; i--) {
    const m = /^Mar (\d{4})$/.exec(q.t[i] || ""); if (!m) continue;
    const y = +m[1], need = half ? [`Sep ${y - 1}`, `Mar ${y}`] : [`Jun ${y - 1}`, `Sep ${y - 1}`, `Dec ${y - 1}`, `Mar ${y}`];
    const idx = need.map(t => q.t.indexOf(t)); if (idx.some(j => j < 0)) return null;
    const sum = a => idx.reduce((s, j) => (s == null || a[j] == null) ? null : s + a[j], 0);
    const sales = sum(q.sales), profit = sum(q.profit);
    const ebitda = idx.reduce((s, j) => (s == null || q.sales[j] == null || q.opm[j] == null) ? null : s + q.sales[j] * q.opm[j] / 100, 0);
    const opm = sales > 0 && ebitda != null ? ebitda / sales * 100 : num(f.opm_last_year);
    return {fy: "FY" + String(y).slice(2), y, sales, profit, ebitda, opm, npm: sales > 0 && profit != null ? profit / sales * 100 : null};
  }
  return null;
}
const rng = (a, fmt) => !a || !a.length ? "" : a.length > 1 && a[1] != null && a[1] !== a[0] ? fmt(a[0]) + "–" + fmt(a[1]) : fmt(a[0]);
const crTxt = v => "₹" + Math.round(v).toLocaleString("en-IN") + " cr";
const pRng = a => { const f = v => Math.abs(v).toFixed(Math.abs(v) >= 10 || v % 1 === 0 ? 0 : 1);   // [20, 25] -> "+20–25%"
  const s = v => v >= 0 ? "+" : "−";
  return a.length > 1 && a[1] != null && a[1] !== a[0] ? (s(a[0]) === s(a[1]) ? s(a[0]) + f(a[0]) + "–" + f(a[1]) : pctTxt(a[0]) + " to " + pctTxt(a[1]).slice(0, -1)) + "%" : s(a[0]) + f(a[0]) + "%"; };
function guideHTML(G, f, OB){
  const ly = lastFY(f);
  if (!G && OB) G = {};
  if (!G) return `<div class="gd"><h5>Guidance</h5><div class="mut">Not added yet — ask Claude for a guidance batch.</div></div>`;
  const yrs = g => { const m = /FY(\d{2})/.exec(g.fy || ""); return ly && m ? (2000 + +m[1]) - ly.y : null; };
  const span = g => { const n = yrs(g); return n && n > 1 ? ` (over ${n} years)` : ""; };
  const amount = (g, base, what) => {           // revenue / profit line
    if (!g) return `<span class="mut">Not given by management</span>${base != null ? ` <span class="mut">· ${ly.fy} ${crTxt(base)}</span>` : ""}`;
    let main = "", vs = "";
    if (g.cr) {
      main = `<b>${rng(g.cr, v => "₹" + Math.round(v).toLocaleString("en-IN"))} cr</b>`;
      if (base != null && base > 0) vs = ` = <b class="${g.cr[0] >= base ? "up" : "down"}">${pRng(g.cr.map(v => (v - base) / base * 100))}</b>${span(g)} vs ${ly.fy} ${crTxt(base)}`;
    } else if (g.pct) {
      main = `<b class="up">${pRng(g.pct)}</b> growth`;
      if (base != null && base > 0) vs = ` → about ${rng(g.pct.map(p => base * (1 + p / 100)), v => "₹" + Math.round(v).toLocaleString("en-IN"))} cr vs ${ly.fy} ${crTxt(base)}`;
    }
    return `${main}${vs}${g.text ? ` <span class="mut">· ${esc(g.text)}</span>` : ""}`;
  };
  const R = G.rev, P = G.profit, M = G.margin;
  // green row = guidance above last year, red row = below (middle of a range is used; 13 Nov 2026)
  const mid = a => a && a.length ? (a.length > 1 && a[1] != null ? (a[0] + a[1]) / 2 : a[0]) : null;
  const dir = (g, base) => { if (!g) return "";
    const v = g.cr ? (base != null && base > 0 ? mid(g.cr) - base : null) : g.pct ? mid(g.pct) : null;
    return v == null || Math.abs(v) < 1e-9 ? "" : v > 0 ? " inc" : " dec"; };
  const pk = (P && P.kind) || "PAT", mk = (M && M.kind) || "EBITDA";
  const pBase = !ly ? null : pk === "EBITDA" ? ly.ebitda : ly.profit;
  const mBase = !ly ? null : mk === "PAT" ? ly.npm : ly.opm;
  const marginLine = !M ? `<span class="mut">Not given by management</span>${mBase != null ? ` <span class="mut">· ${ly.fy} ${mBase.toFixed(1)}%</span>` : ""}`
    : `${M.pct ? `<b>${rng(M.pct, v => v.toFixed(v % 1 ? 1 : 0) + "%")}</b>` : ""}${M.text ? ` <span class="mut">${M.pct ? "· " : ""}${esc(M.text)}</span>` : ""}`
      + (mBase != null ? ` vs ${ly.fy} <b>${mBase.toFixed(1)}%</b>${M.pct ? ` (${M.pct[0] >= mBase ? "+" : "−"}${Math.abs(M.pct[0] - mBase).toFixed(1)} pts)` : ""}` : "");
  const fy = g => g && g.fy ? ` <small>${esc(g.fy)}</small>` : "";
  return `<div class="gd"><h5>Guidance & order book${ly ? ` <small>last year = ${ly.fy}, from Screener results</small>` : ""}</h5>
    <div class="gl${dir(R, ly && ly.sales)}"><span class="gk">Revenue${fy(R)}</span><span>${amount(R, ly && ly.sales)}</span></div>
    <div class="gl${dir(P, pBase)}"><span class="gk">${esc(pk === "EBITDA" ? "EBITDA" : "Profit")}${fy(P)}</span><span>${amount(P, pBase)}</span></div>
    <div class="gl${M && M.pct && mBase != null ? (mid(M.pct) > mBase + 0.05 ? " inc" : mid(M.pct) < mBase - 0.05 ? " dec" : "") : ""}"><span class="gk">${esc(mk)} margin${fy(M)}</span><span>${marginLine}</span></div>
    ${obRow()}
    ${G.note ? `<div class="how">${hl(G.note)}</div>` : ""}${gRule()}</div>`;
  function obRow(){     // UNEXECUTED order book (orders won but not yet billed as revenue; 9 Dec 2026):
    //   company's last stated unexecuted order book (OB.cr, as of OB.asof)
    //   + new orders announced after that date (OB.new: [{date, cr, text}], added by the daily catalyst task)
    //   − revenue of the quarters reported after that date (= orders executed)  = estimated unexecuted order book today
    if (!OB || !OB.cr) return `<div class="gl"><span class="gk">Unexecuted order book</span><span class="mut">Not disclosed${ly && ly.sales ? ` · ${ly.fy} revenue ${crTxt(ly.sales)}` : ""}</span></div>`;
    const MON = {Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12};
    const key = s => { const m = /([A-Z][a-z]{2})[a-z]* (\d{4})/.exec(s || ""); return m && MON[m[1]] ? +m[2] * 12 + MON[m[1]] : null; };
    const k0 = key(OB.asof), base = mid(OB.cr);
    const nw = (OB.new || []).filter(o => o && o.cr && (k0 == null || key(new Date(o.date + "T00:00:00").toLocaleString("en-US", {month: "short", year: "numeric"})) >= k0));
    const added = nw.reduce((a, o) => a + (+o.cr || 0), 0);
    const q = f && f.quarters; let done = 0, qs = [];
    if (q && q.t && q.sales && k0 != null) q.t.forEach((t, i) => { const k = key(t); if (k != null && k > k0 && q.sales[i] != null) { done += q.sales[i]; qs.push(t); } });
    const now = Math.max(0, base + added - done);
    const ttm = q && q.sales ? q.sales.slice(-4).reduce((a, v) => a + (v || 0), 0) : null;
    const pc = ly && ly.sales > 0 ? now / ly.sales * 100 : null;
    const months = ttm > 0 ? now / (ttm / 12) : null;
    const steps = (added || done) ? `<div class="how" style="margin-top:4px">${crTxt(base)} unexecuted as of ${esc(OB.asof || "—")} (company)${added ? ` + <b>${crTxt(added)}</b> new orders since (${nw.length}: ${nw.map(o => `${esc(o.date)} ${crTxt(o.cr)}${o.text ? " " + esc(o.text) : ""}`).join("; ")})` : ""}${done ? ` − <b>${crTxt(done)}</b> executed (revenue of ${qs.join(", ")})` : ""} = <b>${crTxt(now)}</b> estimated today</div>` : "";
    return `<div class="gl${pc != null && pc >= 100 ? " inc" : ""}"><span class="gk">Unexecuted order book${(added || done) ? " <small>estimated today</small>" : OB.asof ? ` <small>${esc(OB.asof)}</small>` : ""}</span><span>
      <b>${added || done ? crTxt(now) : rng(OB.cr, v => "₹" + Math.round(v).toLocaleString("en-IN")) + " cr"}</b>${pc != null ? ` = <b>${Math.round(pc)}%</b> of ${ly.fy} revenue ${crTxt(ly.sales)} (${(pc / 100).toFixed(1)}× a year of sales)` : ""}${months != null ? ` · about <b>${Math.round(months)} months</b> of revenue ahead` : ""}${OB.text ? ` <span class="mut">· ${esc(OB.text)}</span>` : ""}</span></div>${steps}`;
  }
  function gRule(){      // same rule as the robot (13 Nov 2026; 20% from 21 Nov 2026): revenue guidance below 20% a year -> removed at the monthly review
    if (!R) return "";
    let yr = null;
    if (R.pct) yr = mid(R.pct);
    else if (R.cr && ly && ly.sales > 0) { const n = yrs(R); if (n >= 1) yr = (Math.pow(mid(R.cr) / ly.sales, 1 / n) - 1) * 100; }
    if (yr == null || yr >= 20) return "";
    return `<div class="gwarn">⚠ Revenue guidance ${pctTxt(yr)} a year is below 20% — removed from SP / DT at the monthly review.</div>`;
  }
}
// Next Quarter Expected Numbers (1 Dec 2026). Same quarter last year (base) x expected growth.
//  1. Claude's forecast in data/catalysts.json "nextq" (from concall / investor PPT / annual report), when written
//  2. else management guidance in the catalyst note: revenue growth (FY % or ₹ cr vs last FY), EBITDA margin (= OPM),
//     profit growth (guided, else sales growth x margin change vs the base quarter)
//  3. else Screener's own "Expected quarterly" numbers (needs Sacheen's Screener login, GitHub secret SCREENER_SESSIONID)
//  4. else a statistical estimate like Screener's "expected quarterly" numbers: median YoY growth of the last 4
//     quarters (2 half-years) and the average OPM of the last 4 quarters (2 half-years)
const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
function nextLabel(t, add){ const m = /^(\w{3}) (\d{4})$/.exec(t || ""); if (!m) return "";
  let i = MON.indexOf(m[1]) + add, y = +m[2]; while (i > 11) { i -= 12; y++; } return MON[i] + " " + y; }
function nextQ(r, f, k){
  const q = f && f.quarters; if (!q || !q.t || q.t.length < 2) return null;
  const half = +f.result_period_months === 6, back = half ? 2 : 4, n = q.t.length, j = n - back;
  const t = nextLabel(q.t[n - 1], half ? 6 : 3);
  const S0 = j >= 0 ? q.sales[j] : null, P0 = j >= 0 ? q.profit[j] : null, E0 = j >= 0 ? q.eps[j] : null, O0 = j >= 0 ? q.opm[j] : null;
  const vs = j >= 0 ? q.t[j] : "";
  const N = k && k.nextq;
  if (N && (N.sales_g != null || N.profit_g != null || N.eps != null)) {
    const eps = N.eps != null ? N.eps : (E0 != null && E0 > 0 && N.profit_g != null ? E0 * (1 + N.profit_g / 100) : null);
    return {t: N.q || t, vs, sales: N.sales_g ?? null, profit: N.profit_g ?? null, eps: eps == null ? null : +eps.toFixed(2),
      epsg: N.eps_g != null ? N.eps_g : (eps != null && E0 > 0 ? (eps - E0) / E0 * 100 : N.profit_g ?? null),
      opm: N.opm ?? null, opmch: N.opm != null && O0 != null ? N.opm - O0 : null,
      basis: "Claude forecast" + (N.date ? " of " + N.date : ""), note: N.note || ""};
  }
  if (j < 0 || S0 == null) return {t, why: "needs the same " + (half ? "half-year" : "quarter") + " of last year"};
  const med = a => { a = a.filter(x => x != null && isFinite(x)).sort((x, y) => x - y); if (!a.length) return null;
    const m = Math.floor(a.length / 2); return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
  const yoy = arr => { const out = []; for (let i = Math.max(back, n - back); i < n; i++) {
      const a = arr[i], b = arr[i - back]; if (a != null && b != null && b > 0) out.push((a - b) / b * 100); } return out; };
  const avg = a => { a = a.filter(x => x != null); return a.length ? a.reduce((s, x) => s + x, 0) / a.length : null; };
  // guidance (only for the financial year the next quarter falls in, or a multi-year path)
  const G = (k && k.guide) || {}, ly = lastFY(f);
  const midA = a => a && a.length ? (a.length > 1 && a[1] != null ? (a[0] + a[1]) / 2 : a[0]) : null;
  const yrs = g => { const m = /FY(\d{2})/.exec(g.fy || ""); return ly && m ? (2000 + +m[1]) - ly.y : null; };
  const gGrowth = (g, base) => { if (!g) return null;
    if (g.pct) return midA(g.pct);
    if (g.cr && base > 0) { const n_ = Math.max(1, yrs(g) || 1); return (Math.pow(midA(g.cr) / base, 1 / n_) - 1) * 100; }
    return null; };
  let sg = gGrowth(G.rev, ly && ly.sales), basis = [];
  // revenue guidance for the current year: what is left of it after the results already out this year
  // (e.g. FY27 guided ₹1,000 cr, Apr–Sep done ₹420 cr vs ₹350 cr last year -> Oct–Mar needs ₹580 cr vs last year's rest)
  if (sg != null && ly && ly.sales > 0 && G.rev && G.rev.fy === "FY" + String(ly.y + 1).slice(2)) {
    const fyEnd = ly.y + 1, inFY = (tt, y) => { const m = /^(\w{3}) (\d{4})$/.exec(tt || ""); if (!m) return false;
      const i = MON.indexOf(m[1]); return (+m[2] === y - 1 && i >= 3) || (+m[2] === y && i <= 2); };
    let ytd = 0, ytdLY = 0, ok = true, cnt = 0;
    q.t.forEach((tt, i) => { if (inFY(tt, fyEnd)) { const b_ = i - back; cnt++;
      if (b_ < 0 || q.sales[i] == null || q.sales[b_] == null) ok = false; else { ytd += q.sales[i]; ytdLY += q.sales[b_]; } } });
    const fyG = ly.sales * (1 + sg / 100), restLY = ly.sales - ytdLY;
    if (ok && cnt && restLY > 0) { sg = ((fyG - ytd) / restLY - 1) * 100; basis.push("rest-of-year"); }
  }
  let opm = G.margin && G.margin.pct && (G.margin.kind || "EBITDA") !== "PAT" ? midA(G.margin.pct) : null;
  let pg = G.profit && (G.profit.kind || "PAT") !== "EBITDA" ? gGrowth(G.profit, ly && ly.profit) : null;
  if (sg != null) basis.unshift("revenue guidance"); if (opm != null) basis.push("margin guidance"); if (pg != null) basis.push("profit guidance");
  const stat = !basis.length;
  let lossToProfit = false;
  // no guidance: Screener's own "Expected quarterly" numbers (read with Sacheen's Screener login), when there
  if (stat && (f.exq_sales != null || f.exq_profit != null || f.exq_eps != null || f.exq_sales_g != null)) {
    const es = num(f.exq_sales), ep = num(f.exq_profit), ee = num(f.exq_eps), eo = num(f.exq_op);
    const s_g = num(f.exq_sales_g) != null ? num(f.exq_sales_g) : es != null && S0 > 0 ? (es - S0) / S0 * 100 : null;
    const e_g = ee != null && E0 > 0 ? (ee - E0) / E0 * 100 : null;
    // no expected net profit on the page: profit grows like EPS (same number of shares)
    const p_g = num(f.exq_profit_g) != null ? num(f.exq_profit_g) : ep != null && P0 > 0 ? (ep - P0) / P0 * 100 : e_g;
    // no expected operating profit: OPM = average of the last 4 quarters (2 half-years)
    const oAvg = avg(q.opm.slice(n - back)), o = eo != null && es > 0 ? eo / es * 100 : oAvg;
    return {t, vs, lossToProfit: ep != null && P0 != null && P0 <= 0 && ep > 0, sales: s_g, profit: p_g,
      eps: ee, epsg: e_g != null ? e_g : p_g, opm: o, opmch: o != null && O0 != null ? o - O0 : null,
      basis: "Screener's expected quarterly numbers" + (f.as_of ? " (read " + f.as_of + ")" : "")
        + (ep == null && e_g != null ? "; profit growth = expected EPS growth" : "") + (eo == null && o != null ? "; OPM = average of recent quarters" : "")};
  }
  if (sg == null) sg = med(yoy(q.sales));
  if (opm == null) opm = avg(q.opm.slice(n - back));
  if (pg == null) {
    if (!stat && P0 > 0 && O0 != null && O0 >= 5 && opm != null && sg != null) pg = ((1 + sg / 100) * (opm / O0) - 1) * 100;
    else if (sg != null && P0 != null) {     // expected sales x average net margin of the last 4 quarters (2 half-years)
      const npm = avg(q.t.map((_, i) => i >= n - back && q.sales[i] > 0 && q.profit[i] != null ? q.profit[i] / q.sales[i] : null));
      const pNext = npm == null ? null : S0 * (1 + sg / 100) * npm;
      if (pNext != null) { if (P0 > 0) pg = (pNext - P0) / P0 * 100; else if (pNext > 0) lossToProfit = true; }
    }
    if (pg == null && !lossToProfit) pg = med(yoy(q.profit));
  }
  if (sg == null && pg == null && !lossToProfit) return {t, why: "not enough past results"};
  const eps = E0 != null && E0 > 0 && pg != null ? E0 * (1 + pg / 100)
    : (q.eps[n - 1] != null && q.profit[n - 1] > 0 && P0 != null && pg != null ? q.eps[n - 1] / q.profit[n - 1] * P0 * (1 + pg / 100) : null);
  return {t, vs, lossToProfit, sales: sg, profit: pg, eps: eps == null ? null : +eps.toFixed(2), epsg: eps != null && E0 > 0 ? (eps - E0) / E0 * 100 : pg,
    opm, opmch: opm != null && O0 != null ? opm - O0 : null,
    basis: stat ? `statistical estimate like Screener's expected numbers: sales = median YoY growth of the last ${back} ${half ? "half-years" : "quarters"}, profit = that sales × their average net margin, OPM = their average`
                : "from management " + basis.filter(x => x !== "rest-of-year").join(" + ") + (G.rev && G.rev.fy ? " (" + G.rev.fy + ")" : "")
                  + (basis.includes("rest-of-year") ? "; sales growth = what the yearly guidance still needs after the results already out this year" : "")};
}
function nextQBlock(r, f, k, word){
  const x = nextQ(r, f, k); if (!x) return "";
  if (x.why) return `<div class="cs"><h4>Next ${word} Expected Numbers<small>${esc(x.t)}</small></h4><div class="mut">Not available: ${esc(x.why)}.</div></div>`;
  const o = {...x, opm: x.opm == null ? null : +(+x.opm).toFixed(1), sales: x.sales == null ? null : +(+x.sales).toFixed(1),
    profit: x.profit == null ? null : +(+x.profit).toFixed(1), epsg: x.epsg == null ? null : +(+x.epsg).toFixed(1)};
  return qBlock(`Next ${word} Expected Numbers`, o, null).replace("</div></div>",
    `</div><div class="how">Estimate, not reported numbers — ${esc(x.basis)}.${x.note ? " " + hl(x.note) : ""}</div></div>`);
}
function qBlock(title, x, better){
  if (!x) return "";
  const cmp = (a, b) => better && a != null && b != null && a > b && a > 0;      // green = better than the quarter before
  const P = better || {};
  const item = (label, txt, good, bad) => `<span class="${good ? "g" : bad ? "r" : ""}">${label} <b>${txt}</b></span>`;
  return `<div class="cs"><h4>${title}<small>${esc(x.t)}${x.vs ? " vs " + esc(x.vs) : ""}</small></h4><div class="nv">
    ${item("Sales growth", pctTxt(x.sales), cmp(x.sales, P.sales), x.sales != null && x.sales < 0)}
    ${item("Profit growth", x.lossToProfit ? "loss → profit" : pctTxt(x.profit), x.lossToProfit || cmp(x.profit, P.profit), x.profit != null && x.profit < 0)}
    ${item("EPS growth", pctTxt(x.epsg), cmp(x.epsg, P.epsg), x.epsg != null && x.epsg < 0)}
    ${item("EPS", x.eps == null ? "—" : "₹" + x.eps, better && x.eps != null && P.eps != null && x.eps > P.eps && x.eps > 0, x.eps != null && x.eps < 0)}
    ${item("OPM", x.opm == null ? "—" : x.opm.toFixed(1) + "%" + (x.opmch == null ? "" : ` (${x.opmch >= 0 ? "+" : "−"}${Math.abs(x.opmch).toFixed(1)} pts)`),
      x.opmch != null && x.opmch > 0 && (!better || P.opmch == null || x.opmch > P.opmch), x.opmch != null && x.opmch < 0)}
  </div></div>`;
}
// Business announcements from BSE / NSE (robot, 13 Nov 2026). "new" = filed after the catalyst note was written.
function annHTML(sym, k){
  const a = ANN[sym] || []; if (!a.length) return "";
  const nw = new Set(newAnn(sym, k));
  return `<div class="cs"><h4>Business announcements<small>last 30 days, from ${esc([...new Set(a.map(x => x.ex))].join(" / "))}</small></h4>
    <ul class="ann">${a.map(x => `<li class="${nw.has(x) ? "nw" : ""}"><span class="ad">${esc(x.d)}</span> <span class="ak">${esc(x.k)}</span>
      <a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.t)}</a>${nw.has(x) ? ` <b class="nb">new</b>` : ""}</li>`).join("")}</ul>
    ${nw.size ? `<div class="how">“new” = filed after the catalyst note — Claude checks these next day and adds the real catalysts.</div>` : ""}</div>`;
}
// Catalyst checklist (18 Dec 2026): CAT[sym].cx = facts from the Catalyst task (items with ₹ impact and dates,
// guidance history, negatives, smart money, re-rating, order-book quality, stage); D.ctsc[sym] = src/cat_score.py
// {total, parts{size 0-3, timing 0-2, guidance 0-2, money 0-1, negatives 0-1, priced 0-1}, why, priced{}, forecast{}}.
const CT_PARTS = [["size", "Catalyst size", 3], ["timing", "Timing", 2], ["guidance", "Guidance & surprises", 2], ["money", "Smart money & re-rating", 1], ["negatives", "Negatives", 1], ["priced", "Priced in?", 1]];
const ctScore = sym => { const s = (D.ctsc || {})[sym]; return s && s.total != null ? s.total : null; };
function cxHTML(sym){
  const k = CAT[sym] || {}, X = k.cx || {}, S = (D.ctsc || {})[sym] || {}, P = S.parts || {}, Y = S.why || {}, PI = S.priced || {}, FC = S.forecast;
  const dots = (v, n) => { if (v == null) return "–"; let o = ""; for (let i = 1; i <= n; i++) o += v >= i ? "●" : v >= i - 0.5 ? "◐" : "○"; return o; };
  const srcTag = t => t ? ` <span class="mut">[${esc(t)}]</span>` : "";
  const now = new Date().toISOString().slice(0, 10);
  const isNew = d => d && (Date.parse(now) - Date.parse(d)) / 864e5 <= 7;
  const items = (X.items || []).slice().sort((a, b) => String(a.expected || "9").localeCompare(String(b.expected || "9")));
  const cal = items.length ? `<h5>Catalyst calendar</h5><table class="mgt">${items.map(it => `<tr><td>${it.sign === "-" ? "🔻" : "🔺"} ${esc(it.expected || "—")}</td>
      <td>${isNew(it.since) ? `<b class="nb">NEW</b> ` : ""}${esc(it.what || "")}${it.impact_cr ? ` · <b>₹${Math.round(it.impact_cr).toLocaleString("en-IN")} cr</b>${S.sales_annual ? ` (${Math.round(it.impact_cr / S.sales_annual * 100)}% of sales)` : ""}` : ""}${it.status === "done" ? ` <span class="mut">(done)</span>` : ""}${srcTag(it.source)}</td></tr>`).join("")}</table>` : "";
  const gh = (X.guide_hist || []).slice().sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
  const ghTxt = gh.length ? `<h5>Guidance history</h5><ul class="mgl">${gh.slice(0, 5).map(g => `<li>${esc(g.date || "")}: <b class="${g.dir === "raised" ? "up" : g.dir === "cut" ? "down" : ""}">${esc(g.dir || "")}</b> ${esc(g.what || "")}${g.from != null || g.to != null ? ` (${esc(g.from ?? "?")} → ${esc(g.to ?? "?")})` : ""}</li>`).join("")}</ul>` : "";
  const NG = X.negatives || {}, ngL = [NG.lockin_expiry ? "Share lock-in ends " + NG.lockin_expiry : "", NG.dilution_planned ? "Fresh share issue planned" : "", NG.order_book_falling ? "Order book falling" : "",
    NG.rm_spike ? "Raw material price spike" : "", NG.customer_loss ? "Lost a big customer" : "", NG.plant_issue ? "Plant shutdown / fire / strike" : "", NG.policy_risk ? "Policy / duty risk" : "", ...(NG.other || [])].filter(Boolean);
  const SM = X.smart_money || {};
  const smL = [SM.mf_change_qtr != null ? `MF ${SM.mf_change_qtr > 0 ? "+" : ""}${SM.mf_change_qtr} pts` : "", SM.fii_change_qtr != null ? `FII ${SM.fii_change_qtr > 0 ? "+" : ""}${SM.fii_change_qtr} pts` : "",
    SM.shareholders_change_pct != null ? `shareholders ${SM.shareholders_change_pct > 0 ? "+" : ""}${SM.shareholders_change_pct}%` : "", ...(SM.marquee_buy || [])].filter(Boolean);
  const OQ = X.ob_quality || {};
  const obq = OQ.book_to_bill != null || OQ.inflow_qtr_cr != null ? `Order inflow ₹${esc(OQ.inflow_qtr_cr ?? "?")} cr last quarter · book-to-bill <b>${esc(OQ.book_to_bill ?? "?")}</b>${OQ.exec_years != null ? ` · executes in ~${esc(OQ.exec_years)} yrs` : ""}${OQ.top_order_pct != null ? ` · top order ${esc(OQ.top_order_pct)}%` : ""}` : "";
  const piL = [PI.ret_6m != null ? `6-month return <b class="${PI.ret_6m >= 0 ? "up" : "down"}">${PI.ret_6m > 0 ? "+" : ""}${PI.ret_6m}%</b>` : "",
    PI.ret_since != null ? `since “${esc(PI.since_what || "")}” (${esc(PI.since)}) <b class="${PI.ret_since >= 0 ? "up" : "down"}">${PI.ret_since > 0 ? "+" : ""}${PI.ret_since}%</b>` : "", PI.peg != null ? `PEG <b>${PI.peg}</b>` : ""].filter(Boolean).join(" · ");
  const fc = FC && (FC.claude[1] || FC.screener[1] || (FC.surprises || []).length) ? `<h5>Forecast check (after results)</h5><div class="how">${FC.claude[1] ? `Claude's forecasts right ${FC.claude[0]} of ${FC.claude[1]}` : ""}${FC.screener[1] ? ` · Screener's ${FC.screener[0]} of ${FC.screener[1]}` : ""}
      ${(FC.surprises || []).length ? "<br>Results vs expected profit growth: " + FC.surprises.map(x => `${esc(x.q)} <b class="${x.s === "beat" ? "up" : x.s === "miss" ? "down" : ""}">${esc(x.s)}</b> (${x.exp > 0 ? "+" : ""}${esc(x.exp)}% exp, ${x.act > 0 ? "+" : ""}${esc(x.act)}% actual)`).join(" · ") : ""}</div>` : "";
  const head = Object.keys(P).length ? `<div class="mgr"><span class="mgk">⚡ Catalyst score</span><span>${S.total != null ? `<span class="sun ${mgCls(S.total)}">${esc(S.total)}/10</span> ` : ""}<span class="mut mgp">${CT_PARTS.map(([kk, l, n]) => `<span title="${esc(l)} ${P[kk] == null ? "not scored yet" : P[kk] + "/" + n}: ${esc((Y[kk] || []).join(" · "))}">${l.split(" ")[0]} ${dots(P[kk], n)}</span>`).join(" · ")}</span></span></div>` : "";
  const how = Object.keys(P).length ? `<details class="mgd"><summary>How the catalyst score was made</summary>${CT_PARTS.map(([kk, l, n]) => `<div class="mgw"><b>${l} ${P[kk] == null ? "–" : P[kk]}/${n}</b>${(Y[kk] || []).length ? "<br>" + Y[kk].map(esc).join("<br>") : ""}</div>`).join("")}</details>` : "";
  const row = (icon, label, txt) => txt ? `<div class="mgr"><span class="mgk">${icon} ${label}</span><span>${txt}</span></div>` : "";
  return head + (X.stage ? row("🧭", "Stage", `Structural change <b>${esc(X.stage)}</b> stage${X.stage_quarters ? ` · ${esc(X.stage_quarters)} quarters of proof` : ""}`) : "")
    + cal + ghTxt + row("🔻", "Negatives", ngL.length ? `<span class="down">${esc(ngL.join(" · "))}</span>` : (X.negatives ? "None found" : ""))
    + row("🏦", "Smart money", esc(smL.join(" · "))) + row("📈", "Re-rating", esc((X.rerating || []).join(" · "))) + row("📦", "Order book", obq)
    + row("💸", "Priced in?", piL) + fc + how
    + (X.date ? `<div class="how">Checklist ${esc(X.date)}${S.stale && !/^no /.test(S.stale) ? ` · <span class="mut">refresh due: ${esc(S.stale)}</span>` : ""}</div>` : (S.stale ? `<div class="mut">Catalyst checklist not written yet – the Catalyst task adds 40 stocks a run.</div>` : ""));
}
function openCat(sym){
  const [r] = findRow(sym); if (!r) return;
  const k = CAT[sym] || {}, f = (D.fund || {})[sym], st = qStats(f), pt = f && priceTarget(r, f);
  const src = (k.sources || []).map(([t, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`).join(" · ");
  const word = st && st.half ? "Half-year" : "Quarter";
  const f2 = v => v == null ? "—" : v.toFixed(2);
  const pegTxt = !pt ? "" : pt.peg == null ? "not usable" : pt.peg.toFixed(2);
  const tgt = !pt ? "" : `<div class="cs"><h4>Price Target Expected</h4>${pt.avoid
      ? `<div class="pt down">Don't invest</div><div class="how">${pt.slow ? `TTM profit growth ${pctTxt(pt.g)} is below 20%, and the latest quarter's profit growth ${pctTxt(pt.q)} is not above 20%.`
          : pt.noPeg ? `TTM profit growth ${pctTxt(pt.g)}: profit is not growing, so there is no PEG.` : `TTM PEG ${pegTxt} is above 3 (TTM profit growth ${pctTxt(pt.g)}).`}</div>`
      : pt.price ? `<div class="pt ${pt.up >= 0 ? "" : "down"}">${fmtINR(Math.round(pt.price))}
      ${pt.up == null ? "" : `<small class="${pt.up >= 0 ? "up" : "down"}" style="font-size:13px">${pctTxt(pt.up)} vs ${fmtINR(num(r.last_close))}</small>`}</div>
      <div class="how">= current P/E ${f2(pt.pe)} × ${PT_RULES[pt.band]} = ${f2(pt.pe)} × ₹${f2(pt.eps)}
        <br>Latest EPS ₹${f2(pt.L)} (${esc(st.last.t)}), previous EPS ₹${f2(pt.P)} (${esc(st.prev ? st.prev.t : "")})${st.half ? " — half-year EPS ÷ 2" : ""} · TTM profit growth ${pctTxt(pt.g)}${pt.qSaved ? ` (below 20%, but latest quarter +${pt.q.toFixed(0)}% is above 20%)` : ""} · TTM PEG ${pegTxt}</div>`
      : `<div class="mut">Not available: ${esc(pt.why)}</div>`}
      <div class="how">Rule: PEG ≤ 0.5 → P/E × (latest EPS × 4 + previous × 2) · 0.5–1 → P/E × (latest × 4 + previous × 1) · 1–3 → P/E × (latest × 4) · above 3 → Don't invest. TTM profit growth below 20% → Don't invest, unless the latest quarter's profit growth is above 20%.</div></div>`;
  const o = document.getElementById("order");
  o.classList.add("wide", "two");
  o.innerHTML = `<div class="oh cat"><h3 id="o-title">${esc(r.name || sym)}</h3><button class="btn x" data-oclose aria-label="Close">✕</button></div>
    <div class="ob catbody">
      <div class="bizcat"><div>${bizHTML(sym)}${mgmtHTML(sym)}</div>
      <div class="cs"><h4>Catalyst${ctScore(sym) != null ? ` <span class="sun ${mgCls(ctScore(sym))}" title="Catalyst score (fixed checklist)">⚡ ${esc(ctScore(sym))}/10</span>` : ""}</h4>${k.text ? `<p>${hl(k.text)}</p>` : `<div class="mut">Not written yet — ask Claude for the next catalyst batch.</div>`}
        ${k.structural ? `<h5>Strong structural changes</h5><p>${hl(k.structural)}</p>` : ""}${k.text ? guideHTML(k.guide, f, k.ob) : ""}${cxHTML(sym)}</div></div>
      ${annHTML(sym, k)}
      ${st ? nextQBlock(r, f, k, word) + qBlock(`Latest ${word} Numbers`, st.last, st.prev) + qBlock(`Previous ${word} Numbers`, st.prev, null) : ""}
      ${tgt}
      <p class="src">Green = important point, or better than the ${word.toLowerCase()} before. Numbers: Screener ${esc((f && f.basis) || "")} results${f && f.as_of ? " as read on " + esc(f.as_of) : ""}.
      ${k.text ? `Catalyst written ${esc(k.date || "")}${src ? " · Sources: " + src : ""}.` : ""} Not investment advice.</p></div>`;
  document.getElementById("oscrim").hidden = false; o.hidden = false; o.querySelector("[data-oclose]").focus();
}
// Overall Rank Score (2 Dec 2026, src/overall.py): marks 25 + 3-month RS 20 + next quarter 20 + sunrise sector 20 +
// chart setup 15 = 100. Rank = place inside its own list (SP or DT). Tap the chip to see the points of each part.
const RANKS = (D.rank && D.rank.stocks) || {};
const RANK_W = (D.rank && D.rank.weights) || {marks: 25, rs: 20, nextq: 20, sector: 20, setup: 15};
function rankChip(r){ const o = RANKS[r.symbol]; if (!o) return "";
  const cls = o.score >= 70 ? "hi" : o.score >= 50 ? "mid" : "";
  return `<button class="rk sun ${cls}" data-rank="${esc(r.symbol)}" title="Overall rank of all SP + DT stocks${o.lrank ? " (#" + o.lrank + " in " + o.list + ")" : ""} – tap for details">#${o.rank} · ${Math.round(o.score)}</button>`; }
function rankText(sym){ const o = RANKS[sym]; if (!o) return ""; const p = o.parts || {};
  const L = [["Fundamental marks", "marks"], ["3-month RS" + (o.rs3 != null ? " (" + o.rs3 + ")" : " (not known)"), "rs"],
    ["Next quarter profit growth" + (o.pg != null ? " (" + (o.pg > 0 ? "+" : "") + o.pg + "%)" : " (not known)"), "nextq"],
    ["Sunrise sector" + (o.sun != null ? " (" + o.sun + "/10)" : ""), "sector"], ["Chart setup", "setup"]];
  return `<div style="display:block;text-align:left;line-height:1.55"><b>Overall rank #${o.rank} of ${o.of} (all SP + DT) · ${o.score}/100</b>${o.lrank ? `<div class="mut">#${o.lrank} of ${o.lof} in ${esc(o.list)}</div>` : ""}` +
    L.map(([t, k]) => `<div>${esc(t)}: <b>${p[k] ?? 0}</b> / ${RANK_W[k]}</div>`).join("") + `</div>`; }
document.addEventListener("click", e => { const b = e.target.closest("[data-rank]"); if (!b) return; e.stopPropagation(); showToast(rankText(b.dataset.rank), 9000); });
// the explanation box remembers whether you closed it
(() => { const ex = document.getElementById("explain"); if (!ex) return;
  try { if (localStorage.getItem("tf-explain") === "closed") ex.open = false; } catch (e) {}
  ex.addEventListener("toggle", () => { try { localStorage.setItem("tf-explain", ex.open ? "open" : "closed"); } catch (e) {} }); })();
function stockRow(r, list){
  const mk = marksOf(r), c = num(r.last_close);
  const pct = mk == null ? 0 : Math.min(100, mk / FULL * 100);
  return `<article class="row ${list === "DT" ? "dt" : ""}">
    <div><div class="nmline"><button class="nm linkish" data-open="${esc(r.symbol)}" data-tab="chart">${esc(r.name || r.symbol)}</button><span class="px">${c ? fmtINR(c) : "—"}</span>${rankChip(r)}</div>
      <div class="meta">${codesHTML(r)}${tgtChip(r)}</div>${list === "MR" ? mrWhy(r) : ""}</div>
    ${catBox(r)}
    <div class="mk"${r.last_fund_check ? ` title="Marks checked ${esc(r.last_fund_check)}"` : ""}><div class="top"><span>Marks</span><b>${mk == null ? "not marked" : mk + "/" + FULL}</b></div>
      <div class="bar ${mk != null && mk < PASS ? "low" : ""}" role="img" aria-label="${mk == null ? "No marks yet" : mk + " of " + FULL + " marks, pass mark " + PASS}"><i style="width:${pct}%"></i><u style="left:${PASS / FULL * 100}%"></u></div></div>
    <div class="acts"><div class="r1"><button class="btn pri" data-open="${esc(r.symbol)}" data-tab="chart">Chart</button><button class="btn" data-open="${esc(r.symbol)}" data-tab="fund">Screener</button></div>
      <div class="r2"><button class="btn buy" data-order="BUY" data-sym="${esc(r.symbol)}" aria-label="Buy ${esc(r.name || r.symbol)}" title="Buy">B</button><button class="btn sell" data-order="SELL" data-sym="${esc(r.symbol)}" aria-label="Sell ${esc(r.name || r.symbol)}" title="Sell">S</button></div></div>
    ${posStrip(r)}
  </article>`;
}

// MR list (4 Dec 2026): same card as SP / DT, plus why and when it was removed
const mrWhy = r => `<div class="mrwhy" style="margin-top:6px;font-size:13px;line-height:1.4;color:var(--down)"><b>Removed ${esc(r.mr_date || "—")}${r.mr_checked && r.mr_checked !== r.mr_date ? ` · checked again ${esc(r.mr_checked)}` : ""}:</b> ${esc(r.mr_reason || "")}</div>`;
let view = "sp";
// The stocks of a list in the same order as on screen (search + sort), also used by Prev / Next
function listRows(key){
  const q = document.getElementById("q").value.trim().toLowerCase();
  let rows = D[key].filter(r => [r.symbol, r.name, r.nse, r.bse].join(" ").toLowerCase().includes(q));
  const s = document.getElementById("sort").value;
  const by = {rank: r => { const o = RANKS[r.symbol]; return o ? o.rank : 1e6 - (marksOf(r) ?? 0); },
    marks: r => -(marksOf(r) ?? -1), ema: r => Math.abs(emaGap(r) ?? 999), new: r => -Date.parse(r.added_on || 0), name: r => (r.name || r.symbol).toLowerCase(),
    sun: r => -((((BIZ.stocks || {})[r.symbol] || {}).score ?? -1) * 100 + (marksOf(r) ?? 0))}[s];
  rows.sort((a, b) => { const x = by(a), y = by(b); return x < y ? -1 : x > y ? 1 : 0; });
  return rows;
}
function drawList(){
  const key = view === "dt" ? "DT" : view === "mr" ? "MR" : "SP", q = document.getElementById("q").value.trim().toLowerCase();
  const rows = listRows(key);
  document.getElementById("list").innerHTML = rows.length ? rows.map(r => stockRow(r, key)).join("")
    : `<div class="empty">${q ? "No stock matches “" + esc(q) + "”." : key === "DT" ? "No stock is below its 200 EMA right now." : key === "MR" ? "No stocks in MR. Stocks that fail a monthly review will be kept here." : "SP is empty. Stocks that pass your marks will appear here after the next run."}</div>`;
}

function evBlock(title, pill, cls, items){
  if (!items || !items.length) return "";
  return `<h2>${title}<span class="cnt">${items.length}</span></h2><div class="ev">${items.map(([s, n, why]) =>
    `<div><div><b>${esc(n || s)}</b> <span class="sym mut">${esc(s)}</span></div><span class="pill ${cls}">${pill}</span>${why ? `<div class="why">${esc(why)}</div>` : ""}</div>`).join("")}</div>`;
}
function drawToday(){
  const r = D.run || {};
  const warn = [...(r.warnings || []).map(w => ["", "Robot", w]), ...(r.no_price || []).map(([s, n]) => [s, n, "No price data, 200 EMA not checked"]), ...(r.unchecked || [])];
  const html = [
    evBlock("Added to SP", "Added", "p-add", r.added),
    evBlock("Moved SP → DT", "Below EMA", "p-dt", r.to_dt),
    evBlock("Back to SP", "Above EMA", "p-sp", r.to_sp),
    evBlock("Removed in monthly review", "Removed", "p-rem", r.removed),
    evBlock("Marks updated (added by hand, or data was missing before)", "Marked", "p-sp", r.first_marked),
    evBlock("New listings (under 200 trading days → judged on the 20 EMA)", "New listing", "p-sp", r.new_listing),
    evBlock("Checked but below pass marks", "Not added", "p-warn", r.rejected),
    evBlock("Needs attention", "Check", "p-warn", warn),
  ].join("");
  document.getElementById("v-today").innerHTML = actionHTML() + `<h2 style="margin-top:22px">List changes in the last run</h2>` +
    (html || `<div class="empty">No changes in the last run.</div>`);
}
// Today's Action (2 Dec 2026, src/action.py): what to do today – Smart Switch setups (best overall rank first),
// open trades near their stop or above target, trades closed in the last run, new results / news
function actionHTML(){
  const A = D.action || {}; if (!A.buy) return "";
  const inr = v => "₹" + Number(v).toLocaleString("en-IN", {maximumFractionDigits: 2});
  const buy = A.buy.length ? `<div class="tk-g">🟢 Ready to buy today · Smart Switch · best rank first</div>` + A.buy.map((x, i) => `
      <div class="tk" style="grid-template-columns:minmax(0,1.3fr) minmax(0,2fr) auto"><div><b class="n">${i + 1}. ${esc(x.name)}${x.add ? " (add)" : ""}</b>
        <div class="w">${x.rank ? `Rank #${x.rank} · ${Math.round(x.score)}/100` : ""}</div></div>
        <div class="lt">Buy above <b>${inr(x.buy_above)}</b>${x.max_open ? ` <small>(skip if it opens above ${inr(x.max_open)})</small>` : ""}<br>
          Stop <b>${inr(x.stop)}</b> <small>· risk ${x.risk_pct}%</small> · <b>${x.qty}</b> shares <small>(${inr(Math.round(x.amount))})</small></div>
        <button class="btn" data-open="${esc(x.symbol)}" data-tab="chart">Chart</button></div>`).join("")
    : `<div class="empty">🟢 No stock is ready to buy today — no setup meets all the entry rules.</div>`;
  const watch = (A.watch || []).length ? `<div class="tk-g">⚠ Open trades to watch</div>` + A.watch.map(x => `
      <div class="tk pend" style="grid-template-columns:minmax(0,1.3fr) minmax(0,2fr) auto"><b class="n">${esc(x.name)}</b>
        <div class="lt">${inr(x.ltp)} <small>(${x.gain_pct > 0 ? "+" : ""}${x.gain_pct}%)</small> – ${esc(x.why)}</div>
        <button class="btn" data-open="${esc(x.symbol)}" data-tab="chart">Chart</button></div>`).join("") : "";
  const closed = (A.closed || []).length ? `<div class="tk-g">🔚 Closed in the last run</div><div class="w">` +
    A.closed.map(x => `<b>${esc(x.name)}</b> ${(x.pnl_pct || 0) > 0 ? "+" : ""}${x.pnl_pct}% <small>(${esc(x.why)})</small>`).join(" · ") + `</div>` : "";
  const news = (A.news || []).length ? `<div class="tk-g">📰 New results / news (${A.news_count})</div>` + A.news.map(x => {
      const [r] = findRow(x.symbol); return `<div class="tk" style="grid-template-columns:minmax(0,1fr) auto"><div><b class="n">${esc((r && r.name) || x.symbol)}</b>
        <div class="w">${esc(x.text)}…</div></div><button class="btn" data-cat="${esc(x.symbol)}">Read</button></div>`; }).join("") : "";
  return `<div class="st-head"><div><h2 style="margin:0">Today's Action</h2><div class="meta">Paper trading only · from the robot run ${esc(A.run_at || "")}</div></div></div>`
    + buy + watch + closed + news;
}
function drawHistory(){
  document.getElementById("hist").innerHTML = D.history.length ? D.history.map(h =>
    `<tr><td class="num">${esc(h.date)}</td><td><b>${esc(h.name || h.symbol)}</b><br><span class="sym mut">${esc(h.symbol)}</span></td><td>${esc(h.action)}</td><td class="r">${esc(h.reason)}</td></tr>`).join("")
    : `<tr><td colspan="4" class="mut">No changes recorded yet.</td></tr>`;
}

// ---------------- Stock panel (Chart · Screener numbers · Marks), all inside this page
// chart library: our own copy next to the page (no outside server can change it); the CDN copy, checked by its
// fingerprint, only if ours is missing
const LW_URL = "lightweight-charts-4.1.3.js";
const LW_CDN = "https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js";
const LW_SRI = "sha384-JZigAjwiaZtkUbA44CWkPaT3iBb/mU5pO6QOANp+OqHd4q+1+7MG1kzp2OOP9ZfP";
let lwLoad = null, chartObj = null, cur = null, curTab = "chart", curRange = 260, curTf = "D";
try { const v = JSON.parse(localStorage.getItem("tf-view") || "{}");    // Daily / Weekly / Monthly and period, kept on this device
  if (["D", "W", "M"].includes(v.tf)) curTf = v.tf; if ([63, 126, 260, 780, 1300, 0].includes(v.range)) curRange = v.range; } catch (e) {}
function saveView(){ try { localStorage.setItem("tf-view", JSON.stringify({tf: curTf, range: curRange})); } catch (e) {} }
let emaOn = {10: true, 20: true, 50: true, 200: true};
try { emaOn = Object.assign(emaOn, JSON.parse(localStorage.getItem("tf-ema") || "{}")); } catch (e) {}
const chartCache = {};
function loadLW(){
  if (window.LightweightCharts) return Promise.resolve();
  const add = (src, sri) => new Promise((ok, fail) => { const sc = document.createElement("script"); sc.src = src;
    if (sri) { sc.integrity = sri; sc.crossOrigin = "anonymous"; }
    sc.onload = ok; sc.onerror = e => { sc.remove(); fail(e); }; document.head.appendChild(sc); });
  if (!lwLoad) lwLoad = add(LW_URL).catch(() => add(LW_CDN, LW_SRI)).catch(e => { lwLoad = null; throw e; });
  return lwLoad;
}
function loadChart(sym){
  if (D.charts) return Promise.resolve(D.charts[sym]);
  if (!chartCache[sym]) chartCache[sym] = fetch("charts/" + encodeURIComponent(sym) + ".json", {cache: "no-cache"})
    .then(r => r.ok ? r.json() : null).catch(() => { delete chartCache[sym]; throw new Error("net"); });
  return chartCache[sym];
}
const findRow = sym => { for (const k of ["SP", "DT", "MR"]) { const r = (D[k] || []).find(x => x.symbol === sym); if (r) return [r, k]; } return [null, null]; };
const tok = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const alpha = (hex, a) => /^#[0-9a-f]{6}$/i.test(hex) ? hex + Math.round(a * 255).toString(16).padStart(2, "0") : hex;
const fmtN = (v, d = 2) => v == null || !isFinite(v) ? "—" : Number(v).toLocaleString("en-IN", {maximumFractionDigits: d});

let VSEQ = [], VLIST = "SP", backY = 0;
function openPanel(sym, tab, seq){
  const [r, list] = findRow(sym); if (!r) return;
  const wasOpen = !!cur;
  if (seq && seq.syms.length) { VSEQ = seq.syms; VLIST = seq.label; }   // e.g. the stocks of one sub-sector
  else if (!wasOpen || !VSEQ.includes(sym)) {
    // Prev / Next walk through the list this stock is in, in the order shown on screen
    VLIST = list; VSEQ = listRows(list).map(x => x.symbol);
    if (!VSEQ.includes(sym)) VSEQ = D[list].map(x => x.symbol);
  }
  if (!wasOpen) backY = window.scrollY;
  closeMenu();
  cur = {r, list}; curTab = tab || curTab || "chart";
  for (const id of ["v-list", "v-today", "v-history", "v-alerts", "v-strategy", "v-sector", "strip"]) document.getElementById(id).hidden = true;
  document.getElementById("panel").hidden = false;
  document.querySelector("main").classList.add("wide"); document.body.classList.add("viewing");
  drawHead();
  drawPanel();
  if (!wasOpen) { window.scrollTo(0, 0); try { history.pushState({viewer: 1}, ""); } catch (e) {} }
}
// Back button (phone or browser) and Esc / "Back to SP" all return to the list the same way
function requestClose(){ if (history.state && history.state.viewer) history.back(); else closePanel(); }
window.addEventListener("popstate", () => { if (cur) closePanel(); });
function drawHead(){
  if (!cur) return;
  const i = VSEQ.indexOf(cur.r.symbol), n = VSEQ.length;
  document.getElementById("p-count").textContent = n ? `${i + 1} of ${n} · ${VLIST}` : "";
  document.getElementById("p-back").textContent = {sp: "SP", dt: "DT", today: "Today", history: "History", alerts: "Alerts", strategy: "Strategy", sector: "Sector Rotation"}[view] || "list";
  document.getElementById("p-prev").disabled = document.getElementById("p-next").disabled = n < 2;
  document.getElementById("p-row").innerHTML = stockRow(cur.r, cur.list);
}
function stepStock(d){
  if (!cur || VSEQ.length < 2) return;
  const i = VSEQ.indexOf(cur.r.symbol);
  openPanel(VSEQ[(i + d + VSEQ.length) % VSEQ.length], curTab);
}
function closePanel(){
  closeMenu();
  if (chartObj) { chartObj.remove(); chartObj = null; }
  document.getElementById("panel").hidden = true;
  document.getElementById("strip").hidden = false;
  document.querySelector("main").classList.remove("wide"); document.body.classList.remove("viewing");
  cur = null;
  show(view);
  window.scrollTo(0, backY);
  // opened from a sub-sector window: open that window again (14 Nov 2026)
  const sb = secBack; secBack = null;
  if (view === "sector" && sb != null && SEC && SEC.subs[sb]) setTimeout(() => openSector(sb), 0);
}
let secBack = null;
function drawPanel(){
  document.querySelectorAll("[data-p]").forEach(t => { t.setAttribute("aria-selected", t.dataset.p === curTab);
    if (t.dataset.p === curTab && t.scrollIntoView) t.scrollIntoView({block: "nearest", inline: "nearest"}); });
  if (chartObj) { chartObj.remove(); chartObj = null; }
  const body = document.getElementById("p-body"), r = cur.r;
  const links = `<div class="plinks"><a class="btn" href="${esc(r.chart)}" target="_blank" rel="noopener">Open in TradingView ↗</a><a class="btn" href="${esc(r.screener)}" target="_blank" rel="noopener">Open full Screener page ↗</a></div>`;
  if (curTab === "chart") {
    const topLinks = `<span class="tlinks"><a class="btn" href="${esc(r.chart)}" target="_blank" rel="noopener"><span class="lg">Open in </span>TradingView ↗</a><a class="btn" href="${esc(r.screener)}" target="_blank" rel="noopener"><span class="lg">Open full </span>Screener<span class="lg"> page</span> ↗</a></span>`;
    body.innerHTML = `<div class="ranges" role="group" aria-label="Candle size">${[["D", "Daily"], ["W", "Weekly"], ["M", "Monthly"]].map(([k, l]) =>
        `<button class="rg" data-tf="${k}" aria-pressed="${k === curTf}">${l}</button>`).join("")}${topLinks}</div>
      <div class="ranges" role="group" aria-label="Period">${[["3M", 63], ["6M", 126], ["1Y", 260], ["3Y", 780], ["5Y", 1300], ["All", 0]].map(([l, n]) =>
        `<button class="rg" data-range="${n}" aria-pressed="${n === curRange && !ZOOM[curTf]}">${l}</button>`).join("")}
      <span class="vz" role="group" aria-label="Price zoom (up-down)"><button class="rg" data-vz="out" title="Zoom out up-down (or mouse wheel / Ctrl + wheel on the price numbers on the right)" aria-label="Zoom out vertically">↕−</button><button class="rg" data-vz="in" title="Zoom in up-down (or mouse wheel / Ctrl + wheel on the price numbers on the right)" aria-label="Zoom in vertically">↕+</button><button class="rg" data-vz="auto" title="Fit prices to the screen again" aria-label="Auto fit prices">Auto</button></span>
      <div class="legend" id="legend"></div></div>
      <div class="chartbox" id="chartbox"><div class="empty" style="border:0">Loading chart…</div></div>
      <div class="src"><span id="chartsrc"></span> <b>Tip:</b> right-click the chart (long-press on a phone) to set a price alert. Up-down zoom: put the mouse on the price numbers on the right and scroll (Ctrl + scroll also works), ↕+ / ↕− buttons, Shift + mouse wheel, or drag the price numbers on the right up / down (double-click them or tap Auto to fit again).</div>`;
    drawChart();
  } else if (curTab === "fund") {
    body.innerHTML = fundHTML(D.fund[r.symbol]) + links;
  } else if (curTab === "pos") {
    body.innerHTML = posHTML(r) + links;
  } else if (curTab === "alert") {
    body.innerHTML = alertHTML(r) + links;
    const upd = () => {
      const op = document.getElementById("a-op").value, v = document.getElementById("a-price").value.trim(), box = document.getElementById("a-cmd");
      if (box) box.textContent = `/alert ${r.symbol} ${op} ${v || "PRICE"}`;
    };
    document.getElementById("a-op").addEventListener("change", upd);
    document.getElementById("a-price").addEventListener("input", upd);
    document.getElementById("a-price").addEventListener("keydown", e => { if (e.key === "Enter")
      saveAlert(r.symbol, r.name, document.getElementById("a-op").value, e.target.value); });
    upd();
  } else {
    let checks = []; try { checks = JSON.parse(r.marks_detail || "[]"); } catch (e) {}
    body.innerHTML = (checks.length ? `<div class="checks">${checks.map(([l, g, o, d]) =>
      `<div class="ck"><span class="ic ${+g > 0 ? "up" : "down"}">${+g > 0 ? "✓" : "✕"}</span><div><div>${esc(l)} <span class="num mut">${esc(g)}/${esc(o)}</span></div>${d ? `<div class="d">${esc(d)}</div>` : ""}</div></div>`).join("")}</div>
      <p class="src">Marks ${esc(r.fund_result || "")} · checked ${esc(r.last_fund_check || "—")} · pass mark ${PASS} / ${FULL}</p>`
      : `<div class="empty">Not marked yet. Marks appear after the next robot run.</div>`) + links;
  }
}
// Group daily candles into weekly or monthly ones
function resample(h, tf){
  const n = h.t.length, hasOHLC = !!(h.o && h.h && h.l), out = [];
  const key = t => { if (tf === "M") return t.slice(0, 7);
    const d = new Date(t + "T00:00:00Z"), day = (d.getUTCDay() + 6) % 7; d.setUTCDate(d.getUTCDate() - day); return d.toISOString().slice(0, 10); };
  let prev = null;
  for (let i = 0; i < n; i++) {
    const c = h.c[i]; if (c == null) continue;
    // No open/high/low (BSE/NSE SME stocks): each day's candle runs from the previous close to this close
    const o = hasOHLC && h.o[i] != null ? h.o[i] : (prev ?? c);
    const hi = hasOHLC && h.h[i] != null ? h.h[i] : Math.max(o, c), lo = hasOHLC && h.l[i] != null ? h.l[i] : Math.min(o, c);
    const approx = !(hasOHLC && h.o[i] != null && h.h[i] != null && h.l[i] != null);
    prev = c;
    const v = h.v ? (h.v[i] || 0) : 0, k = tf === "D" ? h.t[i] : key(h.t[i]), last = out[out.length - 1];
    if (last && last.k === k) { last.high = Math.max(last.high, hi); last.low = Math.min(last.low, lo); last.close = c; last.v += v; last.end = h.t[i]; last.approx = last.approx || approx; }
    else out.push({k, time: h.t[i], open: o, high: hi, low: lo, close: c, v, end: h.t[i], approx});
  }
  return out;
}
// Same EMA formula the robot uses (pandas ewm, adjust=True)
function ema(vals, span){
  const a = 2 / (span + 1); let num = 0, den = 0; return vals.map(v => { num = v + (1 - a) * num; den = 1 + (1 - a) * den; return num / den; });
}
async function drawChart(){
  const box = document.getElementById("chartbox"), sym = cur.r.symbol;
  let h;
  try { h = await loadChart(sym); await loadLW(); }
  catch (e) { box.innerHTML = `<div class="empty" style="border:0">The chart library could not load. Check your internet connection and tap Chart again, or use Open in TradingView.</div>`; return; }
  if (!cur || cur.r.symbol !== sym || curTab !== "chart") return;
  if (chartObj) { chartObj.remove(); chartObj = null; }
  if (!h || !h.t || !h.t.length) { box.innerHTML = `<div class="empty" style="border:0">Chart appears after the next robot run (7 AM).</div>`; return; }
  box.innerHTML = "";
  fitChart();
  const bars = resample(h, curTf), nApprox = bars.filter(b => b.approx).length, candles = nApprox === 0;
  const ink = tok("--muted"), line = tok("--line"), up = tok("--up"), dn = tok("--down");
  chartObj = LightweightCharts.createChart(box, {
    autoSize: true,
    layout: {background: {type: "solid", color: tok("--surface")}, textColor: ink, fontFamily: tok("--f-body"), fontSize: 11},
    grid: {vertLines: {color: alpha(line, .6)}, horzLines: {color: alpha(line, .6)}},
    rightPriceScale: {borderColor: line, scaleMargins: {top: .14, bottom: .24}}, timeScale: {borderColor: line},
    localization: {priceFormatter: p => p < 0 ? "" : "₹" + Number(p).toLocaleString("en-IN", {maximumFractionDigits: 2})},
    handleScroll: {vertTouchDrag: false},
    handleScale: {axisPressedMouseMove: {time: true, price: true}, axisDoubleClickReset: {time: true, price: true}},
  });
  const main = chartObj.addCandlestickSeries({upColor: up, downColor: dn, borderVisible: false, wickUpColor: up, wickDownColor: dn, priceLineVisible: false,
    autoscaleInfoProvider: vzScale});
  main.setData(bars.map(b => ({time: b.time, open: b.open, high: b.high, low: b.low, close: b.close})));
  if (h.v) {
    const vol = chartObj.addHistogramSeries({priceFormat: {type: "volume"}, priceScaleId: "", lastValueVisible: false, priceLineVisible: false});
    vol.priceScale().applyOptions({scaleMargins: {top: .8, bottom: 0}});
    vol.setData(bars.map(b => ({time: b.time, value: b.v, color: alpha(b.close >= b.open ? up : dn, .35)})));
  }
  const closes = bars.map(b => b.close), tfName = {D: "daily", W: "weekly", M: "monthly"}[curTf];
  // EMA lines: 10, 20, 50, 200 - each can be switched on/off with the chips above the chart
  const EMAS = [[10, "--e10", 1.5, 0], [20, "--e20", 1.5, 0], [50, "--e50", 1.5, 0], [200, "--e200", 2.5, 0]];
  const chips = [];
  for (const [p, col, w, style] of EMAS) {
    const ok = bars.length >= p, on = emaOn[p] !== false;
    chips.push(`<button data-ema="${p}" aria-pressed="${on}" ${ok ? "" : "disabled title=\"Needs " + p + " candles\""}><i style="background:var(${col})"></i>EMA ${p}</button>`);
    if (!ok || !on) continue;
    const e = ema(closes, p);
    chartObj.addLineSeries({color: tok(col), lineWidth: w, lineStyle: style, priceLineVisible: false, lastValueVisible: p === 200,
      crosshairMarkerVisible: false, autoscaleInfoProvider: o => VZ === 1 ? o() : null}).setData(bars.map((b, i) => ({time: b.time, value: e[i]})));
  }
  document.getElementById("legend").innerHTML = chips.join("");
  drawOHLC(box, bars, main, candles);
  const first = h.t[0], lastT = h.t[h.t.length - 1];
  document.getElementById("chartsrc").textContent =
    `Candles from ${first} to ${lastT} (${tfName}). ` +
    (curTf === "D" ? "" : `EMA lines here are on ${tfName} candles; the robot's SP/DT rule uses the daily ${emaN(cur.r)} EMA. `) +
    (candles ? "" : nApprox === bars.length ? "High/low not available yet for this stock: each candle runs from the previous close to the close (≈) until the robot has downloaded the exchange price files. "
                 : `${nApprox} older candle(s) are still approximate (≈); the robot fills in real high/low a few months at a time. `) +
    (bars.length < 200 ? "EMA 200 appears once there are 200 candles." : "");
  cur.bars = bars; cur.main = main;
  for (const a of [...activeAlerts(), ...AL.pending].filter(x => x.symbol === sym))
    main.createPriceLine({price: +a.price, color: tok("--accent"), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "🔔 " + String(a.op).slice(0, 6)});
  attachMenu(box);
  if (!box.__vzWheel) {          // zoom up-down: mouse wheel (with or without Ctrl) over the price numbers on the right, or Shift + wheel anywhere
    box.__vzWheel = true;          // (wheel / Ctrl + wheel over the candles still zooms left-right) - 28 Nov 2026
    box.addEventListener("wheel", e => {
      if (!chartObj) return;
      let onPrices = false;
      try { const r = box.getBoundingClientRect(), w = chartObj.priceScale("right").width();
            onPrices = w > 0 && e.clientX >= r.right - w - 2 && e.clientX <= r.right; } catch (err) {}
      if (!e.shiftKey && !onPrices) return;
      e.preventDefault(); e.stopPropagation();
      setVZ((e.deltaY || e.deltaX) < 0 ? VZ * 1.15 : VZ / 1.15); }, {capture: true, passive: false});
  }
  setRange();
}
// Up-down (price) zoom, 14 Nov 2026 (zooms in around the latest price): buttons ↕+ / ↕− / Auto, Shift + mouse wheel, or drag the price numbers on the right
// up / down (double-click them = fit again). VZ = how many times the price range is stretched (1 = fit to screen);
// kept for Next / Prev and on this device.
let VZ = 1; try { VZ = Math.min(8, Math.max(0.5, +localStorage.getItem("tf-vzoom") || 1)); } catch (e) { VZ = 1; }
function vzScale(orig){
  const r = orig(); if (!r || !r.priceRange || VZ === 1) return r;
  const a = r.priceRange.minValue, b = r.priceRange.maxValue, half = (b - a) / 2 / VZ;
  const lastC = cur && cur.bars && cur.bars.length ? cur.bars[cur.bars.length - 1].close : null;   // keep today's price in view
  const c = VZ > 1 && lastC != null ? Math.min(b - half, Math.max(a + half, lastC)) : (a + b) / 2;
  return {priceRange: {minValue: c - half, maxValue: c + half}, margins: r.margins};
}
function setVZ(v){
  VZ = Math.abs(v - 1) < 0.04 ? 1 : Math.min(8, Math.max(0.5, v));
  try { localStorage.setItem("tf-vzoom", String(VZ)); } catch (e) {}
  if (chartObj) chartObj.priceScale("right").applyOptions({autoScale: true});   // re-fit with the new stretch
}
// Top-left box: date, O H L C, % change for the candle under the mouse (latest candle otherwise), and the cursor price
function drawOHLC(box, bars, main, real){
  const ov = document.createElement("div"); ov.className = "ohlc"; box.appendChild(ov);
  const M = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const day = t => { const [y, m, d] = t.split("-"); return `${+d} ${M[+m - 1]} ${y}`; };
  const when = b => curTf === "M" ? `${M[+b.end.slice(5, 7) - 1]} ${b.end.slice(0, 4)}` : curTf === "W" ? `Week ${day(b.time)} – ${day(b.end)}` : day(b.time);
  const unit = {D: "day", W: "week", M: "month"}[curTf];
  const f = v => Number(v).toLocaleString("en-IN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const show = (i, price) => {
    const b = bars[i]; if (!b) return;
    const pc = i > 0 ? bars[i - 1].close : b.open, ch = pc ? (b.close - pc) / pc * 100 : 0, abs = b.close - pc;
    const cls = ch >= 0 ? "up" : "down", ap = b.approx ? "≈" : "";
    ov.innerHTML = `<div class="t">${when(b)}${price != null ? ` · <span class="cp">₹${f(price)}</span>` : ""}</div>` +
      `<div><em>O</em>${ap}${f(b.open)} <em>H</em>${ap}${f(b.high)} <em>L</em>${ap}${f(b.low)} <em>C</em><span class="${cls}">${f(b.close)}</span> ` +
      `<span class="${cls}">${ch >= 0 ? "+" : ""}${f(abs)} (${ch >= 0 ? "+" : ""}${ch.toFixed(2)}%)</span> <span class="u">1 ${unit}</span></div>`;
  };
  show(bars.length - 1, null);
  chartObj.subscribeCrosshairMove(p => {
    if (!p || !p.point || p.logical == null) { show(bars.length - 1, null); return; }
    const i = Math.max(0, Math.min(bars.length - 1, Math.round(p.logical)));
    show(i, main.coordinateToPrice(p.point.y));
  });
}
// Laptop: chart fills the rest of the screen, so header + stock card + chart are all visible without scrolling
function fitChart(){
  const box = document.getElementById("chartbox");
  if (!box || !cur) return;
  if (innerWidth <= 720) { box.style.height = ""; return; }
  const top = box.getBoundingClientRect().top + window.scrollY;
  box.style.height = Math.max(260, Math.floor(innerHeight - top - 40)) + "px";
}
// View: the latest candle sits 20% in from the right edge (empty space on the right). When you zoom in or out,
// the number of candles on screen is remembered (per Daily / Weekly / Monthly, also on this device), so Next / Prev
// open the next stock at the same zoom - again with the last candle 20% from the right.
const RIGHT_GAP = 0.2;
let ZOOM = {}; try { ZOOM = JSON.parse(localStorage.getItem("tf-zoom") || "{}") || {}; } catch (e) { ZOOM = {}; }
let zoomBusy = false;
function saveZoom(){ try { localStorage.setItem("tf-zoom", JSON.stringify(ZOOM)); } catch (e) {} }
function showBars(width){
  const n = cur.bars.length, last = n - 1 + 0.5;
  zoomBusy = true;
  chartObj.timeScale().setVisibleLogicalRange({from: last - width * (1 - RIGHT_GAP), to: last + width * RIGHT_GAP});
  setTimeout(() => { zoomBusy = false; }, 80);
}
function setRange(){
  if (!chartObj || !cur || !cur.bars || !cur.bars.length) return;
  const b = cur.bars, n = b.length, ts = chartObj.timeScale();
  if (!ts.__zoomWatch) {   // remember the zoom when YOU change it (mouse wheel, pinch, drag on the time axis)
    ts.__zoomWatch = true;
    ts.subscribeVisibleLogicalRangeChange(r => {
      if (zoomBusy || !r) return;
      const w = r.to - r.from;
      if (w > 3 && Math.abs(w - (ZOOM[curTf] || 0)) > 0.5) { ZOOM[curTf] = Math.round(w * 10) / 10; saveZoom();
        document.querySelectorAll("[data-range]").forEach(x => x.setAttribute("aria-pressed", "false")); }
    });
  }
  if (ZOOM[curTf]) { showBars(ZOOM[curTf]); return; }
  let k = n;                                   // candles in the chosen period (3M, 6M, 1Y ...; All = every candle)
  if (curRange) {
    const lastDay = new Date(b[n - 1].end + "T00:00:00Z"), from = new Date(lastDay);
    from.setUTCDate(from.getUTCDate() - Math.round(curRange * 7 / 5));
    const fromStr = from.toISOString().slice(0, 10), i = b.findIndex(x => x.end >= fromStr);
    k = n - Math.max(0, i);
  }
  showBars(Math.max(k, 5) / (1 - RIGHT_GAP));
}

// ---------------- Sector Rotation: SP + DT stocks by sub-sector (Screener "Broad Industry") vs the Nifty Smallcap 100.
// Data: sectors.json written by the robot each run (equal-weight index of each sub-sector, 1 year of days).
let SEC = null, secLoad = null, secChart = null, secCur = null, secPeriod = "1M", secSector = "", secPhase = "";
try { const p = localStorage.getItem("tf-secp"); if (["1W", "1M", "3M", "6M", "1Y"].includes(p)) secPeriod = p; } catch (e) {}
try { secSector = localStorage.getItem("tf-secs") || ""; secPhase = localStorage.getItem("tf-secph") || ""; } catch (e) {}
const SEC_DAYS = {"1W": 5, "1M": 21, "3M": 63, "6M": 126, "1Y": 252}, SEC_P = Object.keys(SEC_DAYS);
const SEC_NAME = {"1W": "1 week", "1M": "1 month", "3M": "3 months", "6M": "6 months", "1Y": "1 year"};
// Rotation cycle (14 Nov 2026: 3 months = longer trend, 1 month = latest move), shown in this order
const PHASE = {Improving: ["m-imp", "Improving", "behind the index over 3 months, but beating it over the last 1 month"],
  Leading: ["m-good", "Leading", "beating the index over 3 months and 1 month"],
  Weakening: ["m-weak", "Weakening", "ahead over 3 months, but behind over the last 1 month"],
  Lagging: ["m-bad", "Lagging", "behind the index over 3 months and 1 month"]};
function loadSectors(){
  if (!secLoad) secLoad = (D.sectors ? Promise.resolve(D.sectors) : fetch("sectors.json?t=" + Date.now(), {cache: "no-store"})
    .then(r => r.ok ? r.json() : null)).catch(() => null).then(d => (SEC = d));
  return secLoad;
}
const pc = v => v == null ? `<span class="mut">—</span>` : `<span class="${v >= 0 ? "up" : "down"}">${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(1)}%</span>`;
async function drawSectors(){
  const v = document.getElementById("v-sector");
  if (!SEC) { v.innerHTML = `<div class="empty">Loading sector data…</div>`; await loadSectors(); }
  if (!SEC || !SEC.subs) { v.innerHTML = `<div class="empty">Sector Rotation appears after the next robot run.</div>`; return; }
  const P = secPeriod, ix = SEC.index.perf;
  const sectorsAll = [...new Set(SEC.subs.map(x => x.sector))].sort();
  if (secSector && !sectorsAll.includes(secSector)) secSector = "";
  if (secPhase && !PHASE[secPhase]) secPhase = "";
  const inSector = SEC.subs.filter(x => !secSector || x.sector === secSector);
  const subs = inSector.filter(x => !secPhase || x.phase === secPhase).sort((a, b) => (b.perf[P] ?? -1e9) - (a.perf[P] ?? -1e9));
  SEC_ORDER = subs.map(x => SEC.subs.indexOf(x));   // Prev / Next in the sub-sector window follow this list
  const nStocks = s_ => SEC.subs.filter(x => x.sector === s_).reduce((t, x) => t + x.n, 0);
  const cnt = {}; inSector.forEach(x => { cnt[x.phase] = (cnt[x.phase] || 0) + 1; });
  const cell = (x, k) => `<div class="sv ${x.rel[k] != null && x.rel[k] > 0 ? "beat" : ""}${k === P ? " sel" : ""}"><small>${k}</small>${pc(x.perf[k])}</div>`;
  v.innerHTML = `
    <div class="st-head"><div><h2 style="margin:0">Sector Rotation<span class="cnt">${subs.length}</span></h2>
      <div class="meta">${SEC.total - SEC.unclassified} of ${SEC.total} SP + DT stocks in ${SEC.subs.length} sub-sectors${secSector || secPhase ? ` · showing ${[secPhase, secSector].filter(Boolean).map(esc).join(" · ")} (${subs.length})` : ""} · prices of ${esc(SEC.as_of)}</div></div>
      <div class="sx-tools"><select id="sec-filter" aria-label="Show sector"><option value="">All sectors (${sectorsAll.length})</option>${sectorsAll.map(s_ =>
        `<option value="${esc(s_)}"${s_ === secSector ? " selected" : ""}>${esc(s_)} · ${SEC.subs.filter(x => x.sector === s_).length} sub-sectors, ${nStocks(s_)} stocks</option>`).join("")}</select>
      <div class="ranges" role="group" aria-label="Sort by period">${SEC_P.map(k => `<button class="rg" data-secp="${k}" aria-pressed="${k === P}">${k}</button>`).join("")}</div></div></div>
    <div class="st-note sx-index">📈 <b>Nifty Smallcap 100</b> &nbsp; ${SEC_P.map(k => `${k} ${pc(ix[k])}`).join(" · ")}
      <br><small class="mut">Sorted by ${P} performance. Green box = beating the Smallcap 100 over that period. Tap a sub-sector for its chart and stocks.</small></div>
    ${SEC.unclassified ? `<div class="st-note">⏳ ${SEC.unclassified} stock(s) not sorted into a sub-sector yet — the robot reads up to 60 Screener pages a day, so all are in within a few days.</div>` : ""}
    <div class="sx-cycle" aria-label="Rotation cycle"><b>Rotation cycle:</b> ${Object.keys(PHASE).map(k => `<span class="phs ${PHASE[k][0]}">${k}</span>`).join(' <span class="ar">→</span> ')} <span class="ar">→</span> <small class="mut">back to Improving</small>
      <br><small class="mut">Improving = behind over 3 months but ahead over 1 month (early turn up) · Leading = ahead on both · Weakening = ahead over 3 months but behind over 1 month (slowing) · Lagging = behind on both. Compared with the Nifty Smallcap 100.</small></div>
    <div class="sx-legend" role="group" aria-label="Show only">${Object.keys(PHASE).map(k => `<button class="phs ${PHASE[k][0]}" data-secph="${k}" aria-pressed="${k === secPhase}" title="Show only ${k}: ${PHASE[k][2]}">${k} <b>${cnt[k] || 0}</b></button>`).join('<span class="ar">→</span>')}
      ${secPhase ? `<button class="phs" data-secph="">✕ Show all</button>` : `<small class="mut">Tap a label to show only those sub-sectors</small>`}</div>
    <div class="sx-list">${subs.length ? "" : `<div class="empty">No ${esc(secPhase)} sub-sectors${secSector ? " in " + esc(secSector) : ""} right now.</div>`}${subs.map(x => `<button class="sx" data-sec="${SEC.subs.indexOf(x)}">
      <div class="sx-n"><b>${esc(x.name)}</b><small>${esc(x.sector)} · ${x.n} stock${x.n > 1 ? "s" : ""}</small></div>
      ${SEC_P.map(k => cell(x, k)).join("")}
      <div class="sx-p">${x.phase ? `<span class="phs ${PHASE[x.phase][0]}">${x.phase}</span>` : ""}<small class="mut">${x.rel[P] == null ? "" : (x.rel[P] >= 0 ? "+" : "−") + Math.abs(x.rel[P]).toFixed(1) + " vs index"}</small></div>
    </button>`).join("")}</div>
    <p class="src">Sub-sectors are a specific grouping made for your list (stocks not yet grouped use Screener's industry). Each sub-sector line is an equal-weight average of its SP + DT stocks (every stock counts the same).
      1W = 5, 1M = 21, 3M = 63, 6M = 126, 1Y = 252 trading days. Sub-sectors with only 1–2 stocks move with those stocks — read them with care. Not investment advice.</p>`;
  document.getElementById("sec-filter").addEventListener("change", e => {
    secSector = e.target.value; try { localStorage.setItem("tf-secs", secSector); } catch (x) {} drawSectors(); });
}
let SEC_ORDER = [];
async function openSector(i){
  if (!SEC || !SEC.subs[i]) return;
  secCur = SEC.subs[i];
  const o = document.getElementById("order");
  o.classList.add("wide");
  const ord = SEC_ORDER.includes(i) ? SEC_ORDER : SEC.subs.map((_, k) => k), at = ord.indexOf(i), n = ord.length;
  const nav = n > 1 ? `<div class="secnav"><button class="btn" data-secstep="-1" aria-label="Previous sub-sector" title="Previous sub-sector (← key)">◀ Prev</button>
      <span class="small">${at + 1} of ${n}</span><button class="btn" data-secstep="1" aria-label="Next sub-sector" title="Next sub-sector (→ key)">Next ▶</button></div>` : "";
  o.innerHTML = `<div class="oh cat"><h3 id="o-title">${esc(secCur.name)}</h3><div class="ohr">${nav}<button class="btn x" data-oclose aria-label="Close">✕</button></div></div><div class="ob" id="secbody"></div>`;
  document.getElementById("oscrim").hidden = false; o.hidden = false;
  secWin();
  o.querySelector("[data-oclose]").focus();
}
async function secWin(){
  const x = secCur, P = secPeriod, body = document.getElementById("secbody"); if (!x || !body) return;
  const ix = SEC.index.perf;
  const stocks = x.stocks.slice().sort((a, b) => (b[P] ?? -1e9) - (a[P] ?? -1e9));
  body.innerHTML = `<div class="small mut">${esc(x.sector)} · ${x.n} stock${x.n > 1 ? "s" : ""}${x.phase ? ` · <span class="phs ${PHASE[x.phase][0]}">${x.phase}</span> <small>${PHASE[x.phase][2]}</small>` : ""}</div>
    <div class="ranges" role="group" aria-label="Chart period">${SEC_P.map(k => `<button class="rg" data-secp="${k}" aria-pressed="${k === P}">${k}</button>`).join("")}</div>
    <div class="secchart" id="secchart"></div>
    <div class="sx-key"><span><i style="background:var(--accent)"></i>${esc(x.name)}</span><span><i style="background:var(--muted)"></i>Nifty Smallcap 100</span></div>
    <div class="tbl"><table><thead><tr><th></th>${SEC_P.map(k => `<th class="ra" title="${SEC_NAME[k]}">${k}</th>`).join("")}</tr></thead><tbody>
      <tr><td><b>${esc(x.name)}</b></td>${SEC_P.map(k => `<td class="ra${x.rel[k] > 0 ? " beat" : ""}">${pc(x.perf[k])}</td>`).join("")}</tr>
      <tr><td>Nifty Smallcap 100</td>${SEC_P.map(k => `<td class="ra">${pc(ix[k])}</td>`).join("")}</tr>
      <tr><td class="mut" title="Sub-sector minus index, in % points">Difference</td>${SEC_P.map(k => `<td class="ra">${x.rel[k] == null ? "—" : (x.rel[k] >= 0 ? "+" : "−") + Math.abs(x.rel[k]).toFixed(1)}</td>`).join("")}</tr>
    </tbody></table></div>
    <h4 style="margin:6px 0 0">Stocks <small class="mut">(sorted by ${P}, tap to open)</small></h4>
    <div class="tbl"><table><thead><tr><th>Stock</th>${SEC_P.map(k => `<th class="ra">${k}</th>`).join("")}</tr></thead><tbody>
      ${stocks.map(t => `<tr><td><button class="linkish" data-sec-open="${esc(t.s)}">${esc(t.n)}</button> <span class="xc">${t.l}</span></td>${SEC_P.map(k => `<td class="ra">${pc(t[k])}</td>`).join("")}</tr>`).join("")}
    </tbody></table></div>`;
  body.querySelectorAll("[data-secp]").forEach(b => b.setAttribute("aria-pressed", b.dataset.secp === P));
  try { await loadLW(); } catch (e) { document.getElementById("secchart").innerHTML = `<div class="empty" style="border:0">The chart library could not load.</div>`; return; }
  if (secChart) { secChart.remove(); secChart = null; }
  const box = document.getElementById("secchart"); if (!box) return;
  const n = SEC_DAYS[P], d = SEC.dates, from = Math.max(0, d.length - 1 - n);
  const line = (arr) => { const b0 = arr[from]; return d.slice(from).map((t, k) => ({time: t, value: arr[from + k] != null && b0 ? +(arr[from + k] / b0 * 100).toFixed(2) : null})).filter(p => p.value != null); };
  secChart = LightweightCharts.createChart(box, {width: box.clientWidth, height: box.clientHeight || 240,
    layout: {background: {type: "solid", color: tok("--surface")}, textColor: tok("--muted"), fontFamily: tok("--f-body"), fontSize: 11},
    grid: {vertLines: {color: alpha(tok("--line"), .5)}, horzLines: {color: alpha(tok("--line"), .5)}},
    rightPriceScale: {borderColor: tok("--line")}, timeScale: {borderColor: tok("--line")}, handleScroll: false, handleScale: false,
    localization: {priceFormatter: p => (p - 100 >= 0 ? "+" : "") + (p - 100).toFixed(1) + "%"}});
  secChart.addLineSeries({color: tok("--muted"), lineWidth: 2, lineStyle: 2, priceLineVisible: false, lastValueVisible: true}).setData(line(SEC.index.series));
  secChart.addLineSeries({color: tok("--accent"), lineWidth: 3, priceLineVisible: false, lastValueVisible: true}).setData(line(x.series));
  // exact size of the box (re-checked once the window has opened), then all of the period in view
  const fit = () => { if (!secChart || !box.isConnected) return; secChart.applyOptions({width: box.clientWidth, height: box.clientHeight || 240});
    secChart.timeScale().fitContent(); };
  fit(); requestAnimationFrame(fit); setTimeout(fit, 250);
}
// ---------------- Alerts: one-click saving through the user's own GitHub key (kept only in this browser)
const AL = D.alerts || {active: [], done: [], bot: ""};
AL.pending = []; AL.deleting = new Set();
const REPO = D.cfg.repo || (location.hostname.endsWith(".github.io") && location.pathname.split("/")[1]
  ? location.hostname.split(".")[0] + "/" + location.pathname.split("/")[1] : "");
let GH = ""; try { GH = localStorage.getItem("tf-gh-token") || ""; } catch (e) {}
const connected = () => !!(GH && REPO);
const botLink = "";
async function gh(path, opts = {}){
  const r = await fetch("https://api.github.com" + path, Object.assign({}, opts, {headers: Object.assign({
    Authorization: "Bearer " + GH, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}, opts.headers || {})}));
  if (!r.ok) { const e = new Error("GitHub said " + r.status); e.status = r.status; throw e; }
  return r.status === 204 ? null : (opts.raw ? r.text() : r.json());
}
// The alert is sent to the "Price Alerts" robot as a run request. The key only needs permission to start
// that robot (Actions), so it can never change the files or code in the repository.
async function sendRequest(obj){
  await gh(`/repos/${REPO}/actions/workflows/alerts.yml/dispatches`, {method: "POST",
    body: JSON.stringify({ref: "main", inputs: {request: JSON.stringify(obj)}})});
}
function saveError(e){
  const why = e.status === 401 ? "the GitHub key is wrong or has expired" : e.status === 403 ? "the GitHub key is missing a permission"
    : e.status === 404 ? "the GitHub key can't see this repository" : "GitHub could not be reached";
  showToast(`⚠️ Alert not saved: ${why}. Open the <b>Alerts</b> tab → <b>Connect</b> to fix it.`);
}
async function saveAlert(sym, name, op, price){
  price = +(+price).toFixed(2);
  if (!(price > 0)) { showToast("Type a price first."); return; }
  if (!connected()) { needConnect(); return; }
  const same = a => a.symbol === sym && a.op === op && +a.price === price;
  if (activeAlerts().some(same) || AL.pending.some(same)) { showToast(`This alert is already set: ${esc(name || sym)} ${op} ₹${fmtN(price)}.`); return; }
  showToast(`Saving alert: ${esc(name || sym)} ${op} ₹${fmtN(price)}…`);
  try {
    await sendRequest({action: "add", symbol: sym, name: name || sym, op, price});
    AL.pending.push({symbol: sym, name: name || sym, op, price});
    if (cur && cur.r.symbol === sym && cur.main) cur.main.createPriceLine({price, color: tok("--accent"), lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "🔔 " + op});
    showToast(`✅ Alert saved: <b>${esc(name || sym)}</b> ${op} ₹${fmtN(price)}.`);
    redrawAlertViews();
    laterRefresh();
  } catch (e) { saveError(e); }
}
async function deleteAlert(id, btn){
  if (btn && btn.dataset.armed !== "1") { btn.dataset.armed = "1"; btn.textContent = "Tap again to delete";
    setTimeout(() => { if (btn.isConnected) { btn.dataset.armed = ""; btn.textContent = "Delete"; } }, 3000); return; }
  try { await sendRequest({action: "delete", id}); AL.deleting.add(id);
    showToast(`🗑 Alert ${id} deleted.`); redrawAlertViews(); laterRefresh(); }
  catch (e) { saveError(e); }
}
function needConnect(){
  showToast(`🔔 To save alerts from the chart, connect this dashboard once (2 minutes). <a href="#alerts" data-goto-alerts>Connect now</a>`);
}
function laterRefresh(){ for (const ms of [60000, 150000, 300000, 420000]) setTimeout(refreshAlerts, ms); }
async function refreshAlerts(){
  if (!REPO) return;
  try {
    const txt = await fetch(`https://raw.githubusercontent.com/${REPO}/main/data/alerts.json?t=${Date.now()}`, {cache: "no-store"})
      .then(r => r.ok ? r.text() : Promise.reject(r.status));
    const st = JSON.parse(txt), items = st.alerts || [];
    AL.active = items.filter(a => a.status === "active");
    AL.done = items.filter(a => a.status === "triggered").slice(-10).reverse();
    AL.bot = AL.bot || st.bot_username || "";
    // a saved alert shows up in the active list - or already in the triggered list if the price came quickly
    AL.pending = AL.pending.filter(p => ![...AL.active, ...items.filter(a => a.status === "triggered")].some(a => a.symbol === p.symbol && a.op === p.op && +a.price === +p.price));
    for (const id of [...AL.deleting]) if (!AL.active.some(a => a.id === id)) AL.deleting.delete(id);
    AL.live = true; redrawAlertViews();
  } catch (e) {}
}
function redrawAlertViews(){
  drawAlerts();
  document.getElementById("c-alerts").textContent = activeAlerts().length + AL.pending.length;
  if (cur && curTab === "alert") drawPanel();
}
const activeAlerts = () => (AL.active || []).filter(a => !AL.deleting.has(a.id));
function alertRows(list, canDelete){
  return list.map(a => `<div><div><b>${esc(a.name || a.symbol)}</b> <span class="sym mut">${esc(a.symbol)}</span></div>` +
    `<span class="pill ${a.status === "triggered" ? "p-add" : a.pending ? "p-warn" : "p-sp"}">${a.status === "triggered" ? "Hit ₹" + fmtN(a.hit_price) : a.pending ? "Saving…" : "#" + a.id}</span>` +
    `<div class="why">${esc(a.op)} ₹${fmtN(a.price)} · ${a.status === "triggered" ? "triggered " + esc(a.hit_at || "") : a.pending ? "sent from this dashboard" : "set " + esc(a.created || "")}</div>` +
    (canDelete && a.status === "active" && !a.pending && connected() ? `<button class="btn" data-del-alert="${esc(a.id)}">Delete</button>` : "") + `</div>`).join("");
}
function alertHTML(r){
  const c = num(r.last_close);
  const mine = [...activeAlerts().filter(a => a.symbol === r.symbol), ...AL.pending.filter(a => a.symbol === r.symbol).map(a => Object.assign({pending: true, status: "active"}, a))];
  const form = `<div class="aform"><label for="a-op">Alert me when the price is</label>
      <select id="a-op"><option value="above">at or above</option><option value="below">at or below</option></select>
      <span>₹</span><input id="a-price" type="number" inputmode="decimal" step="0.05" min="0" placeholder="${c ? Math.round(c) : "price"}" aria-label="Alert price">
      <button class="btn pri" data-save-alert>🔔 Set alert</button></div>`;
  const how = connected()
    ? `<p class="src">Tip: you can also right-click on the chart (long-press on a phone) and pick a price.</p>`
    : `<p class="src">⚠️ Connect this dashboard once to save alerts: <a href="#alerts" data-goto-alerts>Alerts tab → Connect</a>.</p>`;
  return form + how +
    (mine.length ? `<h2>Alerts for this stock<span class="cnt">${mine.length}</span></h2><div class="ev">${alertRows(mine, true)}</div>` : "") +
    `<p class="src">Prices are checked every 15 minutes, Mon–Fri 9:15 AM–3:30 PM, and can be up to about 15 minutes late. Last close ${c ? fmtINR(c) : "—"}.</p>`;
}
function connectBox(){
  if (!REPO) return `<div class="aform" style="display:block">One-click alerts need the dashboard's GitHub address. They will switch on after the next daily robot run.</div>`;
  if (connected()) return `<div class="aform" style="display:flex;justify-content:space-between">
      <span>✅ <b>Alerts can be saved</b> from this device (connected to <span class="sym">${esc(REPO)}</span>).</span>
      <button class="btn" data-gh-disconnect>Disconnect</button></div>`;
  return `<div class="aform" style="display:block"><b>Connect this dashboard to save alerts (once per phone or computer)</b>
    <ol class="steps"><li>Open <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">GitHub → new fine-grained token ↗</a></li>
      <li>Token name: <b>watchlist dashboard</b>. Expiration: <b>1 year</b>.</li>
      <li>Repository access: <b>Only select repositories</b> → <b>${esc(REPO.split("/")[1] || "technofunda-watchlist")}</b>.</li>
      <li>Permissions → Repository: <b>Actions: Read and write</b> only (nothing else).</li>
      <li><b>Generate token</b>, copy it, paste it here and tap Connect.</li></ol>
    <div class="cmd"><input id="gh-key" type="password" autocomplete="off" placeholder="github_pat_…" aria-label="GitHub token" style="flex:1;min-width:0">
      <button class="btn pri" data-gh-connect>Connect</button></div>
    <p class="src">The key is stored only in this browser and is sent only to GitHub. It can only start the robots of this one repository (price alerts, and “Run now” in the Tasks tab) — it cannot change any file. Disconnect any time, or delete the token on GitHub.</p></div>`;
}
function drawAlerts(){
  const act = [...activeAlerts(), ...AL.pending.map(a => Object.assign({pending: true, status: "active"}, a))], done = AL.done || [];
  document.getElementById("v-alerts").innerHTML = connectBox() +
    `<div class="aform" style="display:block;margin-top:10px"><b>Set an alert:</b> open any stock's chart and <b>right-click</b> on it (on a phone: press and hold),
      then choose the price. Or use the stock's <b>🔔 Alert</b> tab. When the price is reached you get a Telegram message with a voice note.</div>` +
    `<h2>Active alerts<span class="cnt">${act.length}</span></h2>` + (act.length ? `<div class="ev">${alertRows(act, true)}</div>` : `<div class="empty">No active alerts.</div>`) +
    (done.length ? `<h2>Recently triggered<span class="cnt">${done.length}</span></h2><div class="ev">${alertRows(done)}</div>` : "") +
    `<p class="src">${AL.live ? "Live list." : "List from the last daily update" + (AL.as_of ? " (" + esc(AL.as_of) + ")" : "") + "."}</p>`;
}
async function ghConnect(){
  const inp = document.getElementById("gh-key"), key = (inp.value || "").trim();
  if (!key) { showToast("Paste the GitHub token first."); return; }
  GH = key;
  try { await gh(`/repos/${REPO}`); try { localStorage.setItem("tf-gh-token", key); } catch (e) {}
    showToast("✅ Connected. Right-click on any chart to set an alert."); refreshAlerts(); redrawAlertViews(); }
  catch (e) { GH = ""; showToast(`⚠️ That key did not work (${e.status === 401 ? "wrong or expired" : e.status === 404 ? "no access to " + esc(REPO) : "GitHub error " + (e.status || "")}).`); }
}
function ghDisconnect(){ GH = ""; try { localStorage.removeItem("tf-gh-token"); } catch (e) {} showToast("Disconnected on this device."); redrawAlertViews(); }

// ---------------- Right-click (or long-press) on the chart -> set an alert at that price
const tick = p => Math.round(p * 20) / 20;  // NSE tick size 0.05
function attachMenu(box){
  if (box.dataset.menu) return; box.dataset.menu = "1";
  const priceAt = (x, y) => { const r = box.getBoundingClientRect(); const p = cur && cur.main ? cur.main.coordinateToPrice(y - r.top) : null;
    return p != null && isFinite(p) && p > 0 ? tick(p) : null; };
  box.addEventListener("contextmenu", e => { e.preventDefault(); const p = priceAt(e.clientX, e.clientY); if (p) openMenu(e.clientX, e.clientY, p); });
  let timer = null, sx = 0, sy = 0;
  box.addEventListener("touchstart", e => { const t = e.touches[0]; sx = t.clientX; sy = t.clientY;
    timer = setTimeout(() => { const p = priceAt(sx, sy); if (p) openMenu(sx, sy, p); }, 550); }, {passive: true});
  box.addEventListener("touchmove", e => { const t = e.touches[0]; if (Math.hypot(t.clientX - sx, t.clientY - sy) > 10) clearTimeout(timer); }, {passive: true});
  box.addEventListener("touchend", () => clearTimeout(timer));
}
function openMenu(x, y, price){
  const m = document.getElementById("ctx"), c = num(cur.r.last_close), up = !c || price >= c;
  const item = (op, label) => `<button role="menuitem" data-alert-op="${op}" data-alert-price="${price}">🔔 ${label} ₹${fmtN(price)}</button>`;
  m.innerHTML = `<div class="hd">${esc(cur.r.symbol)} · ₹${fmtN(price)}${c ? " · last close ₹" + fmtN(c) : ""}</div>` +
    (up ? item("above", "Alert when price goes above") + item("below", "Alert when price falls below")
        : item("below", "Alert when price falls below") + item("above", "Alert when price goes above")) +
    `<button role="menuitem" data-alert-custom="${price}">✏️ Alert at a different price…</button>`;
  m.hidden = false;
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(x, innerWidth - w - 8)) + "px";
  m.style.top = Math.max(8, Math.min(y, innerHeight - h - 8)) + "px";
  m.querySelector("button").focus();
}
function closeMenu(){ document.getElementById("ctx").hidden = true; }
let toastTimer = null;
function showToast(html){
  const t = document.getElementById("toast"); t.innerHTML = html; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 9000);
}

// ---------------- Buy / Sell order ticket (ready for the broker connection later)
const ORD = {side: "BUY", sym: "", type: "MARKET", product: "CNC", broker: "ZERODHA", qty: 1, price: ""};
try { Object.assign(ORD, JSON.parse(localStorage.getItem("tf-order") || "{}")); } catch (e) {}
const BROKER_READY = false;  // switches to true when Zerodha / Angel One is connected through the VPS
function openOrder(sym, side){
  const [r] = findRow(sym); if (!r) return;
  Object.assign(ORD, {side, sym, price: ""});
  if (side === "SELL" && POS[sym] && POS[sym].qty > 0) ORD.qty = POS[sym].qty;
  drawOrder(r);
  document.getElementById("oscrim").hidden = false; document.getElementById("order").hidden = false;
  document.getElementById("o-qty").focus();
}
function closeOrder(){ const o = document.getElementById("order"); o.hidden = true; o.classList.remove("wide", "two");
  if (secChart) { secChart.remove(); secChart = null; } document.getElementById("oscrim").hidden = true; }
function drawOrder(r){
  const c = num(r.last_close), buy = ORD.side === "BUY";
  const seg = (key, opts) => `<div class="seg" role="group">${opts.map(([v, l]) => `<button data-oset="${key}" data-val="${v}" aria-pressed="${ORD[key] === v}">${l}</button>`).join("")}</div>`;
  document.getElementById("order").innerHTML = `
    <div class="oh ${buy ? "buy" : "sell"}"><div><h3 id="o-title">${buy ? "BUY" : "SELL"} · ${esc(r.name || r.symbol)}</h3>
      <div style="font-size:12.5px;opacity:.9">${esc(r.symbol)} · last close ${c ? fmtINR(c) : "—"}</div></div>
      <button class="x" data-oclose aria-label="Close">✕</button></div>
    <div class="ob">
      <div class="fr"><label>Broker</label>${seg("broker", [["ZERODHA", "Zerodha"], ["ANGEL", "Angel One"]])}</div>
      <div class="fr"><label>Product</label>${seg("product", [["CNC", "Delivery"], ["MIS", "Intraday"]])}</div>
      <div class="fr"><label>Order type</label>${seg("type", [["MARKET", "Market"], ["LIMIT", "Limit"]])}</div>
      <div class="fr"><label for="o-qty">Quantity</label><input id="o-qty" type="number" inputmode="numeric" min="1" step="1" value="${ORD.qty}"></div>
      <div class="fr" ${ORD.type === "LIMIT" ? "" : "hidden"}><label for="o-price">Limit price ₹</label><input id="o-price" type="number" inputmode="decimal" min="0" step="0.05" value="${ORD.price || (c || "")}"></div>
      <div class="est"><span>Approx. value</span><b id="o-est">—</b></div>
      <button class="btn place ${buy ? "buy" : "sell"}" data-oplace ${BROKER_READY ? "" : "disabled"}>${buy ? "Place BUY order" : "Place SELL order"}</button>
      <p class="note">${BROKER_READY ? "The order goes to your broker immediately." : "🔒 No broker is connected yet, so no order can be placed from here. This button will work once Zerodha / Angel One is connected through your VPS. Your choices above are remembered."}</p>
    </div>`;
  const est = () => { const q = +document.getElementById("o-qty").value || 0, pi = document.getElementById("o-price");
    const pr = ORD.type === "LIMIT" ? (+pi.value || 0) : (c || 0); ORD.qty = q > 0 ? q : ORD.qty; if (ORD.type === "LIMIT") ORD.price = pi.value;
    document.getElementById("o-est").textContent = q && pr ? fmtINR(Math.round(q * pr * 100) / 100) : "—";
    try { localStorage.setItem("tf-order", JSON.stringify({type: ORD.type, product: ORD.product, broker: ORD.broker, qty: ORD.qty})); } catch (e) {} };
  document.getElementById("o-qty").addEventListener("input", est);
  document.getElementById("o-price").addEventListener("input", est);
  est();
}

// ---------------- My positions (kept only on this device until a broker is connected)
let POS = {}; try { POS = JSON.parse(localStorage.getItem("tf-pos") || "{}") || {}; } catch (e) {}
const savePos = () => { try { localStorage.setItem("tf-pos", JSON.stringify(POS)); return true; } catch (e) { return false; } };
function posCalc(r){
  const p = POS[r.symbol]; if (!p || !(p.qty > 0) || !(p.avg > 0)) return null;
  const ltp = num(r.last_close), inv = p.qty * p.avg, val = ltp ? p.qty * ltp : null, pl = val != null ? val - inv : null;
  return {qty: p.qty, avg: p.avg, inv, val, pl, pct: pl != null ? pl / inv * 100 : null, ltp};
}
const signed = (v, d = 2) => (v > 0 ? "+" : v < 0 ? "−" : "") + "₹" + Math.abs(v).toLocaleString("en-IN", {maximumFractionDigits: d});
function posStrip(r){
  const p = posCalc(r); if (!p) return "";
  const cls = p.pl == null ? "" : p.pl >= 0 ? "up" : "down";
  return `<button class="pos" data-open="${esc(r.symbol)}" data-tab="pos" aria-label="My position in ${esc(r.name || r.symbol)}">
    <span class="tag">My position</span>
    <span>Qty <b>${fmtN(p.qty, 0)}</b></span><span>Avg <b>${fmtINR(p.avg)}</b></span><span>Invested <b>${fmtINR(Math.round(p.inv))}</b></span>
    <span>P&amp;L <span class="pl ${cls}">${p.pl == null ? "—" : signed(p.pl, 0)}</span></span>
    <span class="pl ${cls}">${p.pct == null ? "" : (p.pct >= 0 ? "▲ " : "▼ ") + Math.abs(p.pct).toFixed(2) + "%"}</span></button>`;
}
function posHTML(r){
  const p = posCalc(r), have = POS[r.symbol] || {};
  const kv = (k, v, cls = "") => `<div class="kv"><div class="k">${k}</div><div class="v ${cls}">${v}</div></div>`;
  const cls = p && p.pl != null ? (p.pl >= 0 ? "up" : "down") : "";
  return (p ? `<div class="pgrid">${kv("Quantity", fmtN(p.qty, 0))}${kv("Avg buy price", fmtINR(p.avg))}${kv("Invested", fmtINR(Math.round(p.inv)))}
      ${kv("Current value", p.val != null ? fmtINR(Math.round(p.val)) : "—")}${kv("Profit / Loss", p.pl != null ? signed(p.pl, 0) : "—", cls)}
      ${kv("Gain / Loss %", p.pct != null ? (p.pct >= 0 ? "+" : "") + p.pct.toFixed(2) + "%" : "—", cls)}</div>` : "") +
    `<div class="aform"><label for="p-qty">Quantity</label><input id="p-qty" type="number" inputmode="numeric" min="0" step="1" value="${have.qty || ""}" placeholder="e.g. 50">
      <label for="p-avg">Avg buy price ₹</label><input id="p-avg" type="number" inputmode="decimal" min="0" step="0.01" value="${have.avg || ""}" placeholder="e.g. 285.40">
      <button class="btn pri" data-pos-save>Save</button>${p ? `<button class="btn" data-pos-del>Remove</button>` : ""}</div>
    <p class="src">Copy quantity and average price from your Zerodha / Angel One holdings. Profit and loss use the last closing price
      (${p && p.ltp ? fmtINR(p.ltp) : "—"}). Saved only on this device and never uploaded. When your broker is connected, positions fill in automatically.</p>`;
}
function totalsStat(){
  let inv = 0, val = 0, n = 0;
  for (const k of ["SP", "DT"]) for (const r of D[k]) { const p = posCalc(r); if (p && p.val != null) { inv += p.inv; val += p.val; n++; } }
  if (!n) return "";
  const pl = val - inv, pct = pl / inv * 100;
  return `<div class="stat"><div class="k">My positions · ${n}</div><div class="v ${pl >= 0 ? "up" : "down"}">${signed(pl, 0)}<small>${(pct >= 0 ? "+" : "") + pct.toFixed(2)}% on ${fmtINR(Math.round(inv))}</small></div></div>`;
}
function posChanged(){ drawList(); drawStrip(); if (cur) { drawHead(); if (curTab === "pos") drawPanel(); } }

function fundHTML(f){
  if (!f) return `<div class="empty">Screener numbers appear after the next robot run (7 AM).</div>`;
  const pc = v => v == null ? "—" : fmtN(v, 1) + "%";
  const kv = (k, v) => `<div class="kv"><div class="k">${k}</div><div class="v">${v}</div></div>`;
  const grp = (t, items) => `<div class="grp">${t}</div><div class="kgrid">${items.join("")}</div>`;
  const half = f.result_period_months === 6;
  let html =
    grp("Price & valuation", [kv("Market cap", f.market_cap != null ? "₹" + fmtN(f.market_cap, 0) + " Cr" : "—"),
      kv("Current price", f.price != null ? fmtINR(f.price) : "—"), kv("52W high / low", f.high_52w != null ? fmtN(f.high_52w, 0) + " / " + fmtN(f.low_52w, 0) : "—"),
      kv("Stock P/E", fmtN(f.pe, 1)), kv("Book value", f.book_value != null ? fmtINR(f.book_value) : "—"), kv("Dividend yield", pc(f.dividend_yield))]) +
    grp("Returns", [kv("ROCE", pc(f.roce)), kv("ROE", pc(f.roe)), kv("ROE 3 years", pc(f.roe_3y))]) +
    grp("Growth", [kv("Sales TTM", pc(f.sales_growth_ttm)), kv("Sales 3 years", pc(f.sales_growth_3y)), kv("Sales 5 years", pc(f.sales_growth_5y)),
      kv("Profit TTM", pc(f.profit_growth_ttm)), kv("Profit 3 years", pc(f.profit_growth_3y)), kv("Profit 5 years", pc(f.profit_growth_5y)),
      kv(half ? "Sales, latest half vs LY" : "Sales, latest qtr vs LY", pc(f.sales_growth_qtr_yoy)), kv(half ? "Profit, latest half vs LY" : "Profit, latest qtr vs LY", pc(f.profit_growth_qtr_yoy))]) +
    grp("Health", [kv("Debt / Equity", fmtN(f.debt_to_equity)), kv("Interest cover", f.interest_coverage == null ? "—" : f.interest_coverage >= 999 ? "No interest" : fmtN(f.interest_coverage, 1) + "×"),
      kv("CFO / Profit 5Y", fmtN(f.cfo_to_profit_5y)), kv("Cash tax / Tax exp. 3Y", fmtN(f.cash_tax_3y)), kv("Debtor days", fmtN(f.debtor_days, 0)), kv("Working cap. days", fmtN(f.working_capital_days, 0)),
      kv("OPM latest " + (half ? "half" : "qtr"), pc(f.opm_latest_qtr)), kv("OPM last year", pc(f.opm_last_year)), kv("Net profit TTM", f.net_profit_ttm != null ? "₹" + fmtN(f.net_profit_ttm, 1) + " Cr" : "—")]) +
    grp("Shareholding", [kv("Promoters", pc(f.promoter_holding)), kv("Promoter change 1Y", f.promoter_change_1y != null ? (f.promoter_change_1y > 0 ? "+" : "") + fmtN(f.promoter_change_1y) + " pts" : "—"),
      kv("FII + DII", pc(f.fii_dii_latest)), kv("Shareholders", fmtN(f.shareholders_latest, 0))]);
  const q = f.quarters;
  if (q && q.t && q.t.length) {
    const row = (lab, arr, suf = "") => `<tr><td>${lab}</td>${q.t.map((_, i) => `<td>${arr && arr[i] != null ? fmtN(arr[i], 2) + suf : "—"}</td>`).join("")}</tr>`;
    html += `<div class="grp">${half ? "Half-yearly" : "Quarterly"} results (₹ Cr)</div><div class="tbl qt"><table><thead><tr><th></th>${q.t.map(t => `<th>${esc(t)}</th>`).join("")}</tr></thead><tbody>` +
      row("Sales", q.sales) + row("Net profit", q.profit) + row("OPM", q.opm, "%") + row("EPS (₹)", q.eps) + `</tbody></table></div>`;
  }
  return html + `<p class="src">From Screener.in · ${esc(f.basis || "")} figures · updated ${esc(f.as_of || "—")}</p>`;
}
document.addEventListener("click", async e => {
  const dl = e.target.closest("[data-dl-log]");
  if (dl) {  // a link to another site can't be "downloaded" directly: fetch it and save it as a file
    e.preventDefault();
    try {
      const txt = await fetch(dl.href + "?t=" + Date.now(), {cache: "no-store"}).then(r => r.ok ? r.text() : Promise.reject(r.status));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([txt], {type: "text/csv"})); a.download = "trade_log.csv";
      document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    } catch (err) { window.open(dl.href, "_blank", "noopener"); }
    return;
  }
  const o = e.target.closest("[data-open]"); if (o) { openPanel(o.dataset.open, o.dataset.tab); return; }
  const pt = e.target.closest("[data-p]"); if (pt && cur) { curTab = pt.dataset.p; drawPanel(); return; }
  if (e.target.closest("[data-pos-save]") && cur) { const q = +document.getElementById("p-qty").value, a = +document.getElementById("p-avg").value;
    if (!(q > 0) || !(a > 0)) { showToast("Enter both quantity and average price."); return; }
    POS[cur.r.symbol] = {qty: q, avg: a, updated: new Date().toISOString().slice(0, 10)};
    showToast(savePos() ? "✅ Position saved on this device." : "⚠️ This browser is blocking storage, so the position can't be saved."); posChanged(); return; }
  if (e.target.closest("[data-pos-del]") && cur) { delete POS[cur.r.symbol]; savePos(); showToast("Position removed."); posChanged(); return; }
  const ob = e.target.closest("[data-order]"); if (ob) { openOrder(ob.dataset.sym, ob.dataset.order); return; }
  const cb = e.target.closest("[data-cat]"); if (cb) { openCat(cb.dataset.cat); return; }
  const sx = e.target.closest("[data-sec]"); if (sx) { openSector(+sx.dataset.sec); return; }
  const ss = e.target.closest("[data-secstep]"); if (ss) { secStep(+ss.dataset.secstep); return; }
  const ph = e.target.closest("[data-secph]"); if (ph) { secPhase = ph.dataset.secph === secPhase ? "" : ph.dataset.secph;
    try { localStorage.setItem("tf-secph", secPhase); } catch (x) {} drawSectors(); return; }
  const sp_ = e.target.closest("[data-secp]"); if (sp_) { secPeriod = sp_.dataset.secp; try { localStorage.setItem("tf-secp", secPeriod); } catch (x) {}
    if (sp_.closest("#order")) { secWin(); } else drawSectors(); return; }
  const so = e.target.closest("[data-sec-open]"); if (so) {   // chart opens at the top of the screen, like from the SP list
    secBack = SEC && secCur ? SEC.subs.indexOf(secCur) : null; if (secBack < 0) secBack = null;
    const syms = secCur ? secCur.stocks.slice().sort((a, b) => (b[secPeriod] ?? -1e9) - (a[secPeriod] ?? -1e9))
      .map(x => x.s).filter(s_ => findRow(s_)[0]) : [];
    closeOrder(); openPanel(so.dataset.secOpen, "chart", secCur ? {syms, label: secCur.name} : null); return; }
  const os = e.target.closest("[data-oset]"); if (os) { ORD[os.dataset.oset] = os.dataset.val; const [r] = findRow(ORD.sym); if (r) drawOrder(r); return; }
  if (e.target.closest("[data-oclose]") || e.target.id === "oscrim") { closeOrder(); return; }
  const ai = e.target.closest("[data-alert-op]"); if (ai) { closeMenu(); saveAlert(cur.r.symbol, cur.r.name, ai.dataset.alertOp, +ai.dataset.alertPrice); return; }
  const sv = e.target.closest("[data-save-alert]"); if (sv && cur) { if (!connected()) { needConnect(); return; } saveAlert(cur.r.symbol, cur.r.name, document.getElementById("a-op").value, document.getElementById("a-price").value); return; }
  const da = e.target.closest("[data-del-alert]"); if (da) { deleteAlert(+da.dataset.delAlert, da); return; }
  if (e.target.closest("[data-gh-connect]")) { ghConnect(); return; }
  if (e.target.closest("[data-st-new]")) { if (!connected()) { needConnect(); return; } stForm = {}; drawStrategies(); document.getElementById("st-name").focus(); return; }
  if (e.target.closest("[data-st-migrate]")) { migrateLocal(); return; }
  if (e.target.closest("[data-st-forget]")) { LOCAL_ST = []; try { localStorage.removeItem("tf-strategies"); } catch (x) {} drawStrategies(); return; }
  if (e.target.closest("[data-st-cancel]")) { stForm = null; drawStrategies(); return; }
  if (e.target.closest("[data-st-save]")) { saveStrategy(); return; }
  const se = e.target.closest("[data-st-edit]"); if (se) { if (!connected()) { needConnect(); return; } const x = STRAT.find(t => t.id === se.dataset.stEdit); stForm = Object.assign({}, x); drawStrategies(); return; }
  const sd = e.target.closest("[data-st-del]"); if (sd) { delStrategy(sd.dataset.stDel, sd); return; }
  if (e.target.closest("[data-gh-disconnect]")) { ghDisconnect(); return; }
  if (e.target.closest("[data-goto-alerts]")) { e.preventDefault(); closePanel(); location.hash = "alerts"; show("alerts"); return; }
  const ac = e.target.closest("[data-alert-custom]"); if (ac) { closeMenu(); const pr = ac.dataset.alertCustom; curTab = "alert"; drawPanel();
    const inp = document.getElementById("a-price"); inp.value = pr; inp.dispatchEvent(new Event("input")); inp.focus(); return; }
  if (!e.target.closest("#ctx")) closeMenu();
  const cp = e.target.closest("[data-copy]"); if (cp) { const t = document.getElementById(cp.dataset.copy).textContent;
    const done = () => { cp.textContent = "Copied"; setTimeout(() => cp.textContent = "Copy", 1500); };
    try { navigator.clipboard.writeText(t).then(done, () => { getSelection().selectAllChildren(document.getElementById(cp.dataset.copy)); }); }
    catch (x) { getSelection().selectAllChildren(document.getElementById(cp.dataset.copy)); } return; }
  const em = e.target.closest("[data-ema]"); if (em) { const p = +em.dataset.ema; emaOn[p] = emaOn[p] === false;
    try { localStorage.setItem("tf-ema", JSON.stringify(emaOn)); } catch (x) {} drawChart(); return; }
  const tf = e.target.closest("[data-tf]"); if (tf) { curTf = tf.dataset.tf; saveView();
    document.querySelectorAll("[data-range]").forEach(x => x.setAttribute("aria-pressed", +x.dataset.range === curRange && !ZOOM[curTf]));
    document.querySelectorAll("[data-tf]").forEach(b => b.setAttribute("aria-pressed", b === tf)); drawChart(); return; }
  const vz = e.target.closest("[data-vz]"); if (vz) { const k = vz.dataset.vz;
    setVZ(k === "auto" ? 1 : k === "in" ? VZ * 1.4 : VZ / 1.4); return; }
  const rg = e.target.closest("[data-range]"); if (rg) { curRange = +rg.dataset.range; delete ZOOM[curTf]; saveZoom(); saveView();
    document.querySelectorAll("[data-range]").forEach(b => b.setAttribute("aria-pressed", b === rg)); setRange(); return; }
});
document.getElementById("p-close").addEventListener("click", requestClose);
document.getElementById("p-prev").addEventListener("click", () => stepStock(-1));
document.getElementById("p-next").addEventListener("click", () => stepStock(1));
function secStep(d){   // next / previous sub-sector in the order shown on the Sector Rotation list
  if (!SEC || !secCur) return;
  const i = SEC.subs.indexOf(secCur), ord = SEC_ORDER.includes(i) ? SEC_ORDER : SEC.subs.map((_, k) => k);
  if (ord.length < 2) return;
  openSector(ord[(ord.indexOf(i) + d + ord.length) % ord.length]);
}
document.addEventListener("keydown", e => {
  if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && !cur && secCur
      && !document.getElementById("order").hidden && document.getElementById("secbody") && !e.target.closest("input,select,textarea")) {
    e.preventDefault(); secStep(e.key === "ArrowLeft" ? -1 : 1); return; }
  if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey && cur && document.getElementById("order").hidden && document.getElementById("ctx").hidden
      && !e.target.closest("input,select,textarea")) { e.preventDefault(); stepStock(e.key === "ArrowLeft" ? -1 : 1); return; }
  if (e.key !== "Escape") return; if (!document.getElementById("ctx").hidden) { closeMenu(); return; }
  if (e.target.closest("input,select,textarea") && document.getElementById("order").hidden) { e.target.blur(); return; }
  if (!document.getElementById("order").hidden) { closeOrder(); return; } if (cur) requestClose(); });
document.addEventListener("scroll", closeMenu, true);

// ---------------- Strategies: settings are saved in GitHub (data/strategies.json) through the Price Alerts robot,
// so every device and the trading robot see the same list. Paper trading until a broker is connected.
const SD = D.strat || {settings: [], setups: {}, open: [], closed: []};
let STRAT = (SD.settings || []).map(x => Object.assign({}, x)), stForm = null, stPending = {};
let LOCAL_ST = []; try { LOCAL_ST = JSON.parse(localStorage.getItem("tf-strategies") || "[]"); if (!Array.isArray(LOCAL_ST)) LOCAL_ST = []; } catch (e) {}
LOCAL_ST = LOCAL_ST.filter(l => !STRAT.some(t => t.name.toLowerCase() === String(l.name || "").toLowerCase()));
const LISTS = {SP: "SP", DT: "DT", BOTH: "SP + DT", GROWTH: "Growth list", RS: "RS list"}, TYPES = {swing: "Swing Strategy rules", positional: "Positional Trading rules", switch: "Smart Switch (Smallcap 100 decides the exits)", weekly: "Weekly Investment rules (weekly candles)", none: "Rules not added yet"};
const RULED = t => t.type === "swing" || t.type === "positional" || t.type === "switch" || t.type === "weekly";
const inr0 = v => v == null || !isFinite(v) ? "—" : "₹" + Number(v).toLocaleString("en-IN", {maximumFractionDigits: 0});
const inr2 = v => v == null || !isFinite(v) ? "—" : "₹" + Number(v).toLocaleString("en-IN", {maximumFractionDigits: 2});
const sgn0 = v => (v >= 0 ? "+" : "−") + inr0(Math.abs(v));
async function sendStrategy(obj, okMsg){
  if (!connected()) { needConnect(); return false; }
  try { await sendRequest(obj); showToast(okMsg + " <span class='mut'>(saved to GitHub in about a minute)</span>"); laterRefreshStrat(); return true; }
  catch (e) { saveError(e); return false; }
}
function laterRefreshStrat(){ for (const ms of [60000, 150000, 300000]) setTimeout(refreshStrat, ms); }
async function refreshStrat(){
  if (!REPO) return;
  try {
    const st = await fetch(`https://raw.githubusercontent.com/${REPO}/main/data/strategies.json?t=${Date.now()}`, {cache: "no-store"}).then(r => r.ok ? r.json() : Promise.reject(r.status));
    if (Array.isArray(st.strategies)) {
      // built-in strategies added in an update (e.g. Positional Trading) stay visible until removed
      const gone = new Set(st.deleted || []), have = new Set(st.strategies.map(x => x.id));
      const srv = [...st.strategies, ...(SD.settings || []).filter(x => !have.has(x.id) && !gone.has(x.id))], now = Date.now();
      // a change sent from here stays on screen until GitHub has it (the robot applies it a minute or two later)
      for (const [id, p] of Object.entries(stPending)) {
        const x = srv.find(z => z.id === id);
        if (!p || !p.at || now - p.at > 20 * 60000) { delete stPending[id]; continue; }
        if (p.del) { if (!x) delete stPending[id]; continue; }
        if (x && Object.keys(p.want).every(k => String(x[k]) === String(p.want[k]))) delete stPending[id];
      }
      STRAT = srv.filter(x => !(stPending[x.id] || {}).del).map(x => (stPending[x.id] || {}).want ? Object.assign({}, x, stPending[x.id].want) : x);
      for (const [id, p] of Object.entries(stPending)) if (p.want && !STRAT.some(x => x.id === id)) STRAT.push(Object.assign({}, p.want));
      if (view === "strategy" && !stForm) drawStrategies(); else document.getElementById("c-strategy").textContent = STRAT.filter(t => t.on).length; }
  } catch (e) {}
}
function tradeRows(list, open){
  if (!list.length) return `<div class="empty">${open ? "No open trades." : "No closed trades yet."}</div>`;
  return `<div class="tbl"><table><thead><tr><th>Stock</th><th>Entry</th><th class="ra">Qty</th><th class="ra">Entry ₹</th>${open
      ? `<th class="ra">Stop</th><th class="ra">Target</th><th class="ra">Now</th><th class="ra">P&amp;L</th>` : `<th>Exit</th><th class="ra">P&amp;L</th>`}</tr></thead><tbody>` +
    list.map(t => {
      const ltp = num(t.ltp), unreal = open && ltp ? (ltp - t.entry) * t.remaining : 0, pl = (t.pnl || 0) + unreal;
      const exits = (t.exits || []).map(x => `${esc(x.date)}: ${x.qty} @ ${inr2(x.price)} — ${esc(x.reason)}`).join("<br>");
      return `<tr><td><b>${esc(t.name || t.symbol)}</b><br><span class="sym mut">${esc(t.symbol)}</span></td><td class="num">${esc(t.entry_date)}</td>
        <td class="num ra">${open ? t.remaining + (t.remaining !== t.qty ? " / " + t.qty : "") : t.qty}</td><td class="num ra">${inr2(t.entry)}</td>` +
        (open ? `<td class="num ra">${inr2(t.stop)}${t.signal_low ? `<br><span class="mut">trail ${inr2(t.signal_low)}</span>` : ""}</td>
                 <td class="num ra">${t.booked ? "50% booked" : inr2(t.target)}</td><td class="num ra">${ltp ? inr2(ltp) : "—"}</td>`
              : `<td class="why">${exits}</td>`) +
        `<td class="num ra ${pl >= 0 ? "up" : "down"}"><b>${sgn0(pl)}</b></td></tr>`;
    }).join("") + `</tbody></table></div>`;
}
// ---- performance report (paper trading and backtest) and the trade log
function curveSVG(curve){
  if (!curve || curve.length < 2) return "";
  const W = 640, H = 140, P = 6, ys = [0, ...curve.map(c => c[1])], lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1;
  const x = i => P + i * (W - 2 * P) / (curve.length - 1), y = v => H - P - (v - lo) * (H - 2 * P) / span;
  const pts = curve.map((c, i) => `${x(i).toFixed(1)},${y(c[1]).toFixed(1)}`).join(" ");
  const end = curve[curve.length - 1][1];
  return `<svg class="eq" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Profit growing trade by trade, ending at ${esc(sgn0(end))}">
    <line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" class="eq0"/><polyline points="${pts}" class="${end >= 0 ? "eqU" : "eqD"}"/></svg>
    <div class="eqlab"><span>${esc(curve[0][0])}</span><span>${esc(curve[curve.length - 1][0])}</span></div>`;
}
function perfTable(r, extra){
  if (!r || !r.trades) return `<div class="empty">${extra || "No closed trades yet."}</div>`;
  const row = (k, v, cls) => `<div class="kv"><div class="k">${k}</div><div class="v ${cls || ""}">${v}</div></div>`;
  const pf = r.profit_factor, wr = r.win_rate;
  return `<div class="kgrid">` +
    row("Closed trades", r.trades + (r.open ? ` <small class="mut">+${r.open} open</small>` : "")) +
    row("Win rate", wr == null ? "—" : wr + "%", "") +
    row("Total P&amp;L", sgn0(r.total_pnl), r.total_pnl >= 0 ? "up" : "down") +
    row("Avg win", r.avg_win == null ? "—" : sgn0(r.avg_win), "up") +
    row("Avg loss", r.avg_loss == null ? "—" : sgn0(r.avg_loss), "down") +
    row("Profit factor", pf == null ? "—" : pf, pf == null ? "" : pf >= 1.5 ? "up" : pf < 1 ? "down" : "") +
    row("Avg P&amp;L per trade", r.expectancy == null ? "—" : sgn0(r.expectancy), r.expectancy >= 0 ? "up" : "down") +
    row("Avg return per trade", r.avg_return_pct == null ? "—" : r.avg_return_pct + "%") +
    row("Max drawdown", inr0(r.max_drawdown), "down") +
    row("Avg holding", r.avg_hold_days == null ? "—" : r.avg_hold_days + " days") +
    row("Best / worst", `${sgn0(r.best)} / ${sgn0(r.worst)}`) +
    (r.open ? row("Open trades now", sgn0(r.open_pnl || 0), (r.open_pnl || 0) >= 0 ? "up" : "down") : "") +
    (r.without_best != null ? row("Without the best trade", sgn0(r.without_best), r.without_best >= 0 ? "up" : "down") : "") +
    `</div>` + curveSVG(r.curve);
}
function readiness(r){
  const n = r ? r.trades : 0, pf = r && r.profit_factor, wr = r && r.win_rate;
  const ck = (ok, txt) => `<li class="${ok ? "up" : "mut"}">${ok ? "✓" : "○"} ${txt}</li>`;
  return `<ul class="ready">` +
    ck(n >= 30, `At least 30 closed paper trades <b>(${n} of 30)</b> — enough trades to judge`) +
    ck(pf != null && pf >= 1.5 && n >= 10, `Profit factor 1.5 or more <b>(${pf == null ? "—" : pf})</b> — winners clearly bigger than losers${n < 10 ? " · counts after 10 trades" : ""}`) +
    ck(r && r.total_pnl > 0 && n >= 10, `Total paper P&amp;L positive <b>(${r ? sgn0(r.total_pnl || 0) : "—"})</b>${n < 10 ? " · counts after 10 trades" : ""}`) +
    ck(r && r.max_drawdown != null && n >= 10 && r.max_drawdown <= Math.max(1, r.total_pnl), `Worst fall (drawdown) smaller than the total profit`) +
    `</ul><p class="src">These are common checks before trading a system with real money; they are not a guarantee.
    Paper results leave out brokerage, taxes and slippage (roughly 0.3–0.5% per round trip in small caps).</p>`;
}
function yearTable(months){
  const ys = {}; for (const [m, v] of Object.entries(months || {})) ys[m.slice(0, 4)] = (ys[m.slice(0, 4)] || 0) + v;
  const ks = Object.keys(ys).sort().reverse(); if (!ks.length) return "";
  return `<div class="ph2" style="margin-top:12px">Profit by year</div><div class="yrs">${ks.map(k =>
    `<span class="yrc ${ys[k] >= 0 ? "pos" : "neg"}"><b>${k}</b> ${sgn0(ys[k])}</span>`).join("")}</div>`;
}
function logTable(rows, sid){
  const mine = rows.filter(r => !sid || r.strategy === sid || r.trade_id.startsWith(sid + "-"));
  const csv = REPO ? `https://raw.githubusercontent.com/${REPO}/main/data/trade_log.csv` : "";
  return (mine.length ? `<div class="tbl"><table><thead><tr><th>Date</th><th>Action</th><th>Stock</th><th class="ra">Qty</th><th class="ra">Price</th><th>Reason</th><th class="ra">P&amp;L</th><th class="ra">Days</th></tr></thead><tbody>` +
    mine.slice(0, 200).map(r => `<tr><td class="num">${esc(r.date)}</td><td><span class="pill ${r.action === "BUY" ? "p-sp" : +r.pnl >= 0 ? "p-add" : "p-dt"}">${esc(r.action)}</span></td>
      <td><b>${esc(r.name)}</b><br><span class="sym mut">${esc(r.symbol)}</span></td><td class="num ra">${esc(r.qty)}</td><td class="num ra">${inr2(+r.price)}</td>
      <td class="why">${esc(r.reason)}</td><td class="num ra ${+r.pnl >= 0 ? "up" : "down"}">${r.pnl === "" ? "" : sgn0(+r.pnl) + (r.pnl_pct !== "" ? `<br><span class="mut">${esc(r.pnl_pct)}%</span>` : "")}</td>
      <td class="num ra">${esc(r.hold_days)}</td></tr>`).join("") + `</tbody></table></div>`
    : `<div class="empty">No trades yet. Every paper BUY and SELL will be written here with date, price, reason and P&amp;L.</div>`) +
    (csv ? `<p class="src"><a href="${esc(csv)}" data-dl-log target="_blank" rel="noopener">⬇ Download the full trade log (CSV, opens in Excel)</a> — every trade is kept permanently in <span class="sym">data/trade_log.csv</span>.</p>` : "");
}
function btTrades(list){
  if (!list || !list.length) return "";
  return `<details class="bt"><summary>Show the ${list.length} backtest trades</summary><div class="tbl"><table><thead><tr><th>Stock</th><th>Entry</th><th class="ra">Entry ₹</th><th>Exits</th><th class="ra">P&amp;L</th><th class="ra">Days</th></tr></thead><tbody>` +
    list.map(t => `<tr><td><b>${esc(t.name)}</b><br><span class="sym mut">${esc(t.symbol)}</span></td><td class="num">${esc(t.entry_date)}</td><td class="num ra">${inr2(t.entry)}</td>
      <td class="why">${t.status === "closed" ? (t.exits || []).map(x => `${esc(x.date)}: ${esc(x.reason)} @ ${inr2(x.price)}`).join("<br>") : "still open"}</td>
      <td class="num ra ${(t.status === "closed" ? t.pnl : t.open_pnl || 0) >= 0 ? "up" : "down"}">${sgn0(t.status === "closed" ? t.pnl : t.open_pnl || 0)}${t.pnl_pct != null ? `<br><span class="mut">${esc(t.pnl_pct)}%</span>` : ""}</td>
      <td class="num ra">${esc(t.hold_days ?? "")}</td></tr>`).join("") + `</tbody></table></div></details>`;
}
function capitalCard(c){
  if (!c) return "";
  const g = c.equity - c.start;
  return `<div class="capc"><div><div class="k">Paper capital now</div><div class="v ${g >= 0 ? "up" : "down"}">${inr0(c.equity)}</div>
      <div class="mut">started ${inr0(c.start)} · ${g >= 0 ? "+" : "−"}${(Math.abs(g) / c.start * 100).toFixed(1)}%</div></div>
    <div><div class="k">In open trades</div><div class="v">${inr0(c.invested)}</div><div class="mut">free cash ${inr0(c.cash)}</div></div>
    <div><div class="k">Next trade size</div><div class="v">${inr0(c.equity * c.pct / 100)}</div><div class="mut">${esc(c.pct)}% of current capital</div></div></div>`;
}
function monthChips(months){
  const ks = Object.keys(months || {}).sort(); if (!ks.length) return "";
  const M = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  return `<div class="yrs">${ks.map(k => `<span class="yrc ${months[k] >= 0 ? "pos" : "neg"}"><b>${M[+k.slice(5) - 1]} ${k.slice(2, 4)}</b> ${sgn0(months[k])}</span>`).join("")}</div>`;
}
function yearSplit(bt){
  const y2 = bt.year2, y1 = bt.year1; if (!y2 && !y1) return "";
  const cell = (lab, y) => !y ? "" : `<div class="kv"><div class="k">${lab}</div><div class="v ${y.profit >= 0 ? "up" : "down"}">${y.return_pct >= 0 ? "+" : ""}${esc(y.return_pct)}%</div>
    <div class="mut" style="font-size:12px">${inr0(y.capital)} → ${inr0(y.final)} · ${esc(y.trades)} trades · ${esc(y.win_rate ?? "—")}% in profit · worst fall ${esc(y.max_drawdown_pct)}%</div></div>`;
  return `<div class="kgrid yrsplit">${cell("2nd last year (" + esc(y2 && y2.start) + " →)", y2)}${cell("Last year (" + esc(y1 && y1.start) + " →)", y1)}</div>`;
}
function compareHTML(){
  const rows = STRAT.filter(RULED).map(t => ({t, b: (SD.backtest || {})[t.id] || {}})).filter(x => x.b.last2y);
  if (rows.length < 2) return "";
  const best = rows.reduce((a, x) => (x.b.last2y.return_pct > a.b.last2y.return_pct ? x : a), rows[0]);
  const pc = y => !y ? "—" : `<span class="${y.return_pct >= 0 ? "up" : "down"}">${y.return_pct >= 0 ? "+" : ""}${esc(y.return_pct)}%</span>`;
  return `<h2>Which strategy did best? · last 2 years</h2><div class="tbl"><table><thead><tr><th>Strategy</th><th class="ra">2nd last year</th><th class="ra">Last year</th>
    <th class="ra">2 years</th><th class="ra">₹10 lakh became</th><th class="ra">Trades</th><th class="ra">In profit</th><th class="ra">Worst fall</th></tr></thead><tbody>` +
    rows.map(({t, b}) => `<tr${t.id === best.t.id ? ' class="best"' : ""}><td><b>${esc(t.name)}</b>${t.id === best.t.id ? ' <span class="pill p-add">best</span>' : ""}</td>
      <td class="num ra">${pc(b.year2)}</td><td class="num ra">${pc(b.year1)}</td><td class="num ra"><b>${pc(b.last2y)}</b></td>
      <td class="num ra">${inr0(b.last2y.final * 1000000 / b.last2y.capital)}</td><td class="num ra">${esc(b.last2y.trades)}</td>
      <td class="num ra">${esc(b.last2y.win_rate ?? "—")}%</td><td class="num ra down">${esc(b.last2y.max_drawdown_pct)}%</td></tr>`).join("") +
    `</tbody></table></div><p class="src">Each strategy: ₹10,00,000 paper capital, every trade the strategy's own % of the capital at that moment (shown on its card), costs included, open trades valued at today's price.
    Uses the stocks in the list today, so real results would likely be lower.</p>`;
}
function yearsHTML(){
  const bt = SD.backtest || {}, mk = ((bt._market || {}).years) || {};
  const strats = STRAT.filter(RULED).filter(t => (bt[t.id] || {}).by_year);
  if (!strats.length) return "";
  const years = Object.keys(bt[strats[0].id].by_year).sort().reverse();
  const tag = {bull: '<span class="pill p-add">bull</span>', bear: '<span class="pill p-dt">bear</span>', sideways: '<span class="pill p-warn">sideways</span>'};
  const cell = y => !y || !y.trades ? '<span class="mut">no trades</span>' :
    `<span class="${y.return_pct >= 0 ? "up" : "down"}">${y.return_pct >= 0 ? "+" : ""}${esc(y.return_pct)}%</span> <span class="mut">(${esc(y.trades)})</span>`;
  const sum = {bull: {}, bear: {}, sideways: {}};
  for (const yr of years) { const m = mk[yr]; if (!m || m.partial) continue;
    for (const t of strats) { const y = bt[t.id].by_year[yr]; if (!y || !y.trades) continue;
      const g = (sum[m.phase][t.id] = sum[m.phase][t.id] || {n: 0, f: 1}); g.n++; g.f *= 1 + y.return_pct / 100; } }
  const avgRow = ph => `<tr class="avg"><td colspan="2"><b>Average ${ph} year</b></td>` + strats.map(t => { const g = sum[ph][t.id];
    if (!g) return '<td class="num ra mut">—</td>'; const a = (Math.pow(g.f, 1 / g.n) - 1) * 100;
    return `<td class="num ra"><b class="${a >= 0 ? "up" : "down"}">${a >= 0 ? "+" : ""}${a.toFixed(1)}%</b> <span class="mut">${g.n} yr</span></td>`; }).join("") + `</tr>`;
  const hist = bt[strats[0].id].stocks_with_history || {};
  return `<h2>Bull vs bear markets · last 10 years</h2><div class="tbl"><table><thead><tr><th>Year</th><th>Smallcap 100</th>${strats.map(t =>
      `<th class="ra">${esc(t.name)}</th>`).join("")}<th class="ra">Stocks with history</th></tr></thead><tbody>` +
    years.map(yr => { const m = mk[yr];
      return `<tr><td class="num">${esc(yr)}${m && m.partial ? " <span class='mut'>(so far)</span>" : ""}</td>
        <td>${m ? `${tag[m.phase]} <span class="num ${m.change >= 0 ? "up" : "down"}">${m.change >= 0 ? "+" : ""}${esc(m.change)}%</span>` : '<span class="mut">index not loaded yet</span>'}</td>` +
        strats.map(t => `<td class="num ra">${cell(bt[t.id].by_year[yr])}</td>`).join("") + `<td class="num ra mut">${esc(hist[yr] ?? "")}</td></tr>`; }).join("") +
    ["bull", "sideways", "bear"].map(avgRow).join("") +
    `</tbody></table></div><p class="src">Each year starts again with ₹10,00,000 (each strategy's own % per trade, costs included); number of trades in brackets.
    Bull = Smallcap 100 up 15% or more in the year, bear = down 10% or more. Only stocks in your list today are tested, and many listed recently
    (see "Stocks with history"), so older years have few trades. The 10-year index history fills in over the next 2–3 robot runs.</p>`;
}
function universeHTML(){
  const u = SD.universe;
  const how = `<ol class="steps"><li>Log in to <a href="https://www.screener.in/screen/new/" target="_blank" rel="noopener">screener.in → Create new screen ↗</a></li>
      <li>Query: <code>Sales growth 5Years &gt; 20 AND Profit growth 5Years &gt; 25</code> (or any screen you like) → <b>Run this query</b></li>
      <li>Click <b>Export</b> above the results and save the Excel / CSV file</li>
      <li>Upload it to the <b>data/universe</b> folder of your GitHub (<a href="https://github.com/${esc(REPO || "")}/upload/main/data/universe" target="_blank" rel="noopener">upload here ↗</a>) and run the robot</li></ol>`;
  if (!u || !u.strategies) return `<h2>Backtest on your own stock list</h2><div class="st-note">🧪 Test the strategies on a bigger list of stocks, for example
    all companies with 5-year sales growth over 20% and profit growth over 25%.${how}</div>`;
  const mk = (((SD.backtest || {})._market || {}).years) || {};
  const ids = STRAT.filter(RULED).map(t => t.id).filter(id => u.strategies[id]);
  const pc = y => !y || !y.trades ? '<span class="mut">—</span>' : `<span class="${y.return_pct >= 0 ? "up" : "down"}">${y.return_pct >= 0 ? "+" : ""}${esc(y.return_pct)}%</span>`;
  const yrsN = p => { const a = new Date(u.strategies[ids[0]].since), b = new Date(u.as_of); return Math.max(0.5, (b - a) / 3.156e10); };
  const cagr = p => p && p.final ? ((Math.pow(p.final / p.capital, 1 / yrsN()) - 1) * 100).toFixed(1) : "—";
  const best = ids.reduce((a, id) => (u.strategies[id].period.return_pct > (u.strategies[a] || {period: {return_pct: -1e9}}).period.return_pct ? id : a), ids[0]);
  const main = `<div class="tbl"><table><thead><tr><th>Strategy</th><th class="ra">Per trade</th><th class="ra">Last 2 years</th><th class="ra">Since ${esc((u.strategies[ids[0]] || {}).since || "").slice(0, 4)}</th>
      <th class="ra">₹10 lakh became</th><th class="ra">Per year</th><th class="ra">Trades</th><th class="ra">Skipped</th><th class="ra">Worst fall</th></tr></thead><tbody>` +
    ids.map(id => { const x = u.strategies[id], p = x.period;
      return `<tr${id === best ? ' class="best"' : ""}><td><b>${esc(x.name)}</b>${id === best ? ' <span class="pill p-add">best</span>' : ""}</td><td class="num ra">${esc(x.pct)}%</td>
        <td class="num ra">${pc(x.last2y)}</td><td class="num ra"><b>${pc(p)}</b></td><td class="num ra">${inr0(p.final * 1000000 / p.capital)}</td><td class="num ra">${cagr(p)}%</td>
        <td class="num ra">${esc(p.trades)}</td><td class="num ra">${esc(p.skipped)}</td><td class="num ra down">${esc(p.max_drawdown_pct)}%</td></tr>`; }).join("") + `</tbody></table></div>`;
  const years = Object.keys(u.strategies[ids[0]].by_year).sort().reverse();
  const tag = {bull: '<span class="pill p-add">bull</span>', bear: '<span class="pill p-dt">bear</span>', sideways: '<span class="pill p-warn">sideways</span>'};
  const yt = `<div class="tbl"><table><thead><tr><th>Year</th><th>Smallcap 100</th>${ids.map(id => `<th class="ra">${esc(u.strategies[id].name)}</th>`).join("")}<th class="ra">Stocks with history</th></tr></thead><tbody>` +
    years.map(yr => { const m = mk[yr]; return `<tr><td class="num">${esc(yr)}</td><td>${m ? `${tag[m.phase]} <span class="num">${m.change >= 0 ? "+" : ""}${esc(m.change)}%</span>` : '<span class="mut">—</span>'}</td>` +
      ids.map(id => { const y = u.strategies[id].by_year[yr]; return `<td class="num ra">${pc(y)} <span class="mut">(${esc((y || {}).trades || 0)})</span></td>`; }).join("") +
      `<td class="num ra mut">${esc((u.stocks_with_history || {})[yr] ?? "")}</td></tr>`; }).join("") + `</tbody></table></div>`;
  // which buy signal first when money is short
  const rn = u.rank_names || {}, rks = Object.keys(rn).filter(k => ids.some(id => (u.strategies[id].rank_test || {})[k]));
  let rt = "";
  if (rks.length) {
    const top = {}; ids.forEach(id => { const r = u.strategies[id].rank_test || {}; top[id] = rks.reduce((a, k) => (r[k] && (!r[a] || r[k].final > r[a].final) ? k : a), rks[0]); });
    rt = `<h2>When money is short: which buy signal is taken first?</h2><div class="st-note">Many signals were skipped because all the money was already in trades.
      This shows the result if, on a day with several signals, the robot takes them in a different order. <b>Now used:</b> ${ids.map(id => `${esc(u.strategies[id].name)} → ${esc(rn[u.strategies[id].rank] || u.strategies[id].rank || "")}`).join(" · ")}</div>
      <div class="tbl"><table><thead><tr><th>Take first</th>${ids.map(id => `<th class="ra">${esc(u.strategies[id].name)}<br><span class="mut">since ${esc(u.strategies[id].since.slice(0, 4))} · last 2 yrs · worst fall · loss years</span></th>`).join("")}</tr></thead><tbody>` +
      rks.map(k => `<tr><td>${esc(rn[k])}</td>` + ids.map(id => { const r = (u.strategies[id].rank_test || {})[k]; if (!r) return '<td class="mut">—</td>';
        return `<td class="num ra"${top[id] === k ? ' style="font-weight:700"' : ""}>${pc(r)}${top[id] === k ? ' <span class="pill p-add">best</span>' : ""} · ${pc({trades: 1, return_pct: r.last2y})} · <span class="down">${esc(r.max_drawdown_pct)}%</span> · ${esc(r.loss_years)}</td>`; }).join("") + `</tr>`).join("") +
      `</tbody></table></div>`;
  }
  // smaller / bigger % of capital per trade
  const pcs = [...new Set(ids.flatMap(id => Object.keys(u.strategies[id].pct_test || {})))].sort((a, b) => a - b);
  let ptt = "";
  if (pcs.length) {
    const top = {}; ids.forEach(id => { const r = u.strategies[id].pct_test || {}; top[id] = pcs.reduce((a, k) => (r[k] && (!r[a] || r[k].final > r[a].final) ? k : a), pcs[0]); });
    ptt = `<h2>How much per trade? · ${esc(u.with_prices)} stocks</h2><div class="st-note">Same trades, a different % of the current capital in each one.
      A smaller % leaves money for more signals (fewer skipped), a bigger % puts more in each winner.</div>
      <div class="tbl"><table><thead><tr><th>Per trade</th>${ids.map(id => `<th class="ra">${esc(u.strategies[id].name)}<br><span class="mut">since ${esc(u.strategies[id].since.slice(0, 4))} · last 2 yrs · worst fall · skipped</span></th>`).join("")}</tr></thead><tbody>` +
      pcs.map(k => `<tr><td class="num">${esc(k)}%</td>` + ids.map(id => { const r = (u.strategies[id].pct_test || {})[k]; if (!r) return '<td class="mut">—</td>';
        const now = Number(u.strategies[id].pct) === Number(k);
        return `<td class="num ra"${top[id] === k ? ' style="font-weight:700"' : ""}>${pc(r)}${top[id] === k ? ' <span class="pill p-add">best</span>' : ""}${now ? ' <span class="pill p-warn">now</span>' : ""} · ${pc({trades: 1, return_pct: r.last2y})} · <span class="down">${esc(r.max_drawdown_pct)}%</span> · ${esc(r.skipped)}</td>`; }).join("") + `</tr>`).join("") +
      `</tbody></table></div>`;
  }
  const lq = ids.filter(id => u.strategies[id].nofilter).map(id => { const x = u.strategies[id], f = x.filter || {}, n = x.nofilter, p = x.period;
    return `<li><b>${esc(x.name)}</b> (only stocks trading ₹${esc(((f.min_turnover || 0) / 1e5).toFixed(0))} lakh+ a day, price ₹${esc(f.min_price || 0)}+):
      with filter ${pc(p)} · worst fall <span class="down">${esc(p.max_drawdown_pct)}%</span> · last 2 yrs ${pc(x.last2y)} — without filter ${pc(n)} · worst fall <span class="down">${esc(n.max_drawdown_pct)}%</span> · last 2 yrs ${pc({trades: 1, return_pct: n.last2y})}</li>`; }).join("");
  const lqt = lq ? `<div class="st-note">💧 <b>Liquidity filter</b> (real orders must be able to buy and sell): <ul>${lq}</ul></div>` : "";
  return `<h2>Backtest on your own stock list · ${esc(u.with_prices)} of ${esc(u.stocks)} stocks</h2>${main}${lqt}${yt}${rt}${ptt}
    <p class="src">Updated ${esc(u.as_of)}. Each strategy: ₹10,00,000 and its own % per trade, costs included. A list made with today's 5-year growth numbers already
    knows which companies grew, so these results are more optimistic than real trading would have been.${(u.missing || []).length ? ` No prices found for: ${esc(u.missing.slice(0, 20).join(", "))}${u.missing.length > 20 ? " …" : ""}.` : ""}</p>
    <details class="bt"><summary>How to change the list</summary>${how}</details>`;
}
function last2HTML(p){
  if (!p || !p.trades) return "";
  const curve = (p.curve || []).map(([m, v]) => [m, v - p.capital]);
  return `<div class="pcol l2"><div class="ph2">📅 Last 2 years with ${inr0(p.capital)} <span class="mut">(each trade ${esc(p.pct)}% of the capital at that moment, costs included, from ${esc(p.start)})</span></div>
    <div class="kgrid">
      <div class="kv"><div class="k">Capital now</div><div class="v ${p.profit >= 0 ? "up" : "down"}">${inr0(p.final)}</div></div>
      <div class="kv"><div class="k">Profit</div><div class="v ${p.profit >= 0 ? "up" : "down"}">${sgn0(p.profit)} <small>(${p.return_pct >= 0 ? "+" : ""}${esc(p.return_pct)}%)</small></div></div>
      <div class="kv"><div class="k">Trades taken</div><div class="v">${esc(p.trades)}${p.open_trades ? ` <small class="mut">${esc(p.open_trades)} still open, valued at today's price</small>` : ""}${p.skipped ? ` <small class="mut">${esc(p.skipped)} skipped (no free cash)</small>` : ""}</div></div>
      <div class="kv"><div class="k">Ended in profit</div><div class="v">${esc(p.win_rate ?? "—")}%</div></div>
      <div class="kv"><div class="k">Worst fall</div><div class="v down">${esc(p.max_drawdown_pct)}%</div></div>
    </div>${curveSVG(curve)}<div class="ph2" style="margin-top:12px">Profit by month</div>${monthChips(p.months)}</div>`;
}
function moodHTML(t){
  if (t.type !== "switch") return "";
  const m = (SD.mood || {})[t.id];
  if (!m) return `<div class="st-note">🧭 Nifty Smallcap 100 not checked yet — it appears after the next robot run.</div>`;
  return `<div class="st-note mood ${m.above ? "m-good" : "m-bad"}">🧭 <b>Nifty Smallcap 100 ${inr0(m.close).slice(1)}</b> is <b>${m.above ? "above" : "below"}</b> its EMA 50 (${inr0(m.ema50).slice(1)}) on ${esc(m.date)}
    → open trades follow the <b>${esc(m.rules)}</b> exit rules today (${m.rules === "Positional" ? "50% at +30%, rest on 2 closes below EMA 50" : "50% at +20%, EMA 10 trail, 10-day time stop"}).
    The robot checks the index every day, so a trade switches rules when small caps turn strong or weak.</div>`;
}
function healthHTML(){
  const h = SD.health;
  if (!h) return "";
  const lab = {healthy: "🟢 Healthy", neutral: "🟡 Neutral", weak: "🔴 Weak", few: "⚪ Too few trades yet", waiting: "⚪ No closed trades yet"}[h.status] || h.status;
  const cls = h.status === "healthy" ? "m-good" : h.status === "weak" ? "m-bad" : "";
  const rule = `Edge factor = (Win% ÷ Loss%) × (Avg gain% ÷ Avg loss%), from your last ${h.last} closed paper trades of all strategies.
    Above ${h.good} = Healthy, below ${h.weak} = Weak, in between = Neutral (a verdict needs at least ${h.min} trades). Shown only — trading is not changed.`;
  if (h.status === "waiting") return `<div class="st-note">🩺 <b>Smallcap market health:</b> ${lab}. ${rule}</div>`;
  const ed = h.edge == null ? "no losing trade yet" : `<b>${esc(h.edge)}</b>`;
  return `<div class="st-note mood ${cls}">🩺 <b>Smallcap market health: ${lab}</b> · Edge factor ${ed}<br>
    Last ${esc(h.trades)} closed trades: won ${esc(h.win_pct)}% (${esc(h.wins)} of ${esc(h.trades)}) · avg gain +${esc(h.avg_gain)}% · avg loss −${esc(h.avg_loss)}%<br>
    <small class="mut">${rule}</small></div>`;
}
function perfHTML(t){
  const live = (SD.live || {})[t.id], bt = (SD.backtest || {})[t.id] || {};
  return moodHTML(t) + `<h2>${esc(t.name)} · is it working?</h2>
    <div class="perf">
      <div class="pcol"><div class="ph2">📝 Paper trading <span class="mut">(real days since you switched it ON)</span></div>
        ${capitalCard((SD.capital || {})[t.id])}
        ${perfTable(live, t.on ? "No closed paper trades yet — they appear here as the strategy trades." : "Switch the strategy ON to start paper trading.")}
        <div class="ph2" style="margin-top:12px">Ready for real money?</div>${readiness(live)}</div>
      ${t.list === "GROWTH" ? growthBt(t) : t.list === "RS" ? rsBt(t) : `<div class="pcol"><div class="ph2">🧪 Backtest · last 2 years <span class="mut">(same rules on the past prices of ${esc(bt.stocks || 0)} stocks in ${LISTS[t.list] || "SP"}, ₹1,00,000 per trade, costs included${bt.as_of ? ", " + esc(bt.as_of) : ""})</span></div>
        ${perfTable(bt.report, "Backtest appears after the next robot run.")}
        <p class="src">Backtest uses the stocks in the list <b>today</b> (they are strong now), so it looks better than real trading would have. Use it to compare rule changes; trust the paper trading log for the real decision.</p>
        ${btTrades(bt.trades)}</div>`}
    </div>
    ${t.list === "GROWTH" || t.list === "RS" ? "" : last2HTML(bt.last2y).replace('<div class="kgrid">', yearSplit(bt) + '<div class="kgrid">')}
    <h2>${esc(t.name)} · trade log</h2>${logTable(SD.log || [], t.id)}`;
}
// RS Smart Switch backtest (28 Dec 2026, src/rs_study.py): the RS list rebuilt for every past day
function rsBt(t){
  const R = SD.rs_study || {}, V = R.variants || {};
  if (!V.base) return `<div class="pcol"><div class="ph2">🧪 Backtest on the RS list</div><div class="empty">Appears after the RS study run.</div></div>`;
  const nm = {base: "Your rules · 10% a trade", below50_stop: "No new buys while Smallcap 100 is below EMA 50", fall10_x075: "¾ size while Smallcap 100 is 10%+ below its high",
    leave_exit: "Sell when the stock leaves the RS list", strict_85_90: "Stricter list (85 / 90)", size_8: "8% a trade", size_12: "12% a trade",
    below50_strict: "EMA 50 rule + stricter list (85/90)", pos_breadth60_nearhigh: "A · Balanced: 85/90 list, EMA 50 rule, breadth ≥ 60, positional exits, nearest-high first",
    pos_list90_size15: "B · Concentrated: 90/95 list, EMA 50 rule, positional exits, 15%", pos_breadth60: "85/90 + breadth ≥ 60 + positional exits",
    pos_breadth60_size12: "A at 12% a trade", switch_breadth60_nearhigh: "85/90 + breadth ≥ 60 + nearest-high first (Smart Switch exits)",
    list90_size15: "90/95 list at 15% (Smart Switch exits)", list90_size15_breadth60: "90/95 at 15% + breadth ≥ 60",
    breadth_50: "85/90 + breadth ≥ 50", breadth_70: "85/90 + breadth ≥ 70", breadth_60: "85/90 + breadth ≥ 60", breadth_40: "85/90 + breadth ≥ 40",
    rank_strength: "85/90 · strongest 6-month rise first", rank_near_high: "85/90 · nearest 52-week high first", rank_tight: "85/90 · tightest base first",
    rank_volume: "85/90 · volume rising first", positional_exits: "85/90 · positional exits", swing_exits: "85/90 · swing exits",
    base_8pct: "85/90 · base up to 8%", stop_8pct: "85/90 · stop up to 8%", no_addon: "85/90 · no Add 1", list_90_95: "90/95 list (10%)",
    liquid_1cr: "85/90 · ₹1 cr/day minimum", list_80_85: "80/85 list + EMA 50 rule", below50_leave: "EMA 50 rule + sell when it leaves the list", below50_size12: "EMA 50 rule + 12% a trade", below50_size8: "EMA 50 rule + 8% a trade"};
  const p = v => v == null ? "—" : `<span class="${v >= 0 ? "up" : "down"}">${v > 0 ? "+" : ""}${(+v).toFixed(1)}%</span>`;
  const mine = Object.entries(V).find(([k, v]) => k === (t.rs_variant || "base"));
  const rows = Object.entries(V).map(([k, v]) => `<tr${mine && mine[0] === k ? ' style="font-weight:700"' : ""}><td>${esc(nm[k] || k)}${mine && mine[0] === k ? " ← in use" : ""}</td><td class="num ra">${p(v.full.ret)}</td><td class="num ra">${p(v.full.cagr)}</td>
    <td class="num ra down">${esc(v.full.dd)}%</td><td class="num ra">${esc(v.trades)}</td><td class="num ra">${Object.entries(v.years || {}).map(([y, z]) => `${y.slice(2)}: ${p(z.ret)}`).join(" · ")}</td></tr>`).join("");
  return `<div class="pcol"><div class="ph2">🧪 Backtest on the RS list <span class="mut">(${esc(R.from)} to ${esc(R.to)}, the RS list rebuilt for every day from ${esc(R.stocks)} smallcaps, ₹10 lakh, costs included, ${esc(R.as_of)})</span></div>
    <div class="tbl"><table><thead><tr><th>Version</th><th class="ra">Total</th><th class="ra">Per year</th><th class="ra">Worst fall</th><th class="ra">Trades</th><th class="ra">By year</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="src">Prices from BSE files (only from Jan 2024, so about 2 years can be tested). The smallcap list is today's, so results are a bit optimistic.</p></div>`
}
function growthBt(t){
  const u = SD.universe || {}, x = (u.strategies || {})[t.id];
  if (!x) return `<div class="pcol"><div class="ph2">🧪 Backtest on the growth list</div><div class="empty">Appears after the next weekly stock-list backtest.</div></div>`;
  const p = x.period || {}, l2 = x.last2y || {};
  const yrs = Math.max(0.5, (new Date(u.as_of) - new Date(x.since)) / 3.156e10), py = p.final ? ((Math.pow(p.final / p.capital, 1 / yrs) - 1) * 100).toFixed(1) : "—";
  return `<div class="pcol"><div class="ph2">🧪 Backtest on the growth list <span class="mut">(${esc(u.with_prices)} of ${esc(u.stocks)} stocks, ${esc(x.pct)}% per trade, costs included, ${esc(u.as_of)})</span></div>
    <div class="tbl"><table><tbody>
      <tr><td>Since ${esc(String(x.since).slice(0, 4))}</td><td class="num ra"><b>${p.return_pct >= 0 ? "+" : ""}${esc(p.return_pct)}%</b> · about ${esc(py)}% a year · worst fall <span class="down">${esc(p.max_drawdown_pct)}%</span></td></tr>
      <tr><td>Last 2 years</td><td class="num ra">${l2.return_pct >= 0 ? "+" : ""}${esc(l2.return_pct)}% · worst fall <span class="down">${esc(l2.max_drawdown_pct)}%</span></td></tr>
      <tr><td>Trades / skipped</td><td class="num ra">${esc(p.trades)} / ${esc(p.skipped)}</td></tr></tbody></table></div>
    <p class="src">Full details: "Backtest on your own stock list" at the bottom of this tab. The list uses today's 5-year growth, so the backtest is more optimistic than real trading.</p></div>`;
}
function setupRows(list){
  if (!list || !list.length) return `<div class="empty">No setups today. When a stock meets all entry rules it appears here with its buy-stop price.</div>`;
  return `<div class="tbl"><table><thead><tr><th>Stock</th><th class="ra">Buy above</th><th class="ra">Stop</th><th class="ra">Risk</th><th class="ra">Qty</th><th class="ra">Amount</th><th class="ra">Base range</th></tr></thead><tbody>` +
    list.map(x => `<tr><td>${x.add ? '<span class="pill p-add" title="Add 1: half-size add-on to a trade already in profit">ADD</span> ' : ""}<b>${esc(x.name)}</b><br><span class="sym mut">${esc(x.symbol)}</span></td><td class="num ra"><b>${inr2(x.buy_above)}</b>${x.max_open ? `<br><span class="mut" title="If the day opens above this price (${x.gap_pct ?? 3}% above resistance), no buy">no buy if open &gt; ${inr2(x.max_open)}</span>` : ""}</td>
      <td class="num ra">${inr2(x.stop)}</td><td class="num ra">${esc(x.risk_pct)}%</td><td class="num ra">${esc(x.qty)}</td><td class="num ra">${inr0(x.amount)}</td><td class="num ra">${esc(x.range_pct)}%</td></tr>`).join("") +
    `</tbody></table></div>`;
}
// Paper-trading report card (3 Dec 2026, src/report_card.py): live paper result vs the backtest, and a verdict
function reportCardHTML(){
  const R = D.reportcard || {}, cs = R.cards || []; if (!cs.length) return "";
  const p = v => v == null ? "—" : (v > 0 ? "+" : "") + (+v).toFixed(1) + "%";
  const n = v => v == null ? "—" : (+v).toFixed(v >= 10 ? 0 : 2);
  const V = {ready: ["ok", "🟢 Ready for real money"], keep: ["pend", "🟡 Keep testing"], early: ["pend", "🟡 Too early"], bad: ["late", "🔴 Not working"]};
  const card = c => { const L = c.live || {}, B = c.backtest || {}, [cls, lab] = V[c.verdict] || V.keep;
    const row = (k, a, b) => `<tr><td>${k}</td><td><b>${a}</b></td><td>${b}</td></tr>`;
    return `<div class="tk ${cls === "late" ? "late" : cls === "pend" ? "pend" : ""}" style="display:block">
      <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center">
        <div><b class="n">${esc(c.name)}</b><div class="w">Paper trading since ${esc(L.since || "—")} · ${L.closed} closed · ${L.open} open · ₹${(L.equity || 0).toLocaleString("en-IN")}</div></div>
        <span class="st ${cls}">${lab}</span></div>
      <div class="w" style="margin:6px 0">${esc(c.why)}</div>
      <table style="width:100%;border-collapse:collapse;font:500 12.5px var(--f-mono)">
        <tr style="text-align:left;color:var(--muted)"><th></th><th>Live (paper)</th><th>Backtest promised</th></tr>
        ${row("Return", p(L.return_pct) + ` <small>(Smallcap 100 ${p(L.index_pct)})</small>`, B.per_year != null ? p(B.per_year) + " a year" : "—")}
        ${row("Win rate", L.win_rate == null ? "—" : L.win_rate + "%", B.win_rate == null ? "—" : B.win_rate + "%")}
        ${row("Avg per trade", p(L.avg_return_pct), p(B.avg_return_pct))}
        ${row("Avg win / loss", p(L.avg_win_pct) + " / " + p(L.avg_loss_pct), "—")}
        ${row("Profit factor", n(L.profit_factor), n(B.profit_factor))}
        ${row("Biggest fall", L.max_drawdown_pct == null ? "—" : "−" + L.max_drawdown_pct + "%", "—")}</table>
      ${c.unusual_pct != null && L.closed ? `<div class="w" style="margin-top:6px">🎲 How unusual is this start? If the strategy really wins ${B.win_rate}% of trades, ${L.wins} or fewer wins in ${L.closed} trades happens <b>${c.unusual_pct}%</b> of the time${c.unusual_pct < 5 ? " – very rare, something may have changed" : c.unusual_pct < 20 ? " – unlucky but possible" : " – normal"}.</div>` : ""}</div>`; };
  // closed by default – tap the title bar to open it (3 Dec 2026)
  const short = c => /growth/i.test(c.name) ? "Growth" : /switch/i.test(c.name) ? "Smart Switch" : c.name.split(" ")[0];
  const chips = cs.map(c => { const [cls, lab] = V[c.verdict] || V.keep;
    return `<span class="st ${cls}" style="font-size:11px;padding:2px 8px" title="${esc(c.name)}: ${esc(lab)}">${esc(short(c))} ${lab.split(" ")[0]}</span>`; }).join(" ");
  return `<details class="explain rcard" style="margin-bottom:16px"><summary>📋 Paper-trading report card <small style="color:var(--muted);font-weight:500">· live paper result vs backtest · tap to open</small>
      <span style="display:inline-flex;gap:4px;flex-wrap:wrap;margin-left:6px;vertical-align:middle">${chips}</span></summary>
    <div class="meta" style="margin:0 0 8px">${esc(R.as_of || "")} · a fair verdict needs 20+ closed trades</div>
    ${cs.map(card).join("")}
    <p class="src">Profit factor = money won ÷ money lost (above 1 = making money; the backtest's is the target).
      🟢 Ready = 20+ trades, profit factor 1.3+ and at least 80% of the backtest's, not behind the index. 🔴 Not working = losing and winning 15+ points less often than the backtest.
      Real orders stay OFF until you decide.</p></details>`;
}
// Feedback loop (12 Dec 2026, src/feedback.py): mistakes found in each strategy's trades, fixes tested, changes made
function feedbackHTML(){
  const F = (D.feedback || {}).strategies || {}, ids = Object.keys(F); if (!ids.length) return `<details class="explain" style="margin-bottom:16px"><summary>🔁 Feedback loop <small style="color:var(--muted);font-weight:500">· first review on the 1st of next month, 6 PM</small></summary><p class="src">Every month each strategy's trades are checked for mistakes; fixes are tested on 10 years of data and only kept if they pass strict checks. A change is checked again after 90 days against the old rules and switched back if it did worse.</p></details>`;
  const M = {quick_stop: "Stopped out within 5 candles (false breakout)", weak_market: "Bought while Smallcap 100 was below its EMA 50",
    late_entry: "Bought 15%+ above the EMA", gap_buy: "Bought above the buy level after a gap-up", gave_back: "Was +10%, then closed with a loss",
    sold_early: "Stock rose 20%+ within 20 candles after the sell", wide_stop: "Lost more than 7% on one trade"};
  const p = v => v == null ? "—" : (v > 0 ? "+" : "") + (+v).toFixed(1) + "%";
  const card = sid => { const f = F[sid], L = f.last || {}, lv = L.live || {}, bt = L.backtest2y || {};
    const rows = Object.keys(M).map(k => { const a = (lv.count || {})[k] || 0, b = (bt.count || {})[k] || 0;
      return (a || b) ? `<tr><td>${M[k]}</td><td class="ra">${a}${lv.closed ? ` <span class="mut">of ${lv.closed}</span>` : ""}</td><td class="ra">${b}${bt.closed ? ` <span class="mut">of ${bt.closed}</span>` : ""}</td></tr>` : ""; }).join("");
    const mk = (lv.market || {}), mb = (bt.market || {});
    const reg = (x, t) => x ? `${t}: ${x.trades} trades, win ${x.win ?? "—"}%, avg ${p(x.avg)}` : "";
    const tested = (L.tested || []).length ? `<details style="margin-top:6px"><summary class="mut">Fixes tested this time (${L.tested.length})</summary><table style="width:100%;font-size:12px">
        ${L.tested.map(r => `<tr><td>${r.pass ? "✅" : "✖"} ${esc(r.what)}</td><td class="ra">PF ${r.pf ?? "—"}</td><td class="ra">${/^rs_/.test(sid) ? "2y" : "5y"} ${p(r.ret)}</td><td class="mut">${esc((r.why_not || []).join("; "))}</td></tr>`).join("")}</table></details>` : "";
    const pend = f.pending ? `<div class="how">🔧 Last change ${esc(f.pending.date)}: <b>${esc(f.pending.what)}</b> · shadow check after 90 days against the old rules</div>` : "";
    const hist = (f.history || []).length ? `<div class="mut" style="font-size:12px;margin-top:4px">History: ${f.history.slice().reverse().map(h => `${esc(h.date)} ${h.event === "changed" ? "🔧" : h.event === "kept" ? "✅ kept" : "↩️ switched back"} ${esc(h.what || "")}`).join(" · ")}</div>` : "";
    return `<div style="border-top:1px solid var(--line);padding:10px 0"><b>${esc(L.name || sid)}</b> <span class="mut">· reviewed ${esc(L.date || "—")}</span>
      <div style="margin:4px 0">${esc(L.status || "")}</div>${pend}
      ${rows ? `<table style="width:100%;font-size:13px;margin-top:4px"><tr class="mut"><th style="text-align:left">Mistake</th><th class="ra">Live trades</th><th class="ra">Backtest 2 yrs</th></tr>${rows}</table>` : `<div class="mut">No mistakes found in the closed trades.</div>`}
      <div class="mut" style="font-size:12px;margin-top:4px">Market condition (live): ${[reg(mk.up, "Smallcap 100 above EMA 50"), reg(mk.down, "below")].filter(Boolean).join(" · ") || "—"}<br>
        Backtest 2 yrs: ${[reg(mb.up, "above"), reg(mb.down, "below")].filter(Boolean).join(" · ") || "—"}</div>${tested}${hist}</div>`; };
  return `<details class="explain" style="margin-bottom:16px"><summary>🔁 Feedback loop <small style="color:var(--muted);font-weight:500">· mistakes found and fixes tested every month · last ${esc((D.feedback || {}).as_of || "—")} · tap to open</small></summary>
    ${ids.map(card).join("")}
    <p class="src">Every month (1st, 6 PM) each strategy's closed trades are checked for these mistakes. When it has closed 10+ trades since the last review, one-step fixes are tested on 10 years of data and kept only if the profit factor is 5%+ better, better in both the older years and the last 3 years, the 5-year return is not lower and the biggest fall not more than 2 points worse. At most one change a month. After 90 days the new and old rules are compared on the new days and the robot switches back if the change did worse.
    <b>RS strategies</b>: tested on today's smallcaps with the RS list rebuilt for every past day (only about 2 years of prices, from Jan 2025), so "older years / last 3 years" means the first half / second half of that period and "5-year return" the 2-year return. They also test the RS list limits (12-week and 52-week percentile) and the "fewer than 60 stocks" breadth rule, and need at least 30 backtest trades before any change.</p></details>`;
}
// Financial-year record of every strategy (8 Dec 2026, src/fy_record.py): one table per year (April – March), kept for ever
function fyRecordHTML(){
  const S = (D.fyrec || {}).strategies || {}, ids = Object.keys(S); if (!ids.length) return "";
  const fys = [...new Set(ids.flatMap(i => Object.keys(S[i].years || {})))].sort().reverse();
  const p = v => v == null ? "—" : (v > 0 ? "+" : "") + (+v).toFixed(1) + "%";
  const c = v => v == null ? "" : `style="color:var(--${v >= 0 ? "up" : "down"});font-weight:700"`;
  const rs = v => v == null ? "—" : (v < 0 ? "−₹" : "₹") + Math.abs(v).toLocaleString("en-IN");
  const tbl = fy => { const rows = ids.filter(i => (S[i].years || {})[fy]).map(i => { const y = S[i].years[fy];
      return `<tr><td style="min-width:190px"><b>${esc(S[i].name)}</b>${S[i].on ? "" : ' <span class="mut">(off)</span>'}<br><span class="mut" style="white-space:nowrap">${esc(y.from)} → ${esc(y.to)}</span></td>
        <td class="num ra" ${c(y.return_pct)}>${p(y.return_pct)}</td>
        <td class="num ra">${p(y.index_pct)}${y.beat_index == null ? "" : y.beat_index ? " ✅" : " ❌"}</td>
        <td class="num ra" ${c(y.booked_pnl)}>${rs(y.booked_pnl)}</td>
        <td class="num ra">${y.closed}${y.open_at_end ? ` <span class="mut">+${y.open_at_end} open</span>` : ""}</td>
        <td class="num ra">${y.win_rate == null ? "—" : y.win_rate + "%"}</td>
        <td class="num ra">${p(y.avg_win_pct)} / ${p(y.avg_loss_pct)}</td>
        <td class="num ra">${y.profit_factor == null ? "—" : (+y.profit_factor).toFixed(2)}</td>
        <td class="num ra">${p(y.best_pct)} / ${p(y.worst_pct)}</td>
        <td class="num ra">${y.max_drawdown_pct ? "−" + y.max_drawdown_pct + "%" : "—"}</td>
        <td class="num ra">${rs(y.start_equity)} → ${rs(y.end_equity)}</td></tr>`; }).join("");
    const fin = ids.some(i => ((S[i].years || {})[fy] || {}).final);
    return `<h3 style="margin:14px 0 6px">FY ${esc(fy)} <small class="mut" style="font-weight:500">(1 Apr ${fy.slice(0, 4)} – 31 Mar ${+fy.slice(0, 4) + 1}) · ${fin ? "final – frozen" : "running – updated every day"}</small></h3>
      <div class="tbl"><table><thead><tr><th>Strategy</th><th class="ra">Return</th><th class="ra">Smallcap 100</th><th class="ra">Profit booked</th><th class="ra">Closed trades</th>
        <th class="ra">Win rate</th><th class="ra">Avg win / loss</th><th class="ra">Profit factor</th><th class="ra">Best / worst trade</th><th class="ra">Biggest fall</th><th class="ra">Capital start → end</th></tr></thead>
        <tbody>${rows}</tbody></table></div>`; };
  return `<details class="explain" style="margin-bottom:16px"><summary>📅 Year-by-year record (financial year) <small style="color:var(--muted);font-weight:500">· every strategy's paper result for each April–March year · tap to open</small></summary>
    ${fys.map(tbl).join("")}
    <p class="src">Return = change of the strategy's capital in the year (booked profit + open trades at their last price). Profit booked = money from sells in the year.
      Closed trades / win rate / profit factor count trades that closed in the year. Biggest fall = largest drop of the capital from its high in the year.
      A finished year is saved once and never changed again, so you can always compare years.</p></details>`;
}
// Does the Overall rank work? (2 Dec 2026, src/rank_check.py): each month the top 20 vs bottom 20 ranked SP stocks
function rankCheckHTML(){
  // month-by-month history (8 Dec 2026): every month is kept for ever – newest first, tap a month for its 20 + 20 stocks
  const R = D.rankcheck || {}, ps = R.periods || []; if (!ps.length) return "";
  const f = v => v == null ? "—" : (v > 0 ? "+" : "") + (+v).toFixed(1) + "%";
  const col = v => v == null ? "" : `style="color:var(--${v >= 0 ? "up" : "down"});font-weight:700"`;
  const S = R.summary || {};
  const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const mname = d => MON[+d.slice(5, 7) - 1] + " " + d.slice(0, 4);
  const lead = r => r.top != null && r.bottom != null ? r.top - r.bottom : null;
  const comp = (list, k) => { let v = 1, n = 0; list.forEach(p => { const x = (p.result || {})[k]; if (x != null) { v *= 1 + x / 100; n++; } }); return n ? (v - 1) * 100 : null; };
  const mem = (l, t) => `<div style="flex:1;min-width:260px"><b>${t}</b><div style="font:500 12px var(--f-mono);margin-top:4px">${(l || []).map(([n, rk, r, gone]) =>
      `<div style="display:flex;justify-content:space-between;gap:10px;padding:3px 0;border-bottom:1px solid var(--line)"><span>#${rk ?? "—"} ${esc(n)}${gone ? ` <small class="mut" title="left the lists on ${esc(gone)} – counted at its last price">(left)</small>` : ""}</span><span ${col(r)}>${f(r)}</span></div>`).join("")}</div></div>`;
  const rows = ps.slice().reverse().map(p => { const r = p.result || {}, L = lead(r), win = L != null && L > 0;
    return `<tr class="rcm" data-m="${esc(p.start)}" style="cursor:pointer" title="Tap to see the 20 + 20 stocks"><td><b>${mname(p.start)}</b>${p.end ? "" : " <small>(running)</small>"}<br><span class="mut" style="font-size:11px;white-space:nowrap">${esc(p.start)} → ${esc(p.end || p.last || "")}</span></td>
      <td ${col(r.top)}>${f(r.top)}</td><td ${col(r.bottom)}>${f(r.bottom)}</td><td ${col(L)}>${f(L)}</td>
      <td ${col(r.all)}>${f(r.all)}</td><td ${col(r.index)}>${f(r.index)}</td><td>${p.end ? (win ? "✅" : "⚠") : "…"}</td></tr>
      <tr class="rcd" data-m="${esc(p.start)}" hidden><td colspan="7"><div style="display:flex;gap:16px;flex-wrap:wrap;padding:6px 0">${mem(p.topm, "Top 20 ranked")}${mem(p.botm, "Bottom 20 ranked")}</div></td></tr>`; }).join("");
  // totals: since the start and per financial year (April – March), finished months only
  const done = ps.filter(p => p.end);
  const fyOf = d => { const y = +d.slice(0, 4), m = +d.slice(5, 7), s0 = m >= 4 ? y : y - 1; return s0 + "-" + String(s0 + 1).slice(2); };
  const fys = [...new Set(done.map(p => fyOf(p.start)))].sort().reverse();
  const tot = (label, list) => { const t = comp(list, "top"), b = comp(list, "bottom"), w = list.filter(p => (lead(p.result || {}) ?? 0) > 0).length;
    return `<tr style="border-top:1px solid var(--line)"><td><b>${label}</b><br><span class="mut" style="font-size:11px">${list.length} month${list.length === 1 ? "" : "s"} · top won ${w}</span></td>
      <td ${col(t)}>${f(t)}</td><td ${col(b)}>${f(b)}</td><td ${col(t != null && b != null ? t - b : null)}>${f(t != null && b != null ? t - b : null)}</td>
      <td ${col(comp(list, "all"))}>${f(comp(list, "all"))}</td><td ${col(comp(list, "index"))}>${f(comp(list, "index"))}</td><td>${list.length ? (w * 2 > list.length ? "✅" : "⚠") : ""}</td></tr>`; };
  const totals = done.length ? fys.map(y => tot("FY " + y, done.filter(p => fyOf(p.start) === y))).join("") + tot("Since start", done) : "";
  const open = ps[ps.length - 1];
  return `<div class="st-head"><div><h2 style="margin:0">Does the Overall rank work?</h2>
      <div class="meta">On the 1st of each month: top 20 vs bottom 20 ranked SP stocks, equal money each, vs all SP and the Smallcap 100 · every month is kept · tap a month to see its stocks</div></div></div>
    <div class="aform" style="display:block;overflow-x:auto"><table class="rc" style="width:100%;border-collapse:collapse;font:500 13px var(--f-mono)">
      <tr style="text-align:left;color:var(--muted)"><th>Month</th><th>Top 20</th><th>Bottom 20</th><th>Top − Bottom</th><th>All SP</th><th>Smallcap 100</th><th>Top won?</th></tr>${rows}${totals}</table>
      <p class="src" style="margin:8px 0 0">${S.months ? `So far the top 20 beat the bottom 20 in <b>${S.top_beat_bottom} of ${S.months}</b> months.`
        : `First finished month on the 1st of next month. This month's top 20 (from ${esc(open.start)}): ${esc((open.top || []).slice(0, 8).join(", "))}…`}
        Totals add the months up (compounded). A stock that leaves the lists counts at its last price. The rank works if the top 20 keeps winning month after month.</p></div>`;
}
// Does the management score work? (18 Dec 2026, src/mgmt_check.py): each month high (7+) vs middle vs low (<4) scores
function mgmtCheckHTML(){
  return scoreCheckHTML(D.mgck, "Does the management score work?", "management score",
    {capability: "Capability", capital: "Capital", walk: "Walk", integrity: "Integrity", accounts: "Accounts"})
    + scoreCheckHTML(D.bzck, "Does the business score work?", "business quality score",
    {moat: "Moat", runway: "Runway", revenue: "Revenue", pricing: "Pricing", risks: "Risks"})
    + scoreCheckHTML(D.ctck, "Does the catalyst score work?", "catalyst score",
    {size: "Size", timing: "Timing", guidance: "Guidance", money: "Smart money", negatives: "Negatives", priced: "Priced in"})
    + forecastAccHTML();
}
// Forecast scorecard of the whole list (18 Dec 2026): Claude's and Screener's next-quarter forecasts vs actual results
function forecastAccHTML(){
  const A = (D.ctsc || {})._accuracy; if (!A) return "";
  const t = w => A[w] && A[w].checked ? `<b>${A[w].hits} of ${A[w].checked}</b> (${A[w].pct}%)` : "none checked yet";
  return `<div class="st-head"><div><h2 style="margin:0">Are the next-quarter forecasts right?</h2>
    <div class="meta">Forecast is "right" when sales growth is within ±10 points, profit growth within ±20 points and EPS within ±15% of the actual result</div></div></div>
    <div class="aform" style="display:block"><p style="margin:0">Claude's forecasts: ${t("claude")} · Screener's expected numbers: ${t("screener")}.
    The first checks come with the Dec 2026 quarter results (Jan–Feb 2027).</p></div>`;
}
function scoreCheckHTML(R, title, what, PN){
  R = R || {}; const ps = R.periods || []; if (!ps.length) return "";
  const f = v => v == null ? "—" : (v > 0 ? "+" : "") + (+v).toFixed(1) + "%";
  const col = v => v == null ? "" : `style="color:var(--${v >= 0 ? "up" : "down"});font-weight:700"`;
  const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const mname = d => MON[+d.slice(5, 7) - 1] + " " + d.slice(0, 4);
  const rows = ps.slice().reverse().map(p => { const r = p.result || {}, n = r.n || {}, pt = r.parts || {};
    return `<tr><td><b>${mname(p.start)}</b>${p.end ? "" : " <small>(running)</small>"}</td>
      <td ${col(r.high)}>${f(r.high)} <small class="mut">(${n.high || 0})</small></td><td ${col(r.mid)}>${f(r.mid)} <small class="mut">(${n.mid || 0})</small></td>
      <td ${col(r.low)}>${f(r.low)} <small class="mut">(${n.low || 0})</small></td><td ${col(r.all)}>${f(r.all)}</td>
      <td style="font-size:11px">${Object.entries(pt).map(([k, v]) => `${PN[k] || k}: <span ${col(v.top - v.bottom)}>${f(v.top - v.bottom)}</span>`).join(" · ")}</td></tr>`; }).join("");
  const S = R.summary || {};
  return `<div class="st-head"><div><h2 style="margin:0">${title}</h2>
      <div class="meta">Each month all SP, DT and MR stocks with a ${what}: high (7+) vs middle (4–6.5) vs low (below 4), equal money each · last column: top half minus bottom half of each part</div></div></div>
    <div class="aform" style="display:block;overflow-x:auto"><table class="rc" style="width:100%;border-collapse:collapse;font:500 13px var(--f-mono)">
      <tr style="text-align:left;color:var(--muted)"><th>Month</th><th>High 7+</th><th>Middle</th><th>Low</th><th>All</th><th>Which part works (top − bottom half)</th></tr>${rows}</table>
      <p class="src" style="margin:8px 0 0">${S.months ? `High scores beat low scores in <b>${S.high_beat_low} of ${S.months}</b> months (average month: high ${f(S.high_avg)}, low ${f(S.low_avg)}).`
        : "The first month finishes on the 1st of next month."} It needs 6–12 months before it means much. If one part keeps showing a big gap, it matters most.</p></div>`;
}
// Rules (28 Dec 2026): SD.rules = {cols: [{id, name}], rows: [{k, v: {id: text}}]} from src/strategy.py rules_table()
function rulesBox(id){
  const R = SD.rules || {}, rows = (R.rows || []).filter(r => r.v[id]);
  if (!rows.length) return "";
  return `<details class="rbox"><summary>📜 Rules</summary><table class="rtab">${rows.map(r => `<tr><td class="mut">${esc(r.k)}</td><td>${esc(r.v[id])}</td></tr>`).join("")}</table></details>`;
}
function rulesCompareHTML(){
  const R = SD.rules || {}, cols = R.cols || [], rows = R.rows || [];
  if (!cols.length) return "";
  const same = r => { const v = cols.map(c => r.v[c.id] || "—"); return v.every(x => x === v[0]); };
  return `<details class="explain" open style="margin:16px 0"><summary>📜 Rules of every strategy, side by side <small style="color:var(--muted);font-weight:500">· tap to close · grey rows are the same for all</small></summary>
    <div style="overflow-x:auto"><table class="rtab rcmp"><tr><th>Rule</th>${cols.map(c => `<th>${esc(c.name)}</th>`).join("")}</tr>
    ${rows.map(r => `<tr class="${same(r) ? "same" : ""}"><td class="mut"><b>${esc(r.k)}</b></td>${cols.map(c => `<td>${esc(r.v[c.id] || "—")}</td>`).join("")}</tr>`).join("")}</table></div></details>`;
}
function drawStrategies(){
  const on = STRAT.filter(t => t.on).length;
  document.getElementById("c-strategy").textContent = on;
  const f = stForm;
  const form = f ? `<div class="aform st-form">
      <b>${f.id ? "Edit strategy" : "New strategy"}</b>
      <div class="fr"><label for="st-name">Name</label><input id="st-name" maxlength="40" placeholder="e.g. 52W High Breakout" value="${esc(f.name || "")}"></div>
      <div class="fr"><label for="st-type">Rules</label><select id="st-type">${Object.entries(TYPES).map(([k, l]) =>
        `<option value="${k}" ${(f.type || "none") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
      <div class="fr"><label for="st-list">Stocks to scan</label><select id="st-list">${Object.entries(LISTS).map(([k, l]) =>
        `<option value="${k}" ${(f.list || "SP") === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
      <div class="fr"><label for="st-cap">Paper capital (₹)</label><input id="st-cap" type="number" inputmode="numeric" min="10000" step="10000" value="${esc(f.capital || 1000000)}"></div>
      <div class="fr"><label for="st-pct">Per trade (% of current capital)</label><input id="st-pct" type="number" inputmode="decimal" min="1" max="100" step="1" value="${esc(f.pct || 10)}"></div>
      <div class="fr"><label for="st-note">Notes (optional)</label><input id="st-note" maxlength="120" placeholder="Entry / exit idea in your words" value="${esc(f.note || "")}"></div>
      <div class="st-acts"><button class="btn pri" data-st-save>${f.id ? "Save changes" : "Add strategy"}</button><button class="btn" data-st-cancel>Cancel</button></div>
    </div>` : "";
  const cards = STRAT.map(t => {
    const opens = (SD.open || []).filter(x => x.strategy === t.id), closed = (SD.closed || []).filter(x => x.strategy === t.id);
    const stt = (SD.stats || {})[t.id], rz = (SD.realized || {})[t.id];
    const realized = rz != null ? rz : closed.reduce((a, x) => a + (x.pnl || 0), 0);
    const wins = stt ? stt.wins : closed.filter(x => x.pnl > 0).length, nClosed = stt ? stt.closed : closed.length;
    const pend = stPending[t.id];
    const state = !RULED(t) ? `<span class="pill p-warn">${t.on ? "ON" : "OFF"}</span> Rules not added yet`
      : t.on ? `<span class="pill p-add">ON</span> Paper trading · ${opens.length} open · ${nClosed} closed${nClosed ? ` · win ${Math.round(wins / nClosed * 100)}% · ${sgn0(realized)}` : ""}`
      : `<span class="pill p-warn">OFF</span> Switch ON to start paper trading`;
    return `<article class="st ${t.on ? "on" : ""}">
      <div class="st-main"><div class="st-name">${esc(t.name)}</div>
        <div class="meta">${esc(TYPES[t.type] || TYPES.none)}${t.tf === "weekly" ? " on <b>weekly candles</b>" : ""} · scans <b>${LISTS[t.list] || "SP"}</b> · capital ${inr0(t.capital || 1000000)} · ${esc(t.pct || 10)}% per trade${t.size_rule ? ` · <b>weak market (${t.size_rule.weak === "fall_10pct" ? "Smallcap 100 10%+ below its 1-year high" : "Smallcap 100 below its EMA 50"}): ${+t.size_rule.mult ? Math.round(t.size_rule.mult * 100) + "% size" : "no new buys"}</b>` : ""}${t.note ? " · " + esc(t.note) : ""}</div>
        <div class="st-state">${pend ? `<span class="pill p-sp">Saving…</span> ` : ""}${state}</div>${rulesBox(t.id)}</div>
      <label class="sw" title="${t.on ? "Switch OFF" : "Switch ON"}"><input type="checkbox" data-st-toggle="${esc(t.id)}" ${t.on ? "checked" : ""} aria-label="${esc(t.name)} ON / OFF"><span></span></label>
      <div class="st-btns"><button class="btn" data-st-edit="${esc(t.id)}">Edit</button><button class="btn" data-st-del="${esc(t.id)}">Remove</button></div>
    </article>`;
  }).join("");
  const swing = STRAT.filter(RULED);
  const detail = swing.map(t => {
    const opens = (SD.open || []).filter(x => x.strategy === t.id), closed = (SD.closed || []).filter(x => x.strategy === t.id);
    return perfHTML(t) + `<h2>${esc(t.name)} · setups for today<span class="cnt">${((SD.setups || {})[t.id] || []).length}</span></h2>${setupRows((SD.setups || {})[t.id])}
      <h2>${esc(t.name)} · open trades<span class="cnt">${opens.length}</span></h2>${tradeRows(opens, true)}
      <h2>${esc(t.name)} · closed trades<span class="cnt">${closed.length}</span></h2>${tradeRows(closed, false)}`;
  }).join("");
  const local = LOCAL_ST.length ? `<div class="st-note">📱 ${LOCAL_ST.length} strateg${LOCAL_ST.length > 1 ? "ies were" : "y was"} saved only on this device earlier
      (${LOCAL_ST.map(l => esc(l.name)).join(", ")}). <button class="btn" data-st-migrate>Save to GitHub</button> <button class="btn" data-st-forget>Forget</button></div>` : "";
  setTimeout(() => document.querySelectorAll("#v-strategy tr.rcm").forEach(tr => tr.onclick = () => {
    const d = document.querySelector(`#v-strategy tr.rcd[data-m="${tr.dataset.m}"]`); if (d) d.hidden = !d.hidden; }), 0);
  document.getElementById("v-strategy").innerHTML = reportCardHTML() + fyRecordHTML() + feedbackHTML() + rankCheckHTML() + mgmtCheckHTML() + `
    <div class="st-head"><div><h2 style="margin:0">Strategies<span class="cnt">${STRAT.length}</span></h2>
      <div class="meta">${on} ON · data of ${esc((D.run || {}).price_date || "—")}</div></div>
      ${f ? "" : `<button class="btn pri" data-st-new>+ Add strategy</button>`}</div>
    <div class="st-note">📝 <b>Paper trading.</b> Strategies that are ON record the trades they would take (as buy-stop orders at the
      "buy above" price) and send them on Telegram each morning. Real orders start when your broker (Zerodha / Angel One) is connected through the VPS.</div>
    ${healthHTML()}
    ${local}${form}
    <div class="st-list">${cards || (f ? "" : `<div class="empty">No strategies yet. Tap <b>+ Add strategy</b> to create one.</div>`)}</div>
    ${rulesCompareHTML()}
    ${compareHTML()}
    ${yearsHTML()}
    ${universeHTML()}
    ${detail}
    <p class="src">ON / OFF and changes are saved to your GitHub (needs the dashboard connected, see the Alerts tab). Prices and paper trades update with the 7 AM robot run.</p>`;
}
function saveStrategy(){
  const name = document.getElementById("st-name").value.trim();
  if (!name) { showToast("Type a name for the strategy."); return; }
  if (STRAT.some(t => t.name.toLowerCase() === name.toLowerCase() && t.id !== stForm.id)) { showToast("A strategy with this name already exists."); return; }
  const s = {id: stForm.id || "s" + Date.now().toString(36), name, type: document.getElementById("st-type").value, list: document.getElementById("st-list").value,
    capital: Math.max(10000, +document.getElementById("st-cap").value || 1000000), pct: Math.min(100, Math.max(1, +document.getElementById("st-pct").value || 10)), note: document.getElementById("st-note").value.trim(), on: !!stForm.on};
  sendStrategy({action: "strategy_save", strategy: s}, `✅ Strategy saved: <b>${esc(name)}</b>`).then(ok => {
    if (!ok) return;
    const i = STRAT.findIndex(t => t.id === s.id); if (i >= 0) STRAT[i] = Object.assign({}, STRAT[i], s); else STRAT.push(s);
    stPending[s.id] = {want: s, at: Date.now()}; stForm = null; drawStrategies();
  });
}
function delStrategy(id, btn){
  if (btn.dataset.armed !== "1") { btn.dataset.armed = "1"; btn.textContent = "Tap again to remove";
    setTimeout(() => { if (btn.isConnected) { btn.dataset.armed = ""; btn.textContent = "Remove"; } }, 3000); return; }
  const t = STRAT.find(x => x.id === id);
  sendStrategy({action: "strategy_delete", id}, `🗑 Strategy removed: ${esc(t ? t.name : "")}`).then(ok => {
    if (ok) { STRAT = STRAT.filter(x => x.id !== id); stPending[id] = {del: true, at: Date.now()}; drawStrategies(); } });
}
document.addEventListener("change", e => {
  const tg = e.target.closest("[data-st-toggle]"); if (!tg) return;
  const t = STRAT.find(x => x.id === tg.dataset.stToggle); if (!t) return;
  const want = tg.checked;
  tg.checked = !want;  // stays as it was until GitHub accepts the change
  sendStrategy({action: "strategy_save", strategy: Object.assign({}, t, {on: want})},
    want ? (RULED(t) ? `▶️ <b>${esc(t.name)}</b> is ON — paper trading starts with the next 7 AM run.`
                               : `▶️ <b>${esc(t.name)}</b> is ON. It will trade once its rules are added.`)
         : `⏸ <b>${esc(t.name)}</b> is OFF.`).then(ok => { if (ok) { t.on = want; stPending[t.id] = {want: Object.assign({}, (stPending[t.id] || {}).want, {on: want}), at: Date.now()}; drawStrategies(); } });
});
async function migrateLocal(){
  if (!connected()) { needConnect(); return; }
  for (const l of LOCAL_ST) {
    const s = {id: "s" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), name: String(l.name || "Strategy").slice(0, 40),
      type: "none", list: LISTS[l.list] ? l.list : "SP", capital: 1000000, pct: 10, note: String(l.note || "").slice(0, 120), on: false};
    try { await sendRequest({action: "strategy_save", strategy: s}); STRAT.push(s); stPending[s.id] = {want: s, at: Date.now()}; } catch (e) { saveError(e); return; }
  }
  LOCAL_ST = []; try { localStorage.removeItem("tf-strategies"); } catch (e) {}
  showToast("✅ Saved to GitHub."); laterRefreshStrat(); drawStrategies();
}

// ---------------------------------------------------------------- Tasks tab (1 Dec 2026)
// Every job that keeps your data up to date. The robot saves when each job was last done (src/tasks.py); this page
// also asks GitHub live for the latest robot runs and data commits, and works out the status against the clock.
const TASKS = D.tasks || [];
const TK_LIVE = {};          // id -> {last, running, failed, url}
const toD = v => { if (!v) return null; const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(v) ? v + "T12:00:00+05:30" : v); return isNaN(d) ? null : d; };
const agoTxt = d => { if (!d) return "never"; const m = (Date.now() - d) / 60000;
  return m < 1 ? "just now" : m < 60 ? Math.round(m) + " min ago" : m < 48 * 60 ? Math.round(m / 60) + " h ago" : Math.round(m / 1440) + " days ago"; };
const dTxt = d => d ? d.toLocaleString("en-IN", {day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata"}) : "—";
function marketOpen(now){ const ist = new Date(now.getTime() + (330 + now.getTimezoneOffset()) * 60000);
  const wd = ist.getDay(), m = ist.getHours() * 60 + ist.getMinutes(); return wd >= 1 && wd <= 5 && m >= 9 * 60 + 15 && m <= 16 * 60 + 22; }
function taskStatus(t){
  const L = TK_LIVE[t.id] || {}, now = new Date();
  let last = toD(t.last); const ll = toD(L.last); if (ll && (!last || ll > last)) last = ll;
  if (L.running) return {cls: "run", txt: "Running now", last};
  if (L.failed) return {cls: "fail", txt: "Failed – check", last};
  if (t.login) { const g = t.login; if (g.missing) return {cls: "late", txt: "Key missing", last};
    return g.ok === false ? {cls: "late", txt: "Key not working – renew", last} : g.ok ? {cls: "ok", txt: "Working", last} : {cls: "idle", txt: "Not checked yet", last}; }
  if (t.on_request) return {cls: "idle", txt: "When you ask", last};
  if (t.once) { const due = toD(t.once); if (last && t.gh_path ? L.found : false) return {cls: "ok", txt: "Done", last};
    return now > new Date(due.getTime() + 36 * 3600e3) ? {cls: "late", txt: "Late – not done", last} : {cls: "pend", txt: "Pending (" + dTxt(due).split(",")[0] + ")", last}; }
  if (t.market) { if (!marketOpen(now)) return {cls: "idle", txt: "Market closed", last};
    return last && now - last < 45 * 60e3 ? {cls: "ok", txt: "Running OK", last} : {cls: "late", txt: "Late", last}; }
  if (t.monthly) { const ym = now.toISOString().slice(0, 7), done = t.last && String(t.last).slice(0, 7) === ym;
    if (done) return {cls: "ok", txt: "Done this month", last};
    return now.getDate() >= 2 ? {cls: "late", txt: "Late – not done this month", last} : {cls: "pend", txt: "Due today", last}; }
  if (!last) return {cls: "pend", txt: "Not done yet", last};
  const age = (now - last) / 3600e3;
  return age <= t.every_h ? {cls: "ok", txt: "Done", last} : {cls: "late", txt: "Late", last};
}
// next due time of a task (India time), from its schedule rule in src/tasks.py ("nxt")
const IST = 330 * 60e3;
const istParts = d => { const x = new Date(d.getTime() + IST); return {y: x.getUTCFullYear(), m: x.getUTCMonth(), d: x.getUTCDate(), wd: x.getUTCDay(), h: x.getUTCHours(), mi: x.getUTCMinutes()}; };
const istDate = (y, m, d, h, mi) => new Date(Date.UTC(y, m, d, h, mi) - IST);
function nextTime(t, st){
  const r = t.nxt || "", now = new Date(), p = istParts(now), last = st.last;
  let m;
  if (r === "every15") {        // alert slots :07 :22 :37 :52 (8:37 AM – 4:22 PM), Mon–Fri
    for (let k = 1; k < 7 * 24 * 4 + 8; k++) { const c = new Date(Math.ceil(now / 900e3) * 900e3 + (k - 1) * 900e3 + 7 * 60e3);
      const q = istParts(c), mins = q.h * 60 + q.mi; if (q.wd >= 1 && q.wd <= 5 && mins >= 8 * 60 + 37 && mins <= 16 * 60 + 22 && c > now) return c; }
    return null; }
  if ((m = /^daily (\d+):(\d+)$/.exec(r))) { let c = istDate(p.y, p.m, p.d, +m[1], +m[2]);
    const doneToday = last && istParts(last).d === p.d && last >= c;
    if (c <= now && (doneToday || !last || last >= c)) c = istDate(p.y, p.m, p.d + 1, +m[1], +m[2]);
    return c; }
  if ((m = /^times ([\d:,]+)$/.exec(r))) {   // several fixed times every day, e.g. "times 06:00,15:40"
    const ts = m[1].split(",").map(x => x.split(":").map(Number));
    for (let k = 0; k < 2; k++) for (const [h, mi] of ts) { const c = istDate(p.y, p.m, p.d + k, h, mi); if (c > now) return c; }
    return null; }
  if ((m = /^dow (\d)-(\d) (\d+):(\d+)$/.exec(r))) { for (let k = 0; k < 8; k++) { const c = istDate(p.y, p.m, p.d + k, +m[3], +m[4]);
      const wd = istParts(c).wd; if (wd >= +m[1] && wd <= +m[2] && c > now) return c; } return null; }
  if (r === "weekly") return last ? new Date(last.getTime() + 7 * 86400e3) : now;
  if ((m = /^monthly (\d+):(\d+)$/.exec(r))) { const doneThis = t.last && String(t.last).slice(0, 7) === now.toISOString().slice(0, 7);
    return doneThis ? istDate(p.y, p.m + 1, 1, +m[1], +m[2]) : istDate(p.y, p.m, 1, +m[1], +m[2]); }
  if ((m = /^months ([\d,]+) day (\d+) (\d+):(\d+)$/.exec(r))) { const ms = m[1].split(",").map(Number);
    for (let k = 0; k < 15; k++) { const mm = p.m + k, c = istDate(p.y, mm, +m[2], +m[3], +m[4]); if (ms.includes(((mm % 12) + 12) % 12 + 1) && c > now) return c; } return null; }
  if ((m = /^once (\S+) (\d+):(\d+)$/.exec(r))) { const [y, mo, d] = m[1].split("-").map(Number); return istDate(y, mo - 1, d, +m[2], +m[3]); }
  return null;
}
const inTxt = d => { const m = (d - Date.now()) / 60000; if (m < 0) return "overdue";
  return m < 60 ? "in " + Math.round(m) + " min" : m < 48 * 60 ? "in " + Math.round(m / 60) + " h" : "in " + Math.round(m / 1440) + " days"; };

function progHTML(p){ if (!p) return ""; return (Array.isArray(p) ? p : [p]).map(x => { const pc = x.total ? Math.round(x.done / x.total * 100) : 0;
  return `<div class="pb"><i><u style="width:${pc}%"></u></i><span><b>${x.done}</b> of ${x.total} ${esc(x.label)} (${pc}%)</span></div>`; }).join(""); }
function drawTasks(){
  const el = document.getElementById("v-tasks"); if (!el) return;
  if (!TASKS.length) { el.innerHTML = `<div class="empty">The task list appears after the next robot run.</div>`; return; }
  const rows = TASKS.map(t => { let s = taskStatus(t);
    // done before, but this time's run has not started yet (e.g. GitHub starts the 7 AM robot late)
    if (s.cls === "ok" && !t.once && !t.market) { const nx = nextTime(t, s); if (nx && nx < new Date()) s = {...s, cls: "pend", txt: "Due now – not started yet"}; }
    return {t, s}; });
  const bad = rows.filter(x => x.s.cls === "late" || x.s.cls === "fail").length;
  document.getElementById("c-tasks").textContent = bad || "✓";
  document.getElementById("c-tasks").className = bad ? "bad" : "";
  const cnt = c => rows.filter(x => x.s.cls === c).length;
  const groups = [...new Set(TASKS.map(t => t.group))];
  el.innerHTML = `<div class="st-head"><div><h2 style="margin:0">Tasks<span class="cnt">${TASKS.length}</span></h2>
      <div class="meta">Every job that keeps your data up to date · checked live with GitHub · ${dTxt(new Date())}</div></div></div>
    <div class="tk-sum"><span>✅ ${cnt("ok")} done</span><span>🔄 ${cnt("run")} running</span><span>⏳ ${cnt("pend")} pending</span>
      <span style="${bad ? "color:var(--down);border-color:var(--down)" : ""}">⚠ ${bad} late / failed</span><span>💤 ${cnt("idle")} not needed now</span></div>
    ${bad ? `<div class="aform" style="display:block;border-color:var(--down)">⚠ <b>${bad} job${bad > 1 ? "s are" : " is"} late or failed</b> – the data may be old. Tell Claude in chat: “Task X is late”.</div>` : ""}
    ${groups.map(g => `<div class="tk-g">${esc(g)}</div>` + rows.filter(x => x.t.group === g).map(({t, s}) => `
      <div class="tk ${s.cls}"><div><b class="n">${esc(t.name)}</b><div class="w">${esc(t.what)}</div></div>
        <div><div class="w">${esc(t.who)}</div><div class="w">⏰ ${esc(t.when)}</div></div>
        <div class="lt"><div><span class="lb">Last done</span> ${s.last ? dTxt(s.last) + " <small>· " + agoTxt(s.last) + "</small>" : "—"}${(TK_LIVE[t.id] || {}).url ? ` <a href="${esc(TK_LIVE[t.id].url)}" target="_blank" rel="noopener">↗</a>` : ""}</div>
          <div><span class="lb">Next due</span> ${(() => { if (t.on_request) return "when you ask"; if (t.login) return "only if it stops working";
            const nx = nextTime(t, s); if (!nx) return "—"; if (t.once && s.cls === "ok") return "— (done)";
            return dTxt(nx) + ` <small>· ${inTxt(nx)}</small>`; })()}</div></div>
        <div class="tkr"><span class="st ${s.cls}">${esc(s.txt)}</span>
          ${t.run ? `<button class="btn tkrun" data-run="${esc(t.id)}" title="Start it now on GitHub">▶ Run now</button>`
                  : t.ask ? `<button class="btn tkrun" data-ask="${esc(t.ask)}" title="Copy a message for Claude">💬 Ask Claude</button>` : ""}</div>
        ${t.progress ? `<div class="bars">${progHTML(t.progress)}</div>` : ""}</div>`).join("")).join("")}
    <p class="src">Done = finished within its normal time. Late = not done when it should have been (GitHub sometimes starts the 7 AM robot a few hours late).
      Progress bars show jobs that work through all stocks a few at a time. Claude's scheduled tasks are checked by their saved data on GitHub.</p>`;
}
// Run a missed job by hand: with this device connected to GitHub (Alerts tab) it starts at once; otherwise the GitHub
// page of that robot opens, where the green "Run workflow" button starts it. Claude jobs: copy a message for Claude.
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-run],[data-ask]"); if (!b || !b.closest("#v-tasks")) return;
  if (b.dataset.ask) { const msg = b.dataset.ask; try { await navigator.clipboard.writeText(msg); } catch (er) {}
    showToast(`📋 Copied: “${esc(msg)}”. Paste it to Claude in chat.`); return; }
  const t = TASKS.find(x => x.id === b.dataset.run); if (!t || !t.run) return;
  if (!connected()) { window.open(`https://github.com/${REPO}/actions/workflows/${t.run.wf}`, "_blank", "noopener");
    showToast("On GitHub: click <b>Run workflow</b> → green <b>Run workflow</b>." + (t.run.inputs.mode ? ` Mode: <b>${esc(t.run.inputs.mode)}</b>.` : "")); return; }
  b.disabled = true;
  try { await gh(`/repos/${REPO}/actions/workflows/${t.run.wf}/dispatches`, {method: "POST",
          body: JSON.stringify({ref: "main", inputs: t.run.inputs || {}})});
    showToast("▶ Started on GitHub. The status here changes to Running in a minute."); setTimeout(refreshTasks, 20e3); setTimeout(refreshTasks, 90e3); }
  catch (er) { showToast(`⚠️ Could not start it (${er.status === 403 || er.status === 401 ? "the connected key cannot start this robot" : "GitHub error " + (er.status || "")}).`); }
  b.disabled = false;
});
async function refreshTasks(){
  if (!REPO) { drawTasks(); return; }
  const get = u => fetch("https://api.github.com/repos/" + REPO + u, {cache: "no-store"}).then(r => r.ok ? r.json() : null).catch(() => null);
  await Promise.all(TASKS.map(async t => {
    try {
      if (t.gh_wf) { const j = await get(`/actions/workflows/${t.gh_wf}/runs?per_page=5`); const runs = (j && j.workflow_runs) || [];
        const r0 = runs[0]; if (!r0) return;
        const done = runs.find(r => r.status === "completed");
        TK_LIVE[t.id] = {running: r0.status !== "completed", failed: r0.status === "completed" && r0.conclusion === "failure",
          last: done ? done.updated_at : null, url: r0.html_url}; }
      if (t.gh_path) { const j = await get(`/commits?path=${encodeURIComponent(t.gh_path)}&per_page=30`);
        const since = t.once ? new Date(toD(t.once).getTime() - 2 * 86400e3) : null;    // a one-time job counts only near its date
        const c = (j || []).find(x => (!t.gh_msg || (x.commit.message || "").toLowerCase().includes(t.gh_msg.toLowerCase()))
                                      && (!since || new Date(x.commit.committer.date) >= since));
        if (c) TK_LIVE[t.id] = {last: c.commit.committer.date, found: true, url: c.html_url}; }
    } catch (e) {}
  }));
  drawTasks();
}

document.addEventListener("click", e => { const b = e.target.closest("[data-v-go]"); if (b) { location.hash = b.dataset.vGo; show(b.dataset.vGo); } });
function show(v){
  if (!["sp", "dt", "mr", "rs", "today", "history", "alerts", "strategy", "sector", "tasks"].includes(v)) v = "sp";
  view = v;
  if (cur) { if (chartObj) { chartObj.remove(); chartObj = null; } cur = null; document.getElementById("panel").hidden = true;
    document.getElementById("strip").hidden = false; document.querySelector("main").classList.remove("wide"); document.body.classList.remove("viewing"); }
  document.querySelectorAll(".tabs .tab").forEach(t => t.setAttribute("aria-selected", t.dataset.v === v));
  document.getElementById("v-list").hidden = !(v === "sp" || v === "dt" || v === "mr");
  document.getElementById("v-today").hidden = v !== "today";
  document.getElementById("v-history").hidden = v !== "history";
  document.getElementById("v-alerts").hidden = v !== "alerts";
  document.getElementById("v-strategy").hidden = v !== "strategy";
  document.getElementById("v-sector").hidden = v !== "sector";
  document.getElementById("v-rs").hidden = v !== "rs";
  document.getElementById("v-tasks").hidden = v !== "tasks";
  // the 4 count boxes (SP / DT / changes / average marks) only on the SP, DT and Sector Rotation tabs (2 Dec 2026)
  document.getElementById("strip").hidden = !["sp", "dt", "sector"].includes(v);
  if (v === "tasks") drawTasks();
  if (v === "sp" || v === "dt" || v === "mr") drawList();
  if (v === "strategy") drawStrategies();
  if (v === "sector") drawSectors();
  if (v === "rs") drawRS();
}
// RS scanner (24 Dec 2026, src/rs_scan.py): smallcaps (AMFI rank 251+, avg mcap ₹500 cr+) beating the Smallcap 100 over
// 12 weeks AND 52 weeks and trading above the 200 EMA. Independent of SP / DT / MR.
let rsSort = "score";
function drawRS(){
  const R = D.rs || {}, el = document.getElementById("v-rs");
  if (!R.as_of) { el.innerHTML = `<div class="empty">The RS scanner fills after the next robot run (the first price download takes 2 runs).</div>`; return; }
  const q = "";
  const key = {score: x => -x.score, rs12: x => -(x.p12 ?? x.rs12), rs52: x => -(x.p52 ?? x.rs52), mcap: x => -x.mcap, ema: x => x.above_ema_pct, high: x => x.from_high_pct ?? 99, new: x => -Date.parse(x.since || 0), name: x => x.name.toLowerCase()}[rsSort];
  const rows = (R.stocks || []).filter(x => !q || (x.name + " " + x.nse + " " + x.code).toLowerCase().includes(q)).slice().sort((a, b) => { const p = key(a), r = key(b); return p < r ? -1 : p > r ? 1 : 0; });
  const pc = v => v == null ? "–" : `<span class="${v >= 0 ? "up" : "down"}">${v > 0 ? "+" : ""}${(+v).toFixed(1)}%</span>`;
  const prk = v => v == null ? "–" : `<b style="color:var(--${v >= 90 ? "up" : v >= 70 ? "ink" : "muted"})">${v}</b>`;
  const ix = R.index || {};
  const days = d => Math.round((Date.parse(R.as_of) - Date.parse(d)) / 864e5);
  const fmtCr = v => v >= 1000 ? "₹" + (v / 1000).toFixed(1) + "k cr" : "₹" + Math.round(v) + " cr";
  const tr = rows.map((x, i) => {
    const nw = days(x.since) <= 7;
    const scr = `https://www.screener.in/company/${encodeURIComponent(x.nse || x.code)}/`, tv = `https://www.tradingview.com/chart/?symbol=${x.nse ? "NSE:" + encodeURIComponent(x.nse) : "BSE:" + x.code}`;
    return `<tr><td class="mut">${i + 1}</td><td><b>${esc(x.name)}</b>${nw ? ` <b class="nb">NEW</b>` : ""}<br><span class="mut sym">${esc(x.nse || x.bse_sym || "")} · ${esc(x.code)}</span></td>
      <td>₹${(+x.close).toLocaleString("en-IN")}<br><span class="mut">${x.from_high_pct != null ? `${(+x.from_high_pct).toFixed(0)}% below 52w high` : ""}</span></td>
      <td>${prk(x.p12)}</td><td>${prk(x.p52)}</td>
      <td>${prk(Math.round(x.score))}</td><td>${fmtCr(x.mcap)}<br><span class="mut">${x.value_cr != null ? "₹" + x.value_cr + " cr/day" : ""}</span></td>
      <td><a href="${scr}" target="_blank" rel="noopener">Screener</a><br><a href="${tv}" target="_blank" rel="noopener">Chart</a></td></tr>`; }).join("");
  const opt = [["score", "RS score (strongest first)"], ["rs12", "12-week percentile"], ["rs52", "52-week percentile"], ["mcap", "Market cap"], ["ema", "Closest to 200 EMA"], ["high", "Closest to 52-week high"], ["new", "Newest in list"], ["name", "Name"]];
  el.innerHTML = `<div class="st-head"><div><h2 style="margin:0">RS scanner – smallcap leaders</h2>
      <div class="meta">${esc(R.as_of)} · Smallcap 100: 12 weeks ${pc(ix.r12)}, 52 weeks ${pc(ix.r52)} · ${R.count} of ${R.measured} smallcaps pass (AMFI ${esc(R.amfi_period || "")} list: rank 251+, avg market cap ₹500 cr+, ${R.smallcaps} stocks, ${R.with_bse} on BSE)
      ${R.complete === false || (R.too_short || 0) > (R.measured || 0) ? `<br>⏳ Price history is still filling – the list grows over the next runs.` : ""}</div></div>
      <label class="mut">Sort <select id="rs-sort">${opt.map(([k, l]) => `<option value="${k}"${k === rsSort ? " selected" : ""}>${l}</option>`).join("")}</select></label></div>
    <div class="aform" style="display:block;overflow-x:auto"><table class="rc rs" style="width:100%;border-collapse:collapse;font:500 13px var(--f-mono)">
      <tr style="text-align:left;color:var(--muted)"><th>#</th><th>Stock</th><th>Price</th><th title="Percentile rank of the 12-week return among all smallcaps (99 = top 1%)">12 weeks</th><th title="Percentile rank of the 52-week return among all smallcaps (99 = top 1%)">52 weeks</th><th>RS score</th><th>Mcap</th><th></th></tr>${tr || `<tr><td colspan="8" class="mut">No stock matches.</td></tr>`}</table>
      <p class="src" style="margin:8px 0 0">Leaders only: 12-week percentile at least ${(R.rules || {}).p12 ?? 80} and 52-week percentile at least ${(R.rules || {}).p52 ?? 85} (rank of the return among all smallcaps – works in bull and bear markets), price within ${(R.rules || {}).from_high ?? 30}% of its 52-week high, above the 200-day EMA, and traded value at least ₹${(R.rules || {}).value_cr ?? 0.5} cr a day (20-day average). 12 weeks / 52 weeks = percentile rank of the stock's return among all ${R.measured || ""} smallcaps checked (99 = stronger than 99% of them). RS score = average of the 12-week and 52-week percentiles (1–99). Updated every robot run. Not linked to SP / DT / MR.</p></div>`;
  const sel = document.getElementById("rs-sort"); if (sel) sel.onchange = () => { rsSort = sel.value; drawRS(); };
}

let drawStrip = () => {};
(function init(){
  const r = D.run || {};
  const changes = ["added", "to_dt", "to_sp", "removed"].reduce((n, k) => n + ((r[k] || []).length), 0);
  document.getElementById("c-sp").textContent = D.SP.length;
  document.getElementById("c-dt").textContent = D.DT.length;
  document.getElementById("c-mr").textContent = (D.MR || []).length;
  document.getElementById("c-rs").textContent = ((D.rs || {}).stocks || []).length;
  document.getElementById("c-today").textContent = changes;
  document.getElementById("runline").textContent = r.run_at ? "Last run " + r.run_at + (r.price_date ? " · prices of " + r.price_date : "") + (r.charts_at ? " · charts " + r.charts_at : "") : "Waiting for first run";
  const stat = (k, v, sub, cls) => `<div class="stat"><div class="k">${k}</div><div class="v ${cls || ""}">${v}${sub ? `<small>${sub}</small>` : ""}</div></div>`;
  const avg = l => { const m = l.map(marksOf).filter(x => x != null); return m.length ? (m.reduce((a, b) => a + b, 0) / m.length).toFixed(1) : "—"; };
  drawStrip = () => { document.getElementById("strip").innerHTML =
    stat("SP · above 200 EMA", D.SP.length, "stocks") +
    stat("DT · below 200 EMA", D.DT.length, "stocks", D.DT.length ? "down" : "") +
    stat("Changes in last run", changes, (r.added || []).length ? `${r.added.length} added` : "") +
    stat("Average marks (SP)", avg(D.SP), "/ " + FULL) + totalsStat(); };
  drawStrip();
  document.getElementById("note").textContent =
    `New stocks need ${D.cfg.pass_new} of ${FULL} marks to enter SP; SP and DT stocks need ${PASS} of ${FULL} on the monthly review (1st of each month). ` +
    `The black line on each marks bar is the pass mark. Marks shown are the automatic part of the TechnoFunda system, scaled to ${FULL}.` + (D.cfg.banner ? " " + D.cfg.banner : "");
  drawToday(); drawHistory(); drawAlerts(); drawStrategies();
  document.getElementById("c-alerts").textContent = (AL.active || []).length;
  refreshAlerts(); refreshStrat(); drawTasks(); refreshTasks(); setInterval(refreshTasks, 5 * 60e3);
  document.querySelectorAll(".tabs .tab").forEach(t => t.addEventListener("click", () => { location.hash = t.dataset.v; show(t.dataset.v); }));
  document.getElementById("q").addEventListener("input", drawList);
  document.getElementById("sort").addEventListener("change", drawList);
  window.addEventListener("hashchange", () => show(location.hash.slice(1)));
  window.addEventListener("resize", fitChart);
  show(location.hash.slice(1));
})();
</script>
"""

FULL_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex,nofollow">
</head><body>
{fragment}
</body></html>
"""


def screener_url(symbol, consolidated="yes"):
    return f"https://www.screener.in/company/{symbol}/" + ("consolidated/" if consolidated != "no" else "")


def _alerts_view(store):
    store = store or {}
    items = store.get("alerts", [])
    return {"bot": store.get("bot_username", ""), "as_of": store.get("as_of", ""),
            "active": [a for a in items if a.get("status") == "active"],
            "done": [a for a in items if a.get("status") == "triggered"][-10:][::-1]}


def _strategy_view(strategies, sp, dt):
    if not strategies:
        return {"settings": [], "setups": {}, "open": [], "closed": []}
    book = strategies.get("book") or {}
    last = {s: (sp.get(s) or dt.get(s) or {}).get("last_close") for s in set(sp) | set(dt)}
    opens = [{**t, "ltp": last.get(t["symbol"]) or t.get("ltp")} for t in book.get("open", [])]
    import strategy as _stg
    live = {}
    for st in (strategies.get("settings") or {}).get("strategies", []):
        mine = [t for t in book.get("open", []) + book.get("closed", []) if t.get("strategy") == st.get("id")]
        rep = _stg.report([dict(t, open_pnl=round((float(last.get(t["symbol"]) or t.get("ltp") or t["entry"]) - t["entry"]) * t["remaining"], 2))
                           if t.get("status") != "closed" else t for t in mine])
        live[st.get("id")] = rep
    return {"settings": (strategies.get("settings") or {}).get("strategies", []), "setups": book.get("setups", {}),
            "open": opens, "live": live, "stats": book.get("stats", {}), "realized": book.get("realized", {}),
            # the last 100 closed trades of each strategy
            "closed": [t for sid in {t.get("strategy") for t in book.get("closed", [])}
                       for t in [x for x in book.get("closed", []) if x.get("strategy") == sid][-100:]][::-1],
            "backtest": strategies.get("backtest") or {}, "log": (strategies.get("log") or [])[-400:][::-1],
            "capital": {st.get("id"): _stg.capital_of(st, book) for st in (strategies.get("settings") or {}).get("strategies", [])},
            "mood": book.get("mood", {}), "universe": strategies.get("universe"), "health": _stg.edge(book.get("closed")),
            "rs_study": _rs_study(), "rules": _rules_table(strategies)}


def _catalysts(sp, dt):
    """data/catalysts.json (written by Claude): {CODE: {text, date, sources: [[title, url], ...]}}, only listed stocks."""
    try:
        import storage
        cat = storage.load_json("catalysts.json", {}) or {}
    except Exception:
        return {}
    mr = _mr_list()
    return {k: v for k, v in cat.items() if (k in sp or k in dt or k in mr) and isinstance(v, dict) and v.get("text")}


def _business(sp, dt, snaps):
    """Business Overview box: sub-sector + sunrise-sector score of each stock (src/sunrise.py)."""
    try:
        import sunrise
        return sunrise.view(sp, dt, snaps or {})
    except Exception:
        return {}


def _management(sp, dt):
    """data/management.json (written by Claude, 'Management notes' task): {CODE: {score, verdict, promoters, ...}}."""
    try:
        import storage
        m = storage.load_json("management.json", {}) or {}
        mr = _mr_list()
        return {k: v for k, v in m.items() if (k in sp or k in dt or k in mr) and isinstance(v, dict)}
    except Exception:
        return {}


def _mgmt_scores(sp, dt):
    """data/mgmt_scores.json (src/mgmt_score.py, 18 Dec 2026): fixed-checklist management score of every listed stock."""
    try:
        import storage
        sc = (storage.load_json("mgmt_scores.json", {}) or {}).get("scores") or {}
        mr = _mr_list()
        return {k: {kk: v.get(kk) for kk in ("total", "parts", "why", "provisional", "stale")}
                for k, v in sc.items() if k in sp or k in dt or k in mr}
    except Exception:
        return {}


def _biz_notes(sp, dt):
    """data/business.json ('Business notes' task, 18 Dec 2026)."""
    try:
        import storage
        m = storage.load_json("business.json", {}) or {}
        mr = _mr_list()
        return {k: v for k, v in m.items() if (k in sp or k in dt or k in mr) and isinstance(v, dict)}
    except Exception:
        return {}


def _biz_scores(sp, dt):
    """data/biz_scores.json (src/biz_score.py, 18 Dec 2026)."""
    try:
        import storage
        sc = (storage.load_json("biz_scores.json", {}) or {}).get("scores") or {}
        mr = _mr_list()
        return {k: v for k, v in sc.items() if k in sp or k in dt or k in mr}
    except Exception:
        return {}


def _rules_table(strategies):
    """Plain-English rules of every strategy (src/strategy.py rules_table, 28 Dec 2026)."""
    try:
        import strategy as _s
        return _s.rules_table((strategies or {}).get("settings") or {})
    except Exception:
        return {}


def _rs_study():
    """data/rs_study.json (src/rs_study.py, 28 Dec 2026): RS Smart Switch backtest."""
    try:
        import storage
        d = storage.load_json("rs_study.json", {}) or {}
        for f in ("rs_study2.json", "rs_study2b.json"):   # later rounds (28 Dec 2026) - same period, more versions
            x = storage.load_json(f, {}) or {}
            for k, v in (x.get("variants") or {}).items():
                if k != "in_use" and k not in (d.get("variants") or {}):
                    d.setdefault("variants", {})[k] = v
        return d
    except Exception:
        return {}


def _rs_scan():
    """data/rs_scan.json (src/rs_scan.py, 24 Dec 2026): the RS scanner list."""
    try:
        import storage
        return storage.load_json("rs_scan.json", {}) or {}
    except Exception:
        return {}


def _cat_scores(sp, dt):
    """data/cat_scores.json (src/cat_score.py, 18 Dec 2026)."""
    try:
        import storage
        d = storage.load_json("cat_scores.json", {}) or {}
        sc = d.get("scores") or {}
        mr = _mr_list()
        out = {k: v for k, v in sc.items() if k in sp or k in dt or k in mr}
        out["_accuracy"] = d.get("accuracy")
        return out
    except Exception:
        return {}


def _mgmt_check(file="mgmt_check.json"):
    """data/mgmt_check.json / biz_check.json: does the score work? (month results only, not the member lists)."""
    try:
        import storage
        d = storage.load_json(file, {}) or {}
        return {"summary": d.get("summary"), "as_of": d.get("as_of"),
                "periods": [{"start": p["start"], "end": p.get("end"), "result": p.get("result")} for p in d.get("periods") or []]}
    except Exception:
        return {}


def _feedback():
    """Feedback loop of every strategy (src/feedback.py, 12 Dec 2026)."""
    try:
        import storage
        d = storage.load_json("feedback.json", {})
        out = {}
        for sid, v in (d.get("strategies") or {}).items():
            last = dict(v.get("last") or {})
            last["tested"] = [{k: r.get(k) for k in ("what", "pass", "why_not", "fixes")} | {"pf": (r.get("result") or {}).get("pf"),
                              "ret": (r.get("result") or {}).get("ret"), "dd": (r.get("result") or {}).get("dd")}
                              for r in last.get("tested") or []]
            out[sid] = {"last": last, "pending": v.get("pending"), "history": (v.get("history") or [])[-10:]}
        return {"as_of": d.get("as_of"), "strategies": out}
    except Exception:
        return {}


def _fy_record():
    """Financial-year record of every strategy (src/fy_record.py)."""
    try:
        import storage
        d = storage.load_json("fy_performance.json", {})
        return {"as_of": d.get("as_of"), "strategies": d.get("strategies") or {}}
    except Exception:
        return {}


def _report_card():
    try:
        import storage
        d = storage.load_json("report_card.json", {})
        return {"as_of": d.get("as_of"), "cards": d.get("cards") or []}
    except Exception:
        return {}


def _rank_check():
    """Month-by-month check of the Overall rank (src/rank_check.py), without the long member lists."""
    try:
        import storage
        d = storage.load_json("rank_check.json", {})
        r_ = lambda m: round((m["last"] / m["p0"] - 1) * 100, 1) if m.get("p0") and m.get("last") else None
        g_ = lambda p, k: [[m["name"], m.get("rank"), r_(m), m.get("gone") or ""] for m in p["groups"][k]][:20]
        ps = [{"start": p["start"], "end": p.get("end"), "last": p.get("idx_lastd") or "", "result": p.get("result") or {},
               "top": [m["name"] for m in p["groups"]["top"]][:20], "topm": g_(p, "top"), "botm": g_(p, "bottom")}
              for p in d.get("periods") or []]
        return {"periods": ps, "summary": d.get("summary") or {}}
    except Exception:
        return {}


def _action():
    try:
        import action
        return action.build()
    except Exception:
        return {}


def _mr_list():
    """MR list (Monthly Removed, 4 Dec 2026)."""
    try:
        import storage
        return storage.load_list("MR")
    except Exception:
        return {}


def _overall_rank():
    try:
        import storage
        return storage.load_json("overall_rank.json", {})
    except Exception:
        return {}


def _tasks(sp, dt, snaps):
    """Tasks tab: every job that keeps the data up to date (src/tasks.py)."""
    try:
        import tasks
        return tasks.build(sp, dt, snaps or {})
    except Exception:
        return []


def _announcements(sp, dt):
    """Business announcements of the last 30 days (data/announcements.json, written by the robot from BSE / NSE)."""
    try:
        import announce
        return announce.recent(sp, dt)
    except Exception:
        return {}


def page_data(sp, dt, run, history, rules_cfg, banner="", snaps=None, charts=None, alerts=None, strategies=None):
    mr_ = _mr_list()

    def rows(items):
        return [{**items[s], "symbol": s, "chart": chart_url(s),
                 "screener": screener_url(s, items[s].get("consolidated", "yes"))} for s in sorted(items)]
    return {
        "SP": rows(sp), "DT": rows(dt), "MR": rows(mr_), "run": run or {}, "history": history or [], "rs": _rs_scan(),
        "fund": {k: v for k, v in (snaps or {}).items() if k in sp or k in dt or k in mr_},
        "alerts": _alerts_view(alerts),
        "catalysts": _catalysts(sp, dt),
        "ann": _announcements(sp, dt),
        "tasks": _tasks(sp, dt, snaps),
        "rank": _overall_rank(),
        "action": _action(),
        "rankcheck": _rank_check(),
        "reportcard": _report_card(), "fyrec": _fy_record(), "mgmt": _management(sp, dt), "mgsc": _mgmt_scores(sp, dt), "mgck": _mgmt_check(), "bnote": _biz_notes(sp, dt), "bzsc": _biz_scores(sp, dt), "bzck": _mgmt_check("biz_check.json"), "ctsc": _cat_scores(sp, dt), "ctck": _mgmt_check("cat_check.json"), "feedback": _feedback(),
        "biz": _business(sp, dt, snaps),
        "strat": _strategy_view(strategies, sp, dt),
        "charts": charts,  # None on the live site: the page loads charts/SYMBOL.json instead
        "cfg": {"full": rules_cfg.get("full_marks", 11), "pass_new": rules_cfg.get("new_stock_pass", 7),
                "pass_monthly": rules_cfg.get("monthly_pass", 7), "banner": banner,
                "repo": rules_cfg.get("_repo", "")},
    }


def render_fragment(data):
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return FRAGMENT.replace("__DATA__", blob)


def build(sp, dt, run, history, rules_cfg, out=None, snaps=None, charts=None, alerts=None, strategies=None, sectors=None):
    """Write the dashboard page. charts (price history) goes to charts.json next to it, loaded when a chart opens."""
    out = out or OUT
    os.makedirs(os.path.dirname(out), exist_ok=True)
    page = FULL_PAGE.replace("{fragment}", render_fragment(page_data(sp, dt, run, history, rules_cfg, snaps=snaps, alerts=alerts, strategies=strategies)))
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    if sectors is not None:   # Sector Rotation tab data, loaded when the tab is opened
        with open(os.path.join(os.path.dirname(out), "sectors.json"), "w", encoding="utf-8") as f:
            json.dump(sectors, f, separators=(",", ":"))
    # the chart library is published next to the page (see LW_URL)
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "lightweight-charts-4.1.3.js")
    if os.path.exists(lib):
        import shutil
        shutil.copyfile(lib, os.path.join(os.path.dirname(out), "lightweight-charts-4.1.3.js"))
    if charts is not None:
        # one file per stock (docs/charts/SYMBOL.json), loaded only when that stock's chart is opened
        folder = os.path.join(os.path.dirname(out), "charts")
        os.makedirs(folder, exist_ok=True)
        mr = _mr_list()   # MR stocks keep their chart too (5 Dec 2026)
        for sym, hist in charts.items():
            if sym in sp or sym in dt or sym in mr:
                with open(os.path.join(folder, f"{sym}.json"), "w", encoding="utf-8") as f:
                    json.dump(hist, f, separators=(",", ":"))
        for name in os.listdir(folder):  # remove charts of stocks no longer in SP or DT
            if name.endswith(".json") and name[:-5] not in sp and name[:-5] not in dt and name[:-5] not in mr:
                os.remove(os.path.join(folder, name))
        old = os.path.join(os.path.dirname(out), "charts.json")
        if os.path.exists(old):
            os.remove(old)
