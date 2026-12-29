"""Allowlisted handoff of the updated district project, without runtime/caches."""
from pathlib import Path
import json
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'

guide='''谪星街区漫游 · Blender 4.5

打开“谪星街区漫游.blend”。贴图已经打包，本机谪星插件已经启用。
本机右侧“谪星”面板可直接使用；侧栏隐藏时在3D视图按N。

选择数值：
1. 点“妖刀姬”或“阔刀”选择模型。
2. “预设”下拉框提供各4组客户端预设。
3. 默认输入后自动应用；关闭自动应用时，修改后点“应用星格数值”。点“随机星格”立即生成并应用。
4. 超频炽光、超载锋芒均使用关闭0/开启1开关；随机也只取0或1。
5. 自定义或随机数值会在面板中显示，预设栏显示“自定义 / 随机”。
6. 面板显示当前还原范围；载机、炽光及锋芒标记为未还原，这些输入目前只记录数值。
7. “已应用；已接入的效果未变化”表示当前已接入的材质/显隐没有变化，不能据此认为整个游戏效果相同。
8. 例如颜色648与649、妆发650与651在源规则中结果完全相同；切换颜色648到0则会改变已接入的区域材质。

浏览场景：
“模型近景”查看完整模型；“街区全景”查看建筑群；“街道入口”回到地面视角。
点“进入自由漫游”：WASD移动，鼠标转向，滚轮调速，E/Q升降，左键确认，Esc退出。
也可将鼠标放在3D视图，按Shift+反引号（Tab上方的键）调用Blender原生步行模式。
这是Blender视口漫游，默认不启用重力，也没有游戏角色控制器、建筑碰撞和行走动画。
模型直接站在广场上，中央展台已移除。F12可渲染当前模型近景。
当前默认材质预览；如果打开旧工程为灰色，可按Z再M切到材质预览。

换电脑使用：
工程无需原游戏目录。安装Blender4.5后，在编辑 > 偏好设置 > 插件 > 右上菜单 > 从磁盘安装，选择随附的tn_star_viewer.py并勾选启用，即可获得相同面板。
无需启用“自动运行Python脚本”。插件只读取本工程内的压缩JSON规则，不执行工程内嵌脚本。

还原范围：
模型、贴图、星格规则来自测试服实际资源；建筑街区是本次新搭的预览布景，并非提取的游戏地图。
主体区域颜色、金属度、粗糙度和部分发光已连接；面部合成、完整发型变形、载机、贴花、透明外壳和动态粒子仍未完整还原。
开关数值已规范化为0/1，不能据此认为完整炽光/锋芒特效已复现。
目前685条源规则中，77条接入材质或对象显隐；这是规则连接覆盖数，不是游戏画面还原准确率。游戏引用值合成、区域Shader含义仍有近似。
本次另定位到16套原始头发配置，已存入工程作为证据；仍未将全部分区染发和头发特效接入画面。
'''

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    target=OUT/'谪星街区漫游-工程与预览.zip'
    (OUT/'街区漫游使用说明.txt').write_text(guide,'utf-8-sig')
    files=['谪星街区漫游.blend','tn_star_viewer.py','街区漫游使用说明.txt','谪星数值与材质参数.csv','街区全景.png','妖刀姬-街区预览.png','阔刀-街区预览.png']
    response=None
    if (OUT/'parameter-response/verification.json').exists():
        response=json.loads((OUT/'parameter-response/verification.json').read_text('utf-8'))
        assert all(c['passed'] for c in response['checks'])
        files.append('星格参数响应对照.png')
    audit=json.loads((OUT/'district-verification.json').read_text('utf-8'))
    cold=json.loads((OUT/'cold-start-verification.json').read_text('utf-8'))
    assert cold['addon_enabled'] and cold['panel'] and len(audit['presets'])==8 and sum(r['runs'] for r in audit['random'])==32
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name in files:archive.write(OUT/name,name)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None and sorted(archive.namelist())==sorted(files)
    report={'archive':target.name,'entries':files,'bytes':target.stat().st_size,'crc_passed':True,'cold_start_panel':True,'random_checks':32,'parameter_response_checks':len(response['checks']) if response else 0,'cold_start_auto_apply':cold.get('automatic_parameter_properties',False)}
    (OUT/'district-handoff-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
