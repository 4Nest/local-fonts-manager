import io
import json

import pytest
from fontTools.ttLib import TTFont
from PIL import Image

from font_manager.library import Library


def test_refresh_preserves_organization_and_failed_refresh_keeps_index(library):
    font = library.search("Test Sans")["items"][0]
    collection = library.create_collection("字幕候选")
    library.annotate(
        [font["id"]], favorite=True, tags=["字幕", "待看"], note="测试备注", collection_id=collection["id"]
    )
    library.refresh()
    reloaded = Library(library.settings)
    assert reloaded.search(favorite=True)["total"] == 1
    assert reloaded.search(tag="字幕", collection=collection["id"])["total"] == 1
    assert reloaded.get(font["id"])["note"] == "测试备注"
    (library.root / "字体目录.html").write_text("incomplete write")
    with pytest.raises(ValueError, match="格式无法识别"):
        library.refresh()
    assert library.search()["total"] == 3
    assert library.get(font["id"])["tags"] == ["字幕", "待看"]


def test_batch_is_atomic_and_collection_removal_does_not_delete_font(library):
    font = library.search("Test Sans")["items"][0]
    with pytest.raises(KeyError):
        library.annotate([font["id"], "missing-id"], favorite=True)
    assert not library.get(font["id"])["favorite"]
    collection = library.create_collection("字幕")
    library.annotate([font["id"]], collection_id=collection["id"], tags=["Tag"])
    path = library.path(font["id"])
    library.delete_collection(collection["id"])
    assert path.exists()
    assert library.get(font["id"])["tags"] == ["Tag"]
    assert library.get(font["id"])["collections"] == []


def test_search_covers_unicode_names_and_filters_and_paginates(library):
    assert library.search("test sans", language="西文")["total"] == 1
    assert library.search("别名", format="TTC")["total"] == 1
    first = library.search(limit=2)
    second = library.search(limit=2, offset=2)
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    assert not {r["id"] for r in first["items"]} & {r["id"] for r in second["items"]}


def test_path_guard_rejects_traversal_and_symlink_escape(library, tmp_path):
    for value in ("../secret.ttf", "/etc/passwd", "完整包/../../secret.ttf", "完整包\\..\\secret.ttf"):
        with pytest.raises(ValueError):
            library.checked(value)
    outside = tmp_path / "outside.ttf"
    outside.write_bytes(b"outside")
    link = library.root / "完整包/link.ttf"
    link.symlink_to(outside)
    with pytest.raises(ValueError):
        library.checked("完整包/link.ttf")


def test_ttc_face_selection_coverage_and_subset_are_real(library):
    font = library.search(format="TTC")["items"][0]
    latin = library.details(font["id"], face=0, text="A山海")
    chinese = library.details(font["id"], face=1, text="A山海😀")
    assert latin["face_count"] == 2
    assert latin["missing_characters"] == ["山", "海"]
    assert chinese["missing_characters"] == ["😀"]
    preview = library.preview_font(font["id"], "A山海😀", face=1)
    with TTFont(preview) as result:
        assert {ord("A"), ord("山"), ord("海")} <= set(result.getBestCmap())
        assert ord("B") not in result.getBestCmap()
    assert json.loads(preview.with_suffix(".json").read_text()) == ["😀"]
    image = Image.open(io.BytesIO(library.preview_image(font["id"], "A山海", face=1)))
    assert image.format == "PNG" and image.width == 1200
    assert image.getextrema()[0][0] < 255  # Actual drawn glyphs, not a blank image.
    with pytest.raises(ValueError, match="不支持当前文本"):
        library.preview_image(font["id"], "山海", face=0)
    with pytest.raises(ValueError, match="face"):
        library.details(font["id"], face=2)


def test_full_scan_excludes_backups_and_reconciles_missing_files(library):
    removed = library.search("Test Sans")["items"][0]
    library.annotate([removed["id"]], favorite=True)
    library.path(removed["id"]).unlink()
    (library.root / "_入库重复备份").mkdir()
    (library.root / "_入库重复备份/ignored.ttf").write_bytes(b"not a font")
    assert library.refresh("scan")["indexed"] == 2
    assert library.search()["total"] == 2
    assert library.search(favorite=True)["total"] == 0


def test_delete_font_removes_file_organization_and_catalog_entry(library):
    font = library.search("Test Sans")["items"][0]
    collection = library.create_collection("待删除")
    library.annotate([font["id"]], favorite=True, tags=["删除"], collection_id=collection["id"])
    path = library.path(font["id"])

    result = library.delete_font(font["id"])

    assert result["warning"] is None
    assert not path.exists()
    assert library.search()["total"] == 2
    with pytest.raises(KeyError):
        library.get(font["id"])
    with library.db() as db:
        assert not db.execute("SELECT 1 FROM annotations WHERE font_id=?", (font["id"],)).fetchone()
        assert not db.execute("SELECT 1 FROM members WHERE font_id=?", (font["id"],)).fetchone()
    page = (library.root / "字体目录.html").read_text()
    entries = json.loads(page.split("const data=", 1)[1].split(";const $=", 1)[0])
    deleted = next(row for row in entries if row["p"] == font["path"])
    assert deleted["a"] == "已删除" and deleted["deleted_at"] > 0

    library.refresh()
    assert library.search()["total"] == 2
    with pytest.raises(KeyError):
        library.delete_font(font["id"])


def test_delete_font_rejects_unmanaged_paths(library):
    path = library.root / "outside.ttf"
    path.write_bytes(b"not empty")
    row = library.index_row("outside.ttf", "Outside", "Vendor", "西文", 9, "")
    with library.db() as db:
        db.execute("INSERT INTO fonts VALUES(?,?,?,?,?,?,?,?,?,?)", row)

    with pytest.raises(ValueError, match="完整包"):
        library.delete_font(row[0])
    assert path.read_bytes() == b"not empty"


def test_recent_ingest_deduplicates_planned_and_preserves_failures(library):
    reports = library.root / "_自动入库" / "入库记录"
    reports.mkdir(parents=True)

    def record(name, event, batch, **extra):
        return json.dumps({
            "id": name,
            "batch": batch,
            "time": f"2026-10-26T18:25:3{len(name)}+08:00",
            "source": f"待入库/{name}.ttf",
            "target": f"完整包/测试/{name}.ttf",
            "action": "入库",
            "reason": "新内容",
            "event": event,
            **extra,
        }, ensure_ascii=False)

    (reports / "20261026_180000_old.jsonl").write_text(
        record("old", "completed", "old") + "\n", encoding="utf-8"
    )
    (reports / "20261026_182534_new.jsonl").write_text(
        "\n".join([
            record("first", "planned", "new"),
            record("first", "completed", "new", completed_at="2026-10-26T18:25:40+08:00"),
            record("second", "completed", "new"),
            record("broken", "deferred", "new", error="文件仍在写入"),
        ]) + "\n",
        encoding="utf-8",
    )

    items = library.recent_ingest(3)
    assert [item["id"] for item in items] == ["broken", "second", "first"]
    assert items[0]["action"] == "等待重试"
    assert items[0]["reason"] == "文件仍在写入"
    assert items[-1]["completed_at"] == "2026-10-26T18:25:40+08:00"
    assert [item["id"] for item in library.recent_ingest(10)] == [
        "broken", "second", "first", "old"
    ]
    with pytest.raises(ValueError, match="1–200"):
        library.recent_ingest(201)


def test_ingest_log_tail_and_unmounted_state(library, tmp_path):
    assert library.ingest_log()["available"] is False
    state = tmp_path / "ingest-state"
    state.mkdir()
    (state / "worker.log").write_text("第一行\n第二行\n第三行\n", encoding="utf-8")
    library.settings.ingest_state = state
    result = library.ingest_log(2)
    assert result["available"] is True
    assert result["items"] == ["第二行", "第三行"]
    assert result["updated_at"] > 0
    (state / "worker.log").unlink()
    assert library.ingest_log()["message"] == "日志尚未生成"
    with pytest.raises(ValueError, match="1–500"):
        library.ingest_log(501)


def test_fts_search_t2s_compact_relevance_sort_and_contains(tmp_path):
    from tests.conftest import make_font

    root = tmp_path / "fonts"
    f1 = root / "完整包/Adobe/简繁/Source Han Sans/SourceHanSans.ttf"
    f2 = root / "完整包/方正/简体/方正蘭亭黑/FZLanTingHei.ttf"
    f3 = root / "完整包/其他/西文/Path Mention/SourceHanRef.ttf"
    make_font(f1, "Source Han Sans", "山海之间蘭亭")
    make_font(f2, "方正蘭亭黑", "山海之间")
    make_font(f3, "Plain Serif", "")

    records = [
        {"p": f1.relative_to(root).as_posix(), "a": "保留", "v": "Adobe", "l": "简繁", "f": "Source Han Sans", "s": 200, "names": "思源黑體"},
        {"p": f2.relative_to(root).as_posix(), "a": "保留", "v": "方正", "l": "简体", "f": "方正蘭亭黑", "s": 100, "names": "FZLanTingHei"},
        {"p": f3.relative_to(root).as_posix(), "a": "保留", "v": "其他", "l": "西文", "f": "Plain Serif", "s": 50, "names": ""},
    ]
    (root / "字体目录.html").write_text("<script>const data=" + json.dumps(records, ensure_ascii=False) + ";const $=1</script>")
    (root / "待入库").mkdir()
    from font_manager.config import Settings

    service = Library(Settings(root=root, state=tmp_path / "state"))
    service.refresh()

    # 1. 简繁互通：简体搜繁体字族与别名、繁体搜简体
    assert service.search("兰亭")["items"][0]["family"] == "方正蘭亭黑"
    assert service.search("思源黑体")["items"][0]["family"] == "Source Han Sans"
    assert service.search("蘭亭")["items"][0]["family"] == "方正蘭亭黑"

    # 2. 紧凑折叠与相关性排序：字族精确/前缀匹配优于路径命中
    hits = service.search("SourceHan")["items"]
    assert hits[0]["family"] == "Source Han Sans"
    assert service.search("Source-Han")["items"][0]["family"] == "Source Han Sans"

    # 3. 排序参数
    assert [r["family"] for r in service.search(sort="size_desc")["items"]] == [
        "Source Han Sans", "方正蘭亭黑", "Plain Serif"
    ]
    assert [r["family"] for r in service.search(sort="size_asc")["items"]] == [
        "Plain Serif", "方正蘭亭黑", "Source Han Sans"
    ]

    # 4. 不缺字筛选 + font_coverage 缓存回填
    zh_only = service.search(contains="山海")
    assert {r["family"] for r in zh_only["items"]} == {"Source Han Sans", "方正蘭亭黑"}
    assert len(service.get_coverage_map()) == 3
    # 再次筛选仅命中有“蘭亭”的字体
    trad_only = service.search(contains="蘭亭")
    assert [r["family"] for r in trad_only["items"]] == ["Source Han Sans"]

    # 5. status 缓存与标注变更失效
    s1 = service.status()
    s2 = service.status()
    assert s1["total"] == s2["total"] == 3
    service.annotate([hits[0]["id"]], tags=["标题", "正文字体"])
    s3 = service.status()
    assert {t["name"] for t in s3["tags"]} == {"标题", "正文字体"}
    assert service.search(tag="标题")["total"] == 1


def test_legacy_sqlite_migrates_cleanly_to_fts5_and_font_tags(tmp_path):
    import sqlite3

    from font_manager.config import Settings

    root = tmp_path / "fonts"
    state = tmp_path / "state"
    (root / "完整包").mkdir(parents=True)
    state.mkdir(parents=True)
    db_path = state / "library.sqlite3"
    # 构造旧版本库：含存量 fonts 与 annotations，无 fonts_fts / font_tags / fts_version
    con = sqlite3.connect(db_path)
    with con:
        con.executescript("""
            CREATE TABLE fonts (
                id TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, family TEXT NOT NULL,
                filename TEXT NOT NULL, vendor TEXT NOT NULL, language TEXT NOT NULL,
                format TEXT NOT NULL, size INTEGER NOT NULL, names TEXT NOT NULL, search TEXT NOT NULL
            );
            CREATE TABLE annotations (
                font_id TEXT PRIMARY KEY, favorite INTEGER NOT NULL DEFAULT 0,
                tags TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT '', updated REAL
            );
            CREATE TABLE collections (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
            CREATE TABLE members (
                collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                font_id TEXT NOT NULL, PRIMARY KEY(collection_id, font_id)
            );
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        con.execute(
            "INSERT INTO fonts VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "legacy001", "完整包/方正/简繁/方正蘭亭黑/FZLanTing.ttf", "方正蘭亭黑",
                "FZLanTing.ttf", "Founder Type（方正）", "简繁", "TTF", 123456,
                "FZLanTingHei", "完整包/方正/简繁/方正蘭亭黑/fzlanting.ttf 方正蘭亭黑",
            ),
        )
        con.execute(
            "INSERT INTO annotations VALUES('legacy001', 1, '[\"字幕\",\"标题\"]', '老备注', 1.0)"
        )
        con.execute("INSERT INTO settings VALUES('api_token', 'existing-token-123456')")
    con.close()

    # 用新版 Library 打开旧库，必须零错误平滑迁移且支持简繁互通与标签筛选
    migrated = Library(Settings(root=root, state=state))
    assert migrated.api_token() == "existing-token-123456"
    assert migrated.search("方正兰亭")["total"] == 1
    assert migrated.search(tag="字幕")["total"] == 1
    assert migrated.search(favorite=True)["total"] == 1
