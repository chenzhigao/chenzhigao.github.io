"""在 Windows 的 input 副本目录按 CSV 改名。默认只预览，Python 3.12。"""
import csv
import hashlib
import json
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent
FOLDER = BASE / "input"
LOG = BASE / "rename-log.json"


def key(name):
    return unicodedata.normalize("NFC", name).casefold()


def check_name(name):
    if (not isinstance(name, str) or not name.strip() or name.endswith((" ", "."))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]",
                            name.split(".")[0].rstrip(), re.I)
            or len(name.encode("utf-16-le")) > 510):
        raise ValueError(f"请使用单个合法文件名：{name!r}")


def regular(path, directory=False):
    info = path.lstat()
    good = stat.S_ISDIR if directory else stat.S_ISREG
    if not good(info.st_mode) or (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"不处理链接或特殊路径：{path.name}")


def digest(path):
    regular(path)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_rows(mode):
    if mode == "undo":
        regular(LOG)
        rows = json.loads(LOG.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not all(
            isinstance(r, list) and len(r) == 3 and isinstance(r[2], str)
            and re.fullmatch("[0-9a-f]{64}", r[2]) for r in rows
        ):
            raise ValueError("日志格式不正确")
        return rows
    path = BASE / ("conflict.csv" if mode == "conflict" else "plan.csv")
    regular(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != ["原文件名", "新文件名"]:
            raise ValueError("请保留两列表头：原文件名,新文件名")
        rows = []
        for n, row in enumerate(reader, 2):
            if len(row) != 2:
                raise ValueError(f"第 {n} 行需要两列")
            rows.append([*row, None])
        return rows


def prepare(mode):
    regular(FOLDER, directory=True)
    rows = read_rows(mode)
    if not rows:
        raise ValueError("清单为空")
    sources, targets = {}, {}
    for old, new, _ in rows:
        check_name(old)
        check_name(new)
        if Path(old).suffix.casefold() != Path(new).suffix.casefold():
            raise ValueError(f"请保留扩展名：{old} → {new}")
        if key(old) in sources:
            raise ValueError(f"原文件重复：{old}")
        if key(new) in targets:
            raise ValueError(f"目标重名：{targets[key(new)]} 和 {old} → {new}")
        sources[key(old)] = old
        targets[key(new)] = old
    if sources.keys() & targets.keys():
        raise ValueError("新旧名称有交叉，请拆批处理，避免互换或只改大小写")

    names = {p.name for p in FOLDER.iterdir()}
    occupied = {key(n) for n in names}
    jobs = []
    for row in rows:
        old, new, expected = row
        src, dst = old, new
        if mode == "undo" and new in names:
            src, dst = new, old
        if src not in names:
            raise ValueError(f"找不到清单中的文件：{src}，请核对拼写和大小写")
        if key(dst) in occupied or os.path.lexists(FOLDER / dst):
            raise ValueError(f"目标已存在：{dst}")
        actual = digest(FOLDER / src)
        if expected is not None and expected != actual:
            raise ValueError(f"内容与日志不符：{src}")
        row[2] = actual
        if mode != "undo" or src == new:
            jobs.append((src, dst, actual))
    return rows, jobs


def make_plan():
    regular(FOLDER, directory=True)
    path = BASE / "plan.csv"
    if os.path.lexists(path) or os.path.lexists(LOG):
        raise ValueError("已有清单或日志，请在新的副本目录生成")
    prefix = input("输入要加的前缀，例如 07月_：").strip()
    if not prefix:
        raise ValueError("前缀不能为空")
    rows = []
    for p in sorted(FOLDER.iterdir(), key=lambda item: key(item.name)):
        if p.is_dir():
            continue
        regular(p)
        pair = [p.name, prefix + p.name]
        for name in pair:
            check_name(name)
            if name.lstrip().startswith(("=", "+", "-", "@")):
                raise ValueError("名称可能被表格软件当成公式，请先核对副本文件名和前缀")
        rows.append(pair)
    if not rows:
        raise ValueError("input 里没有可列出的文件")
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["原文件名", "新文件名"])
        writer.writerows(rows)
    print(f"已生成 plan.csv，共 {len(rows)} 行数据。请核对清单，再运行预览。")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "preview"
    if len(sys.argv) > 2 or mode not in ("plan", "conflict", "preview", "apply", "undo"):
        raise ValueError("用法：python rename_files.py [plan|conflict|preview|apply|undo]")
    if mode == "plan":
        return make_plan()
    if mode in ("apply", "undo") and os.name != "nt":
        raise ValueError("本例只在 Windows 上执行改名与撤销")
    if mode == "apply" and os.path.lexists(LOG):
        raise ValueError("已有日志，请先核对上一批。新任务请另建目录")
    rows, jobs = prepare(mode)
    for src, dst, _ in jobs:
        print(f"{src} → {dst}")
    if mode in ("preview", "conflict"):
        print(f"预览通过，共 {len(jobs)} 个文件。未改名，未写日志。")
        return
    if not jobs:
        print("已全部恢复，无需再撤销。")
        return
    word = "YES" if mode == "apply" else "UNDO"
    if input(f"共 {len(jobs)} 个文件，输入 {word} 确认：").strip() != word:
        print("已取消，未改名。")
        return
    if prepare(mode) != (rows, jobs):
        raise ValueError("确认期间清单或文件发生变化，请重新预览")
    if mode == "apply":
        # 独占创建，先保存整批映射和内容摘要，再开始第一步改名。
        with LOG.open("x", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
    for src, dst, expected in jobs:
        if digest(FOLDER / src) != expected:
            raise ValueError(f"文件发生变化：{src}")
        # Windows 的 os.rename 在目标存在时会报错，不使用 os.replace。
        os.rename(FOLDER / src, FOLDER / dst)
    print(f"{'改名' if mode == 'apply' else '撤销'}完成，共 {len(jobs)} 个文件。保留 rename-log.json。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError, csv.Error, KeyboardInterrupt) as exc:
        print(f"停止：{exc or '操作中断'}", file=sys.stderr)
        if os.path.lexists(LOG):
            print("请保留日志和现场，核对冲突后用 undo 查看可恢复项。", file=sys.stderr)
        sys.exit(1)
