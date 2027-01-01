"""Actual synthetic license inventory/files; no installed package or external IO."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import csv,io
from importlib.metadata import PathDistribution
import unittest
import collect_reader_notices as notices

class NoticeFiles(unittest.TestCase):
    def fixture(self,root):
        py=root/'python';py.mkdir()
        (py/'LICENSE.txt').write_bytes(b'CPython synthetic license')
        wheels={};targets=[]
        for name in notices.RUNTIME_WHEELS:
            loc=root/name;prefix=Path(name+'-0.0.dist-info')
            entries=[prefix/'LICENSE',prefix/'licenses'/'NOTICE']
            if name=='pypdfium2':entries.append(prefix/'licenses'/'BUILD_LICENSES'/'LICENSE')
            for i,entry in enumerate(entries):
                path=loc/entry;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes((f'{name} synthetic license {i}').encode());targets.append(path)
            wheels[name]=SimpleNamespace(files=entries,version='0.0',locate_file=lambda p,loc=loc:loc/p)
            wheel=wheels[name]
            def record_text(filename,wheel=wheel):
                if filename!="RECORD":return None
                buf=io.StringIO();csv.writer(buf).writerows((e.as_posix(),"","") for e in wheel.files);return buf.getvalue()
            wheel.read_text=record_text
        return py,wheels,targets
    def generate(self,root,py,wheels):
        target=root/'output.txt'
        with patch.object(notices.sys,'base_prefix',str(py)),patch.object(notices,'distribution',side_effect=wheels.__getitem__):
            notices.build_notice('a'*40,target)
        return target
    def test_every_listed_file_needs_content(self):
        for index in range(9):
            for mode in ('missing','directory','empty','bom','multi_bom','mixed_bom','whitespace','oversize'):
                with self.subTest(index=index,mode=mode),TemporaryDirectory() as tmp:
                    root=Path(tmp);py,wheels,targets=self.fixture(root)
                    path=targets[index]
                    if mode=='missing':path.unlink()
                    elif mode=='directory':path.unlink();path.mkdir()
                    elif mode=='oversize':path.write_bytes(b'x'*(notices.NOTICE_LIMIT+1))
                    else:path.write_bytes({'empty':b'','bom':b'\xef\xbb\xbf','multi_bom':b'\xef\xbb\xbf\xef\xbb\xbf','mixed_bom':b'\xef\xbb\xbf \t\xef\xbb\xbf','whitespace':b' \t\r\n'}[mode])
                    with self.assertRaisesRegex(ValueError,'READER_LICENSE_FILE|READER_THIRD_PARTY_NOTICES_TOO_LARGE'):
                        self.generate(root,py,wheels)
                    self.assertFalse((root/'output.txt').exists())
    def test_python_license_needs_content(self):
        for mode in ('missing','directory','empty','bom','multi_bom','mixed_bom','whitespace'):
            with self.subTest(mode=mode),TemporaryDirectory() as tmp:
                root=Path(tmp);py,wheels,_=self.fixture(root);path=py/'LICENSE.txt'
                if mode=='missing':path.unlink()
                elif mode=='directory':path.unlink();path.mkdir()
                else:path.write_bytes({'empty':b'','bom':b'\xef\xbb\xbf','multi_bom':b'\xef\xbb\xbf\xef\xbb\xbf','mixed_bom':b'\xef\xbb\xbf \t\xef\xbb\xbf','whitespace':b' \t\r\n'}[mode])
                with self.assertRaisesRegex(ValueError,'READER_LICENSE_FILE'):
                    self.generate(root,py,wheels)
                self.assertFalse((root/'output.txt').exists())
    def test_actual_record_inventory_never_filters_missing_license(self):
        for mode in ('normal','missing_license','missing_build_license','missing_record','duplicate','malformed','backslash','drive','control'):
            with self.subTest(mode=mode),TemporaryDirectory() as tmp:
                root=Path(tmp);py,wheels,_=self.fixture(root)
                actual={}
                records={}
                for name,wheel in wheels.items():
                    info=wheel.locate_file(wheel.files[0]).parent
                    entries=wheel.files
                    rec=info/'RECORD'
                    (info/'METADATA').write_text('Name: '+name+'\nVersion: 0.0\n',encoding='utf-8')
                    text=io.StringIO()
                    csv.writer(text).writerows((e.as_posix(),"","") for e in entries)
                    rec.write_text(text.getvalue(),encoding='utf-8')
                    actual[name]=PathDistribution(info)
                    records[name]=rec
                if mode=='missing_license':
                    wheels['Pillow'].locate_file(wheels['Pillow'].files[0]).unlink()
                elif mode=='missing_build_license':
                    wheels['pypdfium2'].locate_file(wheels['pypdfium2'].files[-1]).unlink()
                elif mode=='missing_record':records['Pillow'].unlink()
                elif mode in ('duplicate','malformed','backslash','drive','control'):
                    change=records['Pillow']
                    prior=change.read_text()
                    extra={'duplicate':wheels['Pillow'].files[0].as_posix()+',,\n',
                           'malformed':'malformed,path\n',
                           'backslash':'Pillow-0.0.dist-info\\licenses\\LICENSE,,\n',
                           'drive':'C:/Pillow-0.0.dist-info/licenses/LICENSE,,\n',
                           'control':'Pillow-0.0.dist-info/licenses/LIC\x01ENSE,,\n'}[mode]
                    change.write_text(prior+extra,encoding='utf-8')
                if mode=='normal':
                    # Actual metadata mandates a version; fixture RECORD is
                    # the real installed distribution inventory for this test.
                    output=self.generate(root,py,actual)
                    self.assertIn(b'pypdfium2 synthetic license 2',output.read_bytes())
                else:
                    with self.assertRaisesRegex(ValueError,'READER_LICENSE_FILE|READER_WHEEL_RECORD_INVALID'):
                        self.generate(root,py,actual)
                    self.assertFalse((root/'output.txt').exists())
    def test_valid_content_unchanged_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);py,wheels,targets=self.fixture(root)
            targets[0].write_bytes(b'\xef\xbb\xbfLICENSE synthetic BOM')
            targets[1].write_bytes(b'NOTICE synthetic cp1252 \x96')
            output=self.generate(root,py,wheels);data=output.read_bytes()
            self.assertIn(b'LICENSE synthetic BOM',data)
            self.assertIn('NOTICE synthetic cp1252 –'.encode(),data)
            self.assertNotIn(b'\xef\xbb\xbf',data)
            for path in targets[2:]:self.assertIn(path.read_bytes(),data)
            with self.assertRaises(FileExistsError):self.generate(root,py,wheels)
            self.assertEqual(data,output.read_bytes())
if __name__=='__main__':unittest.main()
