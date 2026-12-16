# SPDX-License-Identifier: MIT
"""First moment of the moving side — explicit hypotheses, not scale readings."""
from math import radians,sin,cos
import csv,json
from .common import OUT
from .layout import make

MASS={
    'G20':(6,'LFN 系列质量上界'), 'G21':(6,'LFN 系列质量上界'),
    'G30':(5,'SprintIR-R 图纸约值'), 'G34':(10.8,'NMP 03 KPDC-S 规格'),
    'A16':(14,'Bar02 规格，按全部重量在安装位计算'),
    'I16':(.9,'Lepton 3.5 机芯，不含插座'),
    'E15':(10,'Zero 2 W 含 E16 占位'), 'E16':(0,'并入 E15'),
    'J11':(0,'同轴输出端质量未知；静态重力臂取零，未计转动惯量'),
}


def hypothesis(part):
    key=part.code
    if key in MASS:return MASS[key]
    if key in ('J21','J23','J24','G35','A17','G44','G45','V01','I01'):
        rho=2.70
    elif key in ('G22','G23','G40'):rho=1.30
    elif key=='I04':rho=5.32
    elif key=='V04':rho=2.5
    elif key in ('E11','H31','G32','G41'):rho=1.85
    elif part.colour in ('steel','gold') or key in ('H43','H27'):rho=7.85
    elif part.colour in ('rubber','tread','hose','orange'):rho=1.18
    elif part.colour in ('alloy','titan','ir'):rho=2.70
    else:rho=1.15
    return part.shape.Volume*rho/1000,f'按实体体积 × 假定密度 {rho:.2f} g/cm³'


def estimate():
    parts,_=make(False)
    rows=[]
    for p in parts:
        if p.group not in ('Head','HeadLid','Electronics'):continue
        solids=p.shape.Solids
        vol=sum(q.Volume for q in solids)
        def coord(n):return sum(q.Volume*q.CenterOfMass[n] for q in solids)/vol
        mass,why=hypothesis(p)
        rows.append((p.code,p.label,round(mass,4),round(coord(0),4),round(coord(2),4),why))
    rows.append(('E99','余量 · 线束、胶与接插件',45.,-105.,6.,'假设；称重后替换'))
    total=sum(r[2] for r in rows)
    cx=sum(r[2]*r[3] for r in rows)/total;cz=sum(r[2]*r[4] for r in rows)/total
    def tau(a):return -9.81*total*(cx*cos(radians(a))+cz*sin(radians(a)))/1e6
    moments=[tau(a/10) for a in range(281)]
    peak=max(moments)
    rv=dict(moving_budget_g=round(total,2),x_mm=round(cx,3),z_mm=round(cz,3),horizontal_Nm=round(tau(0),4),
            at_28_Nm=round(tau(28),4),peak_Nm=round(peak,4),peak_deg=moments.index(peak)/10,
            twice_static_Nm=round(2*peak,4),assumptions='No rotor mass, drag, acceleration, impact or thermal derating.')
    OUT.mkdir(exist_ok=True)
    with (OUT/'B1_头部力矩假设.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n');out.writerow(['特征号','项目','假定质量_g','X_mm','Z_mm','依据']);out.writerows(rows)
    (OUT/'loads.json').write_text(json.dumps(rv,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(rv)
