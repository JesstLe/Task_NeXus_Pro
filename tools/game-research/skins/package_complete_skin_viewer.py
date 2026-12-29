"""Explicit delivery allowlist: project, installable addon, guide, table and previews."""
from pathlib import Path
import json,zipfile,hashlib,sys,shutil
ROOT=Path(__file__).resolve().parents[3];BASE=ROOT/'artifacts/game-research/test-stars-20261103/blender';OUT=BASE/'交付';OUT.mkdir(exist_ok=True)
GUIDE='''永劫无间皮肤预览合集 · Blender 4.5 LTS

打开与控制
1. 本机打开“永劫皮肤预览合集.blend”，3D视图按 N，在“谪星”页签中使用“皮肤预览”。
2. 妖刀姬、阔刀、云庆、链剑四个按钮切换模型。播放、暂停、重播以及帧数控制可查看动态效果。
3. 模型全身返回完整构图；妆发近景、载机背面用于查看细节；庭院全景与自由漫游用于看场景。
4. 自由漫游：WASD移动、鼠标转向、滚轮调速、E/Q升降、左键确认、Esc退出。它是Blender原生视口导航，不是带人物碰撞的游戏客户端。
5. F12使用Cycles渲染当前场景。实时材质预览与最终Cycles图片的光照和透明表现会有差异。
6. 四个模型都可调0–360°角度，勾选“自动旋转”持续查看四周。“速度 °/秒”正负值决定方向，“回到正面”停止旋转并复位。旋转围绕模型移动观察相机，暂停特效时也可使用。

星格输入
妖刀姬：颜色0–999、妆发0–999、载机0–999、超频炽光0/1。
阔刀：颜色0–9999、刃光0–999、超载锋芒0/1。
输入后默认自动应用；“随机星格”生成合法范围的数值。开关始终只有0/1。
每个模型提供4个客户端预设；可用750/750/575/0与975/975/975/1比较妖刀姬，7000/700/0与9999/999/1比较阔刀。
妆发使用原16档配置，载机使用原9种造型；某些相邻整数属于同一档，原游戏规则也可能给出相同结果。没有人为添加每个整数都变化的假效果。
载机提供常态、推进、滞空三组源姿态，配套粒子一起切换。

云庆
神品配置“狩猎都市·频域契主”的ss0主体、服装和兜帽已导入。
形态一、形态二、两个切换段，以及连续切换可选择；兜帽和特效可独立开关。
面部使用当前测试服男脸Avatar和male_asian_preset_taotie原始默认角色脸型。

链剑
配置名“寂雪寒”。冰刃、水生花、三段源展示动画、三组当前版战斗特效可选择。
“晶体变形”0–1来自原顶点位移数据贴图及已核对的Shader顶点公式。
配置明确说明改变振刀追击及魂玉【夺魂】特效；三组离线特效片段未强行分配为未经确认的完整角色招式时间轴，也未标成火龙卷云。

换电脑 / 分享
工程已经打包使用中的贴图、模型、源参数和动画数据，不需要原游戏目录。
使用Blender 4.5 LTS。在编辑 > 偏好设置 > 插件 > 从磁盘安装，选择“皮肤预览面板.zip”，启用TN皮肤预览，再打开工程。
插件ZIP内三个Python模块共同工作，不要只复制其中一个.py。无需打开“自动运行Python脚本”；插件读取工程内压缩JSON，不执行工程文本块中的代码。
PNG与MP4可以直接发送，不需要对方安装Blender。项目内未附带服务器凭据或本机源目录路径。

实现与边界
这是源模型、源参数和源动画驱动的Blender还原工程，不是原游戏渲染器。
四项此前缺失功能已经有实际显示连接：16档妆发、9种载机及姿态、炽光与锋芒、可播放粒子。
专有材质的多层合成、实时场景折射、动态布料、复杂噪声/拖尾/子发射器、随机序列和部分运行时切换条件仍是离线近似；没有声称所有Shader及游戏动作1:1复现。
建筑、树群和庭院为本次搭建布景，并非提取的游戏地图。中央无展台，连续石路消除重叠；实体最低点约在路面上方1.2厘米。

布景素材来源
Poly Haven CC0摄影材质与环境图：https://polyhaven.com/license
摄影环境：Belfast Sunset (Pure Sky)，https://polyhaven.com/a/belfast_sunset_puresky
远山：出典：国土地理院 標高タイル https://maps.gsi.go.jp/development/demtile.html
加工して作成：高程网格缩尺、移位，连接预览地表并添加雪材质。不是国土地理院制作的原始场景。
'''
def prepare():
    (OUT/'使用说明.txt').write_text(GUIDE,'utf-8-sig')
    sources={'__init__.py':'tn_star_viewer.py','runtime.py':'tn_star_runtime.py','extra.py':'tn_extra_runtime.py'}
    with zipfile.ZipFile(OUT/'皮肤预览面板.zip','w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for dst,src in sources.items():archive.write(ROOT/'tools/game-research/skins'/src,'tn_star_viewer/'+dst)
    package=BASE/'verify-addon/tn_star_viewer';package.mkdir(parents=True,exist_ok=True)
    for dst,src in sources.items():shutil.copy2(ROOT/'tools/game-research/skins'/src,package/dst)
    shutil.copy2(BASE/'谪星数值与材质参数.csv',OUT/'谪星数值与材质参数.csv')
    print(json.dumps({'prepared':str(OUT),'addon_modules':3},ensure_ascii=False))
def package():
    audit=json.loads((BASE/'complete-validation.json').read_text('utf8'));play=json.loads((BASE/'native-playback-audit.json').read_text('utf8'));cold=json.loads((BASE/'delivery-cold-start.json').read_text('utf8'));rotation=json.loads((BASE/'rotation-audit.json').read_text('utf8'));assert not audit['errors'] and play['status']=='passed' and cold['passed'] and rotation['status']=='passed'
    videos=json.loads((BASE/'video-encode-audit.json').read_text('utf8'));assert len(videos)==4 and all(v['decoded_without_errors'] and (OUT/v['file']).is_file() for v in videos)
    (OUT/'验证结果.txt').write_text('验证完成：\n参数、造型、开关、动态帧、脚底和材质检查：'+str(len(audit['checks']))+'项通过。\n四场景原生时间线连续播放通过。\n四模型手动整圈及暂停时自动旋转：'+str(len(rotation['checks']))+'项通过。\n独立进程重开、打包贴图、插件、参数及路径清理：'+str(len(cold['checks']))+'项通过。\n四段MP4：帧数与时长核对通过，完整解码无错误。\n无展台；单一连续石路；透明粒子层数64。\n专有Shader、布料及部分粒子行为是离线近似，详见使用说明。\n','utf-8-sig')
    files=sorted([p for p in OUT.iterdir() if p.is_file() and p.suffix in ['.blend','.zip','.txt','.csv','.png','.mp4'] and p.name!='永劫皮肤预览合集-完整交付.zip'],key=lambda p:p.name);target=OUT/'永劫皮肤预览合集-完整交付.zip';checks=[]
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as archive:
        for file in files:archive.write(file,file.name);checks.append({'file':file.name,'bytes':file.stat().st_size,'sha256':hashlib.sha256(file.read_bytes()).hexdigest()})
    with zipfile.ZipFile(target) as archive:assert archive.testzip() is None
    result={'archive':target.name,'bytes':target.stat().st_size,'files':checks,'crc_passed':True,'functional_checks':len(audit['checks']),'native_playback':play['status'],'rotation_checks':len(rotation['checks']),'cold_start':cold['passed'],'videos':videos};(OUT/'交付校验.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8');prepare() if '--prepare' in sys.argv else package()
