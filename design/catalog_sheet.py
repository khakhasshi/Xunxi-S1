# SPDX-License-Identifier: MIT
"""Build the S1 component selection workbook from the CSV and numerical fit report.

Requires XlsxWriter. No external CAD geometry, vendor drawings or macros are
embedded in the workbook. Web links go to the provider named on the row.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from urllib.parse import quote

import xlsxwriter

ROOT=Path(__file__).resolve().parents[1]
DIR=ROOT/'工程资料'/'标准件'
FIT=DIR/'S1_fit.json'
DATE='2026-12-16'
NAVY='#112A3A'; TEAL='#006F73'; ORANGE='#BE4A14'; STEEL='#445D70'
LIGHT='#F0F5F7'; PALE='#E0F3F0'; PAPER='#FFFFFF'; INPUT='#FFF2CC'
GRADES={'A':('名义空间可容','#DDF2E9'),'B':('需改接口','#FFF0D4'),
        'C':('需改布局','#FDE0DA'),'D':('备选或排除','#E4E7EE'),'V':('仅台架','#E9E2FA')}
TABS=['选型导航','首轮试样','候选明细','模型复核','原件对照']


def records(fit_path=FIT):
    with (DIR/'S1_候选标准件.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    with (ROOT/'工程资料'/'S1_BOM.csv').open(encoding='utf-8-sig',newline='') as f:
        bom={r['功能件号']:r for r in csv.DictReader(f)}
    cross={n:[] for n in bom}
    for row in rows:
        for code in row['对应RevA件号'].split('/'):
            cross[code].append(row['编号'])
        assert row['适配级'] in GRADES and row['产品或订购页'].startswith('https://')
        assert bool(row['币种'])==bool(row['每包装参考价']) and int(row['每包装量'])>0
    assert len({r['编号'] for r in rows})==len(rows)
    fit=json.loads(fit_path.read_text(encoding='utf8'))
    assert {r['本地STEP名'] for r in rows if r['本地STEP名']}==set(fit['parts'])
    return rows,bom,cross,fit


def main(fit_path=FIT):
    rows,bom,cross,fit=records(fit_path)
    sample=[r for r in rows if r['行动']=='首轮小样']
    count=len(rows); nfit=len(fit['parts']); linked=sum(bool(v) for v in cross.values())
    wb=xlsxwriter.Workbook(DIR/'S1_标准件选型与询价.xlsx',{'strings_to_urls':False})
    wb.set_properties({'title':'寻息 S1 | 标准件选型与样件询价','author':'Xunxi S1',
                       'comments':'基准 Rev A；价格非供应承诺。引用来源见各行。'})
    def style(bg=PAPER,fg=NAVY,size=10,bold=False,align='left',**opts):
        return wb.add_format({'font_name':'Microsoft YaHei','font_size':size,'font_color':fg,
             'bg_color':bg,'align':align,'valign':'vcenter','bold':bold,'text_wrap':True,
             'indent':0 if align=='center' else 1,**opts})

    title=style(NAVY,PAPER,16,True); note=style(PALE,TEAL,10)
    head=style(TEAL,PAPER,10,True,'center'); group=style(NAVY,PAPER,11,True)
    link=style('#ECF5FA','#005783',10,False,'center',underline=1)
    body=[style(PAPER),style(LIGHT)]; mid=[style(PAPER,align='center'),style(LIGHT,align='center')]
    strong=[style(PAPER,TEAL,10,True),style(LIGHT,TEAL,10,True)]
    levels={c:style(col,NAVY,10,True,'center') for c,(_,col) in GRADES.items()}
    price_format='#,##0.00;[Red](#,##0.00);0.00'
    currency=style(PALE,TEAL,10,True,'center',num_format=price_format)
    edit=style(INPUT,'#18529A',10,True,'center')
    editprice=style(INPUT,'#18529A',10,True,'center',num_format=price_format)
    bands=style('#FCEADB',ORANGE,10,True)
    tabs=[wb.add_worksheet(n) for n in TABS]

    def setup(i,text,detail,widths,headers=None,freeze=0,amount=0,zoom=85):
        s=tabs[i];s.hide_gridlines(2);s.set_zoom(zoom)
        s.set_tab_color([NAVY,'#E58B35',TEAL,'#368EA9','#82939B'][i]);s.set_landscape()
        s.set_paper(8);s.fit_to_pages(1,0);s.set_margins(.3,.3,.45,.45);s.repeat_rows(0,2)
        s.set_footer('&LXUNXI S1    /    Rev A   ·   '+DATE+'&R&P / &N')
        for j,w in enumerate(widths):s.set_column(j,j,w)
        s.merge_range(0,0,0,len(widths)-1,'S1    /    '+text,title);s.set_row(0,38)
        s.merge_range(1,0,1,len(widths)-1,detail,note);s.set_row(1,35)
        if headers:
            s.set_row(2,32);s.write_row(2,0,headers,head)
            s.freeze_panes(3,freeze)
            if amount:s.autofilter(2,0,2+amount,len(headers)-1)
        return s

    def url(s,i,j,address,caption):
        if address:
            safe=quote(address,safe=':/?#[]@!$&()*+;=%._~-')
            s.write_url(i,j,safe,link,caption)
        else:s.write(i,j,'—',mid[i%2])

    def jump(s,i,j,num,target):
        s.write_url(i,j,f"internal:'{TABS[num]}'!A1",link,target)

    s=setup(0,'寻息 · 标准件选型与试装',
            f'Rev A  /  v0.1.0     ·     资料核对 {DATE}     ·     长度 mm     ·     目录选型与三维初筛，尚未下单或完成样机试验。',
            [20,18,20,18,20,18,20,18],zoom=95)
    s.set_row(3,38)
    for k,(n,b) in enumerate([(count,'候选规格'),(len(sample),'首轮试样'),(nfit,'原厂 STEP'),(linked,'关联原件号')]):
        s.merge_range(3,k*2,3,k*2+1,f'{n}    {b}',style(LIGHT,TEAL,14,True,'center'))
    s.set_row(5,26);s.merge_range(5,0,5,7,'01    从哪张表开始',group)
    for idx,desc in enumerate(['先看 12 项轮驱、轴系、紧固与图像台架用件。黄色格可改数量或录入到手报价，币种分开，不混加。',
                            '按「行动」筛先询图、二期或备选。蓝色链接指向原厂、型号页或正规渠道；取样量不等于整机订单量。',
                            '13 个厂家文件的包络、原位干涉和改排结果。固定结构中的相交位置须在样机图中解决。',
                            '将 125 个 Rev A 功能号追溯到 P 编号。没有映射的零件仍需定制或继续选型。'],1):
        i=idx+5;s.set_row(i,31);jump(s,i,0,idx,TABS[idx]+'   ›');s.merge_range(i,1,i,7,desc,body[i%2])
    s.set_row(11,26);s.merge_range(11,0,11,7,'02    先处理四个接口',group)
    points=[('关节  P01','WHJ03 法兰 Ø44，总长约 49.36，超出驱动位 12.76。Ø4 通孔不兼容 Ø15.98 贯穿轴。先询单台与输出法兰图。'),
            ('轮驱  P04','3042 按原平面装会撞 K05；上移 5 后净距 0.57，但齿轮盒和浮块都要改。先做一组独立驱动试架。'),
            ('采气  P20–23','双阀分置、泵转向后，四个本体试放无相交。阀座、减振、软管和接线另留空间；先询带负载流量与反向水压。'),
            ('尾缆  P39–40','M10 穿舱件需 Ø10.2 刚性孔和约 45 总长。Ø7.5 短缆可试密封；整机供电和机械卸力须另核。')]
    for i,(key,desc) in enumerate(points,12):
        s.set_row(i,36);s.write(i,0,key,strong[i%2]);s.merge_range(i,1,i,7,desc,body[i%2])
    s.merge_range(17,0,17,7,'03    适配级由尺寸与接口判断；不代表整机水密认证或量产批准',group);s.set_row(17,26)
    meanings=['本体几何或封装可容；安装公差、焊接和电气性能待确认。','需改孔、板、转接、管路或紧固结构。',
              '已知原位冲突或重大结构差异，先改布局。','备选、对照或排除件；不与对应主方案叠加。','外部台架或参考仪器；不计入整机内装数量。']
    for i,((letter,(label,_)),meaning) in enumerate(zip(GRADES.items(),meanings),18):
        s.set_row(i,24);s.merge_range(i,0,i,1,letter+'    '+label,levels[letter]);s.merge_range(i,2,i,7,meaning,body[i%2])
    s.merge_range(24,0,24,7,'采购价格按查询页的销售单位记录；未报价、运费、税费与汇率均不估填。部分型号为配置件，应按最终图纸询价。',bands);s.set_row(24,34)

    headers=['编号','样件 / 用途','厂牌及订货号','规格页','样数','单位','每包量','包数','币种','网页价/包','原币小计','到手价/包 ¥','到手小计 ¥','打样条件 / 需确认']
    s=setup(1,'首轮试样 · 询价工作表','黄色格可改。样数是目标件数，包数自动向上取整；人民币到手价请按本表每包装量折算录入，空白表示未询到。仅用于首轮台架及材料试片。',
            [9,20,30,11,8,7,9,8,8,13,13,15,15,51],headers,3,len(sample),80)
    for i,row in enumerate(sample,3):
        j=i+1;strip=i%2;s.set_row(i,69)
        n=int(row['建议样数']);pack=int(row['每包装量']);npack=math.ceil(n/pack)
        s.write(i,0,row['编号'],mid[strip]);s.write(i,1,row['采购品名'],strong[strip]);s.write(i,2,row['品牌或渠道']+'\n'+row['订货号或配置'],body[strip])
        url(s,i,3,row['产品或订购页'],'查规格');s.write(i,4,n,edit);s.write(i,5,row['单位'],mid[strip]);s.write(i,6,pack,mid[strip])
        s.write_formula(i,7,f'=ROUNDUP(E{j}/G{j},0)',mid[strip],npack)
        s.write(i,8,row['币种'] or '—',mid[strip]);value=row['每包装参考价']
        if value:s.write_number(i,9,float(value),currency)
        else:s.write_blank(i,9,None,body[strip])
        s.write_formula(i,10,f'=IF(ISNUMBER(J{j}),J{j}*H{j},"")',currency,npack*float(value) if value else '')
        s.write_blank(i,11,None,editprice);s.write_formula(i,12,f'=IF(ISNUMBER(L{j}),L{j}*H{j},"")',currency,'')
        s.write(i,13,row['装配判断与采购条件'],body[strip])
    end=3+len(sample)
    for col,kind in [(4,'integer'),(11,'decimal')]:
        s.data_validation(3,col,end-1,col,{'validate':kind,'criteria':'>=','value':0})
    for i,c in enumerate(['USD','EUR'],end+1):
        amount=sum(float(r['每包装参考价'])*math.ceil(int(r['建议样数'])/int(r['每包装量'])) for r in sample if r['币种']==c)
        s.merge_range(i,0,i,8,'有公开标价的样件小计 · '+c+'（未覆盖缺价项）',strong[0]);s.set_row(i,25)
        s.write(i,9,c,mid[0]);s.write_formula(i,10,f'=SUMIF(I4:I{end},"{c}",K4:K{end})',currency,amount)
    i=end+1
    s.write(i,11,'已填报价合计',body[0]);s.write_formula(i,12,f'=IF(COUNT(L4:L{end})=0,"",SUM(M4:M{end}))',currency,'')
    s.write(i+1,11,'缺人民币报价',body[0]);s.write_formula(i+1,12,f'=COUNTIFS(E4:E{end},">0",L4:L{end},"")',mid[1],len(sample))
    s.merge_range(end+4,0,end+4,13,'独立询价：关节、泵、双阀与气室请在「候选明细」按「先询图」筛选。上列金额不包含它们，不能用来估整机总价。',bands);s.set_row(end+4,34)

    cols=['编号','系统','采购品名','订货号或配置','品牌或渠道','对应RevA件号','适配级','行动','整机基数','单位','建议样数','每包装量','币种','每包装参考价','产品或订购页','图纸或交叉依据','厂家规格或模型包络','装配判断与采购条件','本地STEP名']
    s=setup(2,'候选明细 · 型号、链接、数量和边界','整机基数指保留 Rev A 功能时的理论用量，0 表示不叠加，空白表示待实测定长或下料。建议样数只在对应的行动阶段使用。厂商 STEP 与数据表有差异时按指定交付版图纸复核。',
            [9,12,22,30,20,18,10,14,11,8,11,11,9,14,12,13,48,56,22],cols,4,count,76)
    for i,row in enumerate(rows,3):
        s.set_row(i,76);strip=i%2
        for j,key in enumerate(cols):
            a=row[key]
            if j in (14,15):url(s,i,j,a,'查产品' if j==14 else '看依据')
            elif j==6:s.write(i,j,a,levels[a])
            elif j in (8,10,11,13):
                if a:s.write_number(i,j,float(a),currency if j==13 else mid[strip])
                else:s.write(i,j,'待定' if j==8 else '询价',mid[strip])
            else:s.write(i,j,a,strong[strip] if j in (2,3) else mid[strip] if j in (0,1,6,7,9,12) else body[strip])

    s=setup(3,'原厂 STEP 复核 · 本机 FreeCAD 26.3',
            'X/Y/Z 是原厂文件原坐标下的最小轴对齐包围盒边长，单位 mm；不是尺寸公差。供应商模型可能包含插头或引线，系列模型不等于订货版本。',
            [10,34,15,15,15,10,32,16,35],['编号','型号 / 系列','X','Y','Z','实体数','原厂文件简称','参考','读取说明'],2,nfit,90)
    by_step={r['本地STEP名']:r for r in rows if r['本地STEP名']}
    size_fmt=style(LIGHT,TEAL,10,True,'center',num_format='0.000')
    for i,(name,item) in enumerate(fit['parts'].items(),3):
        r=by_step[name];s.set_row(i,35);s.write(i,0,r['编号'],mid[i%2]);s.write(i,1,item['label'],body[i%2]);s.write_row(i,2,item['xyz_mm'],size_fmt)
        s.write(i,5,item['solids'],mid[i%2]);s.write(i,6,name+'.step',body[i%2]);url(s,i,7,r['图纸或交叉依据'],'原厂资料')
        detail={'BR_Bar02_R2':'含长引线；刚体约 16×32×16', 'RM_WHJ03':'法兰 Ø44，输出端 Ø33', 'Pololu_3042':'含轴和端子，安装面后 26.2', 'Pololu_5219':'含轴和侧向插座，安装面后 32', 'LEE_LFN_Flange':'系列模型总长含密封件及端针'}.get(name,'FreeCAD 导入有效')
        s.write(i,8,detail,body[i%2])
    pos=nfit+4;s.merge_range(pos,0,pos,8,'试放相交项  /  括号内为模型重合体积 mm³，不代表需切除的尺寸。未列出接触、公差、运动或软管。',group);s.set_row(pos,28)
    captions={
        'WHJ03_replace_D02_D03':'WHJ03 仅替换 D02/D03',
        '3042_replace_K03_K04':'3042 原安装面', '5219_replace_K03_K04':'5219 原安装面',
        '3042_raise_5':'3042 上移 5', '4036_replace_positive_K10_K11':'4036 仅替换正 Y 侧控制板',
        'NMP03S_at_G07':'KNF 原 G07 中心', 'LFN_at_G04':'LFN 原 G04 中心',
        'new_air_GSS_approx':'改排 · 气室近似体', 'new_air_Pump':'改排 · NMP 03 S',
        'new_air_Inlet':'改排 · 进气阀', 'new_air_Outlet':'改排 · 排气阀'}
    for i,(case,cap) in enumerate(captions.items(),pos+1):
        items=fit['intersections_mm3'][case]
        s.set_row(i,27);s.merge_range(i,0,i,1,cap,body[i%2]);s.merge_range(i,2,i,8,'  ·  '.join(f'{c} ({v:g})' for c,v in items.items()) if items else '本次静态试放未检出正体积相交',bands if items else note)
    i+=2;s.set_row(i,36);s.merge_range(i,0,i,8,'双阀、泵和气室只比较本体，最小件间距 '+str(min(fit['air_gaps_mm'].values()))+' mm；未计完整板卡、进排气歧管、软管、引脚接线及固定件。',note)

    s=setup(4,'原件对照 · 按 Rev A 件号反查','一行可有多个候选，但不应全部采购。原 BOM 的数量是设计分组数，实际采购按配套方式、安装尺寸和包装重新计算。',
            [14,26,12,30,63,48],['功能件号','原组件名称','原数量','候选编号','使用位置','原模型说明'],2,len(bom),86)
    for i,(n,r) in enumerate(bom.items(),3):
        s.set_row(i,42);s.write(i,0,n,mid[i%2]);s.write(i,1,r['组件名称'],strong[i%2]);s.write_number(i,2,int(r['整机数量（件/组）']),mid[i%2])
        s.write(i,3,' / '.join(cross[n]) or '暂无对应',note if cross[n] else body[i%2]);s.write(i,4,r['使用位置'],body[i%2]);s.write(i,5,r['材料 / 说明'],body[i%2])
    wb.close()
    print(f'{count} candidates, {len(sample)} sample lines, {nfit} supplier models, {linked}/{len(bom)} BOM IDs mapped')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--fit',type=Path,default=FIT,help='Numerical report from catalog_fit.py')
    main(cli.parse_args().fit)
