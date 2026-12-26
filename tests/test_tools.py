import codecs
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from moju_tools import guidelines, look

try:
    from PIL import Image
except ImportError:
    Image = None


class Tools(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'AGENTS.md'

    def test_requires_approval(self):
        with self.assertRaises(ValueError):
            guidelines(self.root)
        self.assertFalse(self.path.exists())

    def test_reversible(self):
        for content in (None, b'', codecs.BOM_UTF8 + b'guide\r\n'):
            if content is not None:
                self.path.write_bytes(content)
            self.assertEqual(guidelines(self.root, approve=True), 'installed')
            self.assertEqual(guidelines(self.root, approve=True), 'unchanged')
            self.assertEqual(guidelines(self.root, approve=True, remove=True), 'removed')
            self.assertEqual(self.path.read_bytes() if self.path.exists() else None, content)

    def test_preserves_appended(self):
        guidelines(self.root, approve=True)
        self.path.write_bytes(self.path.read_bytes() + b'USER')
        guidelines(self.root, approve=True, remove=True)
        self.assertEqual(self.path.read_bytes(), b'USER')

    def test_refuse_modified(self):
        guidelines(self.root, approve=True)
        self.path.write_bytes(self.path.read_bytes().replace(b'###', b'####'))
        with self.assertRaises(ValueError):
            guidelines(self.root, approve=True, remove=True)

    def test_pillow_optional(self):
        with patch.dict('sys.modules', {'PIL': None}), self.assertRaisesRegex(ValueError, 'Pillow'):
            look(self.path)

    @unittest.skipIf(Image is None, 'Optional Pillow')
    def test_metrics(self):
        image = Image.new('RGB', (2, 1), '#202020')
        image.putpixel((1, 0), (96, 96, 96))
        shot, sheet = self.root/'shot.png', self.root/'sheet.png'
        image.save(shot)
        result = look(shot, ref=shot, output=sheet, patches=['shadow=0,0,1,1', 'lit=1,0,1,1'])
        self.assertEqual(result['mean_abs_rgb_error'], 0)
        self.assertEqual(result['current']['lit_shadow_ratio'], 3)
        self.assertEqual(result['current']['edge_density'], 1)
        self.assertRaises(FileExistsError, look, shot, output=sheet)
        self.assertRaises(ValueError, look, shot, ref=sheet)
        self.assertRaises(ValueError, look, shot, patches=['lit=-1,0,1,1'])
