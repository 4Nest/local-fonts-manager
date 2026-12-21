"""零依赖 Unicode 脚本与 CJK 简繁日韩特征探针分析模块。"""

# 纯大陆简体高频特有字（120 字）：主要采用简体偏旁，在传统 Big5 与日文 JIS X 0208 中均不存在。
SIMP_ONLY_CHARS = (
    "说话语请让谢议认识记证计设词详调评课谁谈谓读讲许论访试诗诚诺"
    "钟钢钱钻铁铃铅铜铝银铸铺链销锁锋错锦键镇镜门闪闭问闯闲间闷闹"
    "闻阀阁阅阔级组织线结经绘续维练终给继绝综绿缩统红约纪纯纲纳纵"
    "财责贤败账货质贩贪贫购贯贱贴贵贷贸费贺贼资赏赔赖赚赛赞赠赢车"
    "轨转轮软轻载较辅辆辈辉辑输辖马驰驱驶驻驾验骏骑骗鸟鸡鸣鸭鸦鹅"
    "鸿鹊鹏鹤鹰鱼鲁鲜鲤页顶项顺须顾顿颁颂预领颇频颖题颜额风飘飞东"
    "书华长见观视觉览规龙齐齿韦韩饭饮饰饱馆饿饼饺产业严乡买卖云亿"
)

# 纯繁体高频特有字（120 字）：避开大陆简体与日文常用新字体重合字形，在 GB2312 与常见 JIS 中不存在。
TRAD_ONLY_CHARS = (
    "國體學發廣點邊過這為從眾業嚴樂義習鄉買亂雲亞產親億僅價優會偉"
    "傳傷倫偽關觀視覺讓議賣實漢彙處顯驗證選擇創導檢認識錄聯繪續維"
    "練繼綜總對氣當畫盡燈燒熱愛獨環現電飛齊齒龍龜區醫單衛廳歷壓參"
    "雙變號聽啟員響團園圍圖場塊堅壇報執擴掃揚護擬擁換據擺無舊曉暫"
    "術雜權條來楊極槍櫃樹橋檔樓歡歲歸匯湯溝澤潔濟濃測淺滿濫灘說語"
    "請謝計設詞調評課談讀講許論訪試詩誠諾鍾鋼錢鑽鐵鈴鉛銅鋁銀鑄鏈"
)

# 日文特有新字体与国字（40 字）：在纯简体 GB2312 与纯繁体 Big5 中极少同时出现。
JP_ONLY_CHARS = (
    "駅広桜黒図読売仏変辺伝転点鉄発髪払弁歩穂"
    "宝豊毎満薬訳両緑礼歴恋労録湾込働畑辻峠枠"
)

# 香港增补常用粤语字（16 字）。
HKSCS_CHARS = "嘅喺咗啲唔嘢睇攞冇佢咁嗰㗎噃啩乜"

SIMP_ONLY_CP = frozenset(ord(ch) for ch in SIMP_ONLY_CHARS)
TRAD_ONLY_CP = frozenset(ord(ch) for ch in TRAD_ONLY_CHARS)
JP_ONLY_CP = frozenset(ord(ch) for ch in JP_ONLY_CHARS)
HKSCS_CP = frozenset(ord(ch) for ch in HKSCS_CHARS)


def analyze_codepoints(codepoints, has_color_table=False):
    """统计字体 Unicode 码位集合的脚本分布与简繁日韩探针覆盖率。"""
    cjk_count = 0
    hiragana_count = 0
    katakana_count = 0
    hangul_count = 0
    latin_letters = 0
    cyrillic_count = 0
    greek_count = 0
    thai_count = 0
    arabic_count = 0
    hebrew_count = 0
    devanagari_count = 0
    symbol_count = 0
    emoji_count = 0
    simp_hits = 0
    trad_hits = 0
    jp_only_hits = 0
    hkscs_hits = 0

    for cp in codepoints:
        if 0x3400 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF or 0x20000 <= cp <= 0x323AF:
            cjk_count += 1
            if cp in SIMP_ONLY_CP:
                simp_hits += 1
            if cp in TRAD_ONLY_CP:
                trad_hits += 1
            if cp in JP_ONLY_CP:
                jp_only_hits += 1
            if cp in HKSCS_CP:
                hkscs_hits += 1
        elif 0x3041 <= cp <= 0x3096:
            hiragana_count += 1
        elif 0x30A1 <= cp <= 0x30FA:
            katakana_count += 1
        elif 0xAC00 <= cp <= 0xD7A3:
            hangul_count += 1
        elif 65 <= cp <= 90 or 97 <= cp <= 122:
            latin_letters += 1
        elif 0x0400 <= cp <= 0x04FF:
            cyrillic_count += 1
        elif 0x0370 <= cp <= 0x03FF:
            greek_count += 1
        elif 0x0E00 <= cp <= 0x0E7F:
            thai_count += 1
        elif 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F:
            arabic_count += 1
        elif 0x0590 <= cp <= 0x05FF:
            hebrew_count += 1
        elif 0x0900 <= cp <= 0x097F:
            devanagari_count += 1
        elif 0x1F300 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF:
            emoji_count += 1
            symbol_count += 1
        elif 0x2000 <= cp <= 0x2BFF or 0xE000 <= cp <= 0xF8FF:
            symbol_count += 1

    kana_count = hiragana_count + katakana_count
    return {
        "total": len(codepoints),
        "cjk_count": cjk_count,
        "hiragana_count": hiragana_count,
        "katakana_count": katakana_count,
        "kana_count": kana_count,
        "hangul_count": hangul_count,
        "latin_letters": latin_letters,
        "cyrillic_count": cyrillic_count,
        "greek_count": greek_count,
        "thai_count": thai_count,
        "arabic_count": arabic_count,
        "hebrew_count": hebrew_count,
        "devanagari_count": devanagari_count,
        "symbol_count": symbol_count,
        "emoji_count": emoji_count,
        "simp_hits": simp_hits,
        "trad_hits": trad_hits,
        "jp_only_hits": jp_only_hits,
        "hkscs_hits": hkscs_hits,
        "simp_ratio": round(simp_hits / len(SIMP_ONLY_CP), 4),
        "trad_ratio": round(trad_hits / len(TRAD_ONLY_CP), 4),
        "jp_only_ratio": round(jp_only_hits / len(JP_ONLY_CP), 4),
        "has_color_table": bool(has_color_table),
    }


def merge_script_stats(faces):
    """合并多字面（TTC/OTC）的脚本统计：取最大值以代表整个合集的最高覆盖能力。"""
    stats_list = [face.get("script_stats") for face in faces if face.get("script_stats")]
    if not stats_list:
        return None
    if len(stats_list) == 1:
        return dict(stats_list[0])
    merged = {}
    for key in stats_list[0]:
        if key == "has_color_table":
            merged[key] = any(item.get(key) for item in stats_list)
        else:
            merged[key] = max(item.get(key, 0) for item in stats_list)
    return merged
