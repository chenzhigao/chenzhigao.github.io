"""按纯数字文件名合并 PDF。先处理副本；直接运行可预览，--test 可自测。"""
import sys
from io import BytesIO
from itertools import permutations
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError


def ordered_pdfs(paths):
    by_number = {}
    for path in paths:
        if path.suffix.lower() != ".pdf":
            continue
        if not (path.stem.isascii() and path.stem.isdigit()):
            raise ValueError(f"请先明确编号：{path.name}")
        number = int(path.stem)
        if number in by_number:
            raise ValueError(f"编号重复：{by_number[number].name} 和 {path.name}")
        by_number[number] = path
    if not by_number:
        raise ValueError("input 目录里没有 PDF")
    return [by_number[n] for n in sorted(by_number)]


def combine(paths, read_bytes, preview=False):
    writer = PdfWriter()
    count = 0
    for path in paths:
        try:
            reader = PdfReader(BytesIO(read_bytes(path)))
            if reader.is_encrypted:
                raise ValueError(f"文件已加密：{path.name}")
            size = len(reader.pages)
            if not size:
                raise ValueError(f"文件没有页面：{path.name}")
            for page in reader.pages:
                writer.add_page(page)
        except PdfReadError as exc:
            raise ValueError(f"PDF 无法读取：{path.name}") from exc
        if preview:
            print(f"{path.name}  →  第 {count + 1} 至 {count + size} 页")
        count += size
    if preview:
        print(f"共 {len(paths)} 份，{count} 页。请对照清单检查有无缺件。")
        if input("顺序正确？输入 YES 生成文件：").strip() != "YES":
            raise SystemExit("已取消，没有写入文件。")
    buf = BytesIO()
    writer.write(buf)
    buf.seek(0)
    if len(PdfReader(buf).pages) != count:
        raise ValueError("合并前后页数不符")
    return buf.getvalue()


def self_test():
    # 模拟每份一页，用不同的页宽标记来源，测试不读写本地文件。
    samples = {}
    for n in (1, 2, 10):
        writer = PdfWriter()
        writer.add_blank_page(width=400 + n, height=600)
        buf = BytesIO()
        writer.write(buf)
        samples[Path(f"{n}.pdf")] = buf.getvalue()

    def page_order(paths):
        data = combine(paths, samples.__getitem__)
        pages = PdfReader(BytesIO(data)).pages
        return [int(p.mediabox.width) - 400 for p in pages]

    print("按字符排序", page_order(sorted(samples, key=lambda p: p.name)))
    passed = 0
    for paths in permutations(samples):
        if page_order(ordered_pdfs(paths)) != [1, 2, 10]:
            raise ValueError("顺序检查失败")
        passed += 1
    print(f"按数字排序通过 {passed} 组，输出均为 [1, 2, 10]")


def main():
    if sys.argv[1:] == ["--test"]:
        return self_test()
    if sys.argv[1:]:
        raise SystemExit("用法：python merge_pdf.py 或 python merge_pdf.py --test")
    base = Path(__file__).resolve().parent
    folder = base / "input"
    target = base / "merged.pdf"
    if not folder.is_dir():
        raise ValueError("请在脚本旁创建 input 文件夹并放入 PDF 副本")
    if target.exists():
        raise ValueError("merged.pdf 已存在，请先移走旧结果")
    paths = ordered_pdfs(p for p in folder.iterdir() if p.is_file())
    data = combine(paths, Path.read_bytes, preview=True)
    # 即使在预览期间出现同名文件，也不覆盖。
    with target.open("xb") as out:
        out.write(data)
    print("已生成 merged.pdf，请打开核对每份材料的首页。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError) as err:
        raise SystemExit(f"停止：{err}") from None
