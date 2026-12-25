#!/usr/bin/env python3
"""Record build inputs and reject missing/stale outputs or changed dependencies.

This checks declared file freshness, not media quality or complete dependency discovery.
Run start immediately before a build and check before delivering its outputs.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def identity(path):
    path = Path(path).expanduser().resolve()
    stat = path.stat()
    if not path.is_file():
        raise ValueError(f'Not a file: {path}')
    return {'path': str(path), 'bytes': stat.st_size, 'sha256': digest(path)}


def start(receipt, inputs, artifacts):
    receipt = Path(receipt).resolve()
    if receipt.exists():
        raise ValueError('Use a new receipt path for each build; previous evidence is preserved.')
    input_rows = [identity(p) for p in inputs]
    output_paths = sorted({str(Path(p).expanduser().resolve()) for p in artifacts})
    input_paths = {row['path'] for row in input_rows}
    if str(receipt) in input_paths or str(receipt) in output_paths:
        raise ValueError('Receipt cannot be its own input or output.')
    if input_paths.intersection(output_paths):
        raise ValueError('Build outputs must not overwrite declared inputs.')
    data = {'schema': 1, 'started_ns': time.time_ns(), 'inputs': input_rows,
            'artifacts': output_paths, 'scope': 'Declared dependencies only; quality review is separate.'}
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with receipt.open('x') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')
    return data


def check(receipt):
    data = json.loads(Path(receipt).read_text())
    errors, outputs = [], []
    if data.get('schema') != 1 or not data.get('inputs') or not data.get('artifacts'):
        raise ValueError('Incomplete or unsupported build receipt.')
    for old in data['inputs']:
        p = Path(old['path'])
        if not p.is_file():
            errors.append(f'Missing input: {p}')
        elif identity(p)['sha256'] != old['sha256']:
            errors.append(f'Input changed since build start: {p}')
    for name in data['artifacts']:
        p = Path(name)
        if not p.is_file():
            errors.append(f'Missing artifact: {p}')
            continue
        if p.stat().st_size == 0:
            errors.append(f'Empty artifact: {p}')
        if p.stat().st_mtime_ns < data['started_ns']:
            errors.append(f'Stale artifact predates build start: {p}')
        outputs.append(identity(p))
    return {'passed': not errors, 'errors': errors, 'artifacts': outputs,
            'scope': data['scope']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('start')
    make.add_argument('--receipt', required=True)
    make.add_argument('--input', action='append', required=True, dest='inputs')
    make.add_argument('--artifact', action='append', required=True, dest='artifacts')
    verify = commands.add_parser('check')
    verify.add_argument('--receipt', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'start':
            start(args.receipt, args.inputs, args.artifacts)
            print(f'Build receipt saved: {Path(args.receipt).resolve()}')
            return 0
        result = check(args.receipt)
        print(json.dumps(result, indent=2))
        return 0 if result['passed'] else 1
    except (OSError, ValueError, KeyError) as exc:
        print(f'Build receipt error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
