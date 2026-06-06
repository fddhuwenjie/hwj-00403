#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
终端电子书阅读器 - E-Reader
支持纯文本和Markdown格式
"""

import curses
import os
import sys
import re
import json
import time
import shutil
from datetime import datetime, timedelta
from pathlib import Path

CONFIG_DIR = os.path.expanduser("~/.ereader")
BOOKS_DIR = os.path.join(CONFIG_DIR, "books")
DATA_FILE = os.path.join(CONFIG_DIR, "data.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
BOOKMARKS_DIR = os.path.join(CONFIG_DIR, "bookmarks")
NOTES_DIR = os.path.join(CONFIG_DIR, "notes")
PLAN_FILE = os.path.join(CONFIG_DIR, "plan.json")

COLOR_SCHEMES = {
    'default': {
        'bg': -1,
        'fg': curses.COLOR_WHITE,
        'highlight': curses.COLOR_CYAN,
        'title': curses.COLOR_YELLOW,
        'code_bg': curses.COLOR_BLACK,
        'code_fg': curses.COLOR_GREEN,
        'link': curses.COLOR_BLUE,
        'search': curses.COLOR_RED,
    },
    'dark': {
        'bg': curses.COLOR_BLACK,
        'fg': curses.COLOR_WHITE,
        'highlight': curses.COLOR_CYAN,
        'title': curses.COLOR_YELLOW,
        'code_bg': 235,
        'code_fg': curses.COLOR_GREEN,
        'link': curses.COLOR_BLUE,
        'search': curses.COLOR_RED,
    },
    'green': {
        'bg': 22,
        'fg': 255,
        'highlight': curses.COLOR_CYAN,
        'title': 226,
        'code_bg': 22,
        'code_fg': 154,
        'link': 33,
        'search': 196,
    }
}

PAIRS = {
    'text': 1,
    'title': 2,
    'code': 3,
    'link': 4,
    'search': 5,
    'status': 6,
    'highlight': 7,
    'bookmark': 8,
    'note_marker': 9,
}


def detect_encoding(filepath):
    """自动检测文件编码"""
    encodings = ['utf-8', 'gbk', 'utf-16', 'latin-1']
    for enc in encodings:
        try:
            with open(filepath, 'r', encoding=enc) as f:
                f.read()
            return enc
        except (UnicodeDecodeError, UnicodeError):
            continue
    return 'utf-8'


def load_settings():
    """加载设置"""
    default_settings = {
        'line_width': 80,
        'line_spacing': 1,
        'color_scheme': 'default',
        'last_read': {},
        'reading_stats': {},
        'books': {},
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                settings = json.load(f)
                for key, value in default_settings.items():
                    if key not in settings:
                        settings[key] = value
                return settings
        except:
            pass
    return default_settings


def save_settings(settings):
    """保存设置"""
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


def load_bookmarks(book_id):
    """加载书签"""
    bookmark_file = os.path.join(BOOKMARKS_DIR, f"{book_id}.json")
    if os.path.exists(bookmark_file):
        try:
            with open(bookmark_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return []


def save_bookmarks(book_id, bookmarks):
    """保存书签"""
    if not os.path.exists(BOOKMARKS_DIR):
        os.makedirs(BOOKMARKS_DIR)
    bookmark_file = os.path.join(BOOKMARKS_DIR, f"{book_id}.json")
    with open(bookmark_file, 'w', encoding='utf-8') as f:
        json.dump(bookmarks, f, ensure_ascii=False, indent=2)


def load_notes(book_id):
    """加载笔记"""
    note_file = os.path.join(NOTES_DIR, f"{book_id}.json")
    if os.path.exists(note_file):
        try:
            with open(note_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {}


def save_notes(book_id, notes):
    """保存笔记"""
    if not os.path.exists(NOTES_DIR):
        os.makedirs(NOTES_DIR)
    note_file = os.path.join(NOTES_DIR, f"{book_id}.json")
    with open(note_file, 'w', encoding='utf-8') as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)


class MarkdownRenderer:
    """Markdown渲染器"""

    def __init__(self, line_width=80):
        self.line_width = line_width
        self.in_code_block = False
        self.code_block_lines = []

    def wrap_text(self, text, width=None, indent=0):
        """文本换行，支持中英文混合"""
        if width is None:
            width = self.line_width
        if not text:
            return [(" " * indent, [])]
        result = []
        current_line = " " * indent
        current_len = indent

        i = 0
        while i < len(text):
            if i == 0 and text[i].isspace():
                i += 1
                continue

            ch = text[i]
            ch_len = 2 if ord(ch) > 127 else 1

            if ch.isspace():
                if current_len + 1 <= width:
                    current_line += ch
                    current_len += 1
                i += 1
            else:
                if current_len + ch_len <= width:
                    current_line += ch
                    current_len += ch_len
                    i += 1
                else:
                    if current_line.strip():
                        result.append((current_line.rstrip(), []))
                    current_line = " " * indent
                    current_len = indent

        if current_line.strip():
            result.append((current_line.rstrip(), []))
        return result

    def render_line(self, line):
        """渲染单行"""
        styles = []

        if line.strip().startswith('```'):
            self.in_code_block = not self.in_code_block
            return [(line, ['code'])] if self.in_code_block else [(line, ['code'])]

        if self.in_code_block:
            return [(line, ['code'])]

        if line.strip().startswith('#'):
            level = len(line.strip()) - len(line.strip().lstrip('#'))
            content = line.strip().lstrip('#').strip()
            styles = ['title', f'h{level}']
            content = f"{'=' * level} {content}"
            return self.wrap_text(content) if level > 1 else [(content, styles)]

        if line.strip().startswith(('* ', '- ', '+ ')):
            content = line.strip()[2:]
            return self.wrap_text(content, indent=2)

        if re.match(r'^\d+\.\s', line.strip()):
            content = line.strip()
            return self.wrap_text(content, indent=2)

        if line.strip().startswith('>'):
            content = line.strip().lstrip('>').strip()
            wrapped = self.wrap_text(content, indent=2)
            return [(text, ['highlight']) for text, _ in wrapped]

        if '[' in line and '](' in line:
            styles.append('link')

        if '`' in line:
            parts = re.split(r'(`[^`]+`)', line)
            result = []
            for part in parts:
                if part.startswith('`') and part.endswith('`'):
                    result.append((part, ['code']))
                else:
                    result.extend(self.wrap_text(part))
            return result

        return self.wrap_text(line)

    def render(self, lines):
        """渲染所有行"""
        self.in_code_block = False
        rendered = []
        for line in lines:
            rendered.extend(self.render_line(line.rstrip('\n')))
        return rendered


class EReader:
    """电子书阅读器主类"""

    def __init__(self, stdscr, filepath=None, from_library=False):
        self.stdscr = stdscr
        self.filepath = filepath
        self.from_library = from_library
        self.settings = load_settings()
        self.book_id = None
        self.lines = []
        self.rendered_lines = []
        self.toc = []
        self.top_line = 0
        self.current_page = 1
        self.total_pages = 1
        self.search_term = ""
        self.search_results = []
        self.current_search_idx = -1
        self.bookmarks = []
        self.notes = {}
        self.selected_note = 0
        self.editing_note_idx = None
        self.start_time = time.time()
        self.reader_start_time = time.time()
        self.reading_start_page = 0
        self.color_scheme = self.settings.get('color_scheme', 'default')
        self.line_width = self.settings.get('line_width', 80)
        self.line_spacing = self.settings.get('line_spacing', 1)
        self.mode = 'read'
        self.input_buffer = ""
        self.message = ""
        self.message_timer = 0
        self.height, self.width = stdscr.getmaxyx()

        if filepath:
            self.book_id = os.path.basename(filepath)
            self.load_file()
            self.load_last_position()
            self.bookmarks = load_bookmarks(self.book_id)
            self.notes = load_notes(self.book_id)
            self.reading_start_page = self.current_page
        self.init_colors()
        self.load_reading_stats()

    def load_reading_stats(self):
        """加载阅读统计"""
        if self.book_id:
            stats = self.settings.get('reading_stats', {})
            if self.book_id not in stats:
                stats[self.book_id] = {
                    'total_time': 0,
                    'daily_time': {},
                    'last_read_date': None,
                    'total_reads': 0,
                }
            self.settings['reading_stats'] = stats

    def update_reading_stats(self):
        """更新阅读统计"""
        if self.book_id:
            elapsed = int(time.time() - self.reader_start_time)
            if elapsed > 0:
                stats = self.settings['reading_stats'][self.book_id]
                stats['total_time'] += elapsed
                today = datetime.now().strftime('%Y-%m-%d')
                stats['daily_time'][today] = stats['daily_time'].get(today, 0) + elapsed
                stats['last_read_date'] = today
                stats['total_reads'] += 1
            save_settings(self.settings)

    def get_reading_stats(self):
        """获取阅读统计信息"""
        if self.book_id:
            stats = self.settings['reading_stats'][self.book_id]
            total_seconds = stats['total_time']
            current_seconds = int(time.time() - self.reader_start_time)

            total_hours = total_seconds // 3600
            total_minutes = (total_seconds % 3600) // 60

            cur_hours = current_seconds // 3600
            cur_minutes = (current_seconds % 3600) // 60

            daily_times = list(stats['daily_time'].values())
            avg_daily = sum(daily_times) / len(daily_times) if daily_times else 0
            avg_hours = int(avg_daily) // 3600
            avg_minutes = (int(avg_daily) % 3600) // 60

            return {
                'current': (cur_hours, cur_minutes),
                'total': (total_hours, total_minutes),
                'avg_daily': (avg_hours, avg_minutes),
                'total_reads': stats['total_reads'],
            }
        return None

    def init_colors(self):
        """初始化颜色"""
        curses.start_color()
        curses.use_default_colors()
        scheme = COLOR_SCHEMES.get(self.color_scheme, COLOR_SCHEMES['default'])

        bg = scheme['bg']
        curses.init_pair(PAIRS['text'], scheme['fg'], bg)
        curses.init_pair(PAIRS['title'], scheme['title'], bg)
        curses.init_pair(PAIRS['code'], scheme['code_fg'], scheme['code_bg'])
        curses.init_pair(PAIRS['link'], scheme['link'], bg)
        curses.init_pair(PAIRS['search'], scheme['fg'], scheme['search'])
        curses.init_pair(PAIRS['status'], scheme['fg'], 240)
        curses.init_pair(PAIRS['highlight'], scheme['highlight'], bg)
        curses.init_pair(PAIRS['bookmark'], curses.COLOR_RED, bg)
        curses.init_pair(PAIRS['note_marker'], curses.COLOR_MAGENTA, bg)

    def load_file(self):
        """加载文件"""
        encoding = detect_encoding(self.filepath)
        with open(self.filepath, 'r', encoding=encoding) as f:
            self.lines = f.readlines()

        renderer = MarkdownRenderer(self.line_width)
        self.rendered_lines = renderer.render(self.lines)
        self.total_pages = max(1, len(self.rendered_lines) // max(1, self.get_page_size()) + 1)

        if self.filepath.endswith('.md'):
            self.extract_toc()

    def extract_toc(self):
        """提取目录"""
        self.toc = []
        renderer = MarkdownRenderer(self.line_width)
        for i, line in enumerate(self.lines):
            line = line.rstrip('\n')
            if line.strip().startswith('#'):
                level = len(line.strip()) - len(line.strip().lstrip('#'))
                if level <= 3:
                    title = line.strip().lstrip('#').strip()
                    rendered_idx = 0
                    count = 0
                    for j in range(len(self.lines)):
                        if j == i:
                            self.toc.append({
                                'level': level,
                                'title': title,
                                'line_idx': rendered_idx,
                                'file_line': i,
                            })
                            break
                        rendered = renderer.render_line(self.lines[j].rstrip('\n'))
                        rendered_idx += len(rendered)

    def load_last_position(self):
        """加载上次阅读位置"""
        last_read = self.settings.get('last_read', {})
        if self.book_id in last_read:
            self.top_line = last_read[self.book_id].get('position', 0)
            self.current_page = self.top_line // max(1, self.get_page_size()) + 1

    def save_last_position(self):
        """保存阅读位置"""
        if self.book_id:
            last_read = self.settings.get('last_read', {})
            last_read[self.book_id] = {
                'position': self.top_line,
                'last_read': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'filepath': self.filepath,
            }
            self.settings['last_read'] = last_read

            if self.from_library:
                books = self.settings.get('books', {})
                if self.book_id in books:
                    books[self.book_id]['last_read'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    books[self.book_id]['progress'] = self.get_progress()
                    self.settings['books'] = books

            save_settings(self.settings)

    def get_page_size(self):
        """获取每页行数"""
        return (self.height - 2) // (self.line_spacing + 1)

    def get_progress(self):
        """获取阅读进度"""
        if len(self.rendered_lines) == 0:
            return 0
        return min(100, int(self.top_line / len(self.rendered_lines) * 100))

    def show_message(self, msg, duration=3):
        """显示消息"""
        self.message = msg
        self.message_timer = duration

    def draw(self):
        """绘制界面"""
        self.stdscr.clear()
        self.height, self.width = self.stdscr.getmaxyx()
        page_size = self.get_page_size()

        if self.mode == 'read':
            self.draw_reader(page_size)
        elif self.mode == 'search':
            self.draw_reader(page_size)
            self.draw_search_input()
        elif self.mode == 'bookmarks':
            self.draw_bookmarks()
        elif self.mode == 'toc':
            self.draw_toc()
        elif self.mode == 'settings':
            self.draw_settings()
        elif self.mode == 'stats':
            self.draw_stats()
        elif self.mode == 'bookmark_note':
            self.draw_reader(page_size)
            self.draw_bookmark_note_input()
        elif self.mode == 'note_input':
            self.draw_reader(page_size)
            self.draw_note_input()
        elif self.mode == 'notes_list':
            self.draw_notes_list()
        elif self.mode == 'note_edit':
            self.draw_notes_list()
            self.draw_note_edit_input()

        if self.message and self.message_timer > 0:
            self.draw_message()

        self.stdscr.refresh()

    def draw_reader(self, page_size):
        """绘制阅读界面"""
        scheme = COLOR_SCHEMES.get(self.color_scheme, COLOR_SCHEMES['default'])
        note_marker_offset = 2

        for i in range(page_size):
            line_idx = self.top_line + i
            if line_idx >= len(self.rendered_lines):
                break

            y = i * (self.line_spacing + 1)
            if y >= self.height - 2:
                break

            text, styles = self.rendered_lines[line_idx]

            max_text_width = self.width - note_marker_offset - 1
            if len(text) > max_text_width:
                display_text = text[:max_text_width]
            else:
                display_text = text

            has_note = str(line_idx) in self.notes

            if has_note:
                try:
                    self.stdscr.addstr(y, 0, '█', curses.color_pair(PAIRS['note_marker']))
                except curses.error:
                    pass

            attr = curses.color_pair(PAIRS['text'])

            if 'title' in styles:
                attr = curses.color_pair(PAIRS['title']) | curses.A_BOLD
            elif 'code' in styles:
                attr = curses.color_pair(PAIRS['code'])
            elif 'link' in styles:
                attr = curses.color_pair(PAIRS['link']) | curses.A_UNDERLINE
            elif 'highlight' in styles:
                attr = curses.color_pair(PAIRS['highlight'])

            if any(bm['line_idx'] == line_idx for bm in self.bookmarks):
                attr |= curses.color_pair(PAIRS['bookmark'])

            if self.search_term and self.search_term.lower() in display_text.lower():
                attr = curses.color_pair(PAIRS['search'])

            try:
                self.stdscr.addstr(y, note_marker_offset, display_text, attr)
            except curses.error:
                pass

        self.draw_status_bar()

    def draw_status_bar(self):
        """绘制状态栏"""
        progress = self.get_progress()
        total_lines = len(self.rendered_lines)
        current_line = self.top_line + 1
        page_size = self.get_page_size()
        total_pages = max(1, total_lines // page_size + 1)
        current_page = self.top_line // page_size + 1

        status_text = f" {os.path.basename(self.filepath) if self.filepath else 'Library'} "
        status_text += f"| 页 {current_page}/{total_pages} "
        status_text += f"| 行 {current_line}/{total_lines} "
        status_text += f"| 进度 {progress}% "

        if self.search_term:
            status_text += f"| 搜索: {self.search_term} ({len(self.search_results)}个匹配) "

        status_text = status_text[:self.width - 1]
        padding = " " * (self.width - len(status_text) - 1)
        status_text += padding

        try:
            self.stdscr.addstr(self.height - 2, 0, status_text, curses.color_pair(PAIRS['status']))

            help_text = " ↑↓滚动 | N笔记 | L笔记列表 | B书签 | K书签列表 | /搜索 | T目录 | S设置 | H帮助 | Q退出 "
            help_text = help_text[:self.width - 1]
            padding = " " * (self.width - len(help_text) - 1)
            help_text += padding
            self.stdscr.addstr(self.height - 1, 0, help_text, curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

    def draw_message(self):
        """绘制消息"""
        msg = f" {self.message} "
        x = max(0, (self.width - len(msg)) // 2)
        y = self.height // 2
        try:
            self.stdscr.addstr(y, x, msg, curses.color_pair(PAIRS['status']) | curses.A_BOLD)
        except curses.error:
            pass

    def draw_search_input(self):
        """绘制搜索输入框"""
        prompt = "搜索: "
        try:
            self.stdscr.addstr(self.height - 1, 0, prompt + self.input_buffer,
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

    def draw_bookmark_note_input(self):
        """绘制书签备注输入框"""
        prompt = "书签备注: "
        try:
            self.stdscr.addstr(self.height - 1, 0, prompt + self.input_buffer,
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

    def draw_note_input(self):
        """绘制笔记输入框"""
        prompt = "输入笔记 (ESC取消, 回车保存): "
        try:
            self.stdscr.addstr(self.height - 1, 0, prompt + self.input_buffer,
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

    def draw_note_edit_input(self):
        """绘制笔记编辑输入框"""
        prompt = "编辑笔记 (ESC取消, 回车保存): "
        try:
            self.stdscr.addstr(self.height - 1, 0, prompt + self.input_buffer,
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

    def draw_notes_list(self):
        """绘制笔记列表"""
        self.stdscr.clear()
        try:
            self.stdscr.addstr(0, 0, "笔记列表 (J/K上下移动, D删除, E编辑, G跳转, X导出, Q返回):",
                               curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        sorted_notes = self.get_sorted_notes()
        if not sorted_notes:
            try:
                self.stdscr.addstr(2, 0, "  暂无笔记", curses.color_pair(PAIRS['text']))
            except curses.error:
                pass
        else:
            max_display = self.height - 4
            start_idx = max(0, min(self.selected_note - max_display // 2, len(sorted_notes) - max_display))

            for i in range(max_display):
                note_idx = start_idx + i
                if note_idx >= len(sorted_notes):
                    break
                note = sorted_notes[note_idx]
                y = i + 2
                if y >= self.height - 2:
                    break

                line_text = self.rendered_lines[note['line_idx']][0] if note['line_idx'] < len(self.rendered_lines) else ""
                is_selected = note_idx == self.selected_note
                prefix = "→ " if is_selected else "  "

                display = f"{prefix}{note_idx + 1}. 行{note['line_idx'] + 1} [{note['time']}]"
                attr = curses.color_pair(PAIRS['title']) if is_selected else curses.color_pair(PAIRS['text'])
                try:
                    self.stdscr.addstr(y, 0, display[:self.width - 1], attr)
                except curses.error:
                    pass

                note_preview = f"     原文: {line_text[:60]}"
                try:
                    self.stdscr.addstr(y + 1, 0, note_preview[:self.width - 1], curses.color_pair(PAIRS['text']))
                except curses.error:
                    pass

                note_content = f"     笔记: {note['content'][:60]}"
                try:
                    self.stdscr.addstr(y + 2, 0, note_content[:self.width - 1], curses.color_pair(PAIRS['note_marker']))
                except curses.error:
                    pass

        try:
            self.stdscr.addstr(self.height - 2, 0, f" 共 {len(sorted_notes)} 条笔记",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " J/K移动 | D删除 | E编辑 | G跳转 | X导出 | Q返回 ",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()

    def draw_bookmarks(self):
        """绘制书签列表"""
        self.stdscr.clear()
        try:
            self.stdscr.addstr(0, 0, "书签列表 (数字键跳转, D删除, E编辑备注, Q返回):",
                               curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        if not self.bookmarks:
            try:
                self.stdscr.addstr(2, 0, "  暂无书签", curses.color_pair(PAIRS['text']))
            except curses.error:
                pass
        else:
            for i, bm in enumerate(self.bookmarks):
                y = i + 2
                if y >= self.height - 2:
                    break
                line_text = self.rendered_lines[bm['line_idx']][0] if bm['line_idx'] < len(self.rendered_lines) else ""
                note = f" [{bm['note']}]" if bm.get('note') else ""
                display = f"  {i + 1}. [{bm['time']}] 行{bm['line_idx'] + 1}: {line_text[:50]}{note}"
                try:
                    self.stdscr.addstr(y, 0, display[:self.width - 1], curses.color_pair(PAIRS['text']))
                except curses.error:
                    pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 数字跳转 | D删除 | I导入 | E导出 | Q返回 ",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()

    def draw_toc(self):
        """绘制目录"""
        self.stdscr.clear()
        try:
            self.stdscr.addstr(0, 0, "目录 (数字键跳转, Q返回):",
                               curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        if not self.toc:
            try:
                self.stdscr.addstr(2, 0, "  暂无目录", curses.color_pair(PAIRS['text']))
            except curses.error:
                pass
        else:
            for i, item in enumerate(self.toc):
                y = i + 2
                if y >= self.height - 2:
                    break
                indent = "  " * (item['level'] - 1)
                display = f"  {i + 1}. {indent}{item['title']}"
                try:
                    self.stdscr.addstr(y, 0, display[:self.width - 1],
                                       curses.color_pair(PAIRS['title']))
                except curses.error:
                    pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 数字跳转 | Q返回 ",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()

    def draw_settings(self):
        """绘制设置界面"""
        self.stdscr.clear()
        try:
            self.stdscr.addstr(0, 0, "阅读设置:", curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        options = [
            ("1", f"行宽: {self.line_width} (左右键调整)"),
            ("2", f"行间距: {self.line_spacing} (上下键调整)"),
            ("3", f"配色方案: {self.color_scheme} (1-默认 2-暗色 3-护眼绿)"),
        ]

        for i, (key, desc) in enumerate(options):
            try:
                self.stdscr.addstr(i + 2, 2, f"{key}. {desc}", curses.color_pair(PAIRS['text']))
            except curses.error:
                pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 1-3设置 | Q返回保存 ",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()

    def draw_stats(self):
        """绘制阅读统计"""
        self.stdscr.clear()
        stats = self.get_reading_stats()

        try:
            self.stdscr.addstr(0, 0, "阅读统计:", curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        if stats:
            cur_h, cur_m = stats['current']
            tot_h, tot_m = stats['total']
            avg_h, avg_m = stats['avg_daily']

            lines = [
                f"  本次阅读时长: {cur_h}小时{cur_m}分钟",
                f"  总阅读时长: {tot_h}小时{tot_m}分钟",
                f"  平均每日阅读: {avg_h}小时{avg_m}分钟",
                f"  总阅读次数: {stats['total_reads']}次",
            ]

            for i, line in enumerate(lines):
                try:
                    self.stdscr.addstr(i + 2, 0, line, curses.color_pair(PAIRS['text']))
                except curses.error:
                    pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " Q返回 ",
                               curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()

    def scroll_up(self):
        """向上滚动一行"""
        if self.top_line > 0:
            self.top_line -= 1
            self.current_page = self.top_line // max(1, self.get_page_size()) + 1

    def scroll_down(self):
        """向下滚动一行"""
        if self.top_line < len(self.rendered_lines) - 1:
            self.top_line += 1
            self.current_page = self.top_line // max(1, self.get_page_size()) + 1

    def page_up(self):
        """向上翻页"""
        page_size = self.get_page_size()
        self.top_line = max(0, self.top_line - page_size)
        self.current_page = self.top_line // max(1, page_size) + 1

    def page_down(self):
        """向下翻页"""
        page_size = self.get_page_size()
        self.top_line = min(len(self.rendered_lines) - 1, self.top_line + page_size)
        self.current_page = self.top_line // max(1, page_size) + 1

    def go_home(self):
        """跳到开头"""
        self.top_line = 0
        self.current_page = 1

    def go_end(self):
        """跳到结尾"""
        page_size = self.get_page_size()
        self.top_line = max(0, len(self.rendered_lines) - page_size)
        self.current_page = self.top_line // max(1, page_size) + 1

    def search(self, term):
        """搜索文本"""
        self.search_term = term
        self.search_results = []
        if term:
            for i, (text, _) in enumerate(self.rendered_lines):
                if term.lower() in text.lower():
                    self.search_results.append(i)
            if self.search_results:
                self.current_search_idx = 0
                self.top_line = self.search_results[0]
                self.show_message(f"找到 {len(self.search_results)} 个匹配")
            else:
                self.show_message("未找到匹配内容")
        else:
            self.show_message("搜索已清除")

    def search_next(self):
        """下一个搜索结果"""
        if self.search_results:
            self.current_search_idx = (self.current_search_idx + 1) % len(self.search_results)
            self.top_line = self.search_results[self.current_search_idx]

    def search_prev(self):
        """上一个搜索结果"""
        if self.search_results:
            self.current_search_idx = (self.current_search_idx - 1) % len(self.search_results)
            self.top_line = self.search_results[self.current_search_idx]

    def add_bookmark(self, note=""):
        """添加书签"""
        existing = any(bm['line_idx'] == self.top_line for bm in self.bookmarks)
        if not existing:
            self.bookmarks.append({
                'line_idx': self.top_line,
                'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'note': note,
            })
            save_bookmarks(self.book_id, self.bookmarks)
            self.show_message(f"书签已添加 (共{len(self.bookmarks)}个)")
        else:
            self.show_message("该书签已存在")

    def delete_bookmark(self, index):
        """删除书签"""
        if 0 <= index < len(self.bookmarks):
            del self.bookmarks[index]
            save_bookmarks(self.book_id, self.bookmarks)
            self.show_message("书签已删除")

    def jump_to_bookmark(self, index):
        """跳转到书签"""
        if 0 <= index < len(self.bookmarks):
            self.top_line = self.bookmarks[index]['line_idx']
            page_size = self.get_page_size()
            self.current_page = self.top_line // max(1, page_size) + 1
            self.mode = 'read'
            self.show_message(f"已跳转到书签 {index + 1}")

    def import_bookmarks(self, filepath):
        """导入书签"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                imported = json.load(f)
            self.bookmarks.extend(imported)
            save_bookmarks(self.book_id, self.bookmarks)
            self.show_message(f"成功导入 {len(imported)} 个书签")
        except Exception as e:
            self.show_message(f"导入失败: {str(e)}")

    def export_bookmarks(self, filepath):
        """导出书签"""
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(self.bookmarks, f, ensure_ascii=False, indent=2)
            self.show_message(f"成功导出 {len(self.bookmarks)} 个书签到 {filepath}")
        except Exception as e:
            self.show_message(f"导出失败: {str(e)}")

    def get_sorted_notes(self):
        """获取排序后的笔记列表"""
        note_list = []
        for line_idx_str, note_data in self.notes.items():
            line_idx = int(line_idx_str)
            note_list.append({
                'line_idx': line_idx,
                'content': note_data['content'],
                'time': note_data['time'],
            })
        note_list.sort(key=lambda x: x['line_idx'])
        return note_list

    def add_note(self, line_idx, content):
        """添加笔记"""
        if not content.strip():
            self.show_message("笔记内容不能为空")
            return
        self.notes[str(line_idx)] = {
            'content': content,
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        save_notes(self.book_id, self.notes)
        self.show_message(f"笔记已添加 (共{len(self.notes)}条)")

    def delete_note(self, line_idx):
        """删除笔记"""
        line_idx_str = str(line_idx)
        if line_idx_str in self.notes:
            del self.notes[line_idx_str]
            save_notes(self.book_id, self.notes)
            self.show_message("笔记已删除")

    def edit_note(self, line_idx, new_content):
        """编辑笔记"""
        line_idx_str = str(line_idx)
        if line_idx_str in self.notes and new_content.strip():
            self.notes[line_idx_str]['content'] = new_content
            self.notes[line_idx_str]['time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            save_notes(self.book_id, self.notes)
            self.show_message("笔记已更新")

    def export_notes(self, filepath):
        """导出笔记为txt文件"""
        try:
            sorted_notes = self.get_sorted_notes()
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"笔记导出 - {self.book_id}\n")
                f.write(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"共 {len(sorted_notes)} 条笔记\n")
                f.write("=" * 60 + "\n\n")
                for i, note in enumerate(sorted_notes):
                    line_text = self.rendered_lines[note['line_idx']][0] if note['line_idx'] < len(self.rendered_lines) else ""
                    f.write(f"【笔记 {i + 1}】\n")
                    f.write(f"行号: {note['line_idx'] + 1}\n")
                    f.write(f"时间: {note['time']}\n")
                    f.write(f"原文: {line_text}\n")
                    f.write(f"笔记: {note['content']}\n")
                    f.write("-" * 60 + "\n\n")
            self.show_message(f"成功导出 {len(sorted_notes)} 条笔记到 {filepath}")
        except Exception as e:
            self.show_message(f"导出失败: {str(e)}")

    def jump_to_toc(self, index):
        """跳转到目录项"""
        if 0 <= index < len(self.toc):
            self.top_line = self.toc[index]['line_idx']
            page_size = self.get_page_size()
            self.current_page = self.top_line // max(1, page_size) + 1
            self.mode = 'read'
            self.show_message(f"已跳转到: {self.toc[index]['title']}")

    def set_color_scheme(self, scheme):
        """设置配色方案"""
        if scheme in COLOR_SCHEMES:
            self.color_scheme = scheme
            self.settings['color_scheme'] = scheme
            save_settings(self.settings)
            self.init_colors()
            self.show_message(f"配色方案已切换为: {scheme}")

    def set_line_width(self, width):
        """设置行宽"""
        self.line_width = max(40, min(200, width))
        self.settings['line_width'] = self.line_width
        save_settings(self.settings)
        if self.filepath:
            self.load_file()
        self.show_message(f"行宽已设置为: {self.line_width}")

    def set_line_spacing(self, spacing):
        """设置行间距"""
        self.line_spacing = max(0, min(5, spacing))
        self.settings['line_spacing'] = self.line_spacing
        save_settings(self.settings)
        self.show_message(f"行间距已设置为: {self.line_spacing}")

    def handle_key(self, key):
        """处理键盘输入"""
        if self.mode == 'read':
            if key == curses.KEY_UP:
                self.scroll_up()
            elif key == curses.KEY_DOWN:
                self.scroll_down()
            elif key == curses.KEY_PPAGE:
                self.page_up()
            elif key == curses.KEY_NPAGE:
                self.page_down()
            elif key == curses.KEY_HOME:
                self.go_home()
            elif key == curses.KEY_END:
                self.go_end()
            elif key == ord('/'):
                self.mode = 'search'
                self.input_buffer = ""
            elif key == ord('n') and self.search_results:
                self.search_next()
            elif key == ord('N'):
                self.mode = 'note_input'
                self.input_buffer = ""
            elif key == ord('b') or key == ord('B'):
                self.mode = 'bookmark_note'
                self.input_buffer = ""
            elif key == ord('k') or key == ord('K'):
                self.mode = 'bookmarks'
            elif key == ord('l') or key == ord('L'):
                self.mode = 'notes_list'
                self.selected_note = 0
            elif key == ord('t') or key == ord('T'):
                self.mode = 'toc'
            elif key == ord('s') or key == ord('S'):
                self.mode = 'settings'
            elif key == ord('r') or key == ord('R'):
                self.mode = 'stats'
            elif key == ord('h') or key == ord('H'):
                self.show_help()
            elif key == ord('q') or key == ord('Q'):
                return False

        elif self.mode == 'search':
            if key == 27:
                self.mode = 'read'
                self.input_buffer = ""
            elif key == 10 or key == 13:
                self.search(self.input_buffer)
                self.mode = 'read'
                self.input_buffer = ""
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key < 127:
                self.input_buffer += chr(key)

        elif self.mode == 'bookmark_note':
            if key == 27:
                self.mode = 'read'
                self.input_buffer = ""
            elif key == 10 or key == 13:
                self.add_bookmark(self.input_buffer)
                self.mode = 'read'
                self.input_buffer = ""
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key < 127:
                self.input_buffer += chr(key)

        elif self.mode == 'note_input':
            if key == 27:
                self.mode = 'read'
                self.input_buffer = ""
            elif key == 10 or key == 13:
                self.add_note(self.top_line, self.input_buffer)
                self.mode = 'read'
                self.input_buffer = ""
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key < 127:
                self.input_buffer += chr(key)

        elif self.mode == 'notes_list':
            sorted_notes = self.get_sorted_notes()
            if key == ord('q') or key == ord('Q') or key == 27:
                self.mode = 'read'
            elif key == ord('j') or key == ord('J') or key == curses.KEY_DOWN:
                if sorted_notes:
                    self.selected_note = min(len(sorted_notes) - 1, self.selected_note + 1)
            elif key == ord('k') or key == ord('K') or key == curses.KEY_UP:
                if sorted_notes:
                    self.selected_note = max(0, self.selected_note - 1)
            elif key == ord('d') or key == ord('D'):
                if sorted_notes and 0 <= self.selected_note < len(sorted_notes):
                    self.delete_note(sorted_notes[self.selected_note]['line_idx'])
                    self.selected_note = min(self.selected_note, max(0, len(sorted_notes) - 2))
            elif key == ord('e') or key == ord('E'):
                if sorted_notes and 0 <= self.selected_note < len(sorted_notes):
                    self.editing_note_idx = sorted_notes[self.selected_note]['line_idx']
                    self.input_buffer = sorted_notes[self.selected_note]['content']
                    self.mode = 'note_edit'
            elif key == ord('g') or key == ord('G'):
                if sorted_notes and 0 <= self.selected_note < len(sorted_notes):
                    self.top_line = sorted_notes[self.selected_note]['line_idx']
                    page_size = self.get_page_size()
                    self.current_page = self.top_line // max(1, page_size) + 1
                    self.mode = 'read'
                    self.show_message(f"已跳转到行 {sorted_notes[self.selected_note]['line_idx'] + 1}")
            elif key == ord('x') or key == ord('X'):
                if sorted_notes:
                    default_path = os.path.join(CONFIG_DIR, f"{self.book_id}_notes.txt")
                    self.export_notes(default_path)

        elif self.mode == 'note_edit':
            if key == 27:
                self.mode = 'notes_list'
                self.input_buffer = ""
                self.editing_note_idx = None
            elif key == 10 or key == 13:
                if self.editing_note_idx is not None:
                    self.edit_note(self.editing_note_idx, self.input_buffer)
                self.mode = 'notes_list'
                self.input_buffer = ""
                self.editing_note_idx = None
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key < 127:
                self.input_buffer += chr(key)

        elif self.mode == 'bookmarks':
            if key == ord('q') or key == ord('Q') or key == 27:
                self.mode = 'read'
            elif ord('0') <= key <= ord('9'):
                idx = key - ord('1')
                if idx >= 0 and idx < len(self.bookmarks):
                    self.jump_to_bookmark(idx)
            elif key == ord('d') or key == ord('D'):
                if self.bookmarks:
                    self.delete_bookmark(len(self.bookmarks) - 1)
            elif key == ord('i') or key == ord('I'):
                path = input("请输入书签文件路径导入: ").strip()
                if path and os.path.exists(path):
                    self.import_bookmarks(path)
            elif key == ord('e') or key == ord('E'):
                path = input("请输入导出路径: ").strip()
                if path:
                    self.export_bookmarks(path)

        elif self.mode == 'toc':
            if key == ord('q') or key == ord('Q') or key == 27:
                self.mode = 'read'
            elif ord('0') <= key <= ord('9'):
                idx = key - ord('1')
                if idx >= 0 and idx < len(self.toc):
                    self.jump_to_toc(idx)

        elif self.mode == 'settings':
            if key == ord('q') or key == ord('Q') or key == 27:
                self.mode = 'read'
            elif key == ord('1'):
                self.set_color_scheme('default')
            elif key == ord('2'):
                self.set_color_scheme('dark')
            elif key == ord('3'):
                self.set_color_scheme('green')
            elif key == curses.KEY_LEFT:
                self.set_line_width(self.line_width - 5)
            elif key == curses.KEY_RIGHT:
                self.set_line_width(self.line_width + 5)
            elif key == curses.KEY_UP:
                self.set_line_spacing(self.line_spacing + 1)
            elif key == curses.KEY_DOWN:
                self.set_line_spacing(self.line_spacing - 1)

        elif self.mode == 'stats':
            if key == ord('q') or key == ord('Q') or key == 27:
                self.mode = 'read'

        if self.message_timer > 0:
            self.message_timer -= 0.1

        return True

    def show_help(self):
        """显示帮助"""
        help_text = """
快捷键帮助:
  ↑/↓       逐行滚动
  PgUp/PgDn 翻页
  Home/End  跳转到开头/结尾
  /         搜索文本
  n         下一个搜索结果
  N         在当前行添加笔记
  B         添加书签 (可添加备注)
  K         书签列表
  L         笔记列表
  T         目录 (仅Markdown)
  S         阅读设置
  R         阅读统计
  H         显示帮助
  Q         退出

在笔记列表中:
  J/↓       向下移动
  K/↑       向上移动
  D         删除当前笔记
  E         编辑当前笔记
  G         跳转到笔记所在行
  X         导出所有笔记为txt文件
  Q         返回阅读

在书签列表中:
  数字键    跳转到对应书签
  D         删除最后一个书签
  I         导入书签
  E         导出书签

按任意键继续...
        """
        self.stdscr.clear()
        y = 0
        for line in help_text.split('\n'):
            if y < self.height - 1:
                try:
                    self.stdscr.addstr(y, 0, line[:self.width - 1],
                                       curses.color_pair(PAIRS['text']))
                except curses.error:
                    pass
                y += 1
        self.stdscr.refresh()
        self.stdscr.getch()

    def run(self):
        """主循环"""
        curses.curs_set(0)
        self.stdscr.timeout(100)

        while True:
            self.draw()
            key = self.stdscr.getch()
            if key != -1:
                if not self.handle_key(key):
                    break

        self.save_last_position()
        self.update_reading_stats()

        if self.book_id:
            pages_read = max(0, self.current_page - self.reading_start_page)
            minutes_read = int((time.time() - self.reader_start_time) / 60)
            if pages_read > 0 or minutes_read > 0:
                plan, goal_achieved = update_daily_reading(self.book_id, pages_read, minutes_read)
                self.show_reading_summary(pages_read, minutes_read, plan, goal_achieved)

    def show_reading_summary(self, pages_read, minutes_read, plan, goal_achieved):
        """显示阅读总结"""
        self.stdscr.clear()
        try:
            self.stdscr.addstr(0, 0, "今日阅读总结", curses.color_pair(PAIRS['title']) | curses.A_BOLD)
        except curses.error:
            pass

        lines = [
            f"  本次阅读: {pages_read} 页, {minutes_read} 分钟",
            "",
            f"  今日总计:",
            f"    阅读页数: {plan['daily_records'].get(datetime.now().strftime('%Y-%m-%d'), {}).get('pages', 0)} 页",
            f"    阅读时间: {plan['daily_records'].get(datetime.now().strftime('%Y-%m-%d'), {}).get('minutes', 0)} 分钟",
            "",
            f"  每日目标: {plan['daily_goal']} {'页' if plan['goal_type'] == 'pages' else '分钟'}",
            f"  完成状态: {'✅ 已达成' if goal_achieved else '❌ 未达成'}",
            "",
            f"  连续达标: {plan['streak']} 天",
        ]

        for i, line in enumerate(lines):
            y = i + 2
            try:
                self.stdscr.addstr(y, 0, line[:self.width - 1], curses.color_pair(PAIRS['text']))
            except curses.error:
                pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 按任意键退出 ", curses.color_pair(PAIRS['status']))
        except curses.error:
            pass
        self.stdscr.refresh()
        curses.curs_set(0)
        self.stdscr.getch()


class LibraryManager:
    """书库管理器"""

    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.settings = load_settings()
        self.books = self.settings.get('books', {})
        self.selected = 0
        self.mode = 'list'
        self.sort_by = 'recent'
        self.height, self.width = stdscr.getmaxyx()
        self.message = ""
        self.message_timer = 0
        self.init_colors()

    def init_colors(self):
        """初始化颜色"""
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_WHITE, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_CYAN, -1)
        curses.init_pair(5, curses.COLOR_RED, -1)
        curses.init_pair(6, curses.COLOR_WHITE, 240)

    def show_message(self, msg, duration=3):
        """显示消息"""
        self.message = msg
        self.message_timer = duration

    def refresh_books(self):
        """刷新书籍列表"""
        if not os.path.exists(BOOKS_DIR):
            os.makedirs(BOOKS_DIR)
        for filename in os.listdir(BOOKS_DIR):
            if filename.endswith(('.txt', '.md')):
                filepath = os.path.join(BOOKS_DIR, filename)
                if filename not in self.books:
                    self.books[filename] = {
                        'filepath': filepath,
                        'title': filename,
                        'author': '未知',
                        'progress': 0,
                        'last_read': None,
                        'added': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    }
        self.settings['books'] = self.books
        save_settings(self.settings)

    def add_book(self, filepath):
        """添加书籍"""
        if os.path.exists(filepath):
            filename = os.path.basename(filepath)
            dest = os.path.join(BOOKS_DIR, filename)
            if not os.path.exists(dest):
                shutil.copy2(filepath, dest)
                self.books[filename] = {
                    'filepath': dest,
                    'title': filename,
                    'author': '未知',
                    'progress': 0,
                    'last_read': None,
                    'added': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                }
                self.settings['books'] = self.books
                save_settings(self.settings)
                self.show_message(f"已添加书籍: {filename}")
            else:
                self.show_message("书籍已存在")
        else:
            self.show_message("文件不存在")

    def remove_book(self, book_id):
        """删除书籍"""
        if book_id in self.books:
            filepath = self.books[book_id]['filepath']
            if os.path.exists(filepath):
                os.remove(filepath)
            del self.books[book_id]
            self.settings['books'] = self.books
            save_settings(self.settings)
            self.show_message(f"已删除书籍: {book_id}")

    def get_sorted_books(self):
        """获取排序后的书籍列表"""
        book_list = list(self.books.items())
        if self.sort_by == 'progress':
            book_list.sort(key=lambda x: x[1].get('progress', 0), reverse=True)
        elif self.sort_by == 'recent':
            book_list.sort(key=lambda x: x[1].get('last_read', '') or '', reverse=True)
        elif self.sort_by == 'author':
            book_list.sort(key=lambda x: x[1].get('author', ''))
        return book_list

    def draw_progress_bar(self, progress):
        """绘制进度条"""
        bar_width = 20
        filled = int(progress / 100 * bar_width)
        bar = '█' * filled + '░' * (bar_width - filled)
        return f"[{bar}] {progress:3d}%"

    def draw(self):
        """绘制界面"""
        self.stdscr.clear()
        self.height, self.width = self.stdscr.getmaxyx()

        if self.mode == 'list':
            self.draw_list()
        elif self.mode == 'add':
            self.draw_add_prompt()

        if self.message and self.message_timer > 0:
            self.draw_message()

        self.stdscr.refresh()

    def draw_list(self):
        """绘制书籍列表"""
        title = "电子书库"
        try:
            self.stdscr.addstr(0, (self.width - len(title)) // 2, title,
                               curses.color_pair(2) | curses.A_BOLD)
        except curses.error:
            pass

        sort_text = f" 排序: P-进度 R-最近阅读 A-作者 | 当前: {self.sort_by}"
        try:
            self.stdscr.addstr(1, 0, sort_text[:self.width - 1], curses.color_pair(4))
        except curses.error:
            pass

        books = self.get_sorted_books()
        if not books:
            try:
                self.stdscr.addstr(3, 0, "  书库为空。按 A 添加书籍，或预置示例书籍。",
                                   curses.color_pair(1))
            except curses.error:
                pass
        else:
            for i, (book_id, info) in enumerate(books):
                y = i + 3
                if y >= self.height - 2:
                    break

                is_selected = i == self.selected
                prefix = "→ " if is_selected else "  "

                progress = info.get('progress', 0)
                last_read = info.get('last_read', '未阅读')
                progress_bar = self.draw_progress_bar(progress)

                line = f"{prefix}{i + 1}. {book_id[:40]:<42} {progress_bar}  {last_read}"
                attr = curses.color_pair(2) if is_selected else curses.color_pair(1)
                try:
                    self.stdscr.addstr(y, 0, line[:self.width - 1], attr)
                except curses.error:
                    pass

        help_text = " ↑↓选择 | 回车阅读 | A添加 | D删除 | G生成示例 | Q退出 "
        help_text = help_text[:self.width - 1]
        padding = " " * (self.width - len(help_text) - 1)
        help_text += padding
        try:
            self.stdscr.addstr(self.height - 1, 0, help_text, curses.color_pair(6))
        except curses.error:
            pass

    def draw_add_prompt(self):
        """绘制添加书籍提示"""
        self.draw_list()
        prompt = "请输入书籍文件路径: "
        try:
            self.stdscr.addstr(self.height - 2, 0, prompt + self.input_buffer,
                               curses.color_pair(6))
        except curses.error:
            pass

    def draw_message(self):
        """绘制消息"""
        msg = f" {self.message} "
        x = max(0, (self.width - len(msg)) // 2)
        y = self.height // 2
        try:
            self.stdscr.addstr(y, x, msg, curses.color_pair(6) | curses.A_BOLD)
        except curses.error:
            pass

    def create_sample_books(self):
        """创建示例书籍"""
        if not os.path.exists(BOOKS_DIR):
            os.makedirs(BOOKS_DIR)
        self._create_sample1()
        self._create_sample2()
        self._create_sample3()
        self.refresh_books()
        self.show_message("已创建 3 本示例书籍")

    def _create_sample1(self):
        """创建荷塘月色"""
        filepath = os.path.join(BOOKS_DIR, "荷塘月色_朱自清.txt")
        if os.path.exists(filepath):
            return
        lines = [
            "荷塘月色",
            "作者：朱自清",
            "",
            "这几天心里颇不宁静。今晚在院子里坐着乘凉，忽然想起日日走过的荷塘，在这满月的光里，总该另有一番样子吧。月亮渐渐地升高了，墙外马路上孩子们的欢笑，已经听不见了；妻在屋里拍着闰儿，迷迷糊糊地哼着眠歌。我悄悄地披了大衫，带上门出去。",
            "",
            "沿着荷塘，是一条曲折的小煤屑路。这是一条幽僻的路；白天也少人走，夜晚更加寂寞。荷塘四面，长着许多树，蓊蓊郁郁的。路的一旁，是些杨柳，和一些不知道名字的树。没有月光的晚上，这路上阴森森的，有些怕人。今晚却很好，虽然月光也还是淡淡的。",
            "",
            "路上只我一个人，背着手踱着。这一片天地好像是我的；我也像超出了平常的自己，到了另一个世界里。我爱热闹，也爱冷静；爱群居，也爱独处。像今晚上，一个人在这苍茫的月下，什么都可以想，什么都可以不想，便觉是个自由的人。白天里一定要做的事，一定要说的话，现在都可不理。这是独处的妙处，我且受用这无边的荷香月色好了。",
            "",
            "曲曲折折的荷塘上面，弥望的是田田的叶子。叶子出水很高，像亭亭的舞女的裙。层层的叶子中间，零星地点缀着些白花，有袅娜地开着的，有羞涩地打着朵儿的；正如一粒粒的明珠，又如碧天里的星星，又如刚出浴的美人。微风过处，送来缕缕清香，仿佛远处高楼上渺茫的歌声似的。这时候叶子与花也有一丝的颤动，像闪电般，霎时传过荷塘的那边去了。叶子本是肩并肩密密地挨着，这便宛然有了一道凝碧的波痕。叶子底下是脉脉的流水，遮住了，不能见一些颜色；而叶子却更见风致了。",
            "",
            "月光如流水一般，静静地泻在这一片叶子和花上。薄薄的青雾浮起在荷塘里。叶子和花仿佛在牛乳中洗过一样；又像笼着轻纱的梦。虽然是满月，天上却有一层淡淡的云，所以不能朗照；但我以为这恰是到了好处——酣眠固不可少，小睡也别有风味的。月光是隔了树照过来的，高处丛生的灌木，落下参差的斑驳的黑影，峭楞楞如鬼一般；弯弯的杨柳的稀疏的倩影，却又像是画在荷叶上。塘中的月色并不均匀；但光与影有着和谐的旋律，如梵婀玲上奏着的名曲。",
            "",
            "荷塘的四面，远远近近，高高低低都是树，而杨柳最多。这些树将一片荷塘重重围住；只在小路一旁，漏着几段空隙，像是特为月光留下的。树色一例是阴阴的，乍看像一团烟雾；但杨柳的丰姿，便在烟雾里也辨得出。树梢上隐隐约约的是一带远山，只有些大意罢了。树缝里也漏着一两点路灯光，没精打采的，是渴睡人的眼。这时候最热闹的，要数树上的蝉声与水里的蛙声；但热闹是它们的，我什么也没有。",
            "",
            "忽然想起采莲的事情来了。采莲是江南的旧俗，似乎很早就有，而六朝时为盛；从诗歌里可以约略知道。采莲的是少年的女子，她们是荡着小船，唱着艳歌去的。采莲人不用说很多，还有看采莲的人。那是一个热闹的季节，也是一个风流的季节。梁元帝《采莲赋》里说得好：",
            "",
            "于是妖童媛女，荡舟心许；鷁首徐回，兼传羽杯；棹将移而藻挂，船欲动而萍开。尔其纤腰束素，迁延顾步；夏始春余，叶嫩花初，恐沾裳而浅笑，畏倾船而敛裾。",
            "",
            "可见当时嬉游的光景了。这真是有趣的事，可惜我们现在早已无福消受了。",
            "",
            "于是又记起《西洲曲》里的句子：",
            "",
            "采莲南塘秋，莲花过人头；低头弄莲子，莲子清如水。",
            "",
            "今晚若有采莲人，这儿的莲花也算得\"过人头\"了；只不见一些流水的影子，是不行的。这令我到底惦着江南了。——这样想着，猛一抬头，不觉已是自己的门前；轻轻地推门进去，什么声息也没有，妻已睡熟好久了。",
            "",
            "一九二七年七月，北京清华园。",
        ]
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

    def _create_sample2(self):
        """创建论语节选"""
        filepath = os.path.join(BOOKS_DIR, "论语_节选.txt")
        if os.path.exists(filepath):
            return
        lines = [
            "论语",
            "孔子及其弟子",
            "",
            "学而篇第一",
            "",
            "子曰：\"学而时习之，不亦说乎？有朋自远方来，不亦乐乎？人不知而不愠，不亦君子乎？\"",
            "",
            "有子曰：\"其为人也孝弟，而好犯上者，鲜矣；不好犯上，而好作乱者，未之有也。君子务本，本立而道生。孝弟也者，其为仁之本与？\"",
            "",
            "子曰：\"巧言令色，鲜矣仁！\"",
            "",
            "曾子曰：\"吾日三省吾身：为人谋而不忠乎？与朋友交而不信乎？传不习乎？\"",
            "",
            "子曰：\"道千乘之国，敬事而信，节用而爱人，使民以时。\"",
            "",
            "子曰：\"弟子入则孝，出则悌，谨而信，泛爱众，而亲仁。行有余力，则以学文。\"",
            "",
            "为政篇第二",
            "",
            "子曰：\"为政以德，譬如北辰，居其所而众星共之。\"",
            "",
            "子曰：\"《诗》三百，一言以蔽之，曰：'思无邪'。\"",
            "",
            "子曰：\"道之以政，齐之以刑，民免而无耻；道之以德，齐之以礼，有耻且格。\"",
            "",
            "子曰：\"吾十有五而志于学，三十而立，四十而不惑，五十而知天命，六十而耳顺，七十而从心所欲，不逾矩。\"",
            "",
            "八佾篇第三",
            "",
            "孔子谓季氏，\"八佾舞于庭，是可忍也，孰不可忍也？\"",
            "",
            "子曰：\"人而不仁，如礼何？人而不仁，如乐何？\"",
            "",
            "里仁篇第四",
            "",
            "子曰：\"里仁为美。择不处仁，焉得知？\"",
            "",
            "子曰：\"不仁者不可以久处约，不可以长处乐。仁者安仁，知者利仁。\"",
            "",
            "子曰：\"唯仁者能好人，能恶人。\"",
            "",
            "子曰：\"富与贵，是人之所欲也；不以其道得之，不处也。贫与贱，是人之所恶也；不以其道得之，不去也。君子去仁，恶乎成名？君子无终食之间违仁，造次必于是，颠沛必于是。\"",
            "",
            "子曰：\"君子欲讷于言而敏于行。\"",
            "",
            "公冶长篇第五",
            "",
            "子贡问曰：\"孔文子何以谓之'文'也？\"子曰：\"敏而好学，不耻下问，是以谓之'文'也。\"",
            "",
            "雍也篇第六",
            "",
            "子曰：\"知之者不如好之者，好之者不如乐之者。\"",
            "",
            "子曰：\"知者乐水，仁者乐山；知者动，仁者静；知者乐，仁者寿。\"",
            "",
            "述而篇第七",
            "",
            "子曰：\"默而识之，学而不厌，诲人不倦，何有于我哉？\"",
            "",
            "子曰：\"不愤不启，不悱不发。举一隅不以三隅反，则不复也。\"",
            "",
            "子曰：\"饭疏食饮水，曲肱而枕之，乐亦在其中矣。不义而富且贵，于我如浮云。\"",
            "",
            "子曰：\"三人行，必有我师焉。择其善者而从之，其不善者而改之。\"",
            "",
            "子罕篇第九",
            "",
            "子在川上，曰：\"逝者如斯夫！不舍昼夜。\"",
            "",
            "子曰：\"三军可夺帅也，匹夫不可夺志也。\"",
            "",
            "颜渊篇第十二",
            "",
            "颜渊问仁。子曰：\"克己复礼为仁。一日克己复礼，天下归仁焉。为仁由己，而由人乎哉？\"",
            "",
            "子曰：\"己所不欲，勿施于人。在邦无怨，在家无怨。\"",
            "",
            "子路篇第十三",
            "",
            "子曰：\"其身正，不令而行；其身不正，虽令不从。\"",
            "",
            "子曰：\"无欲速，无见小利。欲速，则不达；见小利，则大事不成。\"",
            "",
            "宪问篇第十四",
            "",
            "子曰：\"君子道者三，我无能焉：仁者不忧，知者不惑，勇者不惧。\"子贡曰：\"夫子自道也。\"",
            "",
            "卫灵公篇第十五",
            "",
            "子贡问为仁。子曰：\"工欲善其事，必先利其器。\"",
            "",
            "子曰：\"人无远虑，必有近忧。\"",
            "",
            "子曰：\"躬自厚而薄责于人，则远怨矣。\"",
            "",
            "子曰：\"君子不以言举人，不以人废言。\"",
            "",
            "子贡问曰：\"有一言而可以终身行之者乎？\"子曰：\"其'恕'乎！己所不欲，勿施于人。\"",
            "",
            "季氏篇第十六",
            "",
            "孔子曰：\"益者三友，损者三友。友直，友谅，友多闻，益矣。友便辟，友善柔，友便佞，损矣。\"",
            "",
            "阳货篇第十七",
            "",
            "子曰：\"性相近也，习相远也。\"",
            "",
            "子张篇第十九",
            "",
            "子夏曰：\"博学而笃志，切问而近思，仁在其中矣。\"",
            "",
            "子夏曰：\"仕而优则学，学而优则仕。\"",
        ]
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

    def _create_sample3(self):
        """创建Python教程"""
        filepath = os.path.join(BOOKS_DIR, "Python编程入门教程.md")
        if os.path.exists(filepath):
            return
        lines = [
            "# Python 编程入门教程",
            "",
            "## 第一章 Python 简介",
            "",
            "### 1.1 什么是 Python",
            "",
            "Python 是一种**高级编程语言**，由 Guido van Rossum 于 1991 年创建。它以其简洁的语法和强大的功能而闻名。",
            "",
            "### 1.2 Python 的特点",
            "",
            "- 简单易学",
            "- 语法优雅",
            "- 功能强大",
            "- 跨平台",
            "- 开源免费",
            "",
            "### 1.3 安装 Python",
            "",
            "访问 [Python 官网](https://www.python.org/) 下载并安装最新版本。",
            "",
            "## 第二章 基础语法",
            "",
            "### 2.1 第一个程序",
            "",
            "```python",
            'print("Hello, World!")',
            "```",
            "",
            "这是最经典的入门程序。运行它会在屏幕上输出 `Hello, World!`。",
            "",
            "### 2.2 变量和数据类型",
            "",
            "Python 支持多种数据类型：",
            "",
            "```python",
            "# 整数",
            "age = 25",
            "",
            "# 浮点数",
            "height = 1.75",
            "",
            "# 字符串",
            'name = "张三"',
            "",
            "# 布尔值",
            "is_student = True",
            "",
            "# 列表",
            'fruits = ["apple", "banana", "cherry"]',
            "",
            "# 字典",
            "person = {",
            '    "name": "张三",',
            '    "age": 25,',
            '    "city": "北京"',
            "}",
            "```",
            "",
            "### 2.3 运算符",
            "",
            "Python 支持常见的运算符：",
            "",
            "| 运算符 | 描述 | 示例 |",
            "|--------|------|------|",
            "| + | 加法 | 2 + 3 = 5 |",
            "| - | 减法 | 5 - 2 = 3 |",
            "| * | 乘法 | 3 * 4 = 12 |",
            "| / | 除法 | 10 / 2 = 5.0 |",
            "| % | 取模 | 10 % 3 = 1 |",
            "| ** | 幂 | 2 ** 3 = 8 |",
            "",
            "### 2.4 输入输出",
            "",
            "```python",
            "# 输出",
            'print("Hello, World!")',
            "",
            "# 输入",
            'name = input("请输入你的名字: ")',
            'print(f"你好, {name}!")',
            "```",
            "",
            "## 第三章 控制流程",
            "",
            "### 3.1 条件语句",
            "",
            "```python",
            "age = 18",
            "",
            "if age >= 18:",
            '    print("你是成年人")',
            "elif age >= 13:",
            '    print("你是青少年")',
            "else:",
            '    print("你是儿童")',
            "```",
            "",
            "> 注意：Python 使用缩进来表示代码块。",
            "",
            "### 3.2 循环",
            "",
            "#### for 循环",
            "",
            "```python",
            'fruits = ["apple", "banana", "cherry"]',
            "for fruit in fruits:",
            '    print(f"I like {fruit}")',
            "",
            "# 带范围的循环",
            "for i in range(5):",
            "    print(i)  # 输出: 0, 1, 2, 3, 4",
            "```",
            "",
            "#### while 循环",
            "",
            "```python",
            "count = 0",
            "while count < 5:",
            "    print(count)",
            "    count += 1",
            "```",
            "",
            "### 3.3 break 和 continue",
            "",
            "```python",
            "for i in range(10):",
            "    if i == 5:",
            "        break  # 跳出循环",
            "    if i % 2 == 0:",
            "        continue  # 跳过本次循环",
            "    print(i)",
            "```",
            "",
            "## 第四章 函数",
            "",
            "### 4.1 定义函数",
            "",
            "```python",
            "def greet(name):",
            '    """向指定的人打招呼"""',
            '    return f"Hello, {name}!"',
            "",
            "# 调用函数",
            'message = greet("Alice")',
            "print(message)",
            "```",
            "",
            "### 4.2 函数参数",
            "",
            "```python",
            "# 默认参数",
            "def power(x, n=2):",
            "    return x ** n",
            "",
            "print(power(3))      # 9",
            "print(power(3, 3))   # 27",
            "",
            "# 可变参数",
            "def sum_all(*args):",
            "    return sum(args)",
            "",
            "print(sum_all(1, 2, 3, 4))  # 10",
            "",
            "# 关键字参数",
            "def print_info(**kwargs):",
            "    for key, value in kwargs.items():",
            '        print(f"{key}: {value}")',
            "```",
            "",
            "### 4.3 匿名函数",
            "",
            "```python",
            "# lambda 函数",
            "square = lambda x: x ** 2",
            "print(square(5))  # 25",
            "",
            "# 配合 map 使用",
            "numbers = [1, 2, 3, 4, 5]",
            "squares = list(map(lambda x: x ** 2, numbers))",
            "print(squares)  # [1, 4, 9, 16, 25]",
            "```",
            "",
            "## 第五章 面向对象编程",
            "",
            "### 5.1 类和对象",
            "",
            "```python",
            "class Person:",
            "    def __init__(self, name, age):",
            "        self.name = name",
            "        self.age = age",
            "",
            "    def introduce(self):",
            '        return f"我叫{self.name}，今年{self.age}岁"',
            "",
            "# 创建对象",
            'p1 = Person("张三", 25)',
            "print(p1.introduce())",
            "```",
            "",
            "### 5.2 继承",
            "",
            "```python",
            "class Student(Person):",
            "    def __init__(self, name, age, major):",
            "        super().__init__(name, age)",
            "        self.major = major",
            "",
            "    def introduce(self):",
            '        return f"{super().introduce()}，专业是{self.major}"',
            "",
            's1 = Student("李四", 20, "计算机科学")',
            "print(s1.introduce())",
            "```",
            "",
            "## 第六章 文件操作",
            "",
            "### 6.1 读写文件",
            "",
            "```python",
            "# 写入文件",
            'with open("example.txt", "w", encoding="utf-8") as f:',
            '    f.write("Hello, World!\\n")',
            '    f.write("这是第二行\\n")',
            "",
            "# 读取文件",
            'with open("example.txt", "r", encoding="utf-8") as f:',
            "    content = f.read()",
            "    print(content)",
            "",
            "# 逐行读取",
            'with open("example.txt", "r", encoding="utf-8") as f:',
            "    for line in f:",
            "        print(line.strip())",
            "```",
            "",
            "## 第七章 模块和包",
            "",
            "### 7.1 导入模块",
            "",
            "```python",
            "# 导入整个模块",
            "import math",
            "print(math.sqrt(16))  # 4.0",
            "",
            "# 导入特定函数",
            "from math import sqrt, pi",
            "print(sqrt(25))  # 5.0",
            "print(pi)        # 3.14159...",
            "",
            "# 导入并重命名",
            "import numpy as np",
            "```",
            "",
            "### 7.2 常用标准库",
            "",
            "- `os` - 操作系统接口",
            "- `sys` - Python 运行时环境",
            "- `json` - JSON 数据处理",
            "- `re` - 正则表达式",
            "- `datetime` - 日期和时间",
            "- `random` - 随机数生成",
            "- `collections` - 高性能容器",
            "",
            "## 第八章 异常处理",
            "",
            "```python",
            "try:",
            '    x = int(input("请输入一个数字: "))',
            "    result = 10 / x",
            "except ValueError:",
            '    print("输入不是有效数字")',
            "except ZeroDivisionError:",
            '    print("不能除以零")',
            "else:",
            '    print(f"结果是: {result}")',
            "finally:",
            '    print("程序结束")',
            "```",
            "",
            "## 第九章 实战项目",
            "",
            "### 9.1 猜数字游戏",
            "",
            "```python",
            "import random",
            "",
            "secret = random.randint(1, 100)",
            "attempts = 0",
            "",
            "while True:",
            "    try:",
            '        guess = int(input("猜一个 1-100 之间的数字: "))',
            "        attempts += 1",
            "",
            "        if guess < secret:",
            '            print("太小了!")',
            "        elif guess > secret:",
            '            print("太大了!")',
            "        else:",
            '            print(f"恭喜你，猜对了！用了 {attempts} 次机会。")',
            "            break",
            "    except ValueError:",
            '        print("请输入有效数字")',
            "```",
            "",
            "## 第十章 进阶话题",
            "",
            "### 10.1 列表推导式",
            "",
            "```python",
            "squares = [x ** 2 for x in range(10)]",
            "print(squares)  # [0, 1, 4, 9, 16, 25, 36, 49, 64, 81]",
            "",
            "# 带条件",
            "even_squares = [x ** 2 for x in range(10) if x % 2 == 0]",
            "```",
            "",
            "### 10.2 生成器",
            "",
            "```python",
            "def fibonacci(n):",
            "    a, b = 0, 1",
            "    for _ in range(n):",
            "        yield a",
            "        a, b = b, a + b",
            "",
            "for num in fibonacci(10):",
            "    print(num)",
            "```",
            "",
            "### 10.3 装饰器",
            "",
            "```python",
            "def timer(func):",
            "    import time",
            "    def wrapper(*args, **kwargs):",
            "        start = time.time()",
            "        result = func(*args, **kwargs)",
            "        end = time.time()",
            '        print(f"{func.__name__} 执行时间: {end - start:.4f}秒")',
            "        return result",
            "    return wrapper",
            "",
            "@timer",
            "def slow_function():",
            "    time.sleep(1)",
            "",
            "slow_function()",
            "```",
            "",
            "---",
            "",
            "## 附录：学习资源",
            "",
            "1. [Python 官方文档](https://docs.python.org/zh-cn/3/)",
            "2. [菜鸟教程](https://www.runoob.com/python3/python3-tutorial.html)",
            "3. [LeetCode Python 练习](https://leetcode.com/)",
            "",
            "> 编程是一门需要不断练习的艺术。保持好奇心，持续学习！",
        ]
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

    def handle_key(self, key):
        """处理键盘输入"""
        if self.mode == 'list':
            if key == curses.KEY_UP:
                self.selected = max(0, self.selected - 1)
            elif key == curses.KEY_DOWN:
                self.selected = min(len(self.books) - 1, self.selected + 1)
            elif key == 10 or key == 13:
                books = self.get_sorted_books()
                if 0 <= self.selected < len(books):
                    book_id, info = books[self.selected]
                    return ('read', info['filepath'])
            elif key == ord('a') or key == ord('A'):
                self.mode = 'add'
                self.input_buffer = ""
            elif key == ord('d') or key == ord('D'):
                books = self.get_sorted_books()
                if 0 <= self.selected < len(books):
                    book_id, _ = books[self.selected]
                    self.remove_book(book_id)
                    self.selected = max(0, self.selected - 1)
            elif key == ord('g') or key == ord('G'):
                self.create_sample_books()
            elif key == ord('p') or key == ord('P'):
                self.sort_by = 'progress'
            elif key == ord('r') or key == ord('R'):
                self.sort_by = 'recent'
            elif key == ord('w') or key == ord('W'):
                self.sort_by = 'author'
            elif key == ord('q') or key == ord('Q'):
                return ('quit', None)

        elif self.mode == 'add':
            if key == 27:
                self.mode = 'list'
                self.input_buffer = ""
            elif key == 10 or key == 13:
                self.add_book(self.input_buffer.strip())
                self.mode = 'list'
                self.input_buffer = ""
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key < 127:
                self.input_buffer += chr(key)

        if self.message_timer > 0:
            self.message_timer -= 0.1

        return None

    def run(self):
        """主循环"""
        curses.curs_set(1)
        self.stdscr.timeout(100)
        self.refresh_books()

        while True:
            self.draw()
            key = self.stdscr.getch()
            if key != -1:
                result = self.handle_key(key)
                if result:
                    return result

        return ('quit', None)


def init_config():
    """初始化配置目录"""
    for directory in [CONFIG_DIR, BOOKS_DIR, BOOKMARKS_DIR, NOTES_DIR]:
        if not os.path.exists(directory):
            os.makedirs(directory)


def load_plan():
    """加载阅读计划"""
    default_plan = {
        'goal_type': 'pages',
        'daily_goal': 20,
        'streak': 0,
        'last_complete_date': None,
        'daily_records': {},
    }
    if os.path.exists(PLAN_FILE):
        try:
            with open(PLAN_FILE, 'r', encoding='utf-8') as f:
                plan = json.load(f)
                for key, value in default_plan.items():
                    if key not in plan:
                        plan[key] = value
                return plan
        except:
            pass
    return default_plan


def save_plan(plan):
    """保存阅读计划"""
    with open(PLAN_FILE, 'w', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)


def update_daily_reading(book_id, pages_read, minutes_read):
    """更新每日阅读记录"""
    plan = load_plan()
    today = datetime.now().strftime('%Y-%m-%d')

    if today not in plan['daily_records']:
        plan['daily_records'][today] = {
            'pages': 0,
            'minutes': 0,
            'books': {},
        }

    day_record = plan['daily_records'][today]
    day_record['pages'] += pages_read
    day_record['minutes'] += minutes_read

    if book_id not in day_record['books']:
        day_record['books'][book_id] = {'pages': 0, 'minutes': 0}
    day_record['books'][book_id]['pages'] += pages_read
    day_record['books'][book_id]['minutes'] += minutes_read

    goal_achieved = False
    if plan['goal_type'] == 'pages':
        goal_achieved = day_record['pages'] >= plan['daily_goal']
    else:
        goal_achieved = day_record['minutes'] >= plan['daily_goal']

    if goal_achieved:
        last_date = plan.get('last_complete_date')
        if last_date:
            last_dt = datetime.strptime(last_date, '%Y-%m-%d')
            today_dt = datetime.strptime(today, '%Y-%m-%d')
            delta = (today_dt - last_dt).days
            if delta == 1:
                plan['streak'] += 1
            elif delta > 1:
                plan['streak'] = 1
        else:
            plan['streak'] = 1
        plan['last_complete_date'] = today
    else:
        last_date = plan.get('last_complete_date')
        if last_date:
            last_dt = datetime.strptime(last_date, '%Y-%m-%d')
            today_dt = datetime.strptime(today, '%Y-%m-%d')
            delta = (today_dt - last_dt).days
            if delta > 1:
                plan['streak'] = 0

    save_plan(plan)
    return plan, goal_achieved


class CompareEReader:
    """双文件对比阅读器"""

    def __init__(self, stdscr, file1, file2):
        self.stdscr = stdscr
        self.file1 = file1
        self.file2 = file2
        self.height, self.width = stdscr.getmaxyx()
        self.line_spacing = 1
        self.line_width = 0
        self.settings = load_settings()
        self.color_scheme = self.settings.get('color_scheme', 'default')

        self.left = self._load_file(file1)
        self.right = self._load_file(file2)

        self.left_top = 0
        self.right_top = 0

        self.sync_scroll = False
        self.focus = 'left'
        self.message = ""
        self.message_timer = 0

        self.init_colors()

    def _load_file(self, filepath):
        """加载文件"""
        encoding = detect_encoding(filepath)
        with open(filepath, 'r', encoding=encoding) as f:
            lines = f.readlines()

        self.pane_width = (self.width - 3) // 2
        self.line_width = self.pane_width - 2

        renderer = MarkdownRenderer(self.line_width)
        rendered_lines = renderer.render(lines)
        return {
            'filepath': filepath,
            'lines': lines,
            'rendered_lines': rendered_lines,
            'book_id': os.path.basename(filepath),
        }

    def init_colors(self):
        """初始化颜色"""
        curses.start_color()
        curses.use_default_colors()
        scheme = COLOR_SCHEMES.get(self.color_scheme, COLOR_SCHEMES['default'])
        bg = scheme['bg']

        curses.init_pair(1, scheme['fg'], bg)
        curses.init_pair(2, scheme['title'], bg)
        curses.init_pair(3, scheme['code_fg'], scheme['code_bg'])
        curses.init_pair(4, scheme['link'], bg)
        curses.init_pair(5, scheme['fg'], scheme['search'])
        curses.init_pair(6, scheme['fg'], 240)
        curses.init_pair(7, scheme['highlight'], bg)
        curses.init_pair(8, curses.COLOR_RED, bg)
        curses.init_pair(9, curses.COLOR_CYAN, bg)
        curses.init_pair(10, scheme['fg'], 235)

    def get_page_size(self):
        """获取每页行数"""
        return (self.height - 4) // (self.line_spacing + 1)

    def show_message(self, msg, duration=3):
        """显示消息"""
        self.message = msg
        self.message_timer = duration

    def draw(self):
        """绘制界面"""
        self.stdscr.clear()
        self.height, self.width = stdscr.getmaxyx() if False else self.stdscr.getmaxyx()
        self.pane_width = (self.width - 3) // 2
        self.line_width = self.pane_width - 2

        self.draw_panes()
        self.draw_divider()
        self.draw_status_bar()

        if self.message and self.message_timer > 0:
            self.draw_message()

        self.stdscr.refresh()

    def draw_panes(self):
        """绘制左右两个窗格"""
        page_size = self.get_page_size()

        self.draw_pane(0, self.left, self.left_top, self.focus == 'left', page_size)
        self.draw_pane(self.pane_width + 2, self.right, self.right_top, self.focus == 'right', page_size)

    def draw_pane(self, start_x, pane_data, top_line, is_focused, page_size):
        """绘制单个窗格"""
        scheme = COLOR_SCHEMES.get(self.color_scheme, COLOR_SCHEMES['default'])

        title = os.path.basename(pane_data['filepath'])
        max_title_len = self.pane_width - 4
        display_title = title[:max_title_len] if len(title) > max_title_len else title

        title_attr = curses.color_pair(2) | curses.A_BOLD
        if is_focused:
            title_attr |= curses.A_REVERSE

        try:
            self.stdscr.addstr(0, start_x + (self.pane_width - len(display_title)) // 2, display_title, title_attr)
        except curses.error:
            pass

        rendered = pane_data['rendered_lines']

        for i in range(page_size):
            line_idx = top_line + i
            y = i * (self.line_spacing + 1) + 2

            if y >= self.height - 2:
                break

            if line_idx >= len(rendered):
                break

            text, styles = rendered[line_idx]

            if len(text) > self.line_width:
                display_text = text[:self.line_width]
            else:
                display_text = text

            attr = curses.color_pair(1)

            if 'title' in styles:
                attr = curses.color_pair(2) | curses.A_BOLD
            elif 'code' in styles:
                attr = curses.color_pair(3)
            elif 'link' in styles:
                attr = curses.color_pair(4) | curses.A_UNDERLINE
            elif 'highlight' in styles:
                attr = curses.color_pair(7)

            if is_focused and line_idx == top_line:
                attr |= curses.A_REVERSE

            try:
                self.stdscr.addstr(y, start_x + 1, display_text, attr)
            except curses.error:
                pass

        total_lines = len(rendered)
        progress = min(100, int(top_line / max(1, total_lines - 1) * 100)) if total_lines > 1 else 0

        scrollbar_height = page_size * (self.line_spacing + 1)
        scrollbar_pos = int(progress / 100 * (scrollbar_height - 1)) if total_lines > page_size else 0

        for i in range(scrollbar_height):
            y = i + 2
            if y >= self.height - 2:
                break
            try:
                if i == scrollbar_pos and total_lines > page_size:
                    self.stdscr.addstr(y, start_x + self.pane_width - 1, '█', curses.color_pair(9))
                else:
                    self.stdscr.addstr(y, start_x + self.pane_width - 1, '░', curses.color_pair(6))
            except curses.error:
                pass

    def draw_divider(self):
        """绘制中间分隔线"""
        divider_x = self.pane_width + 1
        for y in range(self.height - 2):
            try:
                attr = curses.color_pair(6)
                if y == 0:
                    self.stdscr.addstr(y, divider_x, '┬', attr)
                elif y == self.height - 3:
                    self.stdscr.addstr(y, divider_x, '┴', attr)
                else:
                    self.stdscr.addstr(y, divider_x, '│', attr)
            except curses.error:
                pass

    def draw_status_bar(self):
        """绘制状态栏"""
        page_size = self.get_page_size()

        left_total = len(self.left['rendered_lines'])
        left_page = self.left_top // max(1, page_size) + 1
        left_total_pages = max(1, left_total // max(1, page_size) + 1)
        left_progress = min(100, int(self.left_top / max(1, left_total - 1) * 100)) if left_total > 1 else 0

        right_total = len(self.right['rendered_lines'])
        right_page = self.right_top // max(1, page_size) + 1
        right_total_pages = max(1, right_total // max(1, page_size) + 1)
        right_progress = min(100, int(self.right_top / max(1, right_total - 1) * 100)) if right_total > 1 else 0

        left_status = f" 页 {left_page}/{left_total_pages} 行 {self.left_top + 1}/{left_total} {left_progress}% "
        right_status = f" 页 {right_page}/{right_total_pages} 行 {self.right_top + 1}/{right_total} {right_progress}% "

        sync_status = "同步滚动: 开" if self.sync_scroll else "同步滚动: 关"
        focus_status = "焦点: 左" if self.focus == 'left' else "焦点: 右"

        status_text = f"{sync_status} | {focus_status} | "
        left_status = left_status[:self.pane_width - 1]
        right_status = right_status[:self.pane_width - 1]

        try:
            self.stdscr.addstr(self.height - 2, 0, left_status + " " * (self.pane_width - len(left_status)),
                               curses.color_pair(6))
            self.stdscr.addstr(self.height - 2, self.pane_width + 1,
                               right_status + " " * (self.pane_width - len(right_status)),
                               curses.color_pair(6))
        except curses.error:
            pass

        help_text = f" {status_text} Tab切换焦点 | S同步滚动 | ↑↓滚动 | PgUp/PgDn翻页 | Q退出 "
        help_text = help_text[:self.width - 1]
        padding = " " * (self.width - len(help_text) - 1)
        help_text += padding

        try:
            self.stdscr.addstr(self.height - 1, 0, help_text, curses.color_pair(6))
        except curses.error:
            pass

    def draw_message(self):
        """绘制消息"""
        msg = f" {self.message} "
        x = max(0, (self.width - len(msg)) // 2)
        y = self.height // 2
        try:
            self.stdscr.addstr(y, x, msg, curses.color_pair(6) | curses.A_BOLD)
        except curses.error:
            pass

    def scroll_up(self, pane='both'):
        """向上滚动"""
        page_size = self.get_page_size()

        if self.sync_scroll or pane == 'both':
            if self.left_top > 0:
                self.left_top -= 1
            if self.right_top > 0:
                self.right_top -= 1
        elif pane == 'left':
            if self.left_top > 0:
                self.left_top -= 1
        elif pane == 'right':
            if self.right_top > 0:
                self.right_top -= 1

    def scroll_down(self, pane='both'):
        """向下滚动"""
        page_size = self.get_page_size()

        if self.sync_scroll or pane == 'both':
            if self.left_top < len(self.left['rendered_lines']) - 1:
                self.left_top += 1
            if self.right_top < len(self.right['rendered_lines']) - 1:
                self.right_top += 1
        elif pane == 'left':
            if self.left_top < len(self.left['rendered_lines']) - 1:
                self.left_top += 1
        elif pane == 'right':
            if self.right_top < len(self.right['rendered_lines']) - 1:
                self.right_top += 1

    def page_up(self, pane='both'):
        """向上翻页"""
        page_size = self.get_page_size()

        if self.sync_scroll or pane == 'both':
            self.left_top = max(0, self.left_top - page_size)
            self.right_top = max(0, self.right_top - page_size)
        elif pane == 'left':
            self.left_top = max(0, self.left_top - page_size)
        elif pane == 'right':
            self.right_top = max(0, self.right_top - page_size)

    def page_down(self, pane='both'):
        """向下翻页"""
        page_size = self.get_page_size()

        if self.sync_scroll or pane == 'both':
            self.left_top = max(0, min(len(self.left['rendered_lines']) - 1, self.left_top + page_size))
            self.right_top = max(0, min(len(self.right['rendered_lines']) - 1, self.right_top + page_size))
        elif pane == 'left':
            self.left_top = max(0, min(len(self.left['rendered_lines']) - 1, self.left_top + page_size))
        elif pane == 'right':
            self.right_top = max(0, min(len(self.right['rendered_lines']) - 1, self.right_top + page_size))

    def go_home(self, pane='both'):
        """跳到开头"""
        if self.sync_scroll or pane == 'both':
            self.left_top = 0
            self.right_top = 0
        elif pane == 'left':
            self.left_top = 0
        elif pane == 'right':
            self.right_top = 0

    def go_end(self, pane='both'):
        """跳到结尾"""
        page_size = self.get_page_size()
        if self.sync_scroll or pane == 'both':
            self.left_top = max(0, len(self.left['rendered_lines']) - page_size)
            self.right_top = max(0, len(self.right['rendered_lines']) - page_size)
        elif pane == 'left':
            self.left_top = max(0, len(self.left['rendered_lines']) - page_size)
        elif pane == 'right':
            self.right_top = max(0, len(self.right['rendered_lines']) - page_size)

    def handle_key(self, key):
        """处理键盘输入"""
        target = 'both' if self.sync_scroll else self.focus

        if key == curses.KEY_UP:
            self.scroll_up(target)
        elif key == curses.KEY_DOWN:
            self.scroll_down(target)
        elif key == curses.KEY_PPAGE:
            self.page_up(target)
        elif key == curses.KEY_NPAGE:
            self.page_down(target)
        elif key == curses.KEY_HOME:
            self.go_home(target)
        elif key == curses.KEY_END:
            self.go_end(target)
        elif key == ord('\t'):
            self.focus = 'right' if self.focus == 'left' else 'left'
            focus_name = '左' if self.focus == 'left' else '右'
            self.show_message(f"已切换到{focus_name}侧窗格")
        elif key == ord('s') or key == ord('S'):
            self.sync_scroll = not self.sync_scroll
            status = "开启" if self.sync_scroll else "关闭"
            self.show_message(f"同步滚动已{status}")
        elif key == ord('q') or key == ord('Q'):
            return False

        if self.message_timer > 0:
            self.message_timer -= 0.1

        return True

    def run(self):
        """主循环"""
        curses.curs_set(0)
        self.stdscr.timeout(100)

        while True:
            self.draw()
            key = self.stdscr.getch()
            if key != -1:
                if not self.handle_key(key):
                    break


class PlanManager:
    """阅读计划管理器"""

    def __init__(self, stdscr, command='status'):
        self.stdscr = stdscr
        self.command = command
        self.plan = load_plan()
        self.mode = 'menu'
        self.input_buffer = ""
        self.selected = 0
        self.height, self.width = stdscr.getmaxyx()
        self.message = ""
        self.message_timer = 0
        self.init_colors()

    def init_colors(self):
        """初始化颜色"""
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_WHITE, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_CYAN, -1)
        curses.init_pair(5, curses.COLOR_RED, -1)
        curses.init_pair(6, curses.COLOR_WHITE, 240)
        curses.init_pair(7, curses.COLOR_MAGENTA, -1)

    def show_message(self, msg, duration=3):
        """显示消息"""
        self.message = msg
        self.message_timer = duration

    def run(self):
        """主循环"""
        curses.curs_set(1)
        self.stdscr.timeout(100)

        while True:
            self.draw()
            key = self.stdscr.getch()
            if key != -1:
                if not self.handle_key(key):
                    break

    def draw(self):
        """绘制界面"""
        self.stdscr.clear()
        self.height, self.width = self.stdscr.getmaxyx()

        if self.command == 'set':
            if self.mode == 'menu':
                self.draw_set_menu()
            elif self.mode == 'goal_type':
                self.draw_goal_type_menu()
            elif self.mode == 'goal_value':
                self.draw_goal_value_input()
        elif self.command == 'status':
            self.draw_status()

        if self.message and self.message_timer > 0:
            self.draw_message()

        self.stdscr.refresh()

    def draw_set_menu(self):
        """绘制设置菜单"""
        title = "设置阅读计划"
        try:
            self.stdscr.addstr(0, (self.width - len(title)) // 2, title,
                               curses.color_pair(2) | curses.A_BOLD)
        except curses.error:
            pass

        current_type = '页数' if self.plan['goal_type'] == 'pages' else '时间'
        options = [
            ("1", f"目标类型: {current_type}"),
            ("2", f"每日目标: {self.plan['daily_goal']} {'页' if self.plan['goal_type'] == 'pages' else '分钟'}"),
        ]

        for i, (key, desc) in enumerate(options):
            y = i + 3
            try:
                self.stdscr.addstr(y, 4, f"{key}. {desc}", curses.color_pair(1))
            except curses.error:
                pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 1设置类型 | 2设置目标值 | Q返回保存 ",
                               curses.color_pair(6))
        except curses.error:
            pass

    def draw_goal_type_menu(self):
        """绘制目标类型选择菜单"""
        try:
            self.stdscr.addstr(0, 0, "选择目标类型:", curses.color_pair(2) | curses.A_BOLD)
        except curses.error:
            pass

        options = [
            ("1", "按页数计算"),
            ("2", "按时间计算(分钟)"),
        ]

        for i, (key, desc) in enumerate(options):
            y = i + 2
            is_selected = i == self.selected
            prefix = "→ " if is_selected else "  "
            attr = curses.color_pair(2) if is_selected else curses.color_pair(1)
            try:
                self.stdscr.addstr(y, 4, f"{prefix}{key}. {desc}", attr)
            except curses.error:
                pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 1/2选择 | 回车确认 | Q取消 ",
                               curses.color_pair(6))
        except curses.error:
            pass

    def draw_goal_value_input(self):
        """绘制目标值输入"""
        try:
            self.stdscr.addstr(0, 0, "设置每日目标值:", curses.color_pair(2) | curses.A_BOLD)
        except curses.error:
            pass

        unit = '页' if self.plan['goal_type'] == 'pages' else '分钟'
        prompt = f"请输入每日目标{unit}数: "
        try:
            self.stdscr.addstr(2, 4, prompt + self.input_buffer, curses.color_pair(1))
        except curses.error:
            pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " 数字输入 | 回车确认 | ESC取消 ",
                               curses.color_pair(6))
        except curses.error:
            pass

    def draw_status(self):
        """绘制阅读计划状态，含7天条形图"""
        title = "阅读计划状态"
        try:
            self.stdscr.addstr(0, (self.width - len(title)) // 2, title,
                               curses.color_pair(2) | curses.A_BOLD)
        except curses.error:
            pass

        current_type = '页数' if self.plan['goal_type'] == 'pages' else '时间'
        unit = '页' if self.plan['goal_type'] == 'pages' else '分钟'

        try:
            self.stdscr.addstr(2, 2, f"目标类型: {current_type}", curses.color_pair(1))
            self.stdscr.addstr(3, 2, f"每日目标: {self.plan['daily_goal']} {unit}", curses.color_pair(1))
            self.stdscr.addstr(4, 2, f"连续达标: {self.plan['streak']} 天", curses.color_pair(3))
        except curses.error:
            pass

        self.draw_weekly_chart()

        today = datetime.now().strftime('%Y-%m-%d')
        today_record = self.plan['daily_records'].get(today, {})
        today_pages = today_record.get('pages', 0)
        today_minutes = today_record.get('minutes', 0)

        try:
            self.stdscr.addstr(self.height - 5, 2, "今日阅读:", curses.color_pair(4) | curses.A_BOLD)
            self.stdscr.addstr(self.height - 4, 4, f"页数: {today_pages} / {self.plan['daily_goal']} {unit if self.plan['goal_type'] == 'pages' else ''}", curses.color_pair(1))
            self.stdscr.addstr(self.height - 3, 4, f"时间: {today_minutes} 分钟", curses.color_pair(1))

            goal_value = today_pages if self.plan['goal_type'] == 'pages' else today_minutes
            if goal_value >= self.plan['daily_goal']:
                self.stdscr.addstr(self.height - 2, 2, "✅ 今日目标已达成!", curses.color_pair(3) | curses.A_BOLD)
            else:
                remaining = self.plan['daily_goal'] - goal_value
                self.stdscr.addstr(self.height - 2, 2, f"还差 {remaining} {unit} 达成今日目标", curses.color_pair(5))
        except curses.error:
            pass

        try:
            self.stdscr.addstr(self.height - 1, 0, " Q退出 ", curses.color_pair(6))
        except curses.error:
            pass

    def draw_weekly_chart(self):
        """绘制本周7天条形图"""
        chart_start_y = 7
        chart_height = 10
        bar_width = 6
        max_bar_height = chart_height - 2

        today = datetime.now()
        week_days = []
        for i in range(6, -1, -1):
            day = today - timedelta(days=i)
            date_str = day.strftime('%Y-%m-%d')
            week_days.append((date_str, day))

        values = []
        max_value = self.plan['daily_goal']
        for date_str, _ in week_days:
            record = self.plan['daily_records'].get(date_str, {})
            value = record.get('pages', 0) if self.plan['goal_type'] == 'pages' else record.get('minutes', 0)
            values.append(value)
            if value > max_value:
                max_value = value

        unit = '页' if self.plan['goal_type'] == 'pages' else '分钟'

        try:
            self.stdscr.addstr(chart_start_y - 1, 2, "本周阅读统计:", curses.color_pair(4) | curses.A_BOLD)
        except curses.error:
            pass

        total_width = len(week_days) * bar_width + 4
        start_x = max(2, (self.width - total_width) // 2)

        for i, (date_str, day) in enumerate(week_days):
            value = values[i]
            bar_x = start_x + i * bar_width
            day_name = ['一', '二', '三', '四', '五', '六', '日'][day.weekday()]
            is_today = date_str == today.strftime('%Y-%m-%d')

            bar_height = min(max_bar_height, int(value / max_value * max_bar_height)) if max_value > 0 else 0

            for j in range(bar_height):
                y = chart_start_y + max_bar_height - 1 - j
                filled_char = '█'
                if value >= self.plan['daily_goal']:
                    color = curses.color_pair(3)
                else:
                    color = curses.color_pair(5) if is_today else curses.color_pair(7)
                if is_today:
                    color |= curses.A_BOLD
                try:
                    self.stdscr.addstr(y, bar_x, filled_char * (bar_width - 1), color)
                except curses.error:
                    pass

            try:
                attr = curses.color_pair(2) | curses.A_BOLD if is_today else curses.color_pair(1)
                self.stdscr.addstr(chart_start_y + max_bar_height, bar_x, f"周{day_name}", attr)
                self.stdscr.addstr(chart_start_y + max_bar_height + 1, bar_x, f"{value}", attr)
                if is_today:
                    self.stdscr.addstr(chart_start_y + max_bar_height + 2, bar_x, "今日", curses.color_pair(2) | curses.A_BOLD)
            except curses.error:
                pass

        goal_line_y = chart_start_y + max_bar_height - int(self.plan['daily_goal'] / max_value * max_bar_height) if max_value > 0 else chart_start_y
        if 0 < goal_line_y < chart_start_y + max_bar_height:
            try:
                self.stdscr.addstr(goal_line_y, start_x - 6, f"目标{self.plan['daily_goal']}", curses.color_pair(4))
            except curses.error:
                pass

    def draw_message(self):
        """绘制消息"""
        msg = f" {self.message} "
        x = max(0, (self.width - len(msg)) // 2)
        y = self.height // 2
        try:
            self.stdscr.addstr(y, x, msg, curses.color_pair(6) | curses.A_BOLD)
        except curses.error:
            pass

    def handle_key(self, key):
        """处理键盘输入"""
        if self.command == 'set':
            return self.handle_set_key(key)
        elif self.command == 'status':
            if key == ord('q') or key == ord('Q') or key == 27:
                return False

        if self.message_timer > 0:
            self.message_timer -= 0.1

        return True

    def handle_set_key(self, key):
        """处理设置模式按键"""
        if self.mode == 'menu':
            if key == ord('q') or key == ord('Q') or key == 27:
                save_plan(self.plan)
                return False
            elif key == ord('1'):
                self.mode = 'goal_type'
                self.selected = 0 if self.plan['goal_type'] == 'pages' else 1
            elif key == ord('2'):
                self.mode = 'goal_value'
                self.input_buffer = str(self.plan['daily_goal'])

        elif self.mode == 'goal_type':
            if key == 27:
                self.mode = 'menu'
            elif key == ord('1'):
                self.plan['goal_type'] = 'pages'
                self.mode = 'menu'
                self.show_message("目标类型已设置为: 页数")
            elif key == ord('2'):
                self.plan['goal_type'] = 'minutes'
                self.mode = 'menu'
                self.show_message("目标类型已设置为: 时间")
            elif key == ord('j') or key == ord('J') or key == curses.KEY_DOWN:
                self.selected = min(1, self.selected + 1)
            elif key == ord('k') or key == ord('K') or key == curses.KEY_UP:
                self.selected = max(0, self.selected - 1)
            elif key == 10 or key == 13:
                self.plan['goal_type'] = 'pages' if self.selected == 0 else 'minutes'
                self.mode = 'menu'
                type_name = '页数' if self.selected == 0 else '时间'
                self.show_message(f"目标类型已设置为: {type_name}")

        elif self.mode == 'goal_value':
            if key == 27:
                self.mode = 'menu'
                self.input_buffer = ""
            elif key == 10 or key == 13:
                try:
                    value = int(self.input_buffer)
                    if value > 0:
                        self.plan['daily_goal'] = value
                        save_plan(self.plan)
                        self.mode = 'menu'
                        unit = '页' if self.plan['goal_type'] == 'pages' else '分钟'
                        self.show_message(f"每日目标已设置为: {value} {unit}")
                    else:
                        self.show_message("目标值必须大于0")
                except ValueError:
                    self.show_message("请输入有效的数字")
                self.input_buffer = ""
            elif key == curses.KEY_BACKSPACE or key == 127:
                self.input_buffer = self.input_buffer[:-1]
            elif ord('0') <= key <= ord('9'):
                self.input_buffer += chr(key)

        if self.message_timer > 0:
            self.message_timer -= 0.1

        return True


def show_usage():
    """显示使用说明"""
    print("终端电子书阅读器 - E-Reader")
    print("")
    print("用法:")
    print("  python ereader.py [FILE]                 打开指定文件阅读")
    print("  python ereader.py library                打开书库管理")
    print("  python ereader.py plan set               设置阅读计划")
    print("  python ereader.py plan status            查看阅读计划状态")
    print("  python ereader.py compare file1 file2    对比阅读两个文件")
    print("")
    print("支持格式: .txt, .md")
    print("配置目录: ~/.ereader/")


def main():
    """主函数"""
    if len(sys.argv) < 2:
        show_usage()
        sys.exit(0)

    init_config()

    if sys.argv[1] == 'library':
        def run_library(stdscr):
            manager = LibraryManager(stdscr)
            while True:
                result = manager.run()
                if result[0] == 'read':
                    reader = EReader(stdscr, result[1], from_library=True)
                    reader.run()
                elif result[0] == 'quit':
                    break

        curses.wrapper(run_library)

    elif sys.argv[1] == 'plan':
        if len(sys.argv) < 3 or sys.argv[2] not in ['set', 'status']:
            print("用法: python ereader.py plan [set|status]")
            print("  set    - 设置阅读计划")
            print("  status - 查看阅读计划状态")
            sys.exit(1)

        command = sys.argv[2]
        def run_plan(stdscr):
            manager = PlanManager(stdscr, command)
            manager.run()

        curses.wrapper(run_plan)

    elif sys.argv[1] == 'compare':
        if len(sys.argv) < 4:
            print("用法: python ereader.py compare file1 file2")
            sys.exit(1)

        file1 = sys.argv[2]
        file2 = sys.argv[3]

        if not os.path.exists(file1):
            print(f"文件不存在: {file1}")
            sys.exit(1)
        if not os.path.exists(file2):
            print(f"文件不存在: {file2}")
            sys.exit(1)

        if not (file1.endswith(('.txt', '.md')) and file2.endswith(('.txt', '.md'))):
            print("只支持 .txt 和 .md 格式")
            sys.exit(1)

        def run_compare(stdscr):
            comparer = CompareEReader(stdscr, file1, file2)
            comparer.run()

        curses.wrapper(run_compare)

    elif os.path.exists(sys.argv[1]):
        filepath = sys.argv[1]
        if filepath.endswith(('.txt', '.md')):
            def run_reader(stdscr):
                reader = EReader(stdscr, filepath)
                reader.run()

            curses.wrapper(run_reader)
        else:
            print(f"不支持的文件格式: {filepath}")
            print("支持的格式: .txt, .md")
    else:
        print(f"文件不存在: {sys.argv[1]}")


if __name__ == '__main__':
    main()
