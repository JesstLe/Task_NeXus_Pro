# 状态反馈、字段原位和运动校正配置

更新于2026-10-23，第十四阶段。复用4个实际配置对象、状态集合、动画字典及效果归档；不新增游戏资源解包，不启动游戏或执行游戏DLL。本批取得更具体的静态引用和原字节位置，未恢复配置消费者或准确战斗窗口。

## 原生对象和字段地址

同一CAB-51bb9f485c2ef7121c1548b6fc4e670b，SHA256=f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d，4个实际对象：

| 类型 | pathID | CAB offset | 字节 |
| --- | --- | --- | --- |
| StateSetSoundConfig | 2197781511685136223 | 0x15bb58 | 296 |
| StateSetEffectConfig | 7477043277082411637 | 0x15ac60 | 3828 |
| StateSetVisualConfig | -876540322546143694 | 0x15bc80 | 96 |
| MotionWarpingRuntimeData | 8562471871579344345 | 0x19d698 | 56080 |

typetree_trace.py使用实际内嵌类型树遍历普通结构/数组，标量和字符串调用已安装解析器；不修改库或补造schema。12337处叶字段和所有数组count覆盖原对象全部字节，独立struct/UTF-8复读通过，与严格完整类型树相等。原类型、路径、相对offset/end、hex和值保留在native-objects.json；路径写法是项目地址记号，不冒充C#原签名。

字段CAB地址=对象CAB offset+object_relative_offset，不是PE RVA。例如两个SoundParam.eventName字段相对对象92和184，包含字符串长度与对齐；内容本身在长度前缀后4字节。64位pathID/clipHash均以字符串保存。

## 输入缓存状态与声音集合

跨状态缓存item0/1的StateFrom低32位3372505573/1275979626，都属于集合1698899533。该集合全部8个状态对应common_sprint_slide及slide_in系列实际动画名，声音配置事件move_scuff_long；这是缓存字段→集合成员→配置事件的数据关系，没有证明缓存处理调用声音，也没有证明进入/退出的执行顺序。

另一个声音集合1228661203有226个状态，事件gman_saw_attack_charge_idle_02，实际SoundConditions保留ConditionType=2、TriggerWeaponType=114等字段。不能简化为226个状态都无条件播放锯类声音。两个集合的完整成员从anim_state_set_archive原状态到集合关系独立核对，与重建结果完全相等。

事件名按已有AkSoundEngine短ASCII哈希模型得到2086396862与2122520017。原GetIDFromString片段RVA=0x76de0、file offset=0x761e0及完整DLL指纹再次核对；没有加载或调用DLL。该32位名称算法与仍未知的64位动画ID函数分开处理。未验证bank加载、PostEvent实际调用、混音队列或设备输出。

两条完整声音配置保留FadeOutTime=0/0.5、VoxelSwitchTickInternal约0.3、switchGroup=material_general、switchParam=ice及SupportTickVoxelSwitches中的shuiyin等实际值。枚举、单位、状态过滤和消费逻辑仍未知；不把FadeOutTime改称可操作时长或延迟收益。

## 效果配置及55状态水下集合

StateSetEffectConfig有16项，id=1000..1015。前15项setId=0，实际含weaponSkinList、condition/weaponTagStatus、粒子/材质动画和隐藏参数；当前集合定义没有0，不给零值虚构集合或启用条件。末项setId=1060969106精确对应55个水下状态，fxName水下通用气泡特效对应归档键，路径battle/_common/underwater/fx_sw_underwater_fast_up_dodge_qipao04。

16项共32次fxName引用、26个不同键，全部匹配效果归档。每条归档原记录hash、键与路径字符串偏移、原CAB payload切片独立复核。左右手不同键可能指向同一路径，未强制一对一。另有30个matAnimConfigs、10个不同wrappedAnimName，和实际renderHideConfigs分别保留，没有把材质动画名当粒子键，也没有在本轮解析全部材质动画消费者。

delayTime、duration、hideTime及timeMode是原字段和值，尚无完整读取/更新函数。特效播放延迟、材质隐藏与碰撞/振刀判定属于不同证据问题。id按配置类记录，不因其他类也出现1000就认定同一个全局对象。

## Visual的两个未匹配项

StateSetVisualConfig的stateSet=167044934及-144039886（low32=4150927410）均未匹配2327个已恢复集合定义；输出保留known_set=false、state_hashes=null。它们也没有因字段名包含StateSet就被强行解释为已知集合。

实际参数是motRadiusScaler、sepRadiusScaler、sepDisScaler、simWeightScaler。没有消费者时，不仅凭Visual类名解释成渲染特效、碰撞半径、移动避让公式或性能选项；其他数据域、生成版本或加载状态等原因仍未知。

## 运动校正的完整矩阵和实际范围

MotionWarpingRuntimeData共1068个无重复(clipHash,bodySize)键，严格覆盖178个动画×6个bodySize：90001/90005/90006/91001/91002/91004各178条。所有64位clipHash原位都匹配动画字典非零字段组，未和flat直接/混合引用ID组混用。

178组中，startTime、endTime、totalRotationY、MatchBones在六个bodySize间全部相等；totalOffset每组都非逐位全同，不能把微小float差异直接解释为显著体型行为。12组MatchBonePos不同；72条记录具有非空MatchBones，整数骨骼编号及坐标空间未取得正式定义。

原动画名字分布为male 101、female 69、zombie 8。关键字attack/shock/parry/hurt都为0；8个dodge均为male/female_unarmed_ceiling_dodge四方向命名。wall/beam/climb等名字提供定位线索，但不是已确认运行类别或通用动作覆盖。

例如male_unarmed_ceiling_dodge_front_01、bodySize=90001配置startTime=0.25、endTime约0.58000004，以及totalOffset和MatchBonePos。这里只记录运动校正区间，没有推导0.33秒可操作/无敌期，也没有把其推广为地面闪避。全批startTime最小0、endTime最大约1.9616065；仅凭这些字段还不能认定秒、帧或归一化时间。

```powershell
python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01
python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01 --body-size 90001
```

同一名字不筛body得到6条，90001得到1条，查询本矩阵不存在的bodySize=1得到0条。只读保存快照，不读取内存或执行运动校正。零结果只表示此矩阵没有记录，不扩大为游戏不支持该body。

## 集中核验与复现

```powershell
python -X utf8 tools/game-research/state_feedback_probe.py
python -X utf8 tools/game-research/validate_state_feedback.py
python -X utf8 tools/game-research/build_state_feedback_reference.py
```

4个原对象完整树和12337字段原字节、3个集合226/8/55原成员、2个Visual未匹配与15个效果零值、32个效果原记录、原生声音getter片段、2个声音名模型、2条输入缓存成员连接、1068个运动配置及完整178×6矩阵通过集中核验。3项CLI分别6/1/0条，所有新JSON检查64位精度。配置与关系核验不等于实际播放、消费者分支、战斗窗口或性能收益。

全量派生输出在ignored artifacts/game-research/state-feedback：native-objects.json含完整树/schema/逐字段原位，set-links.json含全部集合成员及未匹配项，sound-links/effect-links/input-feedback-links含具名引用，motion-warp-links/groups含全部记录及六体型对照。summary/validation保留源指纹、依赖、计数、输出hash及限制。可检索入口：[状态反馈与运动校正](reference/index.html#entry=state-feedback-scope)，页面验收另见reference/README.md。

## 未恢复与下一步

需要实际消费者解释状态条件过滤、声音触发/重定向、效果与材质更新，以及运动校正的数据选择、坐标转换和应用公式。具名字段和原位置使定位更具体，但原生函数调用、准确攻击/闪避/振刀有效窗口和网络确认尚未恢复。全链路目标继续进行；真实游戏仍暂缓，软件交付ZIP不覆盖。
