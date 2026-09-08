"""Audit legacy GSM8K logs against current requests before adopting their samples.

This explicit migration makes no inference calls and never modifies source logs.
Legacy model identity relies on Ollama's tag modification time (recorded in the
audit); those logs did not record a historical model digest.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
from urllib.request import urlopen

from benchmark_config import configuration, results_directory


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_identity(result, model):
    if result.get('model_name') != model['name']:
        raise ValueError('model name differs')
    digest = model['digest'].removeprefix('sha256:')
    if not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('missing current model digest')
    modified = datetime.fromisoformat(model['modified_at'].replace('Z', '+00:00'))
    if modified.tzinfo is None or modified.timestamp() >= result['date']:
        raise ValueError('model tag was modified after the legacy run, or has no timezone')
    return digest


def effective_generation(kwargs, fallback, override=None):
    merged = dict(kwargs)
    merged.update(override or {})
    merged.setdefault('max_gen_toks', fallback)
    return merged


def check_request(sample, instance, task, fallback, overrides):
    arguments = sample['arguments']['gen_args_0']
    if sample['doc'] != instance.doc or sample['target'] != task.doc_to_target(instance.doc):
        raise ValueError('dataset document or target differs')
    # JsonChatStr is a one-field NamedTuple; the sample logger serializes it
    # as a JSON array, not a plain string or an additional nested array.
    if arguments['arg_0'] != json.loads(json.dumps(instance.args[0])):
        raise ValueError('rendered chat prompt differs')
    current = effective_generation(instance.args[1], fallback, overrides)
    if arguments['arg_1'] != current:
        raise ValueError('effective generation arguments differ')


def check_run(result, settings, revision, model, version):
    check_identity(result, model)
    if result['git_hash'] != revision or result['lm_eval_version'] != version:
        raise ValueError('harness revision/version differs')
    old = result['config']
    if old['model'] != settings['backend']:
        raise ValueError('backend differs')
    if old['model_args'].get('tokenized_requests') != settings['tokenized_requests']:
        raise ValueError('tokenization mode differs')
    if old['model_args']['model'] != model['name']:
        raise ValueError('backend model name differs')
    allowed = {'model', 'base_url', 'tokenized_requests', 'num_concurrent', 'max_retries', 'timeout', 'max_gen_toks'}
    if set(old['model_args']) - allowed:
        raise ValueError('unrecognized historical model arguments')
    if result.get('system_instruction') is not None or result.get('chat_template') != '':
        raise ValueError('system instruction or chat template differs')
    if result['fewshot_as_multiturn'] != settings['fewshot_as_multiturn'] or not settings['apply_chat_template']:
        raise ValueError('chat formatting differs')
    seeds = [old[key] for key in ('random_seed', 'numpy_seed', 'torch_seed', 'fewshot_seed')]
    if seeds != settings['seeds']:
        raise ValueError('random seeds differ')


def adopt(root, harness, fallback):
    os.environ['HF_DATASETS_OFFLINE'] = '1'
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['HF_EVALUATE_OFFLINE'] = '1'
    os.environ['TQDM_DISABLE'] = '1'
    from datasets import disable_progress_bars
    from lm_eval.api.task import ConfigurableTask
    from lm_eval.models.api_models import TemplateAPI
    from lm_eval.tasks._yaml_loader import load_yaml
    import importlib.metadata

    disable_progress_bars()
    git = ['git', '-c', f'safe.directory={harness.as_posix()}', '-C', str(harness)]
    revision = subprocess.check_output(git + ['rev-parse', '--short', 'HEAD'], text=True).strip()
    if subprocess.check_output(git + ['status', '--porcelain', '--', 'lm_eval'], text=True).strip():
        raise ValueError('Harness has local changes; legacy code compatibility cannot be verified.')
    settings = read_json(root / 'evaluation-settings.json')
    with urlopen('http://127.0.0.1:11434/api/tags', timeout=30) as response:
        models = json.load(response)['models']
    cfg = configuration(root, harness, fallback)
    destination = results_directory(root, cfg)
    task = ConfigurableTask(config=load_yaml(harness / 'lm_eval/tasks/gsm8k/gsm8k.yaml'))
    version = importlib.metadata.version('lm_eval')
    chat = lambda messages, **kw: TemplateAPI.apply_chat_template(
        SimpleNamespace(tokenizer_backend=None), messages, **kw)
    report = {'destination': str(destination), 'model_identity_basis':
              'Current Ollama tag modified_at precedes every adopted run; legacy logs have no digest.',
              'models': [], 'rejected': []}
    for model in models:
        slug = re.sub('[:/]', '-', model['name'])
        source_root = root / 'results' / slug
        accepted, evidence, seen = [], [], set()
        for source in sorted(source_root.rglob('samples_gsm8k_*.jsonl')):
            result_path = source.with_name('results_' + source.name[len('samples_gsm8k_'):-len('.jsonl')] + '.json')
            try:
                source_hash, result_hash = sha256(source), sha256(result_path)
                result = read_json(result_path)
                check_run(result, settings, revision, model, version)
                # Prompt/target/generation checks below cover the request side;
                # explicitly compare filters and metrics, then independently rescore.
                for key in ('filter_list', 'metric_list', 'num_fewshot', 'repeats'):
                    if result['configs']['gsm8k'][key] != task.dump_config()[key]:
                        raise ValueError(f'{key} differs')
                rows = [json.loads(line) for line in source.read_text(encoding='utf-8').splitlines() if line.strip()]
                ids = sorted({row['doc_id'] for row in rows})
                task.set_fewshot_seed(settings['seeds'][3])
                task.build_all_requests(samples=ids, apply_chat_template=True,
                                        fewshot_as_multiturn=settings['fewshot_as_multiturn'], chat_template=chat)
                # --samples enumerates the selected subset locally; evaluator
                # remaps those local IDs to the original IDs when logging.
                if len(task.instances) != len(ids):
                    raise ValueError('request count differs')
                instances = dict(zip(ids, task.instances, strict=True))
                for row in rows:
                    check_request(row, instances[row['doc_id']], task, fallback, settings['generation_kwargs'])
                    responses = row['resps']
                    if len(responses) != 1 or len(responses[0]) != 1:
                        raise ValueError('unexpected response multiplicity')
                    instance = instances[row['doc_id']]
                    if instance.resps and instance.resps != responses[0]:
                        raise ValueError('conflicting responses for one document')
                    instance.resps = responses[0]
                task.apply_filters()
                for row in rows:
                    instance = instances[row['doc_id']]
                    filtered = instance.filtered_resps[row['filter']]
                    if row['filtered_resps'] != [filtered]:
                        raise ValueError('filtered response differs')
                    scores = task.process_results(instance.doc, [filtered])
                    if any(row[key] != value for key, value in scores.items()):
                        raise ValueError('recomputed score differs')
                if source_hash != sha256(source) or result_hash != sha256(result_path):
                    raise ValueError('source changed during verification')
                # Admit only complete documents, retaining every scored filter.
                filters = set(task.instances[0].filtered_resps)
                for doc_id in ids:
                    doc_rows = [row for row in rows if row['doc_id'] == doc_id]
                    if {row['filter'] for row in doc_rows} != filters:
                        raise ValueError('incomplete filter records')
                for doc_id in ids:
                    if doc_id not in seen:
                        accepted.extend(row for row in rows if row['doc_id'] == doc_id)
                        seen.add(doc_id)
                evidence.append({'samples': str(source), 'samples_sha256': source_hash,
                                 'results': str(result_path), 'results_sha256': result_hash})
            except (ValueError, KeyError, OSError, IndexError) as error:
                report['rejected'].append({'source': str(source), 'reason': str(error)})
        digest = model['digest'].removeprefix('sha256:')
        target = destination / f'{slug}-{digest}' / 'adopted' / 'samples_gsm8k_adopted.jsonl'
        if accepted:
            data = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in accepted)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if target.read_text(encoding='utf-8') != data:
                    raise ValueError(f'Existing adoption differs; refusing to overwrite {target}')
            else:
                temporary = target.with_suffix('.tmp')
                temporary.write_text(data, encoding='utf-8')
                temporary.replace(target)
        next_id = 0
        while next_id in seen:
            next_id += 1
        report['models'].append({'model': model['name'], 'digest': digest,
                                 'modified_at': model['modified_at'], 'documents': len(seen),
                                 'next_doc_id': next_id, 'target': str(target), 'sources': evidence})
        print(f"{model['name']}: adopted {len(seen)} documents, next {next_id}", flush=True)
    (destination / 'legacy-adoption.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"Audit: {destination / 'legacy-adoption.json'}", flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--harness', type=Path, default=Path('C:/git/lm-evaluation-harness'))
    parser.add_argument('--max-gen-toks', type=int, default=512)
    args = parser.parse_args()
    adopt(args.root.resolve(), args.harness.resolve(), args.max_gen_toks)
