"""Content-address scoring inputs, excluding runner and connection implementation."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import tempfile


def configuration(root, harness, max_gen_toks, cache=None):
    files = {}
    cache = {} if cache is None else cache
    for base, paths in (
        (root, [root / 'evaluation-settings.json', *sorted((root / 'task-overrides').glob('*.yaml')),
                *sorted((root / 'task-overrides').glob('*.py'))]),
        (harness, sorted(p for p in (harness / 'lm_eval').rglob('*')
                         if p.suffix in ('.py', '.yaml', '.yml', '.json'))),
    ):
        if not paths:
            raise ValueError(f'No configuration sources found under {base}')
        for path in paths:
            key = ('local/' if base == root else 'harness/') + path.relative_to(base).as_posix()
            stat = path.stat()
            signature = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
            entry = cache.get(str(path))
            if not entry or entry['signature'] != signature:
                entry = {'signature': signature, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                cache[str(path)] = entry
            files[key] = entry['sha256']
    versions = {}
    for package in ('lm_eval', 'datasets', 'transformers', 'evaluate', 'numpy', 'jsonschema', 'sacrebleu', 'rouge-score'):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {'format': 2, 'max_gen_toks': max_gen_toks, 'files': files, 'packages': versions}


def fingerprint(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def results_directory(root, config):
    destination = root / 'results' / ('config-' + fingerprint(config))
    destination.mkdir(parents=True, exist_ok=True)
    manifest = destination / 'configuration.json'
    if not manifest.exists():
        manifest.write_text(json.dumps(config, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--harness', type=Path, required=True)
    parser.add_argument('--max-gen-toks', type=int, required=True)
    args = parser.parse_args()
    cache_path = Path(tempfile.gettempdir()) / 'local-benchmark-source-hashes.json'
    try:
        cache = json.loads(cache_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        cache = {}
    config = configuration(args.root.resolve(), args.harness.resolve(), args.max_gen_toks, cache)
    temporary = cache_path.with_suffix(f'.{os.getpid()}.tmp')
    temporary.write_text(json.dumps(cache), encoding='utf-8')
    temporary.replace(cache_path)
    print(results_directory(args.root, config))
