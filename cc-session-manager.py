#!/usr/bin/env python3
"""
Claude Code 会话管理工具
功能: 查询、筛选、删除 Claude Code 的历史会话记录
"""

import json
import os
import sys
import shutil
import argparse
from datetime import datetime
from pathlib import Path

PROJECTS_DIR = Path.home() / ".claude" / "projects"


def decode_project_name(dirname: str) -> str:
    """将目录名还原为实际路径，例如 -mnt-openai-cpa -> /mnt/openai-cpa"""
    if dirname.startswith("-"):
        return dirname.replace("-", "/", 1).replace("-", "/")
    return dirname


def get_first_user_message(jsonl_path: Path) -> str:
    """从 .jsonl 文件中提取第一条有意义的用户消息"""
    try:
        with open(jsonl_path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                try:
                    d = json.loads(line)
                    if d.get("type") != "user":
                        continue
                    content = d.get("message", {}).get("content", "")
                    if isinstance(content, list):
                        for c in content:
                            if isinstance(c, dict) and c.get("type") == "text":
                                text = c["text"].strip()
                                if not text.startswith("<") and len(text) > 5:
                                    return text[:120]
                    elif isinstance(content, str):
                        text = content.strip()
                        if not text.startswith("<") and len(text) > 5:
                            return text[:120]
                except (json.JSONDecodeError, KeyError):
                    continue
    except (OSError, PermissionError):
        pass
    return "(无法读取内容)"


def get_session_info(jsonl_path: Path) -> dict:
    """获取单个会话文件的元信息"""
    stat = jsonl_path.stat()
    mtime = datetime.fromtimestamp(stat.st_mtime)
    size = stat.st_size

    project_dir = jsonl_path.parent
    project_name = decode_project_name(project_dir.name)
    session_id = jsonl_path.stem

    # 检查是否存在同名子目录（子 agent 数据）
    sub_dir = project_dir / session_id
    sub_size = 0
    if sub_dir.is_dir():
        for f in sub_dir.rglob("*"):
            if f.is_file():
                sub_size += f.stat().st_size

    total_size = size + sub_size

    return {
        "session_id": session_id,
        "project": project_name,
        "project_dir": project_dir,
        "jsonl_path": jsonl_path,
        "sub_dir": sub_dir if sub_dir.is_dir() else None,
        "mtime": mtime,
        "size": total_size,
        "size_str": format_size(total_size),
    }


def format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"


def list_all_sessions(sort_by="mtime", reverse=True, project_filter=None, keyword=None):
    """列出所有会话"""
    sessions = []

    if not PROJECTS_DIR.exists():
        print(f"错误: 找不到 Claude Code 项目目录: {PROJECTS_DIR}", file=sys.stderr)
        sys.exit(1)

    for project_dir in sorted(PROJECTS_DIR.iterdir()):
        if not project_dir.is_dir():
            continue

        project_name = decode_project_name(project_dir.name)

        if project_filter and project_filter.lower() not in project_name.lower():
            continue

        for jsonl_file in project_dir.glob("*.jsonl"):
            info = get_session_info(jsonl_file)

            if keyword:
                first_msg = get_first_user_message(jsonl_file)
                if keyword.lower() not in first_msg.lower() and keyword.lower() not in project_name.lower():
                    continue
                info["first_msg"] = first_msg
            else:
                info["first_msg"] = None  # 懒加载

            sessions.append(info)

    # 排序
    key_map = {
        "mtime": lambda s: s["mtime"],
        "size": lambda s: s["size"],
        "project": lambda s: s["project"],
    }
    sessions.sort(key=key_map.get(sort_by, key_map["mtime"]), reverse=reverse)
    return sessions


def print_sessions(sessions, show_msg=False, index_offset=0):
    """打印会话列表"""
    if not sessions:
        print("没有找到会话记录。")
        return

    # 列宽计算
    max_proj = min(max(len(s["project"]) for s in sessions), 30)

    header = f"{'#':>4}  {'项目路径':<{max_proj}}  {'时间':<16}  {'大小':>8}  {'会话ID':<36}"
    if show_msg:
        header += "  内容摘要"
    print(header)
    print("-" * len(header))

    for i, s in enumerate(sessions):
        proj = s["project"]
        if len(proj) > max_proj:
            proj = "..." + proj[-(max_proj - 3):]

        time_str = s["mtime"].strftime("%Y-%m-%d %H:%M")
        line = f"{i + 1 + index_offset:>4}  {proj:<{max_proj}}  {time_str:<16}  {s['size_str']:>8}  {s['session_id']:<36}"

        if show_msg:
            msg = s.get("first_msg") or get_first_user_message(s["jsonl_path"])
            msg = msg.replace("\n", " ")
            line += f"  {msg}"

        print(line)


def delete_sessions(sessions_to_delete, dry_run=False):
    """删除指定的会话"""
    total_freed = 0
    deleted_count = 0

    for s in sessions_to_delete:
        freed = s["size"]
        if dry_run:
            print(f"[预览] 将删除: {s['jsonl_path']}")
            if s["sub_dir"]:
                print(f"[预览] 将删除: {s['sub_dir']}/")
        else:
            try:
                s["jsonl_path"].unlink()
                if s["sub_dir"] and s["sub_dir"].is_dir():
                    shutil.rmtree(s["sub_dir"])
                print(f"已删除: {s['session_id']}  [{s['project']}]  {s['size_str']}")
                total_freed += freed
                deleted_count += 1
            except OSError as e:
                print(f"删除失败: {s['session_id']}: {e}", file=sys.stderr)

    if dry_run:
        print(f"\n预览完成，共 {len(sessions_to_delete)} 个会话，{format_size(sum(s['size'] for s in sessions_to_delete))}")
    else:
        print(f"\n已删除 {deleted_count} 个会话，释放 {format_size(total_freed)} 磁盘空间")


def interactive_mode():
    """交互式删除模式"""
    print("=== Claude Code 会话管理器 (交互模式) ===\n")

    # 统计信息
    all_sessions = list_all_sessions(sort_by="mtime", reverse=True)
    total_size = sum(s["size"] for s in all_sessions)
    print(f"共找到 {len(all_sessions)} 个会话，总占用 {format_size(total_size)}\n")

    print_sessions(all_sessions, show_msg=True)

    print("\n输入要删除的会话编号（多个用逗号或空格分隔，范围用'-'如 1-5，输入 'q' 退出）:")
    user_input = input("> ").strip()

    if user_input.lower() in ("q", "quit", "exit", ""):
        print("已退出。")
        return

    indices = parse_indices(user_input, len(all_sessions))
    if not indices:
        print("没有有效的编号输入。")
        return

    selected = [all_sessions[i] for i in indices]
    total = format_size(sum(s["size"] for s in selected))

    print(f"\n将删除以下 {len(selected)} 个会话（共 {total}）:")
    for s in selected:
        print(f"  - [{s['project']}] {s['session_id']}  {s['mtime'].strftime('%Y-%m-%d %H:%M')}  {s['size_str']}")

    confirm = input("\n确认删除? (y/N): ").strip().lower()
    if confirm == "y":
        delete_sessions(selected)
    else:
        print("已取消。")


def parse_indices(text: str, max_val: int) -> list:
    """解析用户输入的编号，返回0-based索引列表"""
    indices = set()
    parts = text.replace(",", " ").split()
    for part in parts:
        if "-" in part:
            try:
                start, end = part.split("-", 1)
                for i in range(int(start), int(end) + 1):
                    if 1 <= i <= max_val:
                        indices.add(i - 1)
            except ValueError:
                print(f"忽略无效范围: {part}")
        else:
            try:
                i = int(part)
                if 1 <= i <= max_val:
                    indices.add(i - 1)
                else:
                    print(f"编号超出范围: {part}")
            except ValueError:
                print(f"忽略无效输入: {part}")
    return sorted(indices)


def cmd_list(args):
    sessions = list_all_sessions(
        sort_by=args.sort,
        reverse=not args.asc,
        project_filter=args.project,
        keyword=args.keyword,
    )
    print_sessions(sessions, show_msg=args.msg or bool(args.keyword))

    total_size = sum(s["size"] for s in sessions)
    print(f"\n共 {len(sessions)} 个会话，总计 {format_size(total_size)}")


def cmd_delete(args):
    sessions = list_all_sessions(
        sort_by=args.sort,
        reverse=not args.asc,
        project_filter=args.project,
        keyword=args.keyword,
    )

    if not sessions:
        print("没有找到匹配的会话。")
        return

    if args.all:
        to_delete = sessions
    elif args.ids:
        id_set = set(args.ids)
        to_delete = [s for s in sessions if s["session_id"] in id_set]
        if not to_delete:
            print("没有找到匹配的会话 ID。")
            return
    elif args.num:
        print_sessions(sessions, show_msg=True)
        indices = parse_indices(args.num, len(sessions))
        to_delete = [sessions[i] for i in indices]
    else:
        print_sessions(sessions, show_msg=True)
        print(f"\n共 {len(sessions)} 个会话，总计 {format_size(sum(s['size'] for s in sessions))}")
        print("请使用 --all / --id <id> / --num <编号> 指定要删除的会话")
        return

    if not to_delete:
        print("没有选中任何会话。")
        return

    print(f"将删除 {len(to_delete)} 个会话，共 {format_size(sum(s['size'] for s in to_delete))}")

    if not args.yes and not args.dry_run:
        confirm = input("确认删除? (y/N): ").strip().lower()
        if confirm != "y":
            print("已取消。")
            return

    delete_sessions(to_delete, dry_run=args.dry_run)


def cmd_stats(args):
    """按项目统计磁盘使用"""
    from collections import defaultdict
    sessions = list_all_sessions()

    by_project = defaultdict(lambda: {"count": 0, "size": 0})
    for s in sessions:
        by_project[s["project"]]["count"] += 1
        by_project[s["project"]]["size"] += s["size"]

    rows = sorted(by_project.items(), key=lambda x: x[1]["size"], reverse=True)
    print(f"{'项目路径':<40}  {'会话数':>6}  {'占用大小':>10}")
    print("-" * 62)
    for proj, info in rows:
        p = proj if len(proj) <= 40 else "..." + proj[-37:]
        print(f"{p:<40}  {info['count']:>6}  {format_size(info['size']):>10}")

    total = sum(v["size"] for v in by_project.values())
    print(f"\n合计: {len(sessions)} 个会话，{format_size(total)}")


def main():
    parser = argparse.ArgumentParser(
        description="Claude Code 会话管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s                          # 交互模式
  %(prog)s list                     # 列出所有会话
  %(prog)s list --msg               # 列出并显示内容摘要
  %(prog)s list --project /mnt      # 过滤指定项目
  %(prog)s list --keyword openai    # 按内容关键词搜索
  %(prog)s list --sort size         # 按大小排序
  %(prog)s stats                    # 按项目统计磁盘占用
  %(prog)s delete --num 1,3,5-8     # 交互式删除指定编号
  %(prog)s delete --id <uuid>       # 按 ID 删除
  %(prog)s delete --project /mnt --all --yes   # 删除某项目所有会话
  %(prog)s delete --keyword test --dry-run     # 预览删除匹配内容的会话
        """,
    )

    subparsers = parser.add_subparsers(dest="command")

    # list 子命令
    p_list = subparsers.add_parser("list", help="列出会话")
    p_list.add_argument("--sort", choices=["mtime", "size", "project"], default="mtime", help="排序方式 (默认: mtime)")
    p_list.add_argument("--asc", action="store_true", help="升序排列")
    p_list.add_argument("--project", metavar="PATH", help="过滤项目路径（模糊匹配）")
    p_list.add_argument("--keyword", metavar="KW", help="按会话内容关键词搜索")
    p_list.add_argument("--msg", action="store_true", help="显示内容摘要")

    # stats 子命令
    subparsers.add_parser("stats", help="按项目统计磁盘占用")

    # delete 子命令
    p_del = subparsers.add_parser("delete", help="删除会话")
    p_del.add_argument("--sort", choices=["mtime", "size", "project"], default="mtime")
    p_del.add_argument("--asc", action="store_true")
    p_del.add_argument("--project", metavar="PATH", help="过滤项目路径")
    p_del.add_argument("--keyword", metavar="KW", help="按内容关键词筛选")
    p_del.add_argument("--all", action="store_true", help="删除所有匹配会话")
    p_del.add_argument("--id", dest="ids", metavar="UUID", nargs="+", help="按会话 ID 删除")
    p_del.add_argument("--num", metavar="LIST", help="按列表编号删除，如 '1,3,5-8'")
    p_del.add_argument("--dry-run", action="store_true", help="预览，不实际删除")
    p_del.add_argument("-y", "--yes", action="store_true", help="跳过确认提示")

    args = parser.parse_args()

    if args.command == "list":
        cmd_list(args)
    elif args.command == "stats":
        cmd_stats(args)
    elif args.command == "delete":
        cmd_delete(args)
    else:
        # 无子命令 -> 交互模式
        interactive_mode()


if __name__ == "__main__":
    main()