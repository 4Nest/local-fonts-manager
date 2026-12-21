"""字体分类准确度、单趟流式指纹、高效去重与只读审计专项测试。"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

import classification
import font_ingest
import health
import script_probes


def build_test_font(
    path: Path,
    *,
    family="Test Font",
    style="Regular",
    ps_name=None,
    vendor_id="UKWN",
    manufacturer="",
    vendor_url="",
    copyright_text="",
    designer="",
    extra_chars="",
    localized_families=None,
    revision=1,
):
    chars = " ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789" + extra_chars
    unique_chars = list(dict.fromkeys(chars))
    order = [".notdef"] + [f"uni{ord(c):04X}" for c in unique_chars]
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({ord(c): f"uni{ord(c):04X}" for c in unique_chars})
    glyphs = {}
    for gname in order:
        pen = TTGlyphPen(None)
        if gname != "uni0020":
            pen.moveTo((50, 0))
            pen.lineTo((500 + revision, 0))
            pen.lineTo((250, 700))
            pen.closePath()
        glyphs[gname] = pen.glyph()
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({g: (600, 0) for g in order})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    names = {
        "familyName": family,
        "styleName": style,
        "uniqueFontIdentifier": f"{family}-{revision}",
        "fullName": f"{family} {style}",
        "psName": ps_name or (family.replace(" ", "") + "-" + style),
        "version": f"Version 1.{revision}",
    }
    if copyright_text:
        names["copyright"] = copyright_text
    if manufacturer:
        names["manufacturer"] = manufacturer
    if designer:
        names["designer"] = designer
    if vendor_url:
        names["vendorURL"] = vendor_url
    builder.setupNameTable(names)
    if localized_families:
        name_table = builder.font["name"]
        for name_id, lang_id, text in localized_families:
            name_table.setName(text, name_id, 3, 1, lang_id)
    builder.setupOS2(
        sTypoAscender=800,
        sTypoDescender=-200,
        usWinAscent=800,
        usWinDescent=200,
        achVendID=vendor_id.ljust(4)[:4],
    )
    builder.setupPost()
    builder.setupMaxp()
    path.parent.mkdir(parents=True, exist_ok=True)
    builder.save(path)


class ClassificationAndDedupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="font-opt-test-")
        self.root = Path(self.tmp.name) / "Fonts"
        self.root.mkdir()
        classification.load_custom_rules(None)
        health.ROOT = self.root

    def tearDown(self):
        classification.load_custom_rules(None)
        self.tmp.cleanup()

    def _inspect(self, path: Path):
        rel = path.relative_to(self.root).as_posix()
        st = path.stat()
        return health.inspect({"source": rel, "original_source": path.name, "size": st.st_size, "mtime_ns": st.st_mtime_ns})

    def test_language_probes_distinguish_simp_trad_both_jp_and_fake_gbk(self):
        hiragana = "".join(chr(c) for c in range(0x3041, 0x3094))
        katakana = "".join(chr(c) for c in range(0x30A1, 0x30F4))

        # 1. GB2312 简体（原生含 169 个日文假名，不能再被误判为日文！）
        simp_font = self.root / "待入库" / "DemoSimp.ttf"
        build_test_font(simp_font, family="演示简体中文", extra_chars=script_probes.SIMP_ONLY_CHARS + hiragana + katakana)
        scan = self._inspect(simp_font)
        lang, _, warnings = classification.language_detail({**scan, "source": simp_font.name}, None, "其他（厂商待确认）")
        self.assertEqual(lang, "简体")
        self.assertEqual(warnings, [])

        # 2. 伪 GBK：名称宣称 GBK，实际仅含简体字符
        fake_gbk = self.root / "待入库" / "DemoFontGBK.ttf"
        build_test_font(fake_gbk, family="DemoFont GBK", extra_chars=script_probes.SIMP_ONLY_CHARS)
        scan = self._inspect(fake_gbk)
        lang, _, warnings = classification.language_detail({**scan, "source": fake_gbk.name}, None, "其他（厂商待确认）")
        self.assertEqual(lang, "简体")
        self.assertTrue(any("伪 GBK" in w for w in warnings))

        # 3. 真正简繁双全
        both_font = self.root / "待入库" / "DemoBoth.ttf"
        build_test_font(
            both_font,
            family="DemoBoth",
            extra_chars=script_probes.SIMP_ONLY_CHARS + script_probes.TRAD_ONLY_CHARS,
        )
        scan = self._inspect(both_font)
        lang, _, _ = classification.language_detail({**scan, "source": both_font.name}, None, "其他（厂商待确认）")
        self.assertEqual(lang, "简繁")

        # 4. 纯繁体
        trad_font = self.root / "待入库" / "DemoTrad.ttf"
        build_test_font(trad_font, family="DemoTrad", extra_chars=script_probes.TRAD_ONLY_CHARS)
        scan = self._inspect(trad_font)
        lang, _, _ = classification.language_detail({**scan, "source": trad_font.name}, None, "其他（厂商待确认）")
        self.assertEqual(lang, "繁体")

        # 5. 日文字体（假名 + 日文特有新字体 + JIS 汉字）
        jp_font = self.root / "待入库" / "DemoJP.ttf"
        extra_kanji = "".join(chr(c) for c in range(0x4E00, 0x4E40))
        build_test_font(jp_font, family="DemoJP", extra_chars=hiragana + katakana + script_probes.JP_ONLY_CHARS + extra_kanji)
        scan = self._inspect(jp_font)
        lang, _, _ = classification.language_detail({**scan, "source": jp_font.name}, None, "其他（厂商待确认）")
        self.assertEqual(lang, "日文")

        # 6. 驼峰与下划线地区名边界（PingFangSC / Demo_TC）
        self.assertEqual(
            classification.language({"source": "PingFangSC-Regular.ttf", "faces": []}, None, "Apple（苹果）")[0],
            "简体",
        )
        self.assertEqual(
            classification.language({"source": "Demo_TC.ttf", "faces": []}, None, "其他（厂商待确认）")[0],
            "繁体",
        )

    def test_vendor_layered_matching_fixes_anchors_851_and_uses_urls_copyright(self):
        # 1. 修复逐条匹配：第二条内部名称以 ^FZ 开头应命中方正
        row = {"source": "custom.ttf", "faces": [{"names": {"1": ["Generic"], "6": ["FZHei-B01"]}, "vendor": "UKWN"}]}
        self.assertEqual(classification.vendor(row, None)[0], "Founder Type（方正）")

        # 2. 修复 851 误伤：版本号/编号中的 851 不应判为 851 手写字体
        row_851_num = {"source": "Font_v1.851.ttf", "faces": [{"names": {"1": ["Clean Sans 851"]}, "vendor": "UKWN"}]}
        self.assertNotEqual(classification.vendor(row_851_num, None)[0], "851（手写字体）")
        row_851_real = {"source": "851tegaki_zatsu.ttf", "faces": [{"names": {"1": ["851tegaki"]}, "vendor": "UKWN"}]}
        self.assertEqual(classification.vendor(row_851_real, None)[0], "851（手写字体）")

        # 3. 过滤占位 OS/2 厂商码并走 nameID=11 Vendor URL 命中
        f_url = self.root / "待入库" / "url_test.ttf"
        build_test_font(f_url, family="Mystery Sans", vendor_id="PfEd", vendor_url="https://www.jetbrains.com/lp/mono/")
        scan = self._inspect(f_url)
        self.assertEqual(classification.vendor({**scan, "source": f_url.name}, None), ("JetBrains", "厂商链接字段"))

        # 4. Copyright 兜底命中
        f_copy = self.root / "待入库" / "copy_test.ttf"
        build_test_font(f_copy, family="Mystery Serif", vendor_id="UKWN", copyright_text="Copyright 2024 Xiaomi Inc.")
        scan = self._inspect(f_copy)
        self.assertEqual(classification.vendor({**scan, "source": f_copy.name}, None), ("Xiaomi（小米）", "版权/设计师字段"))

        # 5. 外置自定义规则叠加
        rules_file = self.root / "custom_rules.json"
        rules_file.write_text(json.dumps({"brands": [["MyStudio", "我的字坊"]]}, ensure_ascii=False), encoding="utf-8")
        self.assertTrue(classification.load_custom_rules(rules_file))
        self.assertEqual(
            classification.vendor({"source": "MyStudioSans.ttf", "faces": []}, None)[0],
            "我的字坊",
        )

    def test_family_prefers_zh_cn_lang_id_and_strips_weight_suffixes(self):
        path = self.root / "待入库" / "MultiLang.ttf"
        build_test_font(
            path,
            family="Demo Sans SemiBold",
            style="SemiBold",
            localized_families=[
                (16, 0x0409, "Demo Sans SemiBold"),
                (16, 0x0411, "デモサンズ"),
                (16, 0x0804, "演示黑体 粗体"),
            ],
        )
        scan = self._inspect(path)
        self.assertEqual(classification.family({**scan, "source": path.name}), "演示黑体")

    def test_single_pass_fingerprint_matches_legacy_sample_byte_for_byte(self):
        for size in (0, 1024, 65536, 100000, 300000):
            p = self.root / f"bin_{size}.ttf"
            data = os.urandom(size)
            p.write_bytes(data)
            # 计算传统三段 seek 抽样哈希
            expected_sample = hashlib.sha256()
            for offset in sorted({0, max(0, size // 2 - 32768), max(0, size - 65536)}):
                expected_sample.update(data[offset : offset + 65536])
            expected_sha = hashlib.sha256(data).hexdigest()

            _, full_sha, full_sample = font_ingest.fingerprint(p, full=True)
            _, _, fast_sample = font_ingest.fingerprint(p, full=False)
            self.assertEqual(full_sha, expected_sha)
            self.assertEqual(full_sample, expected_sample.hexdigest())
            self.assertEqual(fast_sample, expected_sample.hexdigest())

    def test_audit_classification_is_read_only_and_reports_diffs(self):
        cfg = {
            "root": str(self.root),
            "inbox": "待入库",
            "library": "完整包",
            "duplicates": "_入库重复备份",
            "review": "_入库待检查",
            "attachments": "附件与原有脚本/自动入库附件",
            "stable_seconds": 60,
            "poll_seconds": 1,
            "retry_seconds": 1,
            "smb_attributes": False,
        }
        worker = font_ingest.Importer(cfg, Path(self.tmp.name) / "state")
        try:
            old_path = worker.library / "其他（厂商待确认）" / "中文（待分简繁）" / "旧名" / "sample.ttf"
            build_test_font(
                old_path,
                family="演示新黑 粗体",
                vendor_id="UKWN",
                vendor_url="https://www.hanyi.com.cn",
                extra_chars=script_probes.SIMP_ONLY_CHARS,
            )
            report = worker.audit_classification()
            self.assertEqual(report["scanned"], 1)
            self.assertEqual(report["diff_count"], 1)
            diff = report["diffs"][0]
            self.assertEqual(diff["proposed"]["vendor"], "Hanyi Fonts（汉仪）")
            self.assertEqual(diff["proposed"]["language"], "简体")
            self.assertEqual(diff["proposed"]["family"], "演示新黑")
            # 确认原文件未被移动
            self.assertTrue(old_path.is_file())
            self.assertTrue((worker.app / "分类审计报告.json").is_file())
            self.assertTrue((worker.app / "分类审计报告.md").is_file())
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
