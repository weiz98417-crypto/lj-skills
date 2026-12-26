# -*- coding: utf-8 -*-
"""pathutil.py — 路径显示与归属判断里，唯一一份「不许为了省字而崩」的实现。

为什么要单独一份：2026-10-14 实测到同一类崩溃有 4 处（audit.py 收尾打印报告路径、
grounding.py 打印 NO-ARCHIVE 的报告路径、industry 的 validate_atoms.py 打印校验对象与逐字节比对行）。
共同形状是 `os.path.relpath(用户给的路径, 套件根)`：Windows 上两个不同盘符之间没有相对路径，
relpath 直接抛 `ValueError: path is on mount 'D:', start on mount 'C:'`。
最坏的地方在于它发生在**所有检查都跑完之后**——判据全对，程序却死在打印那一行，
退出码变成 1 且没有任何一条判据说它红了。

相对路径只是给人看的省字写法，不该成为崩溃源；跨盘就退回绝对路径，多占几个字符换一次不崩。

用法：`from pathutil import safe_relpath`。
自检：`python pathutil.py --selfcheck`（先跑明知为假的 canary，canary 没被抓到就报 INSTRUMENT-VACUOUS）。
"""
import os
import sys


def safe_relpath(path, start):
    """能相对就相对，不能就退回绝对路径。ValueError 是 Windows 跨盘符的那一种。"""
    try:
        return os.path.relpath(str(path), str(start))
    except ValueError:
        return os.path.abspath(str(path))


def display_path(path, start=None):
    """给人看的路径：有基准就相对，没有就绝对；永不抛。"""
    if not start:
        return os.path.abspath(str(path))
    return safe_relpath(path, start)


# 一对「彼此没有相对路径」的输入，用来证明兜底真的在兜东西
if os.name == "nt":
    CROSS_CHILD, CROSS_PARENT = "D:\\elsewhere\\report.txt", "C:\\suite"
else:
    CROSS_CHILD, CROSS_PARENT = "elsewhere/report.txt", "/suite"


def _selfcheck():
    """夹具要在两种机器上都成立：Windows 上是「两个盘符之间没有相对路径」，
    POSIX 上是「绝对与相对之间没有相对路径」——两者都抛 ValueError，
    所以这一格不会因为使用者只有一块盘就变成修不掉的红灯。"""
    fails = []
    counted = [0]

    def case(label, cond):
        if not label.startswith("__canary"):
            counted[0] += 1
        try:
            ok = cond() if callable(cond) else cond
        except Exception as exc:
            ok = False
            label = "%s (raised %s)" % (label, type(exc).__name__)
        if not ok:
            fails.append(label)

    case("__canary__", 1 == 2)
    if "__canary__" not in fails:
        print("[pathutil-selfcheck] checks=%d misses=1" % counted[0])
        print("INSTRUMENT-VACUOUS: case() 判不出明知为假的用例")
        return 1
    fails = [f for f in fails if not f.startswith("__canary")]

    here = os.path.dirname(os.path.abspath(__file__))
    case("同盘内仍给相对路径", lambda: safe_relpath(
        os.path.join(here, "audit.py"), here) == "audit.py")
    case("抛异常的那对路径确实抛（夹具不是摆设）", lambda: _raises_relpath())
    case("跨盘/不同根时退回绝对路径且不抛", lambda: os.path.isabs(
        safe_relpath(CROSS_CHILD, CROSS_PARENT)))
    case("没有基准时给绝对路径", lambda: display_path("x.txt").endswith("x.txt")
         and os.path.isabs(display_path("x.txt")))
    case("有基准时走相对", lambda: display_path(os.path.join(here, "a"), here) == "a")
    case("同一路径当自身时给单点", lambda: safe_relpath(here, here) == ".")

    if counted[0] < 5:
        fails.append("自检项只有 %d 条" % counted[0])
    print("[pathutil-selfcheck] checks=%d misses=%d" % (counted[0], len(fails)))
    for f in fails:
        print("  FAIL " + f.encode("ascii", "replace").decode())
    return 1 if fails else 0


def _raises_relpath():
    """夹具自己也要被验：证明这对输入下 relpath 确实抛，否则兜底那一格是空转。"""
    try:
        os.path.relpath(CROSS_CHILD, CROSS_PARENT)
    except ValueError:
        return True
    return False


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(_selfcheck())
    sys.stdout.write("用法: python pathutil.py --selfcheck\n")
    sys.exit(2)
