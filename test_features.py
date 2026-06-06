#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试核心功能"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ereader import detect_encoding, MarkdownRenderer, init_config

def test_encoding_detection():
    """测试编码检测"""
    print("测试编码检测...")
    enc = detect_encoding("test_encoding.txt")
    print(f"  test_encoding.txt 编码: {enc}")
    assert enc in ['utf-8', 'gbk'], f"编码检测失败: {enc}"
    print("  ✓ 编码检测通过")

def test_markdown_renderer():
    """测试Markdown渲染"""
    print("\n测试Markdown渲染...")
    renderer = MarkdownRenderer(line_width=80)
    
    test_cases = [
        ("# 标题", "= 标题"),
        ("## 二级标题", "== 二级标题"),
        ("- 列表项", "  列表项"),
        ("1. 有序项", "  1. 有序项"),
        ("> 引用", "  引用"),
    ]
    
    for input_line, expected_start in test_cases:
        result = renderer.render_line(input_line)
        rendered_text = result[0][0]
        assert rendered_text.startswith(expected_start), \
            f"渲染失败: '{input_line}' -> '{rendered_text}' (期望以 '{expected_start}' 开头)"
        print(f"  ✓ '{input_line}' -> '{rendered_text}'")
    
    # 测试代码块
    print("\n  测试代码块...")
    renderer2 = MarkdownRenderer(line_width=80)
    result = renderer2.render_line("```python")
    assert 'code' in result[0][1], "代码块开始标记失败"
    print("  ✓ 代码块开始标记")
    
    result = renderer2.render_line("print('hello')")
    assert 'code' in result[0][1], "代码块内容渲染失败"
    print("  ✓ 代码块内容渲染")
    
    result = renderer2.render_line("```")
    assert 'code' in result[0][1], "代码块结束标记失败"
    print("  ✓ 代码块结束标记")
    
    print("\n  ✓ Markdown渲染通过")

def test_config_init():
    """测试配置初始化"""
    print("\n测试配置初始化...")
    init_config()
    
    config_dir = os.path.expanduser("~/.ereader")
    books_dir = os.path.join(config_dir, "books")
    bookmarks_dir = os.path.join(config_dir, "bookmarks")
    
    assert os.path.exists(config_dir), f"配置目录不存在: {config_dir}"
    assert os.path.exists(books_dir), f"书籍目录不存在: {books_dir}"
    assert os.path.exists(bookmarks_dir), f"书签目录不存在: {bookmarks_dir}"
    
    print(f"  ✓ 配置目录: {config_dir}")
    print(f"  ✓ 书籍目录: {books_dir}")
    print(f"  ✓ 书签目录: {bookmarks_dir}")
    print("  ✓ 配置初始化通过")

def test_text_wrap():
    """测试文本换行"""
    print("\n测试文本换行...")
    renderer = MarkdownRenderer(line_width=20)
    
    text = "这是一个很长的中文句子，需要测试自动换行功能是否正常工作。"
    result = renderer.wrap_text(text, width=20)
    
    assert len(result) > 1, "文本应该被换行"
    print(f"  ✓ 原文本长度: {len(text)} 字符")
    print(f"  ✓ 换行后行数: {len(result)}")
    for i, (line, _) in enumerate(result):
        line_len = sum(2 if ord(c) > 127 else 1 for c in line)
        print(f"    行 {i+1}: '{line}' (宽度: {line_len})")
        assert line_len <= 20, f"行宽超出限制: {line_len}"
    print("  ✓ 文本换行通过")

if __name__ == '__main__':
    print("=" * 50)
    print("电子书阅读器核心功能测试")
    print("=" * 50)
    
    try:
        test_encoding_detection()
        test_markdown_renderer()
        test_config_init()
        test_text_wrap()
        
        print("\n" + "=" * 50)
        print("✓ 所有测试通过!")
        print("=" * 50)
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
