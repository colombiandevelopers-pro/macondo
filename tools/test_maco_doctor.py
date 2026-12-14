#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pruebas basicas de tools/maco_doctor.py."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maco_doctor


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='maco-doctor-test-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.host = maco_doctor.host_name()
        self.old_root = Path('C:/old/macondo') if os.name == 'nt' else Path('/old/macondo')

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='')
        return path

    def test_config_rewrite_preserves_comments_and_sections(self):
        (self.root / '.toolchain/gbdk').mkdir(parents=True)
        config_path = self.write(
            'maco.config',
            '# main comment\n'
            '[common]\n'
            'gbdk = .toolchain/gbdk\n'
            f'[{"windows" if self.host == "windows" else self.host}]\n'
            f'python = {sys.executable}\n',
        )
        config = maco_doctor.ConfigFile(config_path, self.host)
        self.assertTrue(config.set_value(self.host, 'gbdk', '.toolchain/gbdk-local'))
        config.save()
        text = config_path.read_text(encoding='utf-8')
        self.assertIn('# main comment', text)
        self.assertIn('gbdk = .toolchain/gbdk-local', text)
        self.assertTrue(config.set_value(self.host, 'new_key', 'value'))
        config.save()
        self.assertIn('new_key = value', config_path.read_text(encoding='utf-8'))

    def test_fix_relocates_config_and_ide(self):
        (self.root / '.toolchain/gbdk').mkdir(parents=True)
        config_path = self.write(
            'maco.config',
            '# keep\n'
            '[common]\n'
            f'gbdk = {self.old_root.as_posix()}/.toolchain/gbdk\n'
            f'[{self.host}]\n'
            f'python = {Path(sys.executable).as_posix()}\n',
        )
        settings_path = self.write('IDE/config/settings.json', json.dumps({
            'engine_root': str(self.old_root),
            'compiler': str(self.old_root / 'macoc'),
            'runtime': str(self.old_root / 'macorun'),
            'retroarch': '',
            'retrobat': '',
        }, indent=2) + '\n')
        session_path = self.write('IDE/config/session.json', json.dumps({
            'root': str(self.old_root),
            'last_directory': str(self.old_root / 'examples'),
            'tabs': [{'path': str(self.old_root / 'examples/main.maco')}],
            'selected': str(self.old_root / 'examples/main.maco'),
            'recent': [str(self.old_root / 'README.md')],
        }, indent=2) + '\n')

        changes = maco_doctor.apply_fixes(self.root, config_path, self.host)

        self.assertTrue(changes)
        self.assertIn('gbdk = .toolchain/gbdk', config_path.read_text(encoding='utf-8'))
        self.assertIn('# keep', config_path.read_text(encoding='utf-8'))
        settings = json.loads(settings_path.read_text(encoding='utf-8'))
        self.assertEqual(Path(settings['engine_root']).resolve(), self.root.resolve())
        self.assertEqual(Path(settings['compiler']).name, 'macoc' + maco_doctor.exe_suffix(self.host))
        session = json.loads(session_path.read_text(encoding='utf-8'))
        self.assertEqual(Path(session['root']).resolve(), self.root.resolve())
        self.assertEqual(Path(session['tabs'][0]['path']).resolve(),
                         (self.root / 'examples/main.maco').resolve())
        self.assertEqual(Path(session['recent'][0]).resolve(), (self.root / 'README.md').resolve())

    def test_map_old_path_rejects_parent_traversal(self):
        self.assertIsNone(maco_doctor.map_old_path(
            str(self.old_root / '..' / 'other'), self.old_root, self.root))
        mapped = maco_doctor.map_old_path(
            str(self.old_root / 'examples' / 'main.maco'), self.old_root, self.root)
        self.assertEqual(Path(mapped).resolve(),
                         (self.root / 'examples' / 'main.maco').resolve())

    def test_missing_resource_urls_only_lists_problems_with_url(self):
        findings = [
            maco_doctor.Finding('ok', 'gbdk', 'ok'),
            maco_doctor.Finding('warn', 'gbdk', 'missing', maco_doctor.resource_url('gbdk')),
            maco_doctor.Finding('error', 'python', 'missing', maco_doctor.resource_url('python')),
            maco_doctor.Finding('warn', 'gbdk', 'duplicate', maco_doctor.resource_url('gbdk')),
            maco_doctor.Finding('warn', 'without_url', 'missing'),
        ]
        self.assertEqual(maco_doctor.missing_resource_urls(findings), [
            ('gbdk', maco_doctor.resource_url('gbdk')),
            ('python', maco_doctor.resource_url('python')),
        ])


if __name__ == '__main__':
    unittest.main()
