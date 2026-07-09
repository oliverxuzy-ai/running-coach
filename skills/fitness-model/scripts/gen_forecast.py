#!/usr/bin/env python3
"""Fan-chart forecast: history line + Monte Carlo weekly percentile bands.
Reads <workspace>/model/params.json + fitness-history.json,
writes <workspace>/model/forecast.html. Self-contained except chart.js CDN."""
import argparse, json, os, sys
from datetime import date, timedelta
from model_core import load_params, simulate_ensemble


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    args = ap.parse_args(argv)
    mdir = os.path.join(args.workspace, "model")
    p = load_params(os.path.join(mdir, "params.json"))
    hist_doc = json.load(open(os.path.join(mdir, "fitness-history.json"), encoding="utf-8"))
    points = sorted(hist_doc["points"], key=lambda x: x["date"])
    if not points:
        print("ERROR: fitness-history.json has no points", file=sys.stderr)
        return 1
    result = simulate_ensemble(p)
    base = date.fromisoformat(points[0]["date"])          # x-axis origin
    di = lambda d: (date.fromisoformat(d) - base).days
    start = date.fromisoformat(p["start_date"])
    fdates = [p["start_date"]] + [(start + timedelta(weeks=i + 1)).isoformat()
                                  for i in range(result["n_weeks"])]
    forecast = {q: [{"x": di(d), "y": v} for d, v in
                    zip(fdates, [p["start_value"]] + result["weekly_percentiles"][q])]
                for q in ("p10", "p25", "p50", "p75", "p90")}
    data = {
        "hist": [{"x": di(pt["date"]), "y": pt["value"]} for pt in points],
        "annot": [{"x": di(pt["date"]), "y": pt["value"], "t": pt["milestone"]}
                  for pt in points if pt.get("milestone")],
        "forecast": forecast, "stats": result["stats"],
        "refs": {"goal": p["goal"], "prior_peak": p["effective_prior_peak"],
                 "today_x": di(p["start_date"]),
                 "xmax": di(p["end_date"]), "metric": hist_doc.get("metric", "fitness")},
        "base_iso": base.isoformat(),
        "assumptions": p.get("meta", {}),
    }
    html = _TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    out = os.path.join(mdir, "forecast.html")
    open(out, "w", encoding="utf-8").write(html)
    s = result["stats"]
    print(f"wrote {out} | P50={s['final_p50']} | P(goal sticky)={s['p_goal_sticky']}% "
          f"| P(goal noisy)={s['p_goal_noisy']}% | P(reclaim)={s['p_reclaim']}%")
    return 0


_TEMPLATE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fitness Forecast · probability fan</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
 :root{color-scheme:dark} body{margin:0;background:#0b1220;color:#e2e8f0;font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif}
 .wrap{max-width:1040px;margin:0 auto;padding:22px} h1{font-size:20px;margin:0 0 4px}
 .sub{color:#94a3b8;font-size:13px;margin-bottom:14px}
 .cards{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}
 .card{background:#131c2e;border:1px solid #1f2a40;border-radius:10px;padding:10px 14px;flex:1;min-width:140px}
 .card .k{color:#94a3b8;font-size:12px}.card .v{font-size:20px;font-weight:700;margin-top:2px}
 .amber{color:#fbbf24}.rose{color:#fb7185}.cyan{color:#38bdf8}.green{color:#34d399}
 .chartbox{background:#0e1726;border:1px solid #1f2a40;border-radius:12px;padding:14px} canvas{max-height:480px}
 .legend{display:flex;gap:16px;flex-wrap:wrap;margin:8px 0 0;font-size:12px;color:#cbd5e1}
 .sw{display:inline-block;width:22px;height:10px;border-radius:2px;vertical-align:middle;margin-right:5px}
 .note{color:#64748b;font-size:12px;margin-top:10px}
 .note b{color:#94a3b8}
</style></head><body><div class="wrap">
<h1>Fitness Forecast <span style="color:#64748b;font-size:13px">· probability fan</span></h1>
<div class="sub">Observed history (solid line) &rarr; Monte Carlo weekly percentile bands. Darker band = more likely outcomes. This is a probability distribution, not three fixed paths.</div>
<div class="cards">
 <div class="card"><div class="k">Most likely (P50)</div><div class="v amber" id="s50"></div></div>
 <div class="card"><div class="k">P(goal, stable)</div><div class="v rose" id="ss"></div></div>
 <div class="card"><div class="k">P(goal, any single reading)</div><div class="v cyan" id="sn"></div></div>
 <div class="card"><div class="k">P(reclaim prior peak)</div><div class="v green" id="sr"></div></div>
 <div class="card"><div class="k">Range P10&ndash;P90</div><div class="v" id="sb"></div></div>
</div>
<div class="chartbox"><canvas id="c"></canvas>
<div class="legend">
 <span><i class="sw" style="background:rgba(56,189,248,.16)"></i>P10&ndash;P90 (80% interval)</span>
 <span><i class="sw" style="background:rgba(56,189,248,.40)"></i>P25&ndash;P75 (50% interval)</span>
 <span><i class="sw" style="background:#fbbf24"></i>P50 median (most likely)</span>
 <span><i class="sw" style="background:#e2e8f0"></i>History</span>
 <span><i class="sw" style="background:#fb7185"></i>Goal</span></div></div>
<div class="note" id="assumptions"><b>Assumptions</b>: <span id="asmp"></span></div>
<div class="note">The fan shows the probability of where the metric lands, not a single deterministic trajectory. "Goal, stable" requires the median to reach the goal; "any single reading" also counts measurement noise. Read every number together with these assumptions.</div>
</div>
<script>
const D=__DATA__,S=D.stats;
s50.textContent=S.final_p50;
ss.textContent=S.p_goal_sticky+'%';
sn.textContent=S.p_goal_noisy+'%';
sr.textContent=S.p_reclaim+'%';
sb.textContent=S.final_p10+' – '+S.final_p90;
// Assumptions block (honesty rule: never a black-box chart)
const A=D.assumptions||{},ap=[];
if(A.metric)ap.push('metric = '+A.metric);
if(A.calibrated)ap.push('calibrated '+A.calibrated);
if(A.notes)ap.push(A.notes);
document.getElementById('asmp').textContent=ap.length?ap.join(' · '):'no calibration metadata supplied';
const F=D.forecast,cy=a=>`rgba(56,189,248,${a})`;
const baseMs=new Date(D.base_iso).getTime();
const day=(v)=>new Date(baseMs+v*864e5);
// y-axis bounds derived from data + reference lines
const ys=[];
for(const p of D.hist)ys.push(p.y);
for(const q of ['p10','p25','p50','p75','p90'])for(const pt of F[q])ys.push(pt.y);
ys.push(D.refs.goal,D.refs.prior_peak);
const yMin=Math.floor(Math.min(...ys)-2),yMax=Math.ceil(Math.max(...ys)+2);
// self-drawn reference lines + milestone markers (replaces the annotation plugin)
const refPlugin={id:'refs',afterDatasetsDraw(ch){const{ctx,scales:{x,y}}=ch;ctx.save();
 const hline=(val,col,txt)=>{const py=y.getPixelForValue(val);ctx.strokeStyle=col;ctx.lineWidth=1.3;ctx.setLineDash([6,4]);
  ctx.beginPath();ctx.moveTo(x.left,py);ctx.lineTo(x.right,py);ctx.stroke();ctx.setLineDash([]);
  ctx.fillStyle=col;ctx.font='11px sans-serif';ctx.fillText(txt,x.left+4,py-4);};
 hline(D.refs.goal,'#fb7185','Goal '+D.refs.goal); hline(D.refs.prior_peak,'#64748b','Prior peak '+D.refs.prior_peak);
 const tx=x.getPixelForValue(D.refs.today_x);ctx.strokeStyle='#475569';ctx.setLineDash([3,3]);
 ctx.beginPath();ctx.moveTo(tx,y.top);ctx.lineTo(tx,y.bottom);ctx.stroke();ctx.setLineDash([]);
 ctx.fillStyle='#94a3b8';ctx.fillText('Today',tx+3,y.top+12);
 (D.annot||[]).forEach(a=>{const px=x.getPixelForValue(a.x),py=y.getPixelForValue(a.y);
  ctx.fillStyle='#fbbf24';ctx.beginPath();ctx.arc(px,py,3,0,7);ctx.fill();
  ctx.fillStyle='#cbd5e1';ctx.font='10px sans-serif';
  ctx.fillText(a.t, Math.min(px+5, x.right-90), py-6);});
 ctx.restore();}};
new Chart(c,{type:'line',data:{datasets:[
 {label:'p10',data:F.p10,borderColor:'transparent',pointRadius:0,fill:false},
 {label:'P10–P90',data:F.p90,borderColor:'transparent',pointRadius:0,backgroundColor:cy(.14),fill:'-1'},
 {label:'p25',data:F.p25,borderColor:'transparent',pointRadius:0,fill:false},
 {label:'P25–P75',data:F.p75,borderColor:'transparent',pointRadius:0,backgroundColor:cy(.32),fill:'-1'},
 {label:'P50 median',data:F.p50,borderColor:'#fbbf24',borderWidth:2.5,pointRadius:0,tension:.15},
 {label:'History',data:D.hist,borderColor:'#e2e8f0',borderWidth:2,pointRadius:2,pointBackgroundColor:'#e2e8f0',tension:.1},
]},options:{responsive:true,parsing:false,interaction:{mode:'index',intersect:false},
 scales:{x:{type:'linear',min:0,max:D.refs.xmax,grid:{color:'#1b2740'},
   ticks:{color:'#94a3b8',maxTicksLimit:10,callback:v=>{const d=day(v);
     return (d.getUTCFullYear()%100)+'/'+String(d.getUTCMonth()+1).padStart(2,'0');}}},
  y:{min:yMin,max:yMax,grid:{color:'#1b2740'},ticks:{color:'#94a3b8'},
     title:{display:true,text:D.refs.metric,color:'#94a3b8'}}},
 plugins:{legend:{display:false},
  tooltip:{filter:t=>['P50 median','History','P10–P90','P25–P75'].includes(t.dataset.label),
   callbacks:{title:i=>day(i[0].parsed.x).toISOString().slice(0,10)}}}},
 plugins:[refPlugin]});
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())
