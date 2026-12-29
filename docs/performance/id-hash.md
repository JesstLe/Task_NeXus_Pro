# 64位ID算法候选排除与种子逆推

更新于2026-10-23，第十三阶段。本批复用101657个已验证名称/ID对，不新增游戏源包解码，不启动游戏或执行游戏DLL。结论是明确候选不成立，尚未识别实际64位游戏ID生成函数、Reader或消费者。项目工具公式与原生代码恢复严格分开。

## 固定参数候选与范围

输入来自animation_info_archive根f1完整记录，名字和ID均唯一。motions.json与前阶段验证指纹一致，并再次从原CAB的payload逐条核对名字、uint64 ID、offset和记录SHA256。

在原顺序每794条选取、取前128项，筛选154个完整参数候选：MD5/SHA1/SHA256/SHA512/BLAKE2b/BLAKE2s摘要首/末8字节和两种字节序；FNV1/FNV1a；XXH64/XXH3-64及XXH3-128截半/XOR；Murmur64A；CityHash64/128；Murmur3 x64/x86的两个64位部分。各自编码和固定seed清单完整记录在fixed-candidate-screenings.json，全部0/128匹配。

这不是对所有算法、所有seed或所有输入构造的穷举，更不是全101657项都执行了全部154种固定参数组合。一个反例即可否定某个确定公式适用于全部名称；128个样本不能证明实际算法属于哪一类。

候选公式参考[FNV RFC 9923](https://datatracker.ietf.org/doc/rfc9923/)、[Austin Appleby公开MurmurHash2代码](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash2.cpp)及[xxHash v0.8.3说明](https://github.com/Cyan4973/xxHash/blob/v0.8.3/doc/xxhash_spec.md)。这些是公开算法参考，不是永劫无间源码。

## 从数学逆运算排除共享固定seed

继续猜固定常量收益有限。对FNV1/FNV1a和Murmur64A，逐步逆转模2^64的乘法与异或；奇数乘数在该模数下有唯一乘法逆元。右移异或y=x XOR (x>>s)也可通过有限次移位异或精确逆转。XXH64对<32字节输入的单累加器路径同样可逐步逆转乘法、循环移位和异或。

本项目hash_seed_models.py包含完整正向和逆推函数；它们是验证假设的研究代码，没有游戏原生地址或函数签名。参考库明确标为project_source，没有将自编函数冒充反编译结果。

每个候选分别使用UTF-8/UTF-16LE，并区分不加结束符与追加一个NUL字符，合计16组。FNV1/FNV1a/Murmur64A的12组各覆盖全部101657项；XXH64仅取编码后长度<32字节，4组分别32299、29422、1739、1533项。结束符在编码之前追加，因此UTF-16LE的NUL是两个零字节。

每一组推得的种子在该组全不相同，最大相同种子桶为1。两个不同种子的原位反例已足以排除该组共享固定seed，全部输入又复核了统计。这里不排除不同输入构造、其他算法或组合，也不推断ID随机、加密或在服务端生成。32位状态/标签CRC关联仍成立，与64位ID问题属于不同域。

## 独立正向核验

仅有逆函数自身返回结果还不足以排除实现错误。validate_id_hash.py从原payload复读101657个真实名字/ID对，再把各个推得seed和同一输入交给独立正向实现：FNV/Murmur由本项目Rust固定宽度核验器计算，XXH64由固定xxhash库计算。合计1284877次正向结果全部等于原ID。这验证了逆推与对应候选运算，不能反向证明原游戏使用该候选。

另有485项合成/边界检查，覆盖0、1、高位和全1种子，0..128字节的多个长度边界、Unicode、NUL、右移异或逆和XXH64长输入明确拒绝。合成案例不当作游戏行为证据。Rust源、编译器版本、生成工具hash与全部输出hash记录在validation.json。

研究依赖仅安装在被忽略的tools/game-research/python：xxhash 3.6.0（内部xxHash 0.8.2）、cityhash 0.4.10、mmh3 5.2.0。固定wheel SHA256和安装来源在id-hash目录的两个pip report中，运行二进制指纹在summary中。这些是离线研究工具，不是游戏DLL，未更改应用运行栈或游戏目录。

## API和可复现文件

项目数学函数：infer_fnv_seed(data,result,xor_first)、infer_murmur64a_seed(data,result)、infer_xxh64_short_seed(data,result)、undo_xor_right(value,shift)。均使用明确的64位原位运算。XXH64输入长度上限按编码后字节计算，不按字符数；>=32明确拒绝，不把未实现分支算作阴性。

```powershell
python -X utf8 tools/game-research/id_hash_probe.py
python -X utf8 tools/game-research/validate_id_hash.py
python -X utf8 tools/game-research/build_id_hash_reference.py
```

validator需要本机Rust编译器，用于生成独立正向工具。游戏目录只读，工具、PDB与分析结果写入ignored artifacts/game-research/id-hash。fixed-candidate-screenings.json保存154项完整参数和样本结果；seed-inferences.json保存16组范围、唯一seed计数和反例的原名字/ID/offset/hash；summary.json保存固定源和研究依赖指纹；validation.json保存全部集中核验。所有64位ID/seed在JSON中为字符串，无不安全JavaScript整数。可检索入口：[ID算法候选验证](reference/index.html#entry=id-hash-candidate-scope)。页面验收另见reference/README.md。

## 未恢复与下一步

本轮没有恢复实际ID哈希函数、输入标准化/拼接、原生Reader/Binding或保护核心的方法映射；也没有得到新的攻击、闪避、振刀执行窗口。已取得的名字与数据引用仍可精确查询，不必在未知ID算法上强行替换公式。

后续把重点转向可读类型、实际输入构造和调用者/Reader定位；新的算法假设须由这些线索引出，避免无限增加热门哈希候选。受保护核心和消费者缺口依旧明确记录，全链路目标继续进行。已交付TN4.2便携包不覆盖，真实游戏仍暂缓。
