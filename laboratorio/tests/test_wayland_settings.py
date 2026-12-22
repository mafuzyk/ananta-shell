import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from adapters.wayland import settings as editor


class Fixture:
    @staticmethod
    def fields(text, **kw):
        return [dict(key='gap', group='Layout', label='Espaço', type='int', min=0, max=99, value=int(text))]

    @staticmethod
    def render(text, changes, **kw):
        return str(changes['gap'])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / '.config/niri/config.kdl'
        self.path.parent.mkdir(parents=True)
        self.path.write_text('10')
        self.env = dict(HOME=folder.name, ANANTA_SESSION_BACKEND='niri', ANANTA_DESKTOP='1')
        self.identity = self.enterContext(patch.object(editor.session_identity, 'identify', return_value={
            'identityValid': True, 'role': 'attached', 'backend': 'niri'}))
        self.enterContext(patch.object(editor, 'provider', return_value=Fixture))
        self.validate = self.enterContext(patch.object(editor, 'validate'))
        self.reload = self.enterContext(patch.object(editor, 'reload_session', return_value=True))
        self.initial = self.call('read')

    def call(self, action, **kw):
        return editor.handle(dict(backend='niri', action=action, outputs=['DP-1']) | kw, self.env)

    def save(self, **changes):
        return self.call('save', revision=self.initial['revision'], changes=changes)

    def test_save_restore_and_no_install_backup_collision(self):
        original = self.path.with_name('config.kdl.ananta-backup')
        original.write_text('installation')
        saved = self.save(gap=42)
        self.assertEqual(self.path.read_text(), '42')
        self.assertTrue(saved['backup'])
        self.assertEqual(saved['fields'][0]['value'], 42)
        self.assertEqual(original.read_text(), 'installation')
        self.reload.assert_called_once()
        self.call('restore', revision=saved['revision'])
        self.assertEqual(self.path.read_text(), '10')

    def test_external_write_during_validation(self):
        self.validate.side_effect = lambda *a: self.path.write_text('23')
        with self.assertRaises(ValueError):
            self.save(gap=8)
        self.assertEqual(self.path.read_text(), '23')
        self.reload.assert_not_called()

    def test_invalid_or_stale_input_does_not_write(self):
        for change in [dict(gap=True), dict(gap=-1), dict(gap=100), dict(gap='4'), dict(other=1), {}]:
            with self.assertRaises(ValueError):
                self.save(**change)
        self.validate.side_effect = ValueError('invalid')
        with self.assertRaises(ValueError):
            self.save(gap=12)
        self.assertEqual(self.path.read_text(), '10')
        self.path.write_text('55')
        self.validate.side_effect = None
        with self.assertRaises(ValueError):
            self.save(gap=22)
        self.assertEqual(self.path.read_text(), '55')
        self.reload.assert_not_called()

    def test_wrong_backend_and_expired_identity(self):
        with self.assertRaises(ValueError):
            self.call('read', backend='labwc')
        self.identity.return_value = {'identityValid': False}
        with self.assertRaises(ValueError):
            self.save(gap=12)
        self.assertEqual(self.path.read_text(), '10')

    def test_symlink_is_never_edited(self):
        other = self.path.rename(self.path.with_suffix('.orig'))
        self.path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.save(gap=11)
        self.assertEqual(other.read_text(), '10')

    def test_alternate_config_is_not_silently_ignored(self):
        for backend, args in [('niri',['--config=/some/path']), ('labwc',['-C','/other']),
                              ('mangowc',['-c/other/config.conf'])]:
            with self.subTest(backend=backend), self.assertRaises(ValueError):
                editor.check_config_args(backend, args, self.path)
        editor.check_config_args('niri', ['--session','--','foot','-c','foo'], self.path)
        editor.check_config_args('niri', ['-c',str(self.path)], self.path)

    def test_reload_failure_still_returns_committed_revision(self):
        self.reload.side_effect = OSError('disconnected')
        saved = self.save(gap=44)
        self.assertFalse(saved['live'])
        self.assertEqual(saved['revision'], self.call('read')['revision'])
        self.assertEqual(self.path.read_text(), '44')


    def test_changed_backup_is_not_restored(self):
        saved = self.save(gap=44)
        self.path.with_name('config.kdl.ananta-previous').write_text('5')
        with self.assertRaises(ValueError):
            self.call('restore', revision=saved['revision'])
        self.assertEqual(self.path.read_text(), '44')


class RepairTests(unittest.TestCase):
    def test_labwc_repair_preserves_remap_and_existing_desktops(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'HOME':home}
            path = Path(home)/'.config/labwc/rc.xml'
            path.parent.mkdir(parents=True)
            path.write_text('<labwc_config>\n  <!-- custom -->\n  <desktops number="3"/>\n</labwc_config>\n')
            editor.config.configure(env,'labwc')
            req = dict(backend='labwc',action='read')
            with patch.object(editor,'verify'), patch.object(editor,'reload_session',return_value=True):
                before = editor.handle(req,env)
                fields = before['fields']
                self.assertNotIn('ananta_motion_preset', {field['key'] for field in fields})
                shortcut = next(f for f in fields if f['group']=='Atalhos')
                focus = next(f for f in fields if f['group']=='Foco' and f['type']=='bool')
                with self.assertRaisesRegex(ValueError,'XKB'):
                    editor.handle(dict(req,action='save',revision=before['revision'],
                                       changes={shortcut['key']:'W-NotARealKeysym'}),env)
                changes = {shortcut['key']:'W-F11', focus['key']:not focus['value']}
                editor.handle(dict(req,action='save',revision=before['revision'],changes=changes),env)
                editor.config.configure(env,'labwc')
                values = {f['key']:f['value'] for f in editor.handle(req,env)['fields']}
                for key,value in changes.items():
                    self.assertEqual(values[key],value)
                self.assertIn('<!-- custom -->',path.read_text())
                self.assertEqual(editor.config._xml_parse(path.read_text()).find('desktops').get('number'),'3')

    def test_mango_monitor_trial_reloads_original_and_keeps_previous_backup(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'HOME':home}
            path = Path(editor.config.configure(env,'mangowc')[0])
            previous = path.with_name(path.name+'.ananta-previous')
            previous.write_text('# previous\n')
            req = dict(backend='mangowc',action='read')
            applied = []
            def reload(*args):
                applied.append(path.read_text())
                return True
            with patch.object(editor,'verify'), patch.object(editor,'validate'), \
                 patch.object(editor,'reload_session',side_effect=reload), patch.object(editor,'confirmation',return_value=False):
                before = editor.handle(req,env)
                result = editor.handle(dict(req,action='save',revision=before['revision'],
                    changes={'new_rule_monitor':'name:DP-1,scale:1.25'}),env)
                self.assertEqual(result['revision'],before['revision'])
                self.assertTrue(result['reverted'])
                self.assertIn('scale:1.25',applied[0])
                self.assertNotIn('scale:1.25',applied[1])
                self.assertEqual(previous.read_text(),'# previous\n')

    def test_monitor_change_reverts_when_the_user_does_not_confirm(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'HOME':home, 'ANANTA_DESKTOP':'1','ANANTA_SESSION_BACKEND':'niri'}
            path = Path(editor.config.configure(env, 'niri')[0])
            original = path.read_bytes()
            req = dict(backend='niri', action='read', outputs=['DP-1'])
            with patch.object(editor, 'verify'), patch.object(editor, 'validate'), \
                 patch.object(editor, 'confirmation', return_value=False) as confirm:
                before = editor.handle(req, env)
                result = editor.handle(dict(req, action='save', revision=before['revision'],
                                            changes={'monitor_DP-1_scale':1.25}), env)
                confirm.assert_called_once()
                self.assertTrue(result['reverted'])
                self.assertEqual(before['revision'], result['revision'])
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(result['revision'],editor.handle(req, env)['revision'])

    def test_mango_repair_keeps_shortcuts_and_effects_in_both_formats(self):
        for suffix in ('toml','conf'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as home:
                env = {'HOME':home}
                path = Path(home)/'.config/mango'/('config.'+suffix)
                path.parent.mkdir(parents=True)
                path.write_text('# user\n')
                editor.config.configure(env,'mangowc', keyboard='br')
                req = dict(backend='mangowc', action='read')
                changes = dict(shortcut_menu='SUPER+F11', animation_duration_open=333)
                with patch.object(editor,'verify'), patch.object(editor,'validate'), patch.object(editor,'reload_session'):
                    before = editor.handle(req,env)
                    editor.handle(dict(req,action='save',revision=before['revision'],changes=changes),env)
                    editor.config.configure(env,'mangowc')
                    values = {f['key']:f['value'] for f in editor.handle(req,env)['fields']}
                    self.assertEqual(values['shortcut_menu'].lower(),'super+f11')
                    self.assertEqual(values['animation_duration_open'],333)
                    editor.config.configure(env,'mangowc',keyboard='de')
                    values = {f['key']:f['value'] for f in editor.handle(req,env)['fields']}
                    self.assertEqual(values['xkb_rules_layout'],'de')
                    self.assertEqual(values['animation_duration_open'],333)

    def test_niri_repair_keeps_edited_shortcuts_and_motion(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'HOME':home, 'ANANTA_DESKTOP':'1','ANANTA_SESSION_BACKEND':'niri'}
            path = Path(editor.config.configure(env, 'niri')[0])
            changes = dict(shortcut_menu='Mod+F11', animations_window_open_ms=333)
            with patch.object(editor, 'verify'), patch.object(editor, 'validate'):
                req = dict(backend='niri', action='read')
                before = editor.handle(req, env)
                editor.handle(dict(req, action='save', revision=before['revision'], changes=changes), env)
            edited = path.read_bytes()
            editor.config.configure(env, 'niri')
            self.assertEqual(edited, path.read_bytes())

    def test_selected_motion_preset_survives_niri_repair(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'HOME': home, 'ANANTA_DESKTOP': '1', 'ANANTA_SESSION_BACKEND': 'niri'}
            path = Path(editor.config.configure(env, 'niri')[0])
            req = dict(backend='niri', action='read', outputs=[])
            with patch.object(editor, 'verify'), patch.object(editor, 'validate'), \
                    patch.object(editor, 'reload_session', return_value=True):
                before = editor.handle(req, env)
                editor.handle(dict(req, action='save', revision=before['revision'],
                                   changes={'ananta_motion_preset': 'Ágil'}), env)
                editor.config.configure(env, 'niri')
                values = {field['key']: field['value']
                          for field in editor.handle(req, env)['fields']}
                self.assertEqual(values['ananta_motion_preset'], 'Ágil')

    def test_selected_motion_preset_survives_mangowc_repair_in_both_formats(self):
        for suffix in ('conf', 'toml'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as home:
                env = {'HOME': home}
                mango_dir = Path(home) / '.config/mango'
                mango_dir.mkdir(parents=True)
                if suffix == 'toml':
                    (mango_dir / 'config.toml').write_text('[global]\n\n[bind.default]\n')
                path = Path(editor.config.configure(env, 'mangowc')[0])
                req = dict(backend='mangowc', action='read', outputs=[])
                with patch.object(editor, 'verify'), patch.object(editor, 'validate'), \
                        patch.object(editor, 'reload_session', return_value=True):
                    before = editor.handle(req, env)
                    editor.handle(dict(req, action='save', revision=before['revision'],
                                       changes={'ananta_motion_preset': 'Suave'}), env)
                    editor.config.configure(env, 'mangowc')
                    values = {field['key']: field['value']
                              for field in editor.handle(req, env)['fields']}
                    self.assertEqual(values['ananta_motion_preset'], 'Suave')

    def test_custom_motion_survives_repair_without_previous_backup(self):
        for backend in ('niri', 'mangowc'):
            suffixes = ('conf', 'toml') if backend == 'mangowc' else ('kdl',)
            for suffix in suffixes:
                with self.subTest(backend=backend, suffix=suffix), \
                        tempfile.TemporaryDirectory() as home:
                    env = {'HOME': home}
                    if backend == 'mangowc' and suffix == 'toml':
                        mango_dir = Path(home) / '.config/mango'
                        mango_dir.mkdir(parents=True)
                        (mango_dir / 'config.toml').write_text(
                            '[global]\n\n[bind.default]\n')
                    path = Path(editor.config.configure(
                        env, backend, motion_preset='gentle')[0])
                    adapter = editor.provider(backend)
                    context = dict(filename=path.name, outputs=[])
                    key = ('animations_window_open_ms' if backend == 'niri'
                           else 'animation_duration_open')
                    changed = adapter.render(path.read_text(), {key: 333}, **context)
                    path.write_text(changed)
                    self.assertFalse(path.with_name(path.name + '.ananta-previous').exists())

                    editor.config.configure(env, backend)

                    fields = {field['key']: field['value'] for field in
                              adapter.fields(path.read_text(), **context)}
                    self.assertEqual(fields['ananta_motion_preset'], 'Personalizado')
                    self.assertEqual(fields[key], 333)

