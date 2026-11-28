#!/usr/bin/env python3
"""Witch on the Holy Night save bridge, Python 3.10+ (Windows/Linux)."""
import argparse
import json
import sys
import struct
import zipfile

from savebridge.bridge import convert, to_switch, to_pc
from savebridge import __version__


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not args or args == ['gui']:
        try:
            from savebridge.gui import launch
            launch()
            return 0
        except ImportError as e:
            print(f'GUI unavailable: {e}. On Linux install python3-tk, or use the CLI.', file=sys.stderr)
            return 1
        except Exception as e:
            print(f'Cannot start GUI: {e}. Use CLI in a headless session.', file=sys.stderr)
            return 1
    # A single original-save path is the default command-line interface.
    if args[0] not in {'convert', 'to-switch', 'to-pc'} and not args[0].startswith('-'):
        args = ['convert', '--source', args[0], *args[1:]]
    elif args[0] == '--source':
        args = ['convert', *args]
    parser = argparse.ArgumentParser(description=__doc__, epilog='Quick start: python app.py "path/to/original-save"')
    parser.add_argument('--version', action='version', version=f'SaveBridge WoH {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ['convert', 'to-switch', 'to-pc']:
        p = commands.add_parser(name)
        p.add_argument('--source', required=True, help='PC ZIP/folder/.sud, or Switch savedata000')
        p.add_argument('--output', help='Optional new output directory; default: beside the original save')
        p.add_argument('--profile', help='Optional compatibility profile .json.gz')
        if name == 'to-switch':
            p.add_argument('--base', help='Optional Switch system settings; default: built-in settings')
        elif name == 'to-pc':
            p.add_argument('--template', help='Optional PC saves for matching native opaque state')
    a = parser.parse_args(args)
    try:
        if a.command == 'convert':
            report = convert(a.source, a.output, a.profile, progress=print)
        elif a.command == 'to-switch':
            report = to_switch(a.source, a.base, a.output, a.profile, progress=print)
        else:
            report = to_pc(a.source, a.output, a.profile, a.template, progress=print)
        print(json.dumps({'output': report['output_directory'], 'converted': report['converted_records'],
                          'failed': report['failed']}, ensure_ascii=False, indent=2))
        return 2 if report['failed'] else 0
    except (ValueError, OSError, KeyError, EOFError, struct.error, zipfile.BadZipFile) as e:
        print(f'Conversion failed: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
