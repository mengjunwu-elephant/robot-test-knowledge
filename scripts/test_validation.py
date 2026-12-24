import importlib.util, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from validate_offline import validate
ROOT=Path(__file__).resolve().parents[1]

class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'repo'
        shutil.copytree(ROOT,self.root,ignore=shutil.ignore_patterns('.git','dist','__pycache__'))
        # Mirrors are expected to match before each mutation.
        shutil.copytree(self.root/'skills',self.root/'.agents/skills',dirs_exist_ok=True)
    def test_shared_extra_files_and_missing_script(self):
        for name in ('extra.docx','extra.xlsx','run.log','note.tmp','__pycache__/extra.docx'):
            for folder in ['skills','.agents/skills']:
                path=self.root/folder/'report-generation'/name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b'')
            self.assertTrue(any(name in e for e in validate(self.root)['errors']))
            for folder in ['skills','.agents/skills']:
                (self.root/folder/'report-generation'/name).unlink()
        for folder in ['skills','.agents/skills']:
            (self.root/folder/'testcase-iteration/scripts/review_format.py').unlink()
        self.assertTrue(any('review_format.py' in e for e in validate(self.root)['errors']))

    def change_both(self,relative,change):
        for root in ['skills','.agents/skills']:
            p=self.root/root/relative
            p.write_text(change(p.read_text(encoding='utf-8') if p.exists() else ''),encoding='utf-8')

    def test_internal_rules_cannot_drift_in_both_trees(self):
        base='report-generation/internal/test-item-collection/references/'
        self.change_both(base+'collection-rules.md',lambda s:s+'changed')
        self.assertTrue(any('canonical rule mismatch' in e for e in validate(self.root)['errors']))
        self.change_both(base+'team-rules.md',lambda s:'extra')
        self.assertTrue(any('team-rules.md' in e for e in validate(self.root)['errors']))

    def test_versions_and_entry_identity(self):
        self.change_both('report-generation/SKILL.md',lambda s:s.replace('本技能随 v','本技能随 v9.'))
        self.change_both('pytest-generation/agents/openai.yaml',lambda s:s.replace('$pytest-generation','$report-generation'))
        errors=validate(self.root)['errors']
        self.assertTrue(any('skill version mismatch' in e for e in errors))
        self.assertTrue(any('wrong skill prompt' in e for e in errors))
        import json
        p=self.root/'.cursor-plugin/plugin.json'
        data=json.loads(p.read_text(encoding='utf-8'))
        data['version']='9.9.9'
        p.write_text(json.dumps(data),encoding='utf-8')
        self.assertIn('Cursor plugin version mismatch',validate(self.root)['errors'])

    def test_internal_step_cannot_be_public(self):
        self.change_both('report-generation/internal/test-item-collection/SKILL.md',lambda s:'extra')
        self.assertFalse(validate(self.root)['passed'])

    def test_extra_mirror_skill_is_rejected(self):
        p=self.root/'.agents/skills/retired-skill/SKILL.md';p.parent.mkdir();p.write_text('retired',encoding='utf-8')
        self.assertTrue(any('extra mirror file' in e for e in validate(self.root)['errors']))
    def test_deleted_source_with_stale_mirror_is_rejected(self):
        p=self.root/'skills/pytest-generation/references/sdk-patterns.md';p.unlink()
        self.assertTrue(any('extra mirror file' in e for e in validate(self.root)['errors']))
    def test_missing_skill_reports_failure_instead_of_crashing(self):
        (self.root/'skills/pytest-generation/SKILL.md').unlink()
        self.assertFalse(validate(self.root)['passed'])
    def test_launcher_import_has_no_runtime_side_effects(self):
        spec=importlib.util.spec_from_file_location('isolated_launcher',ROOT/'scripts/test_launcher_windows.py')
        module=importlib.util.module_from_spec(spec)
        with patch('subprocess.run',side_effect=AssertionError('import ran a command')),patch.object(Path,'write_text',side_effect=AssertionError('import wrote a file')):
            spec.loader.exec_module(module)
        self.assertTrue(callable(module.verify_launcher))

if __name__=='__main__':unittest.main()
