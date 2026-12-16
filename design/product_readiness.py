# SPDX-License-Identifier: MIT
"""Working assessment of Xunxi S1 v0.2.0. Outputs a local project workbook."""
import ast
import json
import math
from collections import Counter
from pathlib import Path

import xlsxwriter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'dist' / 'S1-产品化' / 'S1_产品化缺口与验证计划.xlsx'
OUT.parent.mkdir(parents=True, exist_ok=True)
if OUT.exists():
    raise FileExistsError(f'Keep any filled-in records: {OUT}')
suite = json.loads((ROOT/'simulation/results/suite.json').read_text())
body = json.loads((ROOT/'simulation/model/cad.json').read_text())
model = ast.parse((ROOT/'simulation/model.py').read_text())
drive = {n.targets[0].id: ast.literal_eval(n.value) for n in model.body if isinstance(n, ast.Assign)
         and getattr(n.targets[0], 'id', '') in ('AXLE_TORQUE', 'ACTIVE_R')}
straight = suite['trials']['straight']
mass = straight['mass_kg']
g = straight['weight_n'] / mass
drives = len(body['drives'])
radius = drive['ACTIVE_R']
limit = drive['AXLE_TORQUE']
force = drives * limit / radius
foam_net = 14 * 116.5 * (1000 - 120) / 1e6

# Phase, deliverable, available evidence, next decision or test, role, dependencies, state.
gaps = [
 ('产品定义','救援任务与操作者','有地震废墟和积水探查方向。','与一线救援队走一遍布放、搜索、标记、回撤、清洁和再次出动；确认谁操作、谁读数、谁收缆。','产品 / 救援队','—','待定义'),
 ('产品定义','首版范围与验收工况','84 mm 是直列几何宽度；22° 辅助侧摆扫掠约 571 mm。','确定首版为干地、涉水还是可漂游；冻结入口、转弯、坡面、拖缆距离、工作时长、响应与回收要求。填写指标页。','产品 / 系统','01','待定义'),
 ('产品定义','系统接口与整机预算','Rev A 是整蛇；B1 是单关节台架，接口不同。','画出机身、探头、供电、数据、抗拉件、收放缆与地面站的连接图；分配质量、尺寸、功率、带宽、散热、浮力及成本。','系统工程','02','待设计'),
 ('产品定义','配套与目标成本','有 42 项候选、首轮样件和试装记录。','与用户确认一套设备的标准配置、现场人数和采购预算；列出主机、地面站、备用段、耗材、工具及维修费用。','产品 / 采购','01、02','待定义'),
 ('实物台架','可制造接口与试片','已有 5 件试片、数字装配和名义干涉检查。','用实际器件复核法兰、轮轴、轴承、密封、轮窝和接线空间；交付带公差的零件图、材料表和装配记录。','结构','03','待打样'),
 ('实物台架','电源与板卡','有候选电机和板卡外形；尚缺整机电源方案。','给出供电分区、峰值/持续电流、压降、保护、接地、连接器及线束表；做出供电和控制样板，在目标线长下记录末端电压与温升。','电气','03','待设计'),
 ('实物台架','承力尾缆和收放缆装置','现有缆线为候选件，未验证全长供电和动态弯折。','确定独立承力路径、尾端应力释放、卷盘与长度读数；测直线、转角、粗糙地面的去程和回收阻力、弯折寿命及接插件受力。','机电','03、06','待打样'),
 ('实物台架','单关节与主动轮实物','B1 数字装配已回读；机头水平重力矩估算约 0.625 N·m。','装成实体 B1。测抬首保持、轮对牵引与回驱阻力、齿隙、反向启动、密封摩擦、电流及热稳态。更新仿真参数。','机电 / 测试','05、06','待打样'),
 ('实物台架','低层控制与故障处理','有 Python 转矩控制器，缺样机固件和接口协议。','完成通信、零位标定、限位、限流、温度监控和日志；台架复现断链、断电、卡滞、单节掉线与重连，记录停机和恢复结果。','嵌入式','06、08','待开发'),
 ('实物台架','可见光、照明和拾音','有光机布局与候选器件。','装窗后测暗光、眩光、积尘、镜面结露下的成像；对比开泵、停泵、关节活动、静听时的可辨识声源。','感知','05、06','待实测'),
 ('实物台架','热像和气体采样','有双阀和气路几何，热像窗口为设计值。','测热像视场、窗口透过、漂移；用参考源测整条采气链的流量、延迟、残留、湿度干扰及进水后的恢复。分别记录误报和漏报。','感知 / 测试','05、06','待实测'),
 ('短蛇联调','3–5 节带缆短蛇','单关节 B1 无法代表整蛇。','做出含偏航、俯仰、主动轮、被动轮和真探头的短链。用可控附加载荷模拟后段负担，检查线束、关节干涉、联动和拆换。','结构 / 控制','05、07、08、09','待打样'),
 ('短蛇联调','无外部真值的行进控制','仿真直接使用质心坐标和机身方向。','用可获得的关节反馈、惯性、轮速或视觉信息做姿态估计。用外部测量作对照，验证前进、转弯、倒车和失去定位后的人工接管。','控制 / 定位','09、12','待开发'),
 ('短蛇联调','地面操作台与通信','有仿真查看器，缺实机操作端。','交付可携带供电箱、操控器及收放缆装置；同屏查看视频、姿态、张力、线长及故障，测试信号延迟、丢包、重连和记录导出。','地面端 / 电气','06、07、09、10','待开发'),
 ('短蛇联调','线索定位与交接','现有探头设计用于采集多种线索。','对已知坐标的参考目标盲测。输出入口编号、路线、相对位置及误差、时间、原始片段和复核备注。放缆长度不等于目标坐标。','定位 / 救援队','10、13、14','待联调'),
 ('短蛇联调','带缆通过和失效回收','13 组仿真都在无尾缆水平硬地上。','按最不利弯道、缆长和地面试验；测起步、持续牵引与阻力余量。实测正常倒退与断电回收，记录卡点、峰值张力及损伤。','测试 / 机电','07、12、14','待实测'),
 ('整蛇验证','整机工程版与装配','Rev A 长蛇仍有安装占位；B1 仅重做前端。','把已实测的驱动、板卡、密封和接头铺到全长；复核偏航段、俯仰段和末端，称量分段与整蛇，记录重心及最小弯曲空间。','系统 / 结构','08、12、16','待设计'),
 ('整蛇验证','模型校准与工况扩展','仿真通过步长检查，尚未对照样机。','把实测质量、转矩曲线、摩擦、尾缆拖力和估计误差加入模型；保留独立地面和负载作预测验证，报告误差与失效工况。','建模 / 测试','08、13、16、17','待实测'),
 ('整蛇验证','完整任务、耐久与维护','没有全长带缆现场记录。','在代表性碎石、粉尘、坡面和转角场地反复执行布放、搜索、交接和撤收。测关节与线束寿命、连续工作温升、清洁及更换单节后的恢复。','可靠性 / 救援队','15、16、17','待演练'),
 ('涉水验证','浮力与姿态可行性','浮力鞍只估算了增量，尚无实机排水量。','若保留漂游目标，在长蛇外形冻结前，用等质量密封样段测有效排水量并外推，随后实测整机带缆吃水、纵倾、侧倾及回正。','结构 / 水试','02、03','待实测'),
 ('涉水验证','静密封、动密封及进水响应','有密封座、采样阀和传感器布局。','先做单舱，再做转动关节和整机；按目标水深、时长和循环数测漏，验证泵阀联动、泄漏指示、停机、出水复检和采样恢复。','机电 / 水试','05、06、09、11','待实测'),
 ('涉水验证','浅水任务和岸水过渡','目前只有浅水运动学展示。','在可控浅池实测带缆推力、转向、漂移、出入水和回收，验证水下可见光与声学线索；涉水和自主漂游分别给出适用范围。','水试 / 操作','17、20、21','待实测'),
 ('试点交付','救援队试用与验收','缺任务级测试数据。','让非开发人员按说明独立开展模拟搜救；记录布放耗时、有效线索、定位偏差、失败原因、回收率和复用时间，形成双方认可的验收记录。','产品 / 救援队','19；涉水版另需 21、22','待演练'),
 ('试点交付','可采购制造与小批量试制','现有功能 BOM 和询价表不足以直接排产。','形成可下单的版本化 BOM、备选料、加工图、装配工艺、校准夹具、出厂检验和单机追溯；核算小批量工时、良率及整套成本。','制造 / 采购','04、17','待设计'),
 ('试点交付','产品适用范围与验证证据','尚未给定实际防护、潜深及工作性能等级。','结合目标市场及使用条件，确认电气、环境、防护和电磁兼容等适用要求；使每项对外指标都有对应试验条件、结果和限制。','质量 / 产品','02、19','待定义'),
 ('试点交付','交付包、培训和售后','已有开源设计资料和仿真复现说明。','提供便携箱、工具和备件清单、操作/清洁/校准手册、现场换件与故障排查、培训考核和维修周转方案。按版本归档固件、协议及试验数据。','产品 / 服务','23、24、25','待编制'),
]

# No product requirement or measurement is silently inferred from a simulation.
metrics = [
 ('01','从开箱到首帧回传','规定人员和装备，冷启动，计最慢一次','min','≤'),
 ('02','最小可通过净宽','固定净高、通道长度和转角；记录装鞍情况，要求进退完整','mm','≤'),
 ('02','可工作放缆长度','规定转角与地面；同时通过供电、回传和回收测试','m','≥'),
 ('06','最远端供电最低电压','目标缆长，多轴同时启动和峰值负载，分供电域记录','V','≥'),
 ('07','回收路径峰值张力','规定通过路径和收缆方式；取最不利弯道','N','≤'),
 ('08','连续牵引力','指定速度、支承载荷和地面；热稳态，单轮轴和整机分别测','N','≥'),
 ('08','关节持续保持转矩','指定角度、环境、保持时长和温升限制','N·m','≥'),
 ('09','失联后停止时间','从停止发送控制帧至运动停止，最不利工况','s','≤'),
 ('10','暗光目标可辨识距离','约定照度、目标样式、灰尘条件和盲评判据','m','≥'),
 ('10','静听识别率','规定参考声源、距离和背景噪声；混入无声对照','%','≥'),
 ('11','热像定位误差','装窗后，规定距离、温差、角度及评价方式','mm','≤'),
 ('11','采样链路 T90','从探头入口阶跃到最终读数变化量的 90%，含滤膜和管路','s','≤'),
 ('13','实机轨迹最大偏距','正常控制不使用外部定位真值，另以外测系统记录','mm','≤'),
 ('14','端到端视频延迟','镜头至操作屏，最大缆长和多路并发，报告 P95','ms','≤'),
 ('15','线索位置误差','相对统一入口坐标，盲测已知位置目标，报告 P95','m','≤'),
 ('15','线索漏报率','对已布设目标按场景统计，附目标数与漏报数','%','≤'),
 ('15','线索误报率','按已确认无目标的试次统计，附阴性试次数和误报数','%','≤'),
 ('16','正向牵引余量','实测持续牵引力减实测总阻力，尾缆、坡度与滚阻只计一次','N','≥'),
 ('16','断电完整回收率','规定弯道、卡阻和缆长；定义完整撤回、无损和可复用条件','%','≥'),
 ('19','持续任务时长','最不利温度、供电、缆长、动作与传感器占空比','min','≥'),
 ('19','关节与跨轴线束寿命','规定摆幅与载荷；至首次电气、机械或密封失效','次','≥'),
 ('20','带缆浮力余量','漂游版，实测全浸排水量和实际湿装质量，计尾缆垂向作用','N','≥'),
 ('21','动态浸水后进水量','按确定的水深、时长、关节动作和循环次数测量','g','≤'),
 ('22','带缆水面净前进速度','漂游版，约定水况、鞍配置与放缆长度，双向重复','m/s','≥'),
 ('23','完整任务成功率','部署、抵达、回传、标记、回收都成功才计一次，附原始次数','%','≥'),
 ('24','单套交付成本','含主机、缆盘、地面站、夹具分摊、备件、工时及检测','元','≤'),
 ('26','单节换件恢复时间','受训人员完成换件、重连、校准及复测的用时','min','≤'),
]

book=xlsxwriter.Workbook(OUT, {'strings_to_urls':False})
book.set_properties({'title':'寻息 S1 | 产品化缺口与验证计划','author':'Xunxi S1 · Working assessment',
                     'comments':'基准 v0.2.0，2026-12-16。建议与初算，不是样机实测或承诺指标。'})
navy,teal,orange,gray,pale,white,yellow = '#112A3A','#006F72','#A4490A','#476475','#EFF5F7','#FFFFFF','#FFF1C6'
def style(bg=white,fg=navy,sz=10,b=False,align='left',**more):
    return book.add_format(dict(font_name='Microsoft YaHei',font_size=sz,bold=b,bg_color=bg,font_color=fg,
        text_wrap=True,valign='vcenter',align=align,indent=1 if align=='left' else 0,bottom=1,bottom_color='#DAE5E9',**more))
title=style(navy,white,16,True); sub=style('#DDEEEB',teal,10,True); head=style(teal,white,10,True,'center')
action=style('#FCE9DB',orange,10,True); tag=style('#E0F1F0',teal,10,True,'center');band=style(navy,white,11,True)
regular=[style(),style(pale)];mid=[style(align='center'),style(pale,align='center')];bold=[style(fg=teal,b=True),style(pale,teal,b=True)]
link=style('#E7EFFB','#1B567F',10,True,'center',underline=True);edit=style(yellow); ec=style(yellow,navy,10,False,'center');dt=style(yellow,navy,10,False,'center',num_format='yyyy-mm-dd')
calc=style('#E0F1F0',teal,11,True,'center',num_format='#,##0.00#');number=style(yellow,navy,10,False,'center',num_format='#,##0.00##')
def sheet(name,label,desc,widths,freeze,n=0):
    s=book.add_worksheet(name); s.hide_gridlines(2);s.set_zoom(85);s.set_tab_color(teal);s.set_landscape();s.set_paper(8);s.fit_to_pages(1,n);s.set_margins(.3,.3,.45,.45);s.repeat_rows(0,3)
    s.set_footer('&L寻息 S1   /   产品规划草案   ·   基准 v0.2.0    &R&P / &N');s.freeze_panes(4,freeze)
    for i,w in enumerate(widths):s.set_column(i,i,w)
    s.merge_range(0,0,0,len(widths)-1,'寻息 S1     /     '+label,title);s.set_row(0,40)
    s.merge_range(1,0,1,len(widths)-1,desc,sub);s.set_row(1,32);s.set_row(2,7);s.set_row(3,32)
    return s
cover=sheet('任务路线','从数字样机到可交付系统','基准 v0.2.0   ·   2026-12-16   /   建议按任务证据推进。黄色为待填写项；本表不代表已采购、已试验或已通过验收。',[16,19,49,63,21],0,1)
todo=sheet('缺口台账','产品化工作分解','工作顺序按依赖和应用范围调整；依赖栏为任务编号。把试验条件、工程版本及原始数据路径填在最右侧。',[7,14,24,34,58,16,15,15,13,16,27],3)
test=sheet('验收指标','目标与实测分列','建议指标，阈值由用户和工程团队约定后填写。百分比按 0–100 输入；复制行可记录多个工况。判定仅比较一行数值，不代表整机验收。',[7,23,49,10,8,14,14,16,22,14,29],2)
budget=sheet('牵引与浮力','先算两个决定方案能否成立的量','黄色数值是可替换的假设，空栏待测。绿色为计算结果。轮驱按四根轴直列上坡估算；浮力按静水全浸估算。',[33,22,24,34,57],0,1)

cover.write_row(3,0,['阶段','任务数','先做什么','进入下一阶段所需的证据','查看工作项'],head)
roadmap=[
 ('产品定义','确认救援队的一次完整任务和首版边界。','有带单位、测试条件和验收值的需求表；队员确认目标路线、线索交接方式和失效回收条件。'),
 ('实物台架','做出一套可通电的 B1、实长尾缆和最小操作端。','得到实测牵引、回驱、保持力矩、压降、温升和传感器基线；接口问题有明确改版。'),
 ('短蛇联调','3–5 节样机接真缆，带真实前端；用附加载荷做初筛。','可由操作者完成前进、转向、停驻观察、位置标记、倒退及断电回收；有同步记录。'),
 ('整蛇验证','按通过验证的模块重构全长蛇身，测真实任务边界。','在代表性地形、缆长和温度下重复任务；失效记录、实测与仿真偏差可复查。'),
 ('涉水验证','若首版含积水，立即并行做密封及吃水试验。','分别定义防泼溅、可涉水和可漂游；按选定目标完成湿态动态密封、回正、推力与回收验证。'),
 ('试点交付','由非研发人员盲测，核算整套成本并演练维修。','完成试点验收、小批试制、出厂检验、培训、备件与服务方案。'),
]
for ix,(phase,what,proof) in enumerate(roadmap,4):
    count=Counter(row[0] for row in gaps)[phase];first=next(i+5 for i,e in enumerate(gaps) if e[0]==phase)
    cover.set_row(ix,49);cover.write(ix,0,phase,tag);cover.write(ix,1,count,mid[ix%2]);cover.write(ix,2,what,regular[ix%2]);cover.write(ix,3,proof,regular[ix%2]);cover.write_url(ix,4,f"internal:'缺口台账'!A{first}",link,f'{first-4:02d} – {first+count-5:02d}')
cover.merge_range('A12:E12','建议首版   /   有缆陆地近距离探查：进入指定空间 → 停稳观察与静听 → 回传并标记可复查位置 → 按原路退回或断电回收。',band);cover.set_row(11,29)
for i,(term,bodytext,tab) in enumerate([
  ('最先定的指标','入口净空和最小转弯空间、有效线长、最大坡度、最差通信条件、定位偏差、连续作业时间、回收成功率及单套成本。','验收指标'),
  ('最先测的能力',f'四轴按限矩合计约 {force:.1f} N。按 {mass:.3f} kg 估算，5° 坡上仅重力分量就需要 {mass*g*math.sin(math.radians(5)):.2f} N。先测真实尾缆阻力和持续牵引力。','牵引与浮力'),
  ('关键软件缺口','仿真航向控制直接读取机身和质心位置。实机要有可观测的姿态和定位来源、带缆通信与地面操作台；以独立测量作真值。','缺口台账')],12):
    cover.set_row(i,40);cover.merge_range(i,0,i,1,term,tag);cover.merge_range(i,2,i,3,bodytext,regular[i%2]);cover.write_url(i,4,f"internal:'{tab}'!A1",link,'打开 '+tab)
cover.merge_range('A17:E17','证据索引    /    项目资料只证明当前的设计、计算或数值仿真状态。下列链接固定到 v0.2.0。',band);cover.set_row(16,27)
for i,(urlpath,caption) in enumerate([
 ('README.md','整蛇与设计边界'),('RevB/README.md','B1 数字台架'),('docs/standard-parts.md','标准件与接口'),('simulation/README.md','地面仿真条件'),('docs/validation.md','几何与浮力假设')]):
    cover.write_url(17,i,'https://github.com/khakhasshi/Xunxi-S1/blob/v0.2.0/'+urlpath,link,caption)
cover.set_row(17,32)

todo.write_row(3,0,['编号','阶段','工作项','当前可核实的证据','还需交付 / 如何验证','建议牵头','依赖编号','跟进状态','负责人','目标日期','证据、结论或链接'],head)
for idx,(phase,topic,existing,work,role,depends,state) in enumerate(gaps,1):
    i=idx+3;alt=i%2;todo.set_row(i,61);todo.write(i,0,f'{idx:02d}',mid[alt]);todo.write(i,1,phase,mid[alt]);todo.write(i,2,topic,bold[alt]);todo.write(i,3,existing,regular[alt]);todo.write(i,4,work,regular[alt]);todo.write(i,5,role,mid[alt]);todo.write(i,6,depends,mid[alt]);todo.write(i,7,state,ec);todo.write_blank(i,8,None,ec);todo.write_blank(i,9,None,dt);todo.write_blank(i,10,None,edit)
todo.autofilter(3,0,3+len(gaps),10)
todo.data_validation(4,7,3+len(gaps),7,{'validate':'list','source':['待定义','待设计','待打样','待开发','待实测','待联调','待演练','待编制','进行中','需返工','已验证','本版不适用']})
todo.conditional_format(4,7,3+len(gaps),7,{'type':'cell','criteria':'==','value':'"已验证"','format':tag})
test.write_row(3,0,['关联任务','验收指标','工况与记录口径','单位','方向','目标值','实测值','数值对照','样机版本 / 工况','重复次数','记录路径 / 结论'],head)
for idx,(code,metric,condition,unit,direction) in enumerate(metrics,1):
    i=idx+3;n=i+1;alt=i%2;test.set_row(i,44)
    test.write_url(i,0,f"internal:'缺口台账'!A{4+int(code)}",link,code);test.write(i,1,metric,bold[alt]);test.write(i,2,condition,regular[alt]);test.write(i,3,unit,mid[alt]);test.write(i,4,direction,mid[alt]);test.write_blank(i,5,None,number);test.write_blank(i,6,None,number)
    comparison='<=' if direction=='≤' else '>='
    formula=f'=IF(NOT(ISNUMBER(F{n})),"待定目标",IF(NOT(ISNUMBER(G{n})),"待实测",IF(G{n}{comparison}F{n},"满足数值","未满足")))'
    test.write_formula(i,7,formula,mid[alt],'待定目标');test.write_blank(i,8,None,edit);test.write_blank(i,9,None,ec);test.write_blank(i,10,None,edit)
    if unit=='%':test.data_validation(i,5,i,6,{'validate':'decimal','criteria':'between','minimum':0,'maximum':100})
test.data_validation(4,9,3+len(metrics),9,{'validate':'integer','criteria':'>','value':0})
test.autofilter(3,0,3+len(metrics),10)
for val,fmt in [('满足数值',tag),('未满足',action)]:test.conditional_format(4,7,3+len(metrics),7,{'type':'cell','criteria':'==','value':f'"{val}"','format':fmt})

def line(n,term,value,unit,description,origin,formula=None):
    i=n-1;budget.set_row(i,28);budget.write(i,0,term,bold[i%2]);budget.write(i,2,unit,mid[i%2]);budget.write(i,3,description,regular[i%2]);budget.write(i,4,origin,regular[i%2]);
    if formula:budget.write_formula(i,1,formula,calc,value)
    elif value is None:budget.write_blank(i,1,None,number)
    else:budget.write(i,1,value,number)

budget.write_row(3,0,['01   直列轮驱','输入 / 结果','单位','说明','依据与限制'],head)
line(5,'裸机质量',mass,'kg','不含浮力鞍和外部缆线','simulation/results/suite.json · 估算，待称重')
line(6,'重力加速度',g,'m/s²','按地球重力','MJCF 设置')
line(7,'主动轴数量',drives,'根','一根轴同时驱动左右轮','B02、B06、B10、B14')
line(8,'每根轴的限矩',limit,'N·m','仿真指令上限','simulation/model.py · 未验证连续可用转矩')
line(9,'主动轮半径',radius*1000,'mm','名义直径 32 mm','实际滚动半径需带载量测')
line(10,'理想总轮缘力上限',force,'N','主动轴数 × 限矩 ÷ 半径','未考虑附着、分载、转速、热降额。不是实测牵引力。','=B7*B8*1000/B9')
line(11,'向后作用的尾缆阻力',None,'N','待测：按所选路线、线长记录','按实际入缆方向沿前进轴取分量')
line(12,'其他行进阻力',None,'N','待测：滚阻、刮擦、密封等','分别测试或用等效值，勿与尾缆和坡度重复计入')
budget.write_row(13,0,['示例坡度 (°)','重力分量 (N)','扣除坡度后 (N)','再扣除已填阻力 (N)','初筛判断'],head);budget.set_row(13,28)
for n,a in enumerate([0,5,10],15):
    comp=mass*g*math.sin(math.radians(a));budget.set_row(n-1,26);budget.write(f'A{n}',a,number)
    budget.write_formula(f'B{n}',f'=$B$5*$B$6*SIN(RADIANS(A{n}))',calc,comp)
    budget.write_formula(f'C{n}',f'=$B$10-B{n}',calc,force-comp)
    budget.write_formula(f'D{n}',f'=IF(COUNT($B$11:$B$12)<2,"待测阻力",C{n}-$B$11-$B$12)',calc,'待测阻力')
    budget.write_formula(f'E{n}',f'=IF(C{n}<=0,"仅坡度就已无余量",IF(ISNUMBER(D{n}),IF(D{n}<=0,"理想余量不足","还需测附着和持续牵引力"),"待补实测阻力"))',mid[n%2],'仅坡度就已无余量' if force<=comp else '待补实测阻力')
budget.merge_range('A18:E18','该初算仅适用于轮驱直行，不含蛇身侧摆推进。三个坡度为算例，不是额定坡度。C、D 列为余量上界，正值不证明能通过。',action);budget.set_row(17,28)
budget.write_row(19,0,['02   淡水浮力','输入 / 结果','单位','说明','依据与限制'],head);budget.set_row(19,27)
line(21,'浮力鞍数量',14,'件','假设所有鞍体完全浸没','Rev A 设计')
line(22,'每件泡沫体积',116.5,'cm³','实体体积估值','docs/validation.md · 暂不计吸水和压缩')
line(23,'假设泡沫密度',120,'kg/m³','按所选材料替换','docs/validation.md')
line(24,'水密度',1000,'kg/m³','淡水近似','根据试验水体替换')
line(25,'鞍体净增浮力（等效质量）',foam_net,'kg','已扣除泡沫本体质量','仅为增量，不代表整机已能浮起。','=B21*B22*(B24-B23)/1000000')
line(26,'裸机达到中性所需最低排水量',mass-foam_net,'L','装鞍后，按 B5 裸机质量推算','暂忽略紧固件、拖缆及储备浮力，实际需求可能更高。','=MAX(0,(B5-B25)*1000/B24)')
line(27,'全浸时裸机有效排水量',None,'L','待测：去除鞍体的净排水量','排除进水空隙和夹带气泡；避免重复计算鞍体')
line(28,'其他负载的水下等效质量',None,'kg','待测：加装件、尾缆垂向作用','向下为正；已在 B5、B25、B27 计入的量不再计算')
line(29,'全浸静态净余量（等效质量）','待测排水与负载','kg','正值仍要验证吃水和稳定性','不涉及波浪、运动、回正及推进能力。','=IF(COUNT(B27:B28)<2,"待测排水与负载",B27*B24/1000+B25-B5-B28)')
for n in (5,6,7,8,9,21,22,23,24,27):
    budget.data_validation(f'B{n}',{'validate':'integer' if n in (7,21) else 'decimal','criteria':'>','value':0})
budget.data_validation('B11:B12',{'validate':'decimal','criteria':'>=','value':0})
budget.data_validation('A15:A17',{'validate':'decimal','criteria':'between','minimum':0,'maximum':90})
budget.merge_range('A31:E31','全部系数均为方案初筛用。实测后请换入真实质量、连续转矩、滚动半径、缆阻和有效排水量，并在验收页注明版本和工况。',action);budget.set_row(30,28)
book.close()
print(OUT, len(gaps), 'work items,',len(metrics),'metric rows')
