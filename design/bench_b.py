# SPDX-License-Identifier: MIT
"""Editable B1 receiving, fit and bench log. Run with ordinary Python + XlsxWriter."""
import csv,json
from pathlib import Path
from urllib.parse import quote
import xlsxwriter

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'RevB'
REFERENCE=ROOT/'工程资料'/'标准件'/'S1_候选标准件.csv'
NAVY='#112B3B';TEAL='#007A7D';LIGHT='#EDF4F5';ACCENT='#9A4712'

# B1-specific reference list. Quantities are not copied from the long chain.
PICKS=[
 ('P01',1,'J10 + J11','C01 / C02 先对孔；两特征只用一台驱动。询 24 V 连续保持与热降额。'),
 ('B-P43',1,'J19','对侧浮动支点。8×16×5，检查找正后的空载电流与轴向间隙。'),
 ('P04',1,'K11 + K12','同一 3042。改为 +Y 横置；先确认 D 轴插入长度与固定螺钉。'),
 ('P06',1,'K38','裸板尺寸核型；只接独立 12 V 轮驱支路。'),
 ('P08',1,'K21','轴料需磨至 64.4 并钻 3 个横销孔；先向厂家确认热处理与加工顺序。'),
 ('P09',2,'K26','外侧轴承。先用 C04 上排测配合，再定正式座孔。'),
 ('P10',2,'K27','内侧轴封。试片尺寸和静密封不能代替转动检漏。'),
 ('P16',2,'H27','鼻板试制位置；不可当作 K14 薄头螺钉。'),
 ('P20',1,'G30 / G31','流通型 0–5%，两个接嘴朝同端。订货前核定接嘴、引脚与批次。'),
 ('P21',1,'G34','3 V S 型；必须在实物确认进排气箭头。'),
 ('P22',2,'G20 / G21','独立进、排气。厂家图核实阀垫预压、接嘴、允许反压及持续功耗。'),
 ('P23',2,'仅外部台架','可选：单联阀座只供台架，装舱用 G22/G23 两件，不要重复计入。'),
 ('P28',1,'G42','感湿面朝向折返气道，先测温漂。'),
 ('P29',1,'G42','干气补偿，避免和 Bar02 的 0x76 地址冲突。'),
 ('P30',1,'I16','带镜头热像机芯，先实测入瞳、镜窗视场和辐射误差。'),
 ('P31',1,'I17','按交付器件焊盘确定接口板。'),
 ('P32',1,'V16','定焦可见光，先测 H25 补光效果及排线占用。'),
 ('P33',2,'A03','两侧拾音板，原位仍为封装占位；先测停泵前后噪声。'),
 ('P35',1,'A16','R2 核型，交付版复测对边、对角及出线；先做 C05。'),
 ('P36',1,'E17','IMU 预留区，漏水输入为另一电路。'),
 ('P37',1,'E15/E16','图像链路台架板；接口、电源与散热未实装。'),
 ('P38',1,'A16 线端','核对传感器已带的线端，可能只需板座。'),
 ('P41',None,'H42 / K34','同材质试压后重选两处密封垫。'),
 ('P42',None,'K36 / WF01','按材料密度及机加工余量下料；水鞍可拆。')]


def make():
    with REFERENCE.open(encoding='utf-8-sig') as fp:catalog={row['编号']:row for row in csv.DictReader(fp)}
    catalog['B-P43']={'品牌或渠道':'NMB / MinebeaMitsumi','订货号或配置':'DDL-1680HH',
       '产品或订购页':'https://product.minebeamitsumi.com/en/product/category/bearing/miniature_small/parts/DDL1680HH.html'}
    stats=json.loads((OUT/'checks.json').read_text(encoding='utf8'))
    loads=json.loads((OUT/'loads.json').read_text(encoding='utf8'))
    wb=xlsxwriter.Workbook(OUT/'B1_收货与台架记录.xlsx',{'strings_to_urls':False})
    wb.set_properties({'title':'寻息 S1 / B1 · 台架样件与实测记录','author':'Xunxi S1 contributors'})
    def fmt(bg='#FFFFFF',color=NAVY,bold=False,size=10,align='center',**kw):
        return wb.add_format(dict(font_name='Microsoft YaHei',font_size=size,bold=bold,font_color=color,
            bg_color=bg,align=align,valign='vcenter',text_wrap=True,indent=int(align=='left'),**kw))
    title=fmt(NAVY,'#FFFFFF',True,16,'left');desc=fmt('#E2F4F2',TEAL,False,10,'left')
    head=fmt(TEAL,'#FFFFFF',True);ref=fmt(LIGHT,TEAL,True);text=fmt(LIGHT,NAVY,False,10,'left')
    edit=fmt('#FFF2C8','#1F4C85');num=fmt('#DCEDEF',TEAL,True,num_format='0.000')
    url=fmt('#E8F1FE','#175591',True,underline=1);note=fmt('#FEE9DE',ACCENT,False,10,'left')

    def table(name,intro,headers,widths,n,freeze=1,lines=36):
        ws=wb.add_worksheet(name);ws.set_landscape();ws.set_paper(8);ws.fit_to_pages(1,0);ws.repeat_rows(0,2)
        ws.set_tab_color(TEAL);ws.set_zoom(85);ws.hide_gridlines(2);ws.set_footer('&LXUNXI   /   B1   ·   台架记录&R&P / &N')
        for i,w in enumerate(widths):ws.set_column(i,i,w)
        ws.merge_range(0,0,0,len(widths)-1,'S1   /   B1      +      '+name,title);ws.set_row(0,36)
        ws.merge_range(1,0,1,len(widths)-1,intro,desc);ws.set_row(1,39);ws.set_row(2,35)
        ws.write_row(2,0,headers,head);ws.freeze_panes(3,freeze);ws.autofilter(2,0,n+2,len(headers)-1)
        for i in range(3,n+3):
            ws.set_row(i,lines)
            for j in range(len(widths)):ws.write_blank(i,j,None,edit)
        return ws

    s=table('收货与变更','黄色格录入实物数据。本表只列 B1 主要选型件，用量为单台试制，含另注的外部工具。专制件与紧固件见装配明细；不可照搬 Rev A 整机数量。',
         ['编号','部位','品牌','订货或配置','样件量','资料','收货批号','实收数','确认与变更说明','实物记录'],[12,18,21,33,10,12,17,10,52,26],len(PICKS),2,53)
    for row,(code,count,station,info) in enumerate(PICKS,3):
        item=catalog[code];s.write(row,0,code,ref);s.write(row,1,station,ref);s.write(row,2,item['品牌或渠道'],text)
        s.write(row,3,item['订货号或配置'],text);s.write(row,4,count or '按板材',ref)
        s.write_url(row,5,quote(item['产品或订购页'],safe=':/?&=.%+-_'),url,'规格页');s.write(row,8,info,text)
    s.merge_range(len(PICKS)+4,0,len(PICKS)+4,9,'已取消：P07 伞齿轮、原贯穿关节轴和直角齿轮箱。另询 K18–K20 三个专制齿轮、肩销、止推件和长螺钉。',note)
    s.set_row(len(PICKS)+4,31)

    checks=[('C01','法兰中孔',36.6),('C01','法兰孔距圆',39.6),('C01','5 个通孔',2.4),
            ('C02','6 孔分布圆',28.6),('C02','6 个通孔',2.26),('C03','输入–惰轮中心距',11.55),
            ('C03','惰轮–输出中心距',13.55),('C03','电机安装孔距',9),('C03','D 轴台阶让位',4.4)]
    for name in ('上排深 3 / 轴承','下排深 2 / 轴封'):
        for i,d in enumerate([7.95,8.,8.05],1):checks.append(('C04',f'{name} · {i} 点',d))
    checks.extend([('C05','压力井通孔',10.2),('C05','压力井沉台',22.4),('C05','压力井沉深',10.4),('C05','剩余平面厚度',5.6)])
    s=table('试片尺寸','记录同一方向至少两次的实测。差值为均值减名义值；不自动给出合格结论。C04 的孔径梯度用于选择工艺，实际以供应商安装图为准。',
            ['试片','测量项目','名义 mm','测值 1','测值 2','测值 3','均值','差值','量具 / 材料 / 批次','压入或装配观察'],[10,32,12,12,12,12,13,13,28,45],len(checks),3)
    for i,(code,label,nominal) in enumerate(checks,3):
        j=i+1;s.write_row(i,0,[code,label,nominal],ref)
        s.write_formula(i,6,f'=IF(COUNT(D{j}:F{j})>=2,AVERAGE(D{j}:F{j}),"")',num,'')
        s.write_formula(i,7,f'=IF(ISNUMBER(G{j}),G{j}-C{j},"")',num,'')

    s=table('抬首与回线',f'CAD 估算：{loads["moving_budget_g"]:.1f} g，水平力臂 {abs(loads["x_mm"]):.2f} mm，静态 {loads["horizontal_Nm"]:.3f} N·m。实测列用台秤、重心试验与量角器填写；力臂取当前角度下至重力线的水平距离。',
           ['设定 °','实测 °','实测质量 g','实测力臂 mm','静矩 N·m','理论滑移 mm','实测滑移 mm','鼻高参考 mm\n相对轮底','实测鼻高 mm','壳温 °C','保持电流 A','线束 / 摩擦 / 回差'],[10,11,15,15,14,15,15,17,16,12,15,34],15)
    for i,angle in enumerate([0,7,14,21,28]*3,3):
        import math
        j=i+1;s.write(i,0,angle,ref)
        s.write_formula(i,4,f'=IF(COUNT(C{j}:D{j})=2,C{j}*9.81*D{j}/1E6,"")',num,'')
        s.write_formula(i,5,f'=26*RADIANS(A{j})',num,26*math.radians(angle))
        s.write_formula(i,7,f'=43+192*SIN(RADIANS(A{j}))',num,43+192*math.sin(math.radians(angle)))

    s=table('轮驱与载荷','输入转速是 3042 减速箱输出轴转速。转速比按绝对值计算；轮缘线速按 Ø32，忽略滑移。用外置测速，3042 本身不带编码器。',
            ['试次','供电 V','输入 rpm','轮轴 rpm','理论轮速 rpm','转速差 rpm','轮缘 m/s','电流 A','加载力 N','运行 s','壳温 °C','卡阻、异常或止退记录'],[10,11,13,13,16,16,13,12,13,12,13,42],12)
    for i in range(3,15):
        j=i+1;s.write(i,0,i-2,ref)
        s.write_formula(i,4,f'=IF(ISNUMBER(C{j}),ABS(C{j})*18/26,"")',num,'')
        s.write_formula(i,5,f'=IF(COUNT(C{j}:D{j})=2,ABS(D{j})-E{j},"")',num,'')
        s.write_formula(i,6,f'=IF(ISNUMBER(D{j}),ABS(D{j})*PI()*0.032/60,"")',num,'')

    s=table('气路响应',f'管内几何体积约 {stats["air"]["four_lines_ml"]:.4f} mL，仅含四条弯管。V 须填整条有效容积；5V/Q 是换气参考，不代替实测 T90 或探测结论。分别记录装膜、拆膜及静听时的状态。',
            ['试次','配置与工况','环境 °C','湿度 %RH','V 整路 mL','流量 L/min','5V/Q 秒','基线 ppm','参考源 ppm','实测 T90 秒','恢复 秒','压差 kPa','气嘴、噪声或残液记录'],[10,20,12,12,13,14,13,13,14,14,12,12,36],12)
    for i in range(3,15):
        j=i+1;s.write(i,0,i-2,ref)
        s.write_formula(i,6,f'=IF(AND(ISNUMBER(E{j}),F{j}>0),0.3*E{j}/F{j},"")',num,'')
    s=table('无源检漏','先在独立试片上确认安装工艺。此表记录无源试验条件与现象，不给出额定压力、水深或 IP 等级；尤其注意跨轴线束与阀座螺孔。',
            ['部位','批次','介质','温度 °C','初始压差 kPa','结束压差 kPa','时长 min','循环次数','渗漏位置或读数','纠正措施及复测'],[30,15,14,12,18,18,15,14,32,34],10)
    for i,name in enumerate(['C04 轴封试片','C05 压力座','G22 入口座','G23 出口座','H42 舱缝','K27 轮轴套件','K34 背甲垫','H40 两处座底孔','J41–44 穿舱样件','完整空壳'],3):s.write(i,0,name,ref)
    wb.close()


if __name__=='__main__':make()
