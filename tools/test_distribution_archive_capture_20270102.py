"""Physical synthetic actual distribution package parser; no EXE or VBA execution."""
import hashlib,io,random,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile,ZIP_STORED
from openpyxl import Workbook
import package_ready_to_use_review as package
HEAD='a'*40; VERSION='v4.18.36'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def build(root,name,seed):
    book=root/(name+'.xlsm');reader=root/(name+'.exe');out=root/(name+'.zip')
    wb=Workbook();wb.active.title='操作画面';wb.active['A1']='ふるさと納税 寄附限度額試算    '+VERSION;wb.active['H2']=seed
    page=wb.create_sheet('住宅確申寄附検算');page['A1']='確定申告・住宅ローン控除併用';raw=io.BytesIO();wb.save(raw);wb.close()
    with ZipFile(io.BytesIO(raw.getvalue())) as original,ZipFile(book,'w',ZIP_STORED) as target:
        for part in original.namelist():
            data=original.read(part)
            if part=='[Content_Types].xml':
                root_types=ET.fromstring(data)
                for item in root_types:
                    if item.get('PartName')=='/xl/workbook.xml':item.set('ContentType','application/vnd.ms-excel.sheet.macroEnabled.main+xml')
                ET.SubElement(root_types,package.CONTENT_TYPES+'Override',PartName='/xl/vbaProject.bin',ContentType=package.VBA_CONTENT_TYPE)
                data=ET.tostring(root_types)
            elif part=='xl/_rels/workbook.xml.rels':
                links=ET.fromstring(data);ET.SubElement(links,package.RELATIONSHIPS+'Relationship',Id='synthetic-vba',Type=package.VBA_RELATIONSHIP,Target='vbaProject.bin');data=ET.tostring(links)
            target.writestr(part,data)
        target.writestr('xl/vbaProject.bin',bytes.fromhex('D0CF11E0A1B11AE1')+b'synthetic-not-executable'*100)
        target.writestr('padding.bin',random.Random(seed).randbytes(105000))
    exe=bytearray(24000);exe[:2]=b'MZ';struct.pack_into('<I',exe,0x3c,0x80);exe[0x80:0x84]=b'PE\0\0';struct.pack_into('<H',exe,0x80+20,224);struct.pack_into('<H',exe,0x80+24,0x10b);struct.pack_into('<I',exe,0x80+24+96-4,16);exe[-1]=seed;reader.write_bytes(exe)
    signing={'schema':package.SIGNING_SCHEMA,'head_sha':HEAD,'signing_state':'UNSIGNED','availability':'SIGNING_NOT_CONFIGURED','source_workbook_sha256':sha(book),'signed_workbook_sha256':None}
    args=dict(head_sha=HEAD,version=VERSION,accepted_workbook_sha256=sha(book),accepted_reader_sha256=sha(reader),signing_state='UNSIGNED',signing_evidence=signing)
    result=package.package_distribution(book,reader,out,**args)
    return out,args,result


def replacement_hook(path,other):
    real=ZipFile;calls=[]
    def op(source,*args,**kwargs):
        if calls:return real(source,*args,**kwargs)
        # Real physical rename and restoration while parser opens. If source
        # is private captured bytes, the currently selected path cannot supply members.
        stash=path.with_suffix('.stash');incoming=path.with_suffix('.incoming');incoming.write_bytes(other.read_bytes())
        path.replace(stash);incoming.replace(path)
        try:archive=real(source,*args,**kwargs)
        finally:path.unlink();stash.replace(path)
        calls.append(type(source).__name__)
        return archive
    return op,calls


class DistributionArchiveCapture(unittest.TestCase):
    def test_aba_hash_and_members_cannot_come_from_different_physical_archives(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a,args_a,ra=build(root,'A',12);b,args_b,rb=build(root,'B',13)
            self.assertNotEqual(sha(a),sha(b));self.assertNotEqual(ra['workbook_sha256'],rb['workbook_sha256'])
            before=(sha(a),sha(b));op,calls=replacement_hook(a,b)
            with patch.object(package,'ZipFile',side_effect=op):
                with self.assertRaises(ValueError):package.verify_distribution_archive(a,**args_b)
            self.assertEqual(len(calls),1);self.assertEqual((sha(a),sha(b)),before)
            self.assertEqual(package.verify_distribution_archive(a,**args_a),ra)
            self.assertEqual(package.verify_distribution_archive(b,**args_b),rb)

    def test_capture_refuses_observed_replacement_growth_and_initial_invalid_path(self):
        for kind in ('growth','replacement'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as td:
                root=Path(td);a,args,report=build(root,'A',12);b,_,_=build(root,'B',13);actual=ZipFile;events=[]
                def op(source,*argv,**kwargs):
                    if not events:
                        if kind=='growth':
                            with a.open('ab') as file:file.write(b'observed growth')
                        else:b.replace(a)
                        events.append(True)
                    return actual(source,*argv,**kwargs)
                with patch.object(package,'ZipFile',side_effect=op):
                    with self.assertRaisesRegex(ValueError,'DISTRIBUTION_CHANGED_DURING_VERIFICATION'):
                        package.verify_distribution_archive(a,**args)
                self.assertEqual(events,[True])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a,args,report=build(root,'A',12);empty=root/'empty.zip';empty.touch()
            for path in (empty,root/'missing.zip',root):
                with self.assertRaisesRegex(ValueError,'INVALID_DISTRIBUTION_INPUT_OR_DIGEST'):
                    package.verify_distribution_archive(path,**args)
            alias=root/'alias.zip'
            try:alias.symlink_to(a)
            except (OSError,NotImplementedError):return
            with self.assertRaisesRegex(ValueError,'INVALID_DISTRIBUTION_INPUT_OR_DIGEST'):
                package.verify_distribution_archive(alias,**args)

if __name__=='__main__':unittest.main()
