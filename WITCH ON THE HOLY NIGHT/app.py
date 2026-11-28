#!/usr/bin/env python3
"""Witch on the Holy Night save bridge, Python 3.10+ (Windows/Linux)."""
import argparse
import json
import sys
import struct
import zipfile

from savebridge.bridge import to_switch, to_pc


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version='SaveBridge WoH 0.2.0')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ['to-switch', 'to-pc']:
        p = commands.add_parser(name)
        p.add_argument('--source', required=True, help='PC ZIP/folder/.sud, or Switch savedata000')
        p.add_argument('--output', required=True, help='New output directory; existing directories rejected')
        p.add_argument('--profile', help='Optional compatibility profile .json.gz')
        if name == 'to-switch':
            p.add_argument('--base', required=True, help='Native Switch savedata000 for system settings')
        else:
            p.add_argument('--template', help='Optional PC saves for matching native opaque state')
    a = parser.parse_args(args)
    try:
        if a.command == 'to-switch':
            report = to_switch(a.source, a.base, a.output, a.profile, progress=print)
        else:
            report = to_pc(a.source, a.output, a.profile, a.template, progress=print)
        print(json.dumps({'output': a.output, 'converted': report['converted_records'],
                          'failed': report['failed']}, ensure_ascii=False, indent=2))
        return 2 if report['failed'] else 0
    except (ValueError, OSError, KeyError, EOFError, struct.error, zipfile.BadZipFile) as e:
        print(f'Conversion failed: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
