import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from jsonld_sanitizer import sanitize_json_ld, sanitize_directory  # noqa: E402

VALID = '<script type="application/ld+json">{"@type": "FAQPage", "mainEntity": []}</script>'
BROKEN = (
    '<script type="application/ld+json">\n{\n  "@type": "Question",\n'
    '  "acceptedAnswer": {\n    "@type": "Answer": "Last-Modified"\n  }\n}\n</script>'
)


def test_valid_block_is_kept():
    text = f"# Title\n\nBody\n\n{VALID}\n"
    result, removed = sanitize_json_ld(text)
    assert result == text
    assert removed == 0


def test_malformed_block_is_removed():
    text = f"# Title\n\nBody\n\n{BROKEN}\n"
    result, removed = sanitize_json_ld(text)
    assert removed == 1
    assert "ld+json" not in result
    assert "Body" in result


def test_truncated_block_is_removed():
    text = '# Title\n\nBody\n\n<script type="application/ld+json">\n{"@type": "FAQ'
    result, removed = sanitize_json_ld(text)
    assert removed == 1
    assert result.rstrip().endswith("Body")


def test_mixed_blocks_only_broken_removed():
    text = f"A\n{VALID}\nB\n{BROKEN}\nC\n"
    result, removed = sanitize_json_ld(text)
    assert removed == 1
    assert VALID in result
    assert "Last-Modified" not in result
    assert "A" in result and "B" in result and "C" in result


def test_single_quoted_type_attribute_and_case():
    text = "X\n<SCRIPT type='application/ld+json'>{bad json}</SCRIPT>\nY"
    result, removed = sanitize_json_ld(text)
    assert removed == 1
    assert "bad json" not in result


def test_no_blocks_returns_unchanged():
    text = "plain markdown"
    assert sanitize_json_ld(text) == (text, 0)


def test_sanitize_directory_rewrites_only_broken_files(tmp_path):
    good = tmp_path / "a" / "good.md"
    bad = tmp_path / "b" / "bad.zh.md"
    other = tmp_path / "c.txt"
    good.parent.mkdir()
    bad.parent.mkdir()
    good.write_text(f"ok\n{VALID}\n", encoding="utf-8")
    bad.write_text(f"中文\n{BROKEN}\n", encoding="utf-8")
    other.write_text(BROKEN, encoding="utf-8")

    fixed = sanitize_directory(tmp_path)

    assert fixed == [bad]
    assert VALID in good.read_text(encoding="utf-8")
    assert "ld+json" not in bad.read_text(encoding="utf-8")
    assert "中文" in bad.read_text(encoding="utf-8")
    assert other.read_text(encoding="utf-8") == BROKEN
