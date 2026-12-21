"""字体厂商、语言/字符集与字族分类规则引擎。

支持：
1. 参考目录精准匹配（保留既有分类体系）；
2. 多源置信度分层厂商识别（文件名/内部名称逐条正则 -> OS/2 厂商码 -> Manufacturer/URL -> Copyright/Designer）；
3. 基于真实 cmap 字符探针的简/繁/简繁/日文/韩文/伪 GBK 精准判定；
4. 基于 nameID 与 Windows langID 权重的稳定字族规范化；
5. 可选外置 JSON 自定义规则叠加。
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import unicodedata

import script_probes

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
RECOVERY = ROOT.parent / '字体清理可恢复备份_20261021'
FONT_EXT = {'.otf', '.ttf', '.ttc', '.otc', '.woff', '.woff2', '.fon'}


def read_rows(name):
    if name == '原始清单.jsonl' and (OUT / '原始清单_大小写校正.jsonl').exists():
        name = '原始清单_大小写校正.jsonl'
    return [json.loads(line) for line in (OUT / name).read_text(encoding='utf-8').splitlines() if line]


def dump(name, rows):
    with (OUT / name).open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def safe(value, limit=80):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', value)
    value = re.sub(r'\s+', ' ', value).strip(' .') or '未命名'
    if re.fullmatch(r'CON|PRN|AUX|NUL|COM\d|LPT\d', value, re.I):
        value = '_' + value
    if len(value) > limit:
        value = value[:limit - 9].rstrip() + '_' + hashlib.sha1(value.encode()).hexdigest()[:8]
    return value


def norm(value):
    return re.sub(r'[\s_\-（）()]+', '', unicodedata.normalize('NFKC', value).casefold())


def reference_index():
    ref_path = OUT / '参考站目录.txt'
    exact = collections.defaultdict(list)
    normalized = collections.defaultdict(list)
    if not ref_path.exists():
        return exact, normalized
    stack = []
    for line in ref_path.read_text(encoding='utf-8-sig').splitlines():
        match = re.search('[├└]───', line)
        if match:
            depth = match.start() // 4
            stack = stack[:depth] + [line[match.end():].strip()]
        elif stack and stack[0] == '完整包':
            filename = line.lstrip('│ ').strip()
            if Path(filename).suffix.lower() in FONT_EXT:
                record = stack[1:]
                exact[filename.casefold()].append(record)
                normalized[norm(filename)].append(record)
    return exact, normalized


EXACT, NORMALIZED = reference_index()


def refmatch(filename):
    hits = EXACT.get(filename.casefold(), [])
    if not hits:
        cleaned = re.sub(r'^\d{4,5}[ _]+', '', filename)
        cleaned = re.sub(r'(?:_\d+| \(\d+\))(?=\.[^.]+$)', '', cleaned)
        hits = NORMALIZED.get(norm(cleaned), [])
    # 仅使用唯一明确的厂商/语言归属
    keys = {tuple(h[:3] if h and h[0] == '其他' else h[:2]) for h in hits}
    return hits[0] if hits and len(keys) == 1 else None


# 常见制字工具自动填充的无意义占位 achVendID
PLACEHOLDER_VENDORS = {
    '', 'UKWN', 'NONE', 'PFED', 'PYRS', 'TEST', '0000', '????', 'UNKN', 'NULL',
    'FONT', 'FNTB', 'GLYF', 'XXXX', 'ABCD', 'MYVN', 'DFLT', 'USER',
}

VENDORS = {
    'BDFZ': 'Founder Type（方正）', 'FZ': 'Founder Type（方正）',
    'DYNA': 'DynaFont（华康）', 'DF': 'DynaFont（华康）',
    'MRSW': 'Morisawa（森泽）',
    'FWKS': 'Fontworks',
    'ARPH': 'Arphic（文鼎）',
    'HNYI': 'Hanyi Fonts（汉仪）', 'HANY': 'Hanyi Fonts（汉仪）', 'HY': 'Hanyi Fonts（汉仪）',
    'ADBE': 'Adobe',
    'MS': 'Microsoft（微软）', 'MSFT': 'Microsoft（微软）',
    'AAPL': 'Apple（苹果）',
    'MONO': 'Monotype（蒙纳）', 'MT': 'Monotype（蒙纳）',
    'LINO': 'Linotype',
    'SINO': 'SinoType（华文）', 'STYP': 'SinoType（华文）',
    'TT': 'TensenType（腾祥）',
    'DS': 'SCREEN（屏显字库）',
    'DNP': 'DNP（大日本印刷）',
    'TB': 'TypeBank',
    'JY': 'Jiyukobo（字游工房）',
    'OCC': 'Occupant Fonts',
    'CDK': 'Cadson Demak',
    'DB': 'DB Designs',
    'KTD': 'Katatrad Aksorn',
    'RST': 'Rosetta',
    'SAND': 'Sandoll',
    'YDI': 'YoonDesign',
    'RICO': 'RICOH（理光）',
    'CANO': 'Canon（佳能）',
    'EPSN': 'EPSON（爱普生）',
    'URW': 'URW', 'URW+': 'URW',
    'BITS': 'Bitstream',
    'ITC': 'ITC',
    'FBI': 'Font Bureau',
    'MTY': 'Motoya',
    'IWAT': 'Iwata（岩田）',
    'M+': 'M PLUS',
    'LXGW': 'LXGW（霞鹜）',
    'WQYF': '文泉驿',
    'TSAN': 'Tsanger（仓耳）',
    'CYEL': '长城字库',
    'ZYEC': '中易字库',
    'LETR': 'Letraset',
    'GOOG': 'Google（谷歌）',
    'P3LV': 'Pal3love（字体改版）',
    'SSCF': 'Summitsoft',
    'CYAN': 'Cyano Hao（字体改版）',
    'JB': 'JetBrains',
    'IBM': 'IBM',
    'SIL': 'SIL',
    'DALM': 'Dalton Maag',
    'TTYP': 'TypeTogether',
    'FDBK': 'Fontfabric',
    'ALIB': 'Alibaba（阿里巴巴）',
    'XIAI': 'Xiaomi（小米）',
    'HUAW': 'Huawei（华为）',
    'OPPO': 'OPPO',
    'VIVO': 'vivo',
    'BYTD': 'ByteDance（字节跳动）',
    'TENC': 'Tencent（腾讯）',
    'ZCOO': '站酷（ZCOOL）',
    'JUST': 'justfont',
    'NAVR': 'Naver',
    'KAKO': 'Kakao',
    'REDH': 'Red Hat',
    'INTL': 'Intel',
    'DEJV': 'DejaVu',
    'PARA': 'ParaType',
    'EXLJ': 'exljbris',
    'ATEL': 'atelierAnchor（得意黑）',
    'RSMS': 'Inter',
    'BE5N': 'Sarasa（更纱黑体）',
    'BUTK': 'ButKo（源字型）',
}

EXISTING = {
    'Morisawa': 'Morisawa（森泽）', 'Arphic Types': 'Arphic（文鼎）',
    '写研 Sha-Ken': 'Sha-Ken（写研）', '上海技研 SPTI': 'SPTI（上海技研）',
    '昭和書体 SHOWASHOTAI': 'Showa（昭和书体）', '字游工房 JIYUKOBO': 'Jiyukobo（字游工房）',
    'SCREEN GA': 'SCREEN（屏显字库）', 'SANDOLL': 'Sandoll',
}

# 逐条名称匹配的明确品牌/系列规则（注意不要包含过于宽泛的纯数字模式）
BRANDS = [
    # 明确改版/个人作者优先于继承的母体元数据
    (r'大赦', '大赦（字体改版）'),
    (r'夢回瓊華|梦回琼华', '梦回琼华（字体改版）'),
    (r'Pal3love', 'Pal3love（字体改版）'),
    (r'Nowar', 'Nowar（字体改版）'),
    (r'更纱|更紗|sarasa', 'Sarasa（更纱黑体）'),
    (r'霞鹜|霞鶩|LXGW|落霞孤鹜|落霞孤鶩', 'LXGW（霞鹜）'),
    (r'寒蝉|寒蟬|Chill(?=[A-Z\s_-]|$)', '寒蝉字型'),
    (r'源泉|源柔|源流|源石|源樣|源样|GenJyuu|GenSen|GenRyu|GenSeki|GenYo', 'ButKo（源字型）'),
    (r'得意黑|Smiley\s*Sans', 'atelierAnchor（得意黑）'),
    # 互联网/硬件大厂定制字体
    (r'阿里|Alibaba|钉钉进步体|釘釘進步體|DingTalk', 'Alibaba（阿里巴巴）'),
    (r'MiSans|小米兰亭|小米蘭亭', 'Xiaomi（小米）'),
    (r'HarmonyOS|鸿蒙黑体|鴻蒙黑體', 'Huawei（华为）'),
    (r'OPPOSans|OPPO\s*Sans', 'OPPO'),
    (r'vivo\s*Sans|vivoSans', 'vivo'),
    (r'Douyin\s*Sans|抖音美好体|抖音美好體', 'ByteDance（字节跳动）'),
    (r'Tencent\s*Sans|腾讯体|騰訊體', 'Tencent（腾讯）'),
    (r'PingFang|苹方|蘋方|SF\s*Pro|SF\s*Mono|SF\s*Compact|New\s*York\s*Large', 'Apple（苹果）'),
    (r'JetBrains\s*Mono', 'JetBrains'),
    (r'IBM\s*Plex', 'IBM'),
    # 中文字库厂商与开源系列
    (r'思源|Source[\s_-]?Han', 'Adobe'),
    (r'(?<![A-Za-z])Noto(?=[A-Za-z\s_-]|$)', 'Google（谷歌）'),
    (r'仓耳|倉耳|tsanger', 'Tsanger（仓耳）'),
    (r'造字工房|makefont|^MF(?-i:[A-Z])', 'MakeFont（造字工房）'),
    (r'方正|^FZ(?-i:[A-Z])|Founder', 'Founder Type（方正）'),
    (r'汉仪|漢儀|^HY(?-i:[A-Z])|Hanyi', 'Hanyi Fonts（汉仪）'),
    (r'华康|華康|DynaFont|DynaComware|^DF(?-i:[A-ZＧＰ])|^ＤＦ', 'DynaFont（华康）'),
    (r'文鼎|^AR(?-i:[A-Z])|Arphic', 'Arphic（文鼎）'),
    (r'腾祥|騰祥|tensentype', 'TensenType（腾祥）'),
    (r'华文|華文|SinoType|^ST(?-i:Song|Heiti|Kaiti|Fangsong|XiHei|Zhongsong|Xinwei|Xingkai|Caiyun|Hupo|Liti)', 'SinoType（华文）'),
    (r'蒙纳|蒙納|Monotype', 'Monotype（蒙纳）'),
    (r'站酷|ZCOOL', '站酷（ZCOOL）'),
    (r'上首|ShangShou|Sounso', '上首造字'),
    (r'字由', '字由'),
    (r'字魂', '字魂'),
    (r'字心坊', '字心坊'),
    (r'字语|字語', '字语坊'),
    (r'汉鼎|漢鼎', '汉鼎字库'),
    (r'汉真|漢真', '汉真字库'),
    (r'汉呈|漢呈', '汉呈字库'),
    (r'汉标|漢標', '汉标字库'),
    (r'华光|華光', '华光字库'),
    (r'三极|三極', '三极字库'),
    (r'义启|義啟', '义启字库'),
    (r'锐字|銳字', '锐字字库'),
    (r'文泉驿|文泉驛', '文泉驿'),
    (r'长城|長城', '长城字库'),
    (r'叶根友|葉根友', '叶根友'),
    (r'迷你', '迷你字库'),
    (r'超研泽|超研澤', '超研泽'),
    (r'金梅', '金梅字库'),
    (r'新蒂|Senty', 'Senty（新蒂）'),
    (r'本墨', '本墨字库'),
    (r'优设|優設|YouShe', '优设字库'),
    (r'庞门正道|龐門正道|PangMenZhengDao', '庞门正道'),
    (r'鸿雷|鴻雷|HongLei', '鸿雷字体'),
    (r'胡晓波|胡曉波', '胡晓波字体'),
    (r'江城', '江城字体'),
    (r'杨任东|楊任東', '杨任东字体'),
    (r'猫啃|貓啃|MaoKen', '猫啃字体'),
    (r'清松|JasonHandwriting', '清松手写体'),
    (r'粉圆|粉圓|jf[\s_-]?open|justfont', 'justfont'),
    (r'台北黑体|台北黑體|Taipei\s*Sans', '台北黑体'),
    (r'文悦|文悅|WenYue', '文悦字库'),
    (r'也字工厂|也字工廠|YEFONT', '也字工厂'),
    (r'文道|wendao', '文道字库'),
    (r'锐线|銳線|Rui\s*Xian', '锐线字库'),
    # 严格匹配 851 手写系列，避免误伤版本号或编号中的数字 851
    (r'(?:^|[^0-9])851(?:テガキ|ゴチ|チカラ|マカポップ|MkPOP|H-Kakpop|手書き|tegaki|gothic|chikara|font)', '851（手写字体）'),
    # 日韩厂商与经典系列
    (r'小塚|KozGo|KozMin|^Adobe', 'Adobe'),
    (r'白舟|Hakusyu|Hakushu', 'Hakusyu（白舟书体）'),
    (r'^FOT-|^FOT[ -]|Fontworks|筑紫|Tsukushi', 'Fontworks'),
    (r'^A-OTF|^AP-OTF|^G-OTF|^U-OTF|Morisawa|UDデジタル教科書体|UDDigiKyokasho', 'Morisawa（森泽）'),
    (r'游ゴシック|游明朝|YuGothic|YuMincho|Jiyukobo', 'Jiyukobo（字游工房）'),
    (r'Hiragino|冬青|ヒラギノ', 'SCREEN（屏显字库）'),
    (r'IPAex|IPAGothic|IPAMincho', 'IPA'),
    (r'^Mplus|^M PLUS|^M\+', 'M PLUS'),
    (r'Iwata|イワタ', 'Iwata（岩田）'),
    (r'Motoya|モトヤ', 'Motoya'),
    (r'Pretendard', 'Pretendard'),
    (r'Nanum|나눔', 'Naver'),
    (r'Spoqa\s*Han\s*Sans', 'Spoqa'),
]

# Manufacturer (nameID 8) / Copyright (nameID 0) / Designer (nameID 9) 关键字表
KNOWN_MAKERS = [
    (r'Founder|方正', 'Founder Type（方正）'),
    (r'Hanyi|汉仪|漢儀', 'Hanyi Fonts（汉仪）'),
    (r'DynaComware|DynaFont|华康|華康', 'DynaFont（华康）'),
    (r'Arphic|文鼎', 'Arphic（文鼎）'),
    (r'Morisawa|森泽|モリサワ', 'Morisawa（森泽）'),
    (r'Fontworks|フォントワークス', 'Fontworks'),
    (r'Jiyukobo|字游工房', 'Jiyukobo（字游工房）'),
    (r'SCREEN\s+Graphic|Dainippon\s+Screen', 'SCREEN（屏显字库）'),
    (r'Microsoft|微软', 'Microsoft（微软）'),
    (r'Apple\s+Inc|Apple\s+Computer', 'Apple（苹果）'),
    (r'Google|谷歌', 'Google（谷歌）'),
    (r'Adobe', 'Adobe'),
    (r'Monotype', 'Monotype（蒙纳）'),
    (r'Linotype', 'Linotype'),
    (r'Occupant', 'Occupant Fonts'),
    (r'Summitsoft', 'Summitsoft'),
    (r'Pal3love', 'Pal3love（字体改版）'),
    (r'梦回琼华|夢回瓊華', '梦回琼华（字体改版）'),
    (r'Superior\s*Type', 'Superior Type'),
    (r'SinoType|华文', 'SinoType（华文）'),
    (r'justfont', 'justfont'),
    (r'NIS\s+Corporation', 'NIS Font'),
    (r'Positype', 'Positype'),
    (r'Ascender', 'Ascender'),
    (r'QiSiZhonghe|奇思众和', 'Aa 字库'),
    (r'HanMeiHutong|翰美互通', '字体管家'),
    (r'WenYue|文悦', '文悦字库'),
    (r'Toppan|凸版', 'Toppan（凸版印刷）'),
    (r'YEFONT|也字工厂', '也字工厂'),
    (r'SolidZORO', 'SolidZORO'),
    (r'文道|wendao', '文道字库'),
    (r'Nowar', 'Nowar（字体改版）'),
    (r'Rui\s*Xian|锐线', '锐线字库'),
    (r'Lexend', 'Lexend'),
    (r'Sounso|上首', '上首造字'),
    (r'Alibaba|阿里巴巴', 'Alibaba（阿里巴巴）'),
    (r'Xiaomi|小米', 'Xiaomi（小米）'),
    (r'Huawei|华为', 'Huawei（华为）'),
    (r'ByteDance|字节跳动', 'ByteDance（字节跳动）'),
    (r'Tencent|腾讯', 'Tencent（腾讯）'),
    (r'JetBrains', 'JetBrains'),
    (r'IBM\s+Corp', 'IBM'),
    (r'SIL\s+International', 'SIL'),
    (r'Dalton\s+Maag', 'Dalton Maag'),
    (r'TypeTogether', 'TypeTogether'),
    (r'Fontfabric', 'Fontfabric'),
    (r'Sandoll', 'Sandoll'),
    (r'YoonDesign', 'YoonDesign'),
    (r'Naver', 'Naver'),
    (r'LXGW|霞鹜', 'LXGW（霞鹜）'),
    (r'atelierAnchor', 'atelierAnchor（得意黑）'),
    (r'ZCOOL|站酷', '站酷（ZCOOL）'),
    (r'Tsanger|仓耳', 'Tsanger（仓耳）'),
    (r'TensenType|腾祥', 'TensenType（腾祥）'),
    (r'MakeFont|造字工房', 'MakeFont（造字工房）'),
    (r'Iwata', 'Iwata（岩田）'),
    (r'Motoya', 'Motoya'),
]

# Vendor URL (nameID 11) / Designer URL (nameID 12) 域名映射
VENDOR_URLS = [
    (r'founder\.com\.cn|foundertype\.com', 'Founder Type（方正）'),
    (r'hanyi\.com\.cn', 'Hanyi Fonts（汉仪）'),
    (r'dynacw\.com|dynacw\.co\.jp', 'DynaFont（华康）'),
    (r'arphic\.com', 'Arphic（文鼎）'),
    (r'morisawa\.co\.jp', 'Morisawa（森泽）'),
    (r'fontworks\.co\.jp', 'Fontworks'),
    (r'jiyu-kobo\.co\.jp', 'Jiyukobo（字游工房）'),
    (r'screen\.co\.jp', 'SCREEN（屏显字库）'),
    (r'adobe\.com', 'Adobe'),
    (r'fonts\.google\.com|google\.com/get/noto', 'Google（谷歌）'),
    (r'microsoft\.com', 'Microsoft（微软）'),
    (r'apple\.com', 'Apple（苹果）'),
    (r'monotype\.com|fonts\.com', 'Monotype（蒙纳）'),
    (r'linotype\.com', 'Linotype'),
    (r'justfont\.com', 'justfont'),
    (r'jetbrains\.com', 'JetBrains'),
    (r'ibm\.com', 'IBM'),
    (r'github\.com/lxgw', 'LXGW（霞鹜）'),
    (r'github\.com/be5invis/Sarasa', 'Sarasa（更纱黑体）'),
    (r'github\.com/atelier-anchor', 'atelierAnchor（得意黑）'),
    (r'github\.com/ButTaiwan', 'ButKo（源字型）'),
    (r'zcool\.com\.cn', '站酷（ZCOOL）'),
    (r'izihun\.com', '字魂'),
    (r'tsanger\.cn', 'Tsanger（仓耳）'),
    (r'makefont\.com', 'MakeFont（造字工房）'),
    (r'sandoll\.co\.kr', 'Sandoll'),
    (r'sil\.org', 'SIL'),
    (r'daltonmaag\.com', 'Dalton Maag'),
    (r'typetogether\.com', 'TypeTogether'),
]

_CUSTOM_RULES = {'vendors': {}, 'brands': [], 'urls': [], 'makers': []}


def load_custom_rules(path):
    """加载可选外置自定义规则 JSON 文件（存在则叠加，不存在则清空自定义覆盖）。"""
    global _CUSTOM_RULES
    _CUSTOM_RULES = {'vendors': {}, 'brands': [], 'urls': [], 'makers': []}
    if not path:
        return False
    rule_path = Path(path)
    if not rule_path.is_file():
        return False
    data = json.loads(rule_path.read_text(encoding='utf-8-sig'))
    if isinstance(data.get('vendors'), dict):
        _CUSTOM_RULES['vendors'] = {str(k).strip().upper(): str(v).strip() for k, v in data['vendors'].items() if k and v}
    for key in ('brands', 'urls', 'makers'):
        if isinstance(data.get(key), list):
            _CUSTOM_RULES[key] = [
                (str(item[0]), str(item[1]))
                for item in data[key]
                if isinstance(item, (list, tuple)) and len(item) == 2 and item[0] and item[1]
            ]
    return True


def names(row, ids=(1, 4, 6, 16)):
    return [n for f in row.get('faces', []) for key in ids for n in f.get('names', {}).get(str(key), [])]


def _match_patterns_list(items, patterns):
    """逐条独立匹配正则，避免拼接字符串导致 ^/$ 锚点仅对首尾生效。"""
    for pattern, label in patterns:
        for text in items:
            if re.search(pattern, text, re.I):
                return label
    return None


def vendor(row, ref):
    parts = Path(row['source']).parts
    filename = parts[-1]
    if len(parts) > 1:
        return EXISTING.get(parts[0], parts[0]), '原目录'

    all_brands = _CUSTOM_RULES['brands'] + BRANDS
    all_vendors = {**VENDORS, **_CUSTOM_RULES['vendors']}
    all_urls = _CUSTOM_RULES['urls'] + VENDOR_URLS
    all_makers = _CUSTOM_RULES['makers'] + KNOWN_MAKERS

    # 1. 文件名显式品牌/改版作者（优先覆盖继承的母体元数据）
    cleaned_filename = re.sub(r'^\d{4,5}[ _]+', '', filename)
    filename_candidates = [filename] if cleaned_filename == filename else [filename, cleaned_filename]
    matched = _match_patterns_list(filename_candidates, all_brands)
    if matched:
        return matched, '文件名标识'

    # 2. 参考目录精确归属
    if ref and ref[0] != '慎用':
        if ref[0] != '其他':
            return ref[0], '参考目录匹配'
        if len(ref) > 2:
            return ref[2], '参考目录匹配'

    # 3. 字体内部名称（逐条匹配，保留 ^ 锚点语义）
    internal_names = names(row, (1, 4, 6, 16))
    matched = _match_patterns_list(internal_names, all_brands)
    if matched:
        return matched, '字体内部名称'

    # 4. OS/2 厂商 4 字符标识（剔除工具占位符）
    os2_vendors = {
        f.get('vendor', '').replace('\x00', '').strip().upper()
        for f in row.get('faces', [])
    } - PLACEHOLDER_VENDORS
    if len(os2_vendors) == 1:
        code = next(iter(os2_vendors))
        if code in all_vendors:
            return all_vendors[code], 'OS2 厂商标识'

    # 5. Manufacturer 字段 (nameID 8)
    makers = names(row, (8,))
    matched = _match_patterns_list(makers, all_makers)
    if matched:
        return matched, '厂商名称字段'

    # 6. Vendor URL / Designer URL (nameID 11, 12)
    urls = names(row, (11, 12))
    matched = _match_patterns_list(urls, all_urls)
    if matched:
        return matched, '厂商链接字段'

    # 7. Copyright / Designer 兜底 (nameID 0, 9)
    fallback_meta = names(row, (9, 0))
    matched = _match_patterns_list(fallback_meta, all_makers)
    if matched:
        return matched, '版权/设计师字段'

    return '其他（厂商待确认）', '待确认'


LANGS = {'简体', '繁体', '简繁', '日文', '韩文', '英文', '其他', 'CJK', '地区版', '符号', '图案', '假名', '输简得繁'}
LANG_ALIAS = {
    '英文': '西文', '其他': '其他文字', '图案': '符号与图案', '符号': '符号与图案',
    'CJK': 'CJK 多语言', '地区版': 'CJK 地区版',
}

JP_MAKERS = {
    'Morisawa（森泽）', 'Fontworks', 'Jiyukobo（字游工房）', 'TypeBank',
    'Showa（昭和书体）', 'Sha-Ken（写研）', 'DNP（大日本印刷）',
    'Hakusyu（白舟书体）', 'Iwata（岩田）', 'Motoya', 'IPA', 'M PLUS',
}
CN_MAKERS = {
    'Founder Type（方正）', 'Hanyi Fonts（汉仪）', 'SinoType（华文）',
    'TensenType（腾祥）', 'Tsanger（仓耳）', 'MakeFont（造字工房）',
    'Alibaba（阿里巴巴）', 'Xiaomi（小米）', 'Huawei（华为）', 'OPPO', 'vivo',
    'ByteDance（字节跳动）', 'Tencent（腾讯）', 'LXGW（霞鹜）', '站酷（ZCOOL）',
    '字魂', '上首造字', '文泉驿', '优设字库', '庞门正道', 'atelierAnchor（得意黑）',
}

# 支持驼峰与下划线分隔的地区标识匹配（如 PingFangSC / NotoSans_TC / SourceHanSansCN）
RE_CJK_REGIONAL = re.compile(r'(?:Sans|Serif|Mono|Gothic|Mincho)(?:CN|TW|HK|JP|KR|SC|TC)(?:$|[^A-Za-z])')
RE_GB_BOTH = re.compile(r'GB18030|GBK|简繁|簡繁', re.I)
RE_TRAD_NAME = re.compile(
    r'繁体|繁體|BIG[\s._-]?5|(?:^|[_\s-]|(?<=[a-z]))(?:B5|TC|HK|TW|HKSCS)(?=$|[^A-Za-z])',
    re.I,
)
RE_SIMP_NAME = re.compile(
    r'简体|簡體|GB2312|(?:^|[_\s-]|(?<=[a-z]))(?:GB|SC|CN)(?=$|[^A-Za-z])',
    re.I,
)
RE_JP_NAME = re.compile(
    r'(?:^|[_\s-]|(?<=[a-z]))(?:JP|JPN)(?=$|[^A-Za-z])|仮名|かな|カナ|Pr[56]N|Pro[56]N|JIS2004|StdN',
    re.I,
)
RE_KR_NAME = re.compile(r'(?:^|[_\s-]|(?<=[a-z]))(?:KR|KOR)(?=$|[^A-Za-z])|Hangul|한글', re.I)


def _classify_from_stats(stats, maker, name_hint=''):
    """依据实测 cmap 探针统计精准判定语言/字符集。"""
    cjk = stats['cjk_count']
    kana = stats['kana_count']
    hangul = stats['hangul_count']
    latin = stats['latin_letters']
    simp_r = stats['simp_ratio']
    trad_r = stats['trad_ratio']
    jp_r = stats['jp_only_ratio']

    # 彩色/纯符号字体（无足够字母与汉字）
    if cjk < 20 and kana < 20 and hangul < 20 and latin < 20:
        if stats['has_color_table'] or stats['emoji_count'] >= 20 or stats['symbol_count'] >= 20:
            return '符号与图案', '实际字符映射'

    # 韩文字体（含大量韩文音节且无大规模中/日汉字覆盖）
    if hangul >= 500 and cjk < 15000 and simp_r < 0.5 and trad_r < 0.5:
        return '韩文', '实际字符映射'

    # 汉字类字体细分：简繁 / 简体 / 繁体 / 日文 / CJK 多语言
    if cjk >= 50:
        # 1. CJK 多语言：覆盖海量汉字且同时包含假名与韩文，或超 20,000 汉字+假名
        if (cjk >= 18000 and kana >= 100 and hangul >= 500) or (cjk >= 25000 and kana >= 100):
            return 'CJK 多语言', '实际字符映射'

        # 2. 简繁双高覆盖（GBK / GB18030 / 全字库中文）
        if simp_r >= 0.70 and trad_r >= 0.70:
            # 少数大型日文字体（如 Pro6N / 跨区字库）也可能命中较高简繁，结合厂商与名称倾向判断
            if maker in JP_MAKERS and kana >= 120 and jp_r >= 0.85 and name_hint != '简繁':
                return '日文', '厂商及字符映射'
            return '简繁', '实际字符映射'

        # 3. 纯简体（注意 GB2312 原生含 169 个假名，严禁因假名误判日文！）
        if simp_r >= 0.60 and trad_r < 0.45:
            return '简体', '实际字符映射'

        # 4. 纯繁体（Big5 / 港台字库）
        if trad_r >= 0.60 and simp_r < 0.45:
            return '繁体', '实际字符映射'

        # 5. 日文字体：具备较完整假名 + 日文新字体（且不含大量简体特有字）
        if kana >= 80 and simp_r < 0.45 and (jp_r >= 0.45 or maker in JP_MAKERS or trad_r < 0.55):
            return '日文', '实际字符映射'

        # 6. 少量汉字（如标题精选/手写字库）按相对命中倾向决策
        if simp_r >= 0.25 and simp_r >= trad_r * 1.8:
            return '简体', '实际字符映射'
        if trad_r >= 0.25 and trad_r >= simp_r * 1.8:
            return '繁体', '实际字符映射'
        if simp_r >= 0.25 and trad_r >= 0.25:
            return '简繁', '实际字符映射'
        if kana >= 40 and simp_r < 0.2 and trad_r < 0.2:
            return '日文', '实际字符映射'
        if maker in JP_MAKERS:
            return '日文', '厂商及字符映射'
        if maker in CN_MAKERS:
            return '中文（待分简繁）', '厂商及字符映射'
        return '中文或日文（待确认）', '实际字符映射'

    if hangul >= 50:
        return '韩文', '实际字符映射'
    if kana >= 20:
        return '日文假名', '实际字符映射'

    for key, label in (
        ('thai_count', '泰文'),
        ('arabic_count', '阿拉伯文'),
        ('hebrew_count', '希伯来文'),
        ('devanagari_count', '天城文'),
        ('cyrillic_count', '西里尔文'),
        ('greek_count', '希腊文'),
    ):
        if stats[key] >= 20:
            return label, '实际字符映射'

    if latin >= 26:
        return '西文', '实际字符映射'
    if stats['symbol_count'] >= 10:
        return '符号与图案', '实际字符映射'
    return None, ''


def language_detail(row, ref, maker):
    """返回 (language, basis, warnings)，结合参考目录、名称与实测 cmap 交叉验证。"""
    warnings = []
    parts = Path(row['source']).parts
    paths = {
        'Japanese': '日文', 'Korean': '韩文', 'Latin': '西文',
        'Simplified Chinese': '简体', 'Traditional Chinese': '繁体', 'Others': '其他文字',
    }
    for part in parts[:-1]:
        if part in paths:
            return paths[part], '原目录', warnings

    stats = script_probes.merge_script_stats(row.get('faces', []))
    text_items = [unicodedata.normalize('NFKC', item) for item in ([parts[-1]] + names(row))]
    text = ' | '.join(text_items)

    # 1. 参考目录精确归属（若与实测无严重矛盾，保持与既有体系一致）
    if ref:
        for part in ref[1:]:
            if part in LANGS:
                return LANG_ALIAS.get(part, part), '参考目录', warnings

    # 2. 思源 / Noto CJK 明确多语言或地区版
    if re.search(r'Source[\s_-]?Han|思源|(?<![A-Za-z])Noto.*CJK', text, re.I):
        if RE_CJK_REGIONAL.search(text):
            return 'CJK 地区版', '名称', warnings
        return 'CJK 多语言', '名称', warnings

    # 提取名称标称倾向
    name_lang = None
    name_basis = ''
    if RE_GB_BOTH.search(text):
        name_lang, name_basis = '简繁', '名称标称'
    elif RE_TRAD_NAME.search(text):
        name_lang, name_basis = '繁体', '名称'
    elif RE_SIMP_NAME.search(text):
        name_lang, name_basis = '简体', '名称'
    elif RE_JP_NAME.search(text):
        name_lang, name_basis = '日文', '名称'
    elif RE_KR_NAME.search(text):
        name_lang, name_basis = '韩文', '名称'

    # 3. 若有实测 cmap 探针统计，优先做交叉验证与校正
    if stats is not None:
        # 特殊检测：伪 GBK（标称 GBK/简繁但实测缺失大量繁体常用字）
        if name_lang == '简繁' and stats['simp_ratio'] >= 0.60 and stats['trad_ratio'] < 0.45:
            warnings.append('标称 GBK/简繁但实测缺少大量繁体常用字（疑似伪 GBK），已归入简体')
            return '简体', '实际字符映射校正（伪 GBK）', warnings
        # 名称标称简体但实测简繁双全（如冬青黑体简体中文 GB18030）
        if name_lang == '简体' and stats['simp_ratio'] >= 0.80 and stats['trad_ratio'] >= 0.80:
            return '简繁', '实际字符映射校正', warnings
        # 名称标称与实测一致，直接确认
        if name_lang in {'简体', '繁体', '简繁', '日文', '韩文'}:
            if name_lang == '简体' and stats['simp_ratio'] >= 0.45:
                return '简体', name_basis + '及字符映射', warnings
            if name_lang == '繁体' and stats['trad_ratio'] >= 0.45:
                return '繁体', name_basis + '及字符映射', warnings
            if name_lang == '简繁' and stats['simp_ratio'] >= 0.65 and stats['trad_ratio'] >= 0.65:
                return '简繁', name_basis + '及字符映射', warnings
            if name_lang == '日文' and stats['kana_count'] >= 50:
                return '日文', name_basis + '及字符映射', warnings
            if name_lang == '韩文' and stats['hangul_count'] >= 50:
                return '韩文', name_basis + '及字符映射', warnings

        probed_lang, probed_basis = _classify_from_stats(stats, maker, name_hint=name_lang or '')
        if probed_lang:
            return probed_lang, probed_basis, warnings

    # 4. 无 cmap 统计时回退名称标称与 OS/2 codepages
    if name_lang:
        return name_lang, name_basis, warnings

    cps = 0
    for f in row.get('faces', []):
        cps |= f.get('codepages', 0)
    cjk = {k for k, bit in [('日文', 17), ('简体', 18), ('繁体', 20), ('韩文', 19), ('韩文', 21)] if cps & (1 << bit)}
    if cjk == {'简体', '繁体'}:
        return '简繁', '字符集标记', warnings
    if len(cjk) == 1:
        return next(iter(cjk)), '字符集标记', warnings
    if cjk:
        if maker in JP_MAKERS:
            return '日文', '厂商及字符集', warnings
        if maker in CN_MAKERS:
            return '中文（待分简繁）', '厂商及字符集', warnings
        return 'CJK 多语言', '字符集标记', warnings
    if cps & (1 << 16):
        return '泰文', '字符集标记', warnings
    if cps & ((1 << 5) | (1 << 6)):
        return '希伯来文与阿拉伯文', '字符集标记', warnings
    if any('\u4e00' <= ch <= '\u9fff' for ch in ' '.join(names(row, (1, 16)))):
        return '中文或日文（待确认）', '名称待确认', warnings
    if cps & 1:
        return '西文', '字符集标记', warnings
    return '语言待确认', '缺少标记', warnings


def language(row, ref, maker):
    lang, basis, _ = language_detail(row, ref, maker)
    return lang, basis


STYLE = re.compile(
    r'(?:'
    r'[\s_-]+(?:Extra|Ultra|Semi|Demi)?[\s_-]*(?:Bold|Light|Heavy|Medium|Regular|Roman|Normal|Italic|Oblique|Thin|Black|Book|Hairline|Extralight|Ultralight|Semibold|Demibold|Extrabold|Ultrabold)'
    r'|[\s_-]+(?:Extra|Ultra|Semi)?[\s_-]*(?:Condensed|Cond|Compressed|Narrow|Expanded|Extended|Wide)'
    r'|[\s_-]*W[1-9](?:$|(?=\s))'
    r'|[\s_-]+[ELMRBDHU]'
    r'|[\s_-]*(?:特细|超细|极细|细体|常规|常规体|标准|标准体|中等|中黑|中粗|粗体|特粗|超粗|重黑|極細|細體|常規|標準|粗體)'
    r')$',
    re.I,
)

# Windows langID 挑选优先级：简中 > 繁中/港 > 日文 > 韩文 > 英文 > 其他
_LANG_PRIORITY = {
    0x0804: 0,  # zh-CN
    0x1004: 1,  # zh-SG
    0x0404: 2,  # zh-TW
    0x0C04: 3,  # zh-HK
    0x1404: 4,  # zh-MO
    0x0411: 5,  # ja-JP
    0x0412: 6,  # ko-KR
    0x0409: 7,  # en-US
}


def _is_mojibake(value):
    if not value or any(c in value for c in '\ufffd±¥æ'):
        return True
    # 检测 Shift-JIS / GBK 误按 Latin-1 解码导致的高密度 Latin-1 Supplement 乱码
    high_latin = sum(0x00A0 <= ord(c) <= 0x00FF for c in value)
    if len(value) >= 4 and high_latin / len(value) > 0.4 and not any('\u3040' <= c <= '\u9fff' for c in value):
        return True
    return False


def _pick_face_family(face, fallback_stem):
    localized = face.get('localized_names')
    if localized:
        valid = [item for item in localized if len(item) == 4 and not _is_mojibake(item[3])]
        if valid:
            def rank(item):
                name_id, platform_id, lang_id, text = item
                has_cjk = any('\u3040' <= c <= '\u9fff' or '\uac00' <= c <= '\ud7a3' for c in text)
                lang_rank = _LANG_PRIORITY.get(lang_id, 10 if has_cjk else 20) if platform_id == 3 else (8 if has_cjk else 25)
                # nameID=16 (Typographic Family) 优先于 nameID=1
                return (0 if name_id == 16 else 1, lang_rank, 0 if platform_id == 3 else 1, len(text))

            return min(valid, key=rank)[3]

    candidates = face.get('names', {}).get('16') or face.get('names', {}).get('1') or []
    clean = [n for n in candidates if not _is_mojibake(n)]
    cjk = [n for n in clean if any('\u3040' <= c <= '\u9fff' or '\uac00' <= c <= '\ud7a3' for c in n)]
    if cjk:
        return cjk[0]
    if clean:
        return clean[0]
    return candidates[0] if candidates else fallback_stem


def family(row):
    fallback_stem = Path(row['source']).stem
    values = []
    for face in row.get('faces', []):
        raw_value = _pick_face_family(face, fallback_stem)
        value = raw_value
        last = None
        while value and value != last:
            last = value
            value = STYLE.sub('', value).strip()
        values.append(value or raw_value)
    unique = list(dict.fromkeys(v for v in values if v))
    if not unique:
        return safe(fallback_stem)
    if len(unique) > 1:
        return safe(fallback_stem + '（字体合集）')
    return safe(unique[0])
