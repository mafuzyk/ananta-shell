import os
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import portable_config as pc
from adapters.wayland import labwc_settings as lab

CTX = dict(filename='rc.xml', outputs=[])


def values(text):
    return {f['key']: f['value'] for f in lab.fields(text, **CTX)}


class LabwcSettingsTests(unittest.TestCase):
    def test_generated_config_and_swap(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(pc.configure({'HOME': home}, 'labwc')[0])
            source = path.read_text()
        initial = values(source)
        changes = dict(shortcut_menu=initial['shortcut_controls'], shortcut_controls=initial['shortcut_menu'],
                       theme_cornerRadius=12, focus_followMouse=True, desktops_number=5, menu_showIcons=False)
        result = lab.render(source,changes,**CTX)
        for key,value in changes.items():
            self.assertEqual(values(result)[key],value)
        self.assertEqual(result.count(pc.LABWC_START),1)
        self.assertEqual(result.count(pc.LABWC_END),1)
        self.assertEqual(lab.render(result,changes,**CTX),result)
        for key in ('W-Return','A-Tab',initial['shortcut_controls'],'W-f"/>','W-','W-W-i'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                lab.render(source,{'shortcut_menu':key},**CTX)

    def test_attributes_and_children(self):
        source = '<labwc_config><!-- user --><desktops number="3"/><menu><showIcons>no</showIcons></menu><other a="1"/></labwc_config>'
        self.assertFalse(values(source)['menu_showIcons'])
        out = lab.render(source,{'desktops_number':4,'menu_showIcons':True,'theme_name':'A & B'},**CTX)
        root = ET.fromstring(out)
        self.assertIn('<!-- user -->',out)
        self.assertEqual(root.find('desktops').get('number'),'4')
        self.assertIsNone(root.find('desktops/number'))
        self.assertEqual(root.findtext('menu/showIcons'),'yes')
        self.assertEqual(root.findtext('theme/name'),'A & B')
        self.assertEqual(root.find('other').get('a'),'1')
        cleared = lab.render(out,{'theme_name':''},**CTX)
        self.assertIsNone(ET.fromstring(cleared).find('theme/name'))

    def test_desktop_names(self):
        source = '<labwc_config><desktops><names><name>Code</name><name>Web</name></names></desktops></labwc_config>'
        self.assertEqual(values(source)['desktops_number'],2)
        out = lab.render(source,{'desktops_number':3},**CTX)
        names = ET.fromstring(out).findall('desktops/names/name')
        self.assertEqual([n.text for n in names],['Code','Web','Workspace 3'])
        with self.assertRaises(ValueError):
            lab.render(source,{'desktops_number':1},**CTX)

    def test_reject_invalid_values_and_ambiguous_xml(self):
        for source in ('<bad/>','<labwc_config>', '<labwc_config><theme/><theme/></labwc_config>',
                       '<!DOCTYPE labwc_config><labwc_config/>',
                       '<labwc_config><desktops number="3"><number>2</number></desktops></labwc_config>'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                values(source)
        for changes in ({'focus_followMouse':1},{'theme_cornerRadius':True},{'desktops_number':0},
                        {'theme_name':'../file'},{'theme_name':'a\nb'},{'unknown':False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                lab.render('<labwc_config/>',changes,**CTX)

    def test_reference_config(self):
        path = Path(os.environ.get('ANANTA_TEST_PREFIX','/usr'))/'share/doc/labwc/rc.xml.all'
        if not path.is_file():
            self.skipTest('labwc reference configuration unavailable')
        source = path.read_text()
        result = lab.render(source,{'menu_showIcons':False,'theme_cornerRadius':14},**CTX)
        self.assertFalse(values(result)['menu_showIcons'])
        self.assertEqual(values(result)['theme_cornerRadius'],14)
        self.assertEqual(source.count('<!--'),result.count('<!--'))
