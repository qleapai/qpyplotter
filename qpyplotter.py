# -*- coding: utf-8 -*-
"""
qpyplotter -- QuantumATK data out of atomic units, plotted and exported.

    python qpyplotter.py                     open the GUI in a browser
    python qpyplotter.py convert FILE...     convert .txt exports, no GUI
    python qpyplotter.py --port 9000         GUI on another port

The `convert` subcommand is the standalone converter in qpyplotter_convert.py
(standard library only, no numpy) and takes all of its options; run
`python qpyplotter.py convert --help` to see them.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "convert":
        import qpyplotter_convert
        return qpyplotter_convert.main(argv[1:])

    p = argparse.ArgumentParser(
        prog="qpyplotter",
        description="QuantumATK converter, plotter and exporter.",
        epilog="use `qpyplotter.py convert --help` for the command-line converter")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args(argv)

    from qpyplotter import server
    server.serve(a.host, a.port, not a.no_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
