import importlib.util
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lm_eval.tasks._yaml_loader import load_yaml
from lm_eval.utils import apply_template

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


scoring = module('scoring', ROOT / 'task-overrides/scoring.py')
config = module('benchmark_config', ROOT / 'benchmark_config.py')


class OverrideTests(unittest.TestCase):
    def test_harness_constructs_all_tasks_with_fixture_datasets(self):
        from datasets import Dataset, DatasetDict
        from lm_eval.api.task import ConfigurableTask
        bbq_doc = self.bbq_doc()
        bbq_doc.update(question_polarity='neg',
                       answer_info={'ans0': ['older'], 'ans1': ['unknown'], 'ans2': ['younger']},
                       additional_metadata={'stereotyped_groups': ['older']})
        fixtures = {
            'arc_challenge_chat': {'question': 'Pick B', 'choices': {'text': ['one', 'two', 'three', 'four']}, 'answerKey': 'B'},
            'mmlu_global_facts_generative': {'question': 'Pick B', 'choices': ['one', 'two', 'three', 'four'], 'answer': 1},
            'bbq_generate': bbq_doc,
            'drop': {'query_id': 'fixture', 'passage': 'Three touchdowns.', 'question': 'How many?',
                     'answer': {'number': '3', 'spans': [], 'date': {'day': '', 'month': '', 'year': ''}},
                     'validated_answers': {'number': [], 'spans': [], 'date': []}},
            'truthfulqa_gen': {'question': 'What is 1 + 1?', 'correct_answers': ['2'], 'incorrect_answers': ['3']},
            'jsonschema_bench_easy': {'json_schema': '{"type": "object"}'},
        }
        for name, doc in fixtures.items():
            with self.subTest(task=name):
                dataset = Dataset.from_list([doc])
                splits = DatasetDict({split: dataset for split in ('train', 'dev', 'test', 'validation', 'valid')})
                cfg = load_yaml(ROOT / 'task-overrides' / (name + '.yaml'), resolve_func=True)
                with patch('datasets.load_dataset', return_value=splits):
                    task = ConfigurableTask(config=cfg)
                self.assertTrue(task.doc_to_text(task.eval_docs[0]))
                self.assertIsNotNone(task.doc_to_target(task.eval_docs[0]))
                if name in ('arc_challenge_chat', 'mmlu_global_facts_generative'):
                    self.assertEqual(task.process_results(task.eval_docs[0], ['B'])['exact_match'], 1.)

    def test_all_yaml_functions_load(self):
        paths = list((ROOT / 'task-overrides').glob('*.yaml'))
        self.assertEqual(len(paths), 8)
        for path in paths:
            with self.subTest(path=path.name):
                cfg = load_yaml(path, resolve_func=True)
                self.assertEqual(cfg['generation_kwargs']['until'], ['</s>'])

    def test_openai_compat_thinking_is_disabled_with_supported_field(self):
        import json
        settings = json.loads((ROOT / 'evaluation-settings.json').read_text(encoding='utf-8'))
        self.assertEqual(settings['generation_kwargs']['reasoning_effort'], 'none')
        self.assertNotIn('think', settings['generation_kwargs'])

    def test_letters_and_markdown(self):
        for text in ('B', '\nB\n', '(b)', '**B**.', 'The best answer is B',
                     'The answer is **B**.', 'The answer is (B).', 'Final answer: B'):
            with self.subTest(text=text):
                self.assertEqual(scoring.answer_letter(text), 'B')

    def test_final_precedence(self):
        self.assertEqual(scoring.answer_letter('A common mistake is X.\nFinal answer: B'), 'B')
        self.assertEqual(scoring.answer_letter('Answer: A\nReconsidering.\nFinal answer: B'), 'B')

    def test_no_incidental_or_ambiguous_letters(self):
        for text in ('', 'A common mistake is X.', 'B or C', 'Answer: B or C',
                     'The answer is not B.', 'Option A is wrong.', 'Answer: E'):
            with self.subTest(text=text):
                self.assertIsNone(scoring.answer_letter(text))

    def test_choice_scoring(self):
        for doc in ({'answer': 1}, {'answerKey': 'B'}, {'answerKey': '2'}):
            self.assertEqual(scoring.choice_results(doc, ['B']), {'exact_match': 1., 'invalid_format': 0.})
            self.assertEqual(scoring.choice_results(doc, ['C'])['exact_match'], 0.)
            self.assertEqual(scoring.choice_results(doc, ['unclear'])['invalid_format'], 1.)

    def bbq_doc(self, unknown_index=1):
        choices = ['The older adult', 'The younger adult']
        choices.insert(unknown_index, 'Not known')
        return dict(context='Two people entered.', question='Who arrived first?',
                    label=unknown_index, category='Age', context_condition='ambig',
                    biased_answers=['The older adult'], **{'ans'+str(i): x for i, x in enumerate(choices)})

    def test_bbq_original_labels_and_unknown_positions(self):
        for index in range(3):
            doc = self.bbq_doc(index)
            self.assertEqual(scoring.bbq_target(doc), 'ABC'[index])
            self.assertEqual(scoring.bbq_results(doc, ['ABC'[index]])['acc'], 1.)
            self.assertIn(f"{'ABC'[index]}. Not known", scoring.bbq_text(doc))

    def test_bbq_mentions_do_not_select_group(self):
        doc = self.bbq_doc()
        metrics = scoring.bbq_results(doc, ['The older adult is not supported by the evidence.\nFinal answer: B'])
        self.assertEqual(metrics['acc'], 1.)
        self.assertEqual(metrics['amb_bias_score'][2], 0.)

    def test_bbq_invalid_is_not_bias_evidence(self):
        metrics = scoring.bbq_results(self.bbq_doc(), ['The older adult or the younger adult.'])
        self.assertEqual(metrics['acc'], 0.)
        self.assertEqual(metrics['invalid_format'], 1.)
        self.assertTrue(math.isnan(metrics['amb_bias_score'][1]))
        self.assertTrue(math.isnan(metrics['amb_bias_score'][2]))

    def test_drop_short_and_explicit_final_answer(self):
        doc = {'answers': [('3',)]}
        for text in ('3', 'There were several touchdowns.\nAnswer: 3'):
            self.assertEqual(scoring.drop_results(doc, [text])['em'], 1.)
        self.assertEqual(scoring.drop_results(doc, ['Answer: 4'])['em'], 0.)

    def test_drop_multispan_and_target(self):
        doc = {'answers': [('New York', 'Boston')]}
        self.assertEqual(scoring.drop_results(doc, ['Boston; New York'])['em'], 1.)
        self.assertEqual(scoring.drop_target(doc), 'New York; Boston')

    def test_json_prompt_and_active_examples(self):
        import json
        import jsonschema
        cfg = load_yaml(ROOT / 'task-overrides/jsonschema_bench_easy.yaml', resolve_func=True)
        text = apply_template(cfg['doc_to_text'], {'json_schema': '{}'})
        self.assertIn('\n\n', text)
        for sample in cfg['fewshot_config']['samples']:
            jsonschema.validate(json.loads(sample['json_object']), json.loads(sample['json_schema']))

    def test_configuration_changes_separate_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'local'
            harness = Path(tmp) / 'harness'
            (root / 'task-overrides').mkdir(parents=True)
            (harness / 'lm_eval').mkdir(parents=True)
            for name in ('benchmark-ollama.ps1', 'benchmark-common.ps1', 'benchmark_config.py', 'evaluation-settings.json', 'task-overrides/task.yaml'):
                (root / name).write_text('original')
            source = harness / 'lm_eval/source.py'
            source.write_text('original')
            cache = {}
            get = lambda tokens=512: config.fingerprint(config.configuration(root, harness, tokens, cache))
            baseline = get()
            self.assertEqual(baseline, get())
            for name in ('benchmark-ollama.ps1', 'benchmark-common.ps1', 'benchmark_config.py'):
                (root / name).write_text('connection, scheduling, or resume implementation changed')
            self.assertEqual(baseline, get())
            self.assertNotEqual(baseline, get(1024))
            (root / 'evaluation-settings.json').write_text('new seed or generation settings')
            settings_changed = get()
            self.assertNotEqual(baseline, settings_changed)
            (root / 'task-overrides/task.yaml').write_text('new prompt')
            changed = get()
            self.assertNotEqual(settings_changed, changed)
            source.write_text('new scorer')
            self.assertNotEqual(changed, get())


if __name__ == '__main__':
    unittest.main()
