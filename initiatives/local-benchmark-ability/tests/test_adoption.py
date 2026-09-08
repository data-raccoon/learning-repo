import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adopt_gsm8k import check_identity, check_request, check_run
from lm_eval.models.api_models import JsonChatStr


class AdoptionTests(unittest.TestCase):
    def setUp(self):
        self.model = {'name': 'sample:latest', 'digest': 'a' * 64,
                      'modified_at': '2026-08-01T12:00:00+00:00'}
        self.result = {'model_name': 'sample:latest', 'date': 1788375071,
                       'git_hash': 'revision', 'lm_eval_version': 'version',
                       'system_instruction': None, 'chat_template': '', 'fewshot_as_multiturn': True,
                       'config': {'model': 'local-chat-completions',
                                  'model_args': {'model': 'sample:latest', 'tokenized_requests': False,
                                                 'timeout': 5, 'base_url': 'http://localhost:11434/v1/chat/completions'},
                                  'random_seed': 0, 'numpy_seed': 1234, 'torch_seed': 1234, 'fewshot_seed': 1234}}
        self.settings = {'backend': 'local-chat-completions', 'tokenized_requests': False,
                         'apply_chat_template': True, 'fewshot_as_multiturn': True,
                         'seeds': [0, 1234, 1234, 1234]}

    def test_connection_parameters_do_not_invalidate_adoption(self):
        check_run(self.result, self.settings, 'revision', self.model, 'version')
        self.result['config']['model_args']['timeout'] = 120
        self.result['config']['model_args']['base_url'] = 'http://127.0.0.1:11434/v1/chat/completions'
        check_run(self.result, self.settings, 'revision', self.model, 'version')

    def test_model_replacement_rejected(self):
        self.model['modified_at'] = '2026-09-06T12:00:00+00:00'
        with self.assertRaisesRegex(ValueError, 'modified after'):
            check_identity(self.result, self.model)

    def test_unknown_identity_rejected(self):
        self.model['digest'] = ''
        with self.assertRaisesRegex(ValueError, 'digest'):
            check_identity(self.result, self.model)

    def test_scoring_settings_rejected(self):
        for field, value in (('fewshot_as_multiturn', False), ('system_instruction', 'different'), ('git_hash', 'different')):
            result = copy.deepcopy(self.result)
            result[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_run(result, self.settings, 'revision', self.model, 'version')
        self.settings['seeds'][3] = 42
        with self.assertRaisesRegex(ValueError, 'seeds'):
            check_run(self.result, self.settings, 'revision', self.model, 'version')

    def test_request_replay_compares_serialized_namedtuple(self):
        prompt = JsonChatStr(json.dumps([{'role': 'user', 'content': 'Question\nAnswer:'}]))
        instance = SimpleNamespace(doc={'question': 'Question'}, args=(prompt, {'temperature': 0, 'until': ['</s>']}))
        task = SimpleNamespace(doc_to_target=lambda doc: 'answer')
        sample = {'doc': instance.doc, 'target': 'answer',
                  'arguments': {'gen_args_0': {'arg_0': list(prompt),
                                              'arg_1': {'temperature': 0, 'until': ['</s>'], 'max_gen_toks': 512}}}}
        check_request(sample, instance, task, 512, {'temperature': 0})
        for mutation in ('prompt', 'target', 'limit'):
            altered = copy.deepcopy(sample)
            if mutation == 'prompt':
                altered['arguments']['gen_args_0']['arg_0'][0] += 'different'
            elif mutation == 'target':
                altered['target'] = 'different'
            else:
                altered['arguments']['gen_args_0']['arg_1']['max_gen_toks'] = 256
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                check_request(altered, instance, task, 512, {'temperature': 0})


if __name__ == '__main__':
    unittest.main()
