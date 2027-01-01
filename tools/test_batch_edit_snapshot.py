"""Synthetic private edit transport: stable captured descriptor, no output clobber."""
import csv
import errno
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import batch_manual_edit as editor
from bulk_salary_only import pack_editor_source

class EditSourceSnapshot(unittest.TestCase):
    def setUp(self):
        t = TemporaryDirectory(prefix="synthetic_edit_capture_")
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.source=self.root/"input.tsv"
        self.out=self.root/"output.tsv"
    def source_bytes(self, insurance=1000000, newline="\n"):
        item={"year":2026,"format":"PDF_TEXT","warnings":[],
              "municipality_hint":{"class":"STANDARD"},
              "fields":{"salary_gross":7000000,"salary_reference":5200000,
                        "social_insurance":insurance,"income_tax_withheld":284300}}
        with io.StringIO(newline="") as stream:
            w=csv.DictWriter(stream,fieldnames=editor.INPUT_COLUMNS,delimiter="\t",lineterminator=newline)
            w.writeheader(); w.writerow({"PAGE":1,"RECIPIENT_NAME_HEX":"",**pack_editor_source(item,2026)})
            return stream.getvalue().encode("ascii")
    def test_normal_wire_and_line_endings(self):
        results=[]
        for i, newline in enumerate(("\n","\r\n","\r")):
            raw=self.source_bytes(newline=newline)
            self.source.write_bytes(raw)
            dst=self.root/f"out-{i}.tsv"
            self.assertEqual(editor.recalculate_file(self.source,dst),1)
            results.append(dst.read_bytes())
            self.assertEqual(self.source.read_bytes(),raw)
        self.assertEqual(results[0],results[1]); self.assertEqual(results[0],results[2])
    def test_equal_size_path_swap_before_descriptor(self):
        raw=self.source_bytes(); other=self.source_bytes(1100000)
        self.assertEqual(len(raw),len(other))
        self.source.write_bytes(raw)
        peer=self.root/"other.tsv"; peer.write_bytes(other)
        original=os.open
        def interpose(path,*args,**kwargs):
            if Path(path)==self.source: os.replace(peer,self.source)
            return original(path,*args,**kwargs)
        with patch.object(os,"open",side_effect=interpose):
            with self.assertRaisesRegex(ValueError,"EDIT_FILES_INVALID"):
                editor.recalculate_file(self.source,self.out)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.source.read_bytes(),other)
    @unittest.skipUnless(os.name=="posix","POSIX symlink/FIFO surrogate")
    def test_symlink_and_fifo_replacement_before_open(self):
        raw=self.source_bytes()
        for kind in ("symlink","fifo"):
            self.source.write_bytes(raw)
            peer=self.root/f"{kind}-peer"
            if kind=="symlink":
                target=self.root/"other"; target.write_bytes(raw); peer.symlink_to(target)
            else: os.mkfifo(peer)
            original=os.open
            def interpose(path,*args,**kwargs):
                if Path(path)==self.source: os.replace(peer,self.source)
                return original(path,*args,**kwargs)
            with patch.object(os,"open",side_effect=interpose):
                with self.assertRaisesRegex(ValueError,"EDIT_FILES_INVALID"):
                    editor.recalculate_file(self.source,self.out)
            self.assertFalse(self.out.exists()); self.source.unlink()
    def test_growth_during_descriptor_read(self):
        self.source.write_bytes(self.source_bytes())
        original=os.fdopen
        class Reading:
            def __init__(self, delegate): self.d=delegate
            def __enter__(self): self.d.__enter__(); return self
            def __exit__(self,*a): return self.d.__exit__(*a)
            def read(self,n):
                with self.source_path.open("ab") as append: append.write(b"x"*(editor.LIMIT_BYTES+1))
                return self.d.read(n)
        def open_wrapper(*args,**kwargs):
            w=Reading(original(*args,**kwargs)); w.source_path=self.source; return w
        with patch.object(os,"fdopen",side_effect=open_wrapper):
            with self.assertRaisesRegex(ValueError,"EDIT_FILES_INVALID"):
                editor.recalculate_file(self.source,self.out)
        self.assertFalse(self.out.exists())
    def test_late_destination_peer_remains(self):
        self.source.write_bytes(self.source_bytes())
        real_fsync=os.fsync
        def interpose(fd):
            real_fsync(fd)
            self.out.write_bytes(b"independent peer")
        with patch.object(os,"fsync",side_effect=interpose):
            with self.assertRaisesRegex(ValueError,"EDIT_FILES_INVALID"):
                editor.recalculate_file(self.source,self.out)
        self.assertEqual(self.out.read_bytes(),b"independent peer")
        self.assertFalse(list(self.root.glob(".furusato_batch_*")))
    @unittest.skipUnless(os.name=="posix","POSIX link surrogate")
    def test_input_and_parent_symlink_loop(self):
        self.source.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError,"^EDIT_FILES_INVALID$"):
            editor.recalculate_file(self.source,self.out)
        self.assertFalse(self.out.exists())
        loop=self.root/"loop"
        loop.symlink_to(loop,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,"^EDIT_FILES_INVALID$"):
            editor.recalculate_file(loop/"input.tsv",self.out)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(os.name=="posix","POSIX link surrogate")
    def test_dangling_output_link_is_not_replaced(self):
        self.source.write_bytes(self.source_bytes())
        self.out.symlink_to(self.root/"not_created")
        with self.assertRaisesRegex(ValueError,"EDIT_FILES_INVALID"):
            editor.recalculate_file(self.source,self.out)
        self.assertTrue(self.out.is_symlink()); self.assertFalse((self.root/"not_created").exists())

if __name__=="__main__":
    unittest.main()
