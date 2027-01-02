"""Synthetic parser tests: no actual personal documents in git or CI."""
import json
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest
from unittest.mock import patch
from withholding_reader import CODE_MAP,detect_year,extract_codes,extract_labelled,extract_occupancy_year,extract,finish,write_bridge,pdf_page_count
from audit_withholding_reconciliation import progressive_income_tax, reconcile
from bulk_salary_only import evaluate_page, write_batch_bridge, all_page_rows, COLUMNS


def pdf_fixture_library():
    try:
        # Production uses PDFium. Use the separate audit-only library to
        # create fixtures so the parser is tested against independent files.
        import pypdfium2
        import fitz
    except ImportError as exc:
        raise unittest.SkipTest("PDF runtime or independent fixture writer omitted") from exc
    return fitz


class WithholdingTest(unittest.TestCase):
    def test_native_g29_applied_credit_never_uses_partial_or_borrowed_amount(self):
        """Actual synthetic native code boundaries and two no-edit replays."""
        fitz = pdf_fixture_library()
        from batch_manual_edit import INPUT_COLUMNS, recalculate_file
        cases = ("absent", "blank", "unit", "zero", "zero_unit", "negative_zero",
                 "unknown_zero", "unknown", "fused", "duplicate_same",
                 "duplicate_other", "neighbor", "neighbor_n01", "positive",
                 "malformed_group", "low_blank", "low_unknown",
                 "long_sole", "long_before", "long_after", "long_after_far",
                 "long_remarks", "long_samecol_remarks", "long_only_remarks",
                 "long_caption_same_row", "long_caption_colon", "long_caption_parenthesized",
                 "sole_caption")
        malformed = {"negative_zero", "unknown_zero", "unknown", "fused",
                     "duplicate_same", "duplicate_other", "neighbor_n01",
                     "malformed_group", "low_unknown", "long_sole",
                     "long_before", "long_after", "long_after_far"}
        ordinary = {"absent", "blank", "unit", "zero", "zero_unit", "neighbor",
                    "long_remarks", "long_samecol_remarks", "long_only_remarks",
                    "long_caption_same_row", "long_caption_colon", "long_caption_parenthesized",
                    "sole_caption"}
        warning = "UNSUPPORTED_G29_UNPARSED_AMOUNT"
        ordinary_amounts = (("G04",3200000),("G05",2160000),("G06",1350000),
                            ("G08",41300),("G26",310000),("G46",1040000))
        low_amounts = (("G04",5000000),("G05",3560000),("G06",3956000),
                       ("G08",0),("G26",1600000),("G46",680000))
        def add_page(doc, case):
            page = doc.new_page(width=595, height=842)
            def put(x, y, value, size=10):
                page.insert_text((x,y),value,fontsize=size,
                             fontname="japan" if any(ord(c)>127 for c in value) else "helv")
            put(55,60,"令和8年分",12)
            put(245,62,"給与所得の源泉徴収票",11)
            put(50,90,"支払を受ける者",8)
            put(50,120,"氏名",8)
            put(77,120,"E03",7)
            put(110,120,"合成名",10)
            for i,(key,amount) in enumerate(low_amounts if case.startswith("low_") else ordinary_amounts):
                put(50,150+i*25,key,8)
                put(110,150+i*25,str(amount),12)
            if case not in {"absent","fused","long_sole","long_before","long_only_remarks","sole_caption"}:
                put(50,340,"G29",8)
            if case=="long_sole":
                put(50,340,"G29ABC",8)
                put(110,340,"0",12)
            if case=="long_before":
                put(50,340,"G29ABC",8)
                put(105,340,"G29",8)
                put(180,340,"0",12)
            if case=="long_after":
                put(90,340,"G29ABC",8)
                put(180,340,"0",12)
            if case=="long_after_far":
                put(110,340,"0",12)
                put(230,340,"G29ABC",8)
            if case=="sole_caption":
                put(28,340,"摘要",8)
                put(50,340,"G29ABC",8)
                put(110,340,"0",12)
            if case.startswith("long_caption"):
                put(110,340,"0",12)
                put(195,340,{"long_caption_same_row":"摘要","long_caption_colon":"摘要欄：",
                             "long_caption_parenthesized":"（摘要）"}[case],8)
                put(240,340,"G29ABC",8)
            if case in {"long_remarks","long_samecol_remarks","long_only_remarks"}:
                if case!="long_only_remarks":
                    put(110,340,"0",12)
                put(250 if case=="long_remarks" else 50,500,"G29ABC",8)
                put(305 if case=="long_remarks" else 110,500,"0",12)
            if case=="unit": put(110,340,"円")
            if case in {"zero","zero_unit","negative_zero","unknown_zero",
                        "duplicate_same","duplicate_other"}:
                put(110,340,"0",12)
            if case=="zero_unit": put(143,340,"円")
            if case=="negative_zero": put(90,340,"-")
            if case=="unknown_zero": put(90,340,"?")
            if case in {"unknown","low_unknown"}: put(110,340,"X")
            if case=="fused": put(50,340,"G29?",8)
            if case in {"duplicate_same","duplicate_other"}:
                put(50,366,"G29",8)
                put(110,366,"0" if case=="duplicate_same" else "1",12)
            if case in {"neighbor","neighbor_n01"}:
                put(90,340,"G28" if case=="neighbor" else "N01",8)
                put(130,340,"0",12)
            if case=="positive": put(110,340,"10000",12)
            if case=="malformed_group": put(110,340,"1,00",12)
            if case.startswith("low_"):
                put(50,365,"G36",8)
                put(110,365,"300000",12)
                put(50,390,"G35",8)
                put(110,390,"1",12)
            put(50,550,"SYNTHETIC WITHHOLDING FIXTURE - NO PERSONAL DATA",10)
        def read_rows(path):
            with path.open(encoding="utf-8-sig",newline="") as stream:
                return list(csv.DictReader(stream,delimiter="\t"))
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            mixed=root/"mixed.pdf"
            with fitz.open() as doc:
                for case in cases:
                    add_page(doc,case)
                doc.save(mixed)
            for index,case in enumerate(cases,1):
                with self.subTest(stage="extract",case=case):
                    path=root/f"case-{index}.pdf"
                    with fitz.open() as doc:
                        add_page(doc,case)
                        doc.save(path)
                    report=extract(path)
                    fields=report["fields"]
                    self.assertEqual(fields["salary_gross"],5000000 if case.startswith("low_") else 3200000)
                    self.assertEqual(fields["income_tax_withheld"],0 if case.startswith("low_") else 41300)
                    self.assertEqual(fields["social_insurance"],1600000 if case.startswith("low_") else 310000)
                    if case in malformed:
                        self.assertEqual(report["status"],"REQUIRES_REVIEW")
                        self.assertIn(warning,report["warnings"])
                        self.assertNotIn("mortgage_credit",fields)
                    else:
                        self.assertNotIn(warning,report["warnings"])
                        if case in {"zero","zero_unit","low_blank","long_remarks","long_samecol_remarks",
                                    "long_caption_same_row","long_caption_colon","long_caption_parenthesized"}:
                            self.assertEqual(fields["mortgage_credit"],0)
                        elif case=="positive":
                            self.assertEqual(fields["mortgage_credit"],10000)
                        else:
                            self.assertNotIn("mortgage_credit",fields)
                    if case=="low_unknown":
                        self.assertIn("MORTGAGE_APPLIED_CREDIT_MISSING",report["warnings"])
                        self.assertNotIn("MORTGAGE_ZERO_FROM_ZERO_TAXABLE_INCOME",report["warnings"])
                    elif case=="low_blank":
                        self.assertIn("MORTGAGE_ZERO_FROM_ZERO_TAXABLE_INCOME",report["warnings"])
            rows=all_page_rows(mixed,target_year=2026)
            for attempt in range(3):
                self.assertEqual(len(rows),len(cases))
                for row,case in zip(rows,cases,strict=True):
                    with self.subTest(stage=attempt,case=case):
                        self.assertEqual(str(row["REFERENCE_LIMIT"]), "34000" if case in ordinary else "")
                        self.assertEqual(row["STATUS"],"PROVISIONAL" if case in ordinary else "HOLD")
                        if case in malformed:
                            self.assertIn(warning,row["EDIT_WARNINGS"])
                            self.assertEqual(str(row["EDIT_MORTGAGE_CREDIT"]),"")
                        else:
                            self.assertNotIn(warning,row["EDIT_WARNINGS"])
                if attempt<2:
                    source=root/f"edit-{attempt}.tsv"
                    output=root/f"recalc-{attempt}.tsv"
                    with source.open("w",encoding="ascii",newline="") as stream:
                        writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,extrasaction="ignore",
                                              delimiter="\t",lineterminator="\n")
                        writer.writeheader()
                        writer.writerows(rows)
                    recalculate_file(source,output)
                    rows=read_rows(output)

    def test_multiple_pdf_pages_require_explicit_selection_and_review(self):
        # Two different, synthetic taxpayers in one PDF. No private documents.
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/"two-slips.pdf"
            doc=fitz.open()
            for salary in (5000000,7000000):
                page=doc.new_page()
                page.insert_text((40,30),"G04 "+format(salary,","))
                page.insert_text((40,55),"G08 0")
                page.insert_text((40,80),"G26 1,000,000")
                page.insert_text((40,120),"ANONYMOUS SYNTHETIC SAMPLE: EXPLICIT PAGE SELECTION")
            doc.save(str(file))
            doc.close()
            self.assertEqual(pdf_page_count(file),2)
            unselected=extract(file)
            self.assertEqual(unselected["fields"],{})
            self.assertEqual(unselected["status"],"REQUIRES_REVIEW")
            first=extract(file,page_number=1)
            second=extract(file,page_number=2)
            self.assertEqual(first["fields"]["salary_gross"],5000000)
            self.assertEqual(second["fields"]["salary_gross"],7000000)
            self.assertEqual(first["format"],"PDF_PAGE_SELECTED")
            self.assertEqual(second["format"],"PDF_PAGE_SELECTED")
            for result in (first,second):
                self.assertEqual(result["status"],"REQUIRES_REVIEW")
                self.assertIn("MULTIPAGE_SELECTED_PAGE_REVIEW",result["warnings"])
                self.assertNotIn("personal_name",result["fields"])
            for invalid in (0,3,99,-1):
                with self.assertRaises(ValueError):
                    extract(file,page_number=invalid)
            count_output=Path(tmp)/"page-count.txt"
            cli=Path(__file__).resolve().parent/"withholding_reader.py"
            subprocess.run([sys.executable,str(cli),"--input",str(file),
                            "--output",str(count_output),"--page-count"],
                           check=True,capture_output=True,text=True)
            self.assertEqual(count_output.read_text(encoding="ascii").strip(),"2")
            output=Path(tmp)/"selected-result.json"
            bridge=Path(tmp)/"selected-bridge.tsv"
            subprocess.run([sys.executable,str(cli),"--input",str(file),
                            "--output",str(output),"--bridge",str(bridge),
                            "--page","2"],
                           check=True,capture_output=True,text=True)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["fields"]["salary_gross"],7000000)
            self.assertIn("salary_gross"+chr(9)+"7000000",bridge.read_text(encoding="ascii"))
            self.assertNotIn("5000000",bridge.read_text(encoding="ascii"))

    def test_pdf_text_g20_child_count_and_g73_secondary_count_do_not_mix(self):
        """Exercise the actual PDF word-extraction path, not only word tuples."""
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "anonymous-g20-g73.pdf"
            doc = fitz.open()
            for secondary in (False, True):
                page = doc.new_page()
                # Synthetic layout only; no names or real monetary data.
                for x, y, label in (
                    (40, 30, "G04 5,000,000"),
                    (40, 55, "G08 0"),
                    (40, 80, "G26 1,000,000"),
                    (40, 120, "G72"),
                    (105, 120, "G73"),
                    (185, 120, "G20"),
                    (225, 120, "4"),
                    (40, 200, "SYNTHETIC NO PRIVATE DATA SOURCE FIELD TEST"),
                ):
                    page.insert_text((x, y), label, fontsize=10)
                if secondary:
                    page.insert_text((145, 120), "1", fontsize=10)
            doc.save(str(pdf))
            doc.close()
            self.assertEqual(pdf_page_count(pdf), 2)
            # Page 1: blank G73 does not capture the adjacent G20 count.
            blank = extract(pdf, page_number=1)
            self.assertEqual(blank["fields"]["under16_count"], 4)
            self.assertNotIn("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT",
                             blank["warnings"])
            self.assertEqual(blank["status"], "REQUIRES_REVIEW")
            self.assertIn("MULTIPAGE_SELECTED_PAGE_REVIEW", blank["warnings"])
            # Page 2: G73=1 is a separate, unsupported count, not children.
            secondary = extract(pdf, page_number=2)
            self.assertEqual(secondary["fields"]["under16_count"], 4)
            self.assertNotIn("special_relative_subordinate_count",
                             secondary["fields"])
            self.assertIn("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT",
                          secondary["warnings"])
            self.assertEqual(secondary["status"], "REQUIRES_REVIEW")
            bridge = Path(tmp) / "second-page.tsv"
            write_bridge(secondary, bridge)
            payload = bridge.read_text(encoding="ascii")
            self.assertIn("under16_count\t4", payload)
            self.assertIn("STATUS\tREQUIRES_REVIEW", payload)
            self.assertNotIn("special_relative_subordinate_count\t", payload)

    def test_pdf_text_and_blank_selected_page_do_not_mix(self):
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as temp:
            source = Path(temp) / "合成のみ.pdf"
            with fitz.open() as doc:
                page = doc.new_page()
                page.insert_text((40, 30), "G04 7,000,000")
                page.insert_text((40, 55), "G08 0")
                page.insert_text((40, 80), "G26 1,000,000")
                page.insert_text((40, 120), "SYNTHETIC PDF TEXT PAGE")
                doc.new_page()
                doc.save(source)
            with patch("withholding_reader.image_words") as ocr:
                self.assertEqual(pdf_page_count(source), 2)
                self.assertEqual(extract(source)["fields"], {})
                self.assertEqual(extract(source, page_number=1)["fields"]["salary_gross"],
                                 7_000_000)
                blank = extract(source, page_number=2)
                self.assertEqual(blank["format"], "SCAN_OCR_PAGE_SELECTED")
                self.assertEqual(blank["status"], "REQUIRES_REVIEW")
                self.assertEqual(blank["fields"], {})
                self.assertIn("MULTIPAGE_SELECTED_PAGE_REVIEW", blank["warnings"])
                ocr.assert_not_called()

    def test_pdf_image_render_preserves_ocr_scale_and_review(self):
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as temp:
            source = Path(temp) / "synthetic-raster.pdf"
            with fitz.open() as doc:
                page = doc.new_page(width=250, height=175)
                page.insert_text((20, 35), "G04 7,000,000", fontsize=14)
                png = page.get_pixmap().tobytes("png")
                page = doc.new_page(width=250, height=175)
                page.insert_image(page.rect, stream=png)
                doc.delete_page(0)
                doc.save(source)

            def ocr(image, scale):
                self.assertEqual((image.mode, image.size, scale), ("RGB", (500, 350), 2))
                self.assertTrue(any(lo < hi for lo, hi in image.getextrema()))
                return ("令和 8 年分", [(20, 24, 45, 35, "G04"), (50, 24, 109, 35, "7,000,000")])

            with patch("withholding_reader.image_words", side_effect=ocr) as simulated_ocr:
                report = extract(source)
            simulated_ocr.assert_called_once()
            self.assertEqual(report["format"], "SCAN_OCR")
            self.assertEqual(report["fields"], {"salary_gross": 7_000_000})
            self.assertEqual(report["status"], "REQUIRES_REVIEW")
            self.assertIn("OCR_REQUIRES_VERIFICATION", report["warnings"])

    def test_spouse_g43_requires_age_review(self):
        # Synthetic G43/G46 geometry, not an actual taxpayer slip.
        words = [(270,484,281,490,"G43"),(338,482,372,492,"250,000"),
                 (374,500,385,506,"G46"),(438,499,472,509,"630,000")]
        fields, warnings = extract_codes(words)
        self.assertEqual(warnings, [])
        self.assertEqual(fields["spouse_income_reference"],250000)
        self.assertEqual(fields["basic_reference"],630000)
        report = finish(2025,{**fields,"salary_gross":7000000,
            "social_insurance":1000000,"income_tax_withheld":0},"PDF_TEXT")
        self.assertEqual(report["status"],"REQUIRES_REVIEW")
        self.assertIn("SPOUSE_AGE_AND_INCOME_REVIEW",report["warnings"])
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"bridge.tsv"
            write_bridge(report,target)
            data=target.read_text(encoding="utf-8")
            self.assertIn("spouse_income_reference"+chr(9)+"250000",data)
            self.assertIn("STATUS"+chr(9)+"REQUIRES_REVIEW",data)
        absent=finish(2025,{"salary_gross":7000000,
            "social_insurance":1000000,"income_tax_withheld":0},"PDF_TEXT")
        self.assertEqual(absent["status"],"READY_FOR_EXCEL_CROSSCHECK")

    def test_independent_national_tax_marginal_boundaries(self):
        # Year-end income tax: independent marginal slices, no workbook formulas.
        for taxable, expected in (
                (0,0), (1_949_000,97_450), (1_950_000,97_500),
                (1_951_000,97_600), (3_300_000,232_500),
                (6_950_000,962_500), (9_000_000,1_434_000),
                (18_000_000,4_404_000), (40_000_000,13_204_000)):
            self.assertEqual(progressive_income_tax(taxable),expected)
        with self.assertRaises(ValueError):
            progressive_income_tax(-1)

    def test_year_end_source_tax_oracle_does_not_approve_donation_limit(self):
        # Fully synthetic and anonymized, not a user's withholding slip.
        nominal={"salary_reference":3_560_000,
                 "deductions_reference":1_560_000,
                 "income_tax_withheld":104_600}
        for year in (2025,2026):
            matched=reconcile(year,nominal)
            self.assertEqual(matched["source_tax"],"MATCH")
            self.assertEqual(matched["donation_limit"],"NOT_VERIFIED")
        self.assertEqual(reconcile(2025,{**nominal,
            "income_tax_withheld":100_000})["source_tax"],"MISMATCH")
        self.assertEqual(reconcile(2025,{"income_tax_withheld":0})
                         ["source_tax"],"NOT_COMPARABLE")
        self.assertEqual(reconcile(2027,nominal)["reason"],"UNAPPROVED_YEAR")
        self.assertEqual(reconcile("2026",nominal)["reason"],"UNAPPROVED_YEAR")

    def test_independent_source_tax_mortgage_zero_and_missing_credit(self):
        # Distinguish source housing credit 'possible' from 'actually used'.
        zero={"salary_reference":3_560_000,
              "deductions_reference":3_956_000,
              "income_tax_withheld":0,
              "mortgage_possible_credit":300_000}
        self.assertEqual(reconcile(2026,zero)["source_tax"],"MATCH")
        taxable={"salary_reference":3_560_000,
                 "deductions_reference":1_560_000,
                 "income_tax_withheld":0,
                 "mortgage_possible_credit":300_000}
        self.assertEqual(reconcile(2026,taxable)["reason"],
                         "HOUSING_APPLIED_CREDIT_MISSING")
        applied={**taxable,"mortgage_credit":102_500}
        self.assertEqual(reconcile(2026,applied)["source_tax"],"MATCH")
        self.assertEqual(reconcile(2026,{**applied,
            "mortgage_credit":200_000})["reason"],"INVALID_HOUSING_CREDIT")
        self.assertEqual(reconcile(2025,{**taxable,
            "salary_reference":330_000_001})["reason"],
                         "HIGH_INCOME_TAX_SPECIAL_CASE")

    def test_years(self):
        self.assertEqual(detect_year("令和 8 年分 給与所得の源泉徴収票"),2026)
        self.assertEqual(detect_year("令和 7 年分"),2025)
        self.assertIsNone(detect_year("令和 7 年分 令和 8 年分"))

    def test_layered_pdf_income_year_uses_l01_geometry_not_text_order(self):
        # NTA-style embedded PDF layers can put the year digit before
        # the Reiwa era and the L01 label in extracted text. All synthetic.
        header = [
            (77, 51, 85, 56, "L01"),
            (94, 47, 118, 59, "令和"),
            (141, 47, 152, 59, "7"),
            (169, 48, 193, 60, "年分"),
        ]
        self.assertIsNone(detect_year("7\\n令和\\nL01 年分"))
        self.assertEqual(detect_year("7\\n令和\\nL01 年分", header), 2025)
        self.assertIsNone(detect_year("令和 8 年分", header))
        self.assertIsNone(detect_year("令和 7 年分 令和 8 年分", header))
        # The source's housing occupancy year must not be used.
        elsewhere = [(94, 47, 118, 59, "令和"),
                     (141, 47, 152, 59, "7"),
                     (169, 48, 193, 60, "年分")]
        self.assertIsNone(detect_year("7\\n令和", elsewhere))
        new_year = [(x0, y0, x1, y1, "8" if token == "7" else token)
                    for x0, y0, x1, y1, token in header]
        self.assertEqual(detect_year("8\\n令和\\nL01 年分", new_year), 2026)

    def test_five_page_native_pdf_year_and_case_isolation(self):
        """End-to-end PDFium test: five anonymous pages with scrambled headers."""
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as folder:
            source = Path(folder) / "five-anonymous-slips.pdf"
            with fitz.open() as document:
                for index in range(5):
                    page = document.new_page(width=595, height=842)
                    # Same visual L01 pattern as a withholding form, but
                    # deliberately stagger the year glyph vertically so the
                    # PDF text layer does NOT contain "令和 7 年分".
                    page.insert_text((141, 50), "7", fontsize=12)
                    page.insert_text((93, 60), "令和", fontname="japan", fontsize=12)
                    page.insert_text((77, 58), "L01", fontsize=7)
                    page.insert_text((169, 60), "年分", fontname="japan", fontsize=12)
                    page.insert_text((104, 220), "G04", fontsize=7)
                    page.insert_text((178, 220),
                                     format(5_000_000 + index * 100_000, ","),
                                     fontsize=12)
                    page.insert_text((452, 220), "G08", fontsize=7)
                    page.insert_text((533, 220), "0", fontsize=12)
                    page.insert_text((138, 310), "G26", fontsize=7)
                    if index != 3:
                        page.insert_text((215, 310), "1,000,000", fontsize=12)
                    # Native text must exceed the reader's 40-char threshold.
                    page.insert_text((40, 500),
                                     "SYNTHETIC FIVE PAGE SOURCE ANONYMOUS NO PERSONAL DATA",
                                     fontsize=10)
                document.save(source)
            # Verify a real PDF parser takes the geometry fallback path.
            import pypdfium2
            with pypdfium2.PdfDocument(source) as pdf:
                self.assertEqual(len(pdf), 5)
                for index in range(5):
                    text_page = pdf[index].get_textpage()
                    try:
                        self.assertIsNone(detect_year(text_page.get_text_bounded()))
                    finally:
                        text_page.close()

            self.assertEqual(pdf_page_count(source), 5)
            self.assertIsNone(extract(source)["year"])
            for number in range(1, 6):
                result = extract(source, page_number=number)
                self.assertEqual(result["year"], 2025)
                self.assertEqual(result["fields"]["salary_gross"],
                                 5_000_000 + (number - 1) * 100_000)
                self.assertEqual(result["fields"]["income_tax_withheld"], 0)
                self.assertEqual(result["status"], "REQUIRES_REVIEW")
                self.assertIn("MULTIPAGE_SELECTED_PAGE_REVIEW", result["warnings"])
                if number == 4:
                    self.assertEqual(result["fields"]["social_insurance"], 0)
                    self.assertIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",
                                  result["warnings"])
                else:
                    self.assertEqual(result["fields"]["social_insurance"], 1_000_000)
                    self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",
                                     result["warnings"])

            # Invoke the real local CLI on an anonymous native PDF: one
            # human-readable Excel row per source page, never 5 merged people.
            batch = Path(folder) / "five-source-rows.tsv"
            subprocess.run([sys.executable,
                            str(Path(__file__).parent / "withholding_reader.py"),
                            "--input", str(source),
                            "--output", str(batch), "--batch-bridge"],
                           check=True, capture_output=True, text=True)
            records = batch.read_text(encoding="ascii").splitlines()
            self.assertEqual(len(records), 6)
            self.assertEqual(records[0].split("\t"), list(COLUMNS))
            for number in range(1, 6):
                values = records[number].split("\t")
                self.assertEqual(values[0], str(number))
                self.assertEqual(values[1], "2025")
                self.assertEqual(values[2], str(5_000_000 + (number - 1) * 100_000))
                self.assertIn(values[8], ("HOLD", "PROVISIONAL"))

    def test_batch_salary_only_provisional_and_complex_hold(self):
        # No names, no addresses, no outside income: five independent rows.
        simple = {
            "schema": "furusato-withholding-extract/v1",
            "year": 2025, "format": "PDF_PAGE_SELECTED",
            "status": "REQUIRES_REVIEW",
            "warnings": ["MULTIPAGE_SELECTED_PAGE_REVIEW",
                         "INCOMPLETE_OR_UNVERIFIED"],
            "fields": {
                "salary_gross": 5_000_000,
                "salary_reference": 3_560_000,
                "deductions_reference": 1_680_000,
                "income_tax_withheld": 95_900,
                "social_insurance": 1_000_000,
                "basic_reference": 680_000,
            },
        }
        first = evaluate_page(1, simple)
        self.assertEqual(first["STATUS"], "PROVISIONAL")
        self.assertIsInstance(first["REFERENCE_LIMIT"], int)
        self.assertGreater(first["REFERENCE_LIMIT"], 0)
        self.assertEqual(first["REASON"], "SALARY_ONLY_HYPOTHESIS")
        housing = evaluate_page(2, {**simple,
            "fields": {**simple["fields"], "mortgage_credit": 50_000}})
        self.assertEqual(housing["STATUS"], "HOLD")
        self.assertEqual(housing["REFERENCE_LIMIT"], "")
        self.assertEqual(housing["REASON"], "COMPLEX_DEDUCTIONS_SINGLE_ONLY")
        family = evaluate_page(3, {**simple,
            "fields": {**simple["fields"], "special_relative_count": 1}})
        self.assertEqual(family["STATUS"], "HOLD")
        child = evaluate_page(3, {**simple,
            "fields": {**simple["fields"], "under16_count": 1}})
        self.assertEqual(child["STATUS"], "PROVISIONAL")
        self.assertEqual(child["REFERENCE_LIMIT"], first["REFERENCE_LIMIT"])
        wrong_tax = evaluate_page(4, {**simple,
            "fields": {**simple["fields"], "income_tax_withheld": 0}})
        self.assertEqual(wrong_tax["REASON"], "SOURCE_TAX_NOT_RECONCILED")
        bad_year = evaluate_page(5, {**simple, "year": None})
        self.assertEqual(bad_year["STATUS"], "HOLD")
        self.assertEqual(bad_year["REASON"], "YEAR_UNREADABLE")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "private-safe-numeric-only.tsv"
            write_batch_bridge([first, housing, family, wrong_tax, bad_year], path)
            content = path.read_text(encoding="ascii")
            rows = content.splitlines()
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows[0].split("\t"), list(COLUMNS))
            self.assertTrue(rows[1].startswith("1\t2025\t5000000"))
            self.assertEqual(rows[2].split("\t")[7], "")
            self.assertNotIn("private_name", content)

    def test_batch_2025_source_life_premiums_and_low_income_zero(self):
        # Anonymous figures mirroring two supported salary-only shapes.
        life = {
            "year": 2025,
            "warnings": ["MULTIPAGE_SELECTED_PAGE_REVIEW",
                         "INCOMPLETE_OR_UNVERIFIED"],
            "fields": {
                "salary_gross": 8_800_000,
                "salary_reference": 6_850_000,
                "deductions_reference": 2_831_190,
                "income_tax_withheld": 383_900,
                "social_insurance": 2_183_340,
                "basic_reference": 580_000,
                "life_new": 181_991,
                "medical_care": 35_700,
                "life_deduction_reference": 67_850,
            },
        }
        ordinary = evaluate_page(1, life)
        self.assertEqual(ordinary["STATUS"], "PROVISIONAL")
        self.assertGreater(ordinary["REFERENCE_LIMIT"], 0)
        self.assertEqual(ordinary["REASON"], "SALARY_ONLY_HYPOTHESIS")
        mismatch = evaluate_page(2, {**life,
            "fields": {**life["fields"],
                       "life_deduction_reference": 67_851}})
        self.assertEqual(mismatch["STATUS"], "HOLD")
        self.assertEqual(mismatch["REASON"], "LIFE_DEDUCTION_NOT_RECONCILED")
        low = {
            "year": 2025, "warnings": life["warnings"],
            "fields": {
                "salary_gross": 960_000,
                "salary_reference": 310_000,
                "deductions_reference": 1_012_828,
                "income_tax_withheld": 0,
                "social_insurance": 0,
                "basic_reference": 950_000,
                "life_new": 178_343,
                "medical_care": 25_656,
                "life_deduction_reference": 62_828,
            },
        }
        low_result = evaluate_page(3, low)
        self.assertEqual(low_result["STATUS"], "PROVISIONAL")
        self.assertEqual(low_result["REFERENCE_LIMIT"], 0)
        self.assertEqual(low_result["REASON"], "INCOME_LEVY_EXEMPT_SALARY_ONLY")
        low_with_blank_social = evaluate_page(4, {**low,
            "warnings": low["warnings"] + [
                "BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]})
        self.assertEqual(low_with_blank_social["STATUS"], "PROVISIONAL")
        self.assertEqual(low_with_blank_social["REFERENCE_LIMIT"], 0)
        nonexempt_blank = evaluate_page(5, {**life,
            "warnings": life["warnings"] + [
                "BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]})
        self.assertEqual(nonexempt_blank["STATUS"], "HOLD")

    def test_batch_pdf_pages_are_independent_and_errors_are_isolated(self):
        with TemporaryDirectory() as folder:
            pdf = Path(folder) / "anonymous.pdf"
            pdf.write_bytes(b"synthetic disposable; PDF functions mocked")
            base = {"year": 2025, "fields": {}, "warnings": []}
            with patch("withholding_reader.pdf_page_count", return_value=5):
                with patch("withholding_reader.extract",
                           side_effect=[base, base, RuntimeError("PRIVATE SOURCE"),
                                        base, base]):
                    rows = all_page_rows(pdf)
            self.assertEqual(len(rows), 5)
            self.assertEqual([r["PAGE"] for r in rows], [1, 2, 3, 4, 5])
            self.assertEqual(rows[2]["STATUS"], "HOLD")
            self.assertEqual(rows[2]["REASON"], "PAGE_READ_ERROR")
            self.assertNotIn("PRIVATE", str(rows))

    def test_n01_text_requires_a_complete_calendar_date(self):
        for text in ("1回目N01 令和 6", "1回目N01 令和 6 2",
                     "1回目N01 令和 6 2 30", "1回目N01 令和 7年2月29日",
                     "1回目N01 令和 1年4月30日", "1回目N01 令和 0年12月1日",
                     "11回目N01 令和 6年2月29日"):
            with self.subTest(text=text):
                self.assertEqual(extract_occupancy_year(text), {})
        for text,year in (("1回目N01 令和 6年2月29日", 2024),
                          ("１回目 N01 令和 ６ ２ ２９", 2024),
                          ("1回目N01 令和 1年5月1日", 2019)):
            with self.subTest(text=text):
                self.assertEqual(extract_occupancy_year(text), {"mortgage_occupancy_year":year})

    def test_n01_geometry_rejects_impossible_date(self):
        def words(day):
            return [(i*24,420,i*24+13,430,value)
                    for i,value in enumerate(("N01","令和","6","2",day))]
        self.assertEqual(extract_occupancy_year("",words("30")),{})
        self.assertEqual(extract_occupancy_year("",words("29")),{"mortgage_occupancy_year":2024})
        self.assertEqual(extract_occupancy_year("1回目 N01 令和 5",words("29")),{})
        self.assertEqual(extract_occupancy_year("1回目 N01 令和 6",words("29")),{"mortgage_occupancy_year":2024})

    def test_n01_geometry_stays_on_anchor_line_and_does_not_mix_candidates(self):
        values=("N01","令和","6","2","29")
        def points(tokens, drift=0):
            return [(i*24,400+i*drift,i*24+13,410+i*drift,token)
                    for i,token in enumerate(tokens)]
        self.assertEqual(extract_occupancy_year("",points(values,11)),{})
        self.assertEqual(extract_occupancy_year("1回目N01 令和",
                         points(("N01","令和")),with_flags=True),({},[]))
        self.assertEqual(extract_occupancy_year("",points(("N01","令和","6")),
                         with_flags=True),({},["UNSUPPORTED_N01_OCCUPANCY_DATE_INCOMPLETE"]))
        for blank in (("N01","令和","年","月","日"),("N01","令和","G37","5")):
            self.assertEqual(extract_occupancy_year("",points(blank),with_flags=True),({},[]))
        across=("N01","令和","6","年","G37","2","29")
        self.assertEqual(extract_occupancy_year("",points(across),with_flags=True),
                         ({},["UNSUPPORTED_N01_OCCUPANCY_DATE_INCOMPLETE"]))
        self.assertEqual(extract_occupancy_year("",points(values+("1",))),
                         {"mortgage_occupancy_year":2024})
        self.assertEqual(extract_occupancy_year("1回目N01 令和6年2月29日",
                         points(("N01","令和","5"))),{})
        self.assertEqual(extract_occupancy_year("1回目N01 令和6年2月29日",
                         points(("N01","令和","6"))),{"mortgage_occupancy_year":2024})
        self.assertEqual(extract_occupancy_year("",points(("N01","令和","6","X","2","29"))),{})
        self.assertEqual(extract_occupancy_year("",points(("N01","令和","6","年","2","月","29","日"))),
                         {"mortgage_occupancy_year":2024})
        overlap = points(values) + [(74,400,89,410,"3")]
        self.assertEqual(extract_occupancy_year("",overlap),{})

    def test_invalid_native_n01_cannot_be_hidden_by_labelled_year(self):
        from unittest.mock import patch
        fields=("\n令和8年分\n支払金額:7000000\n源泉徴収税額:300000\n"
                "社会保険料等の金額:1000000\n住宅借入金等特別控除の額:278500\n"
                "住宅借入金等特別控除可能額:300000\n住宅借入金等特別控除居住開始年:2024")
        with TemporaryDirectory() as tmp:
            source=Path(tmp)/"synthetic.pdf"
            source.touch()
            for label,warning in (
                ("1回目N01 令和 6年2月30日","UNSUPPORTED_N01_OCCUPANCY_DATE_INVALID"),
                ("1回目N01 令和 6","UNSUPPORTED_N01_OCCUPANCY_DATE_INCOMPLETE"),
                ("1回目N01 令和 5年2月20日","CONFLICT_mortgage_occupancy_year"),
            ):
                with self.subTest(label=label), patch("withholding_reader.document_content",
                        return_value=(label+fields,[],"PDF_TEXT")):
                    result=extract(source)
                    self.assertEqual(result["status"],"REQUIRES_REVIEW")
                    self.assertIn(warning,result["warnings"])
                    self.assertNotIn("mortgage_occupancy_year",result["fields"])
            with patch("withholding_reader.document_content",
                       return_value=("1回目N01 令和 6年2月29日"+fields,[],"PDF_TEXT")):
                result=extract(source)
                self.assertEqual(result["fields"]["mortgage_occupancy_year"],2024)
                self.assertEqual(result["status"],"READY_FOR_EXCEL_CROSSCHECK")

    def test_n01_same_year_date_conflict_cannot_become_a_trusted_year(self):
        first="1回目 N01 令和 5 年 7 月 15 日"
        different="1回目 N01 令和 5 年 7 月 16 日"
        fullwidth_same="１回目 N01 令和 ５ 年 ７ 月 １５ 日"
        def row(label, day, y):
            return [(20+i*21,y,34+i*21,y+6,value)
                    for i,value in enumerate((label,"令和","5","7",day))]
        warn="CONFLICT_mortgage_occupancy_date"
        self.assertEqual(extract_occupancy_year(first+"\n"+different,with_flags=True),
                         ({},[warn]))
        self.assertEqual(extract_occupancy_year(first,row("N01","16",80),with_flags=True),
                         ({},[warn]))
        self.assertEqual(extract_occupancy_year("",row("N01","15",80)+row("N01","16",120),
                                                with_flags=True),({},[warn]))
        self.assertEqual(extract_occupancy_year(first+"\n"+fullwidth_same,row("N01","15",80),
                                                with_flags=True),({"mortgage_occupancy_year":2023},[]))
        self.assertEqual(extract_occupancy_year(first,row("N01","15",80)+row("N02","16",120),
                                                with_flags=True),({"mortgage_occupancy_year":2023},[]))
        fields="\n令和 7年分\n支払金額：5,000,000\n社会保険料等の金額：1,000,000\n源泉徴収税額：0"
        with TemporaryDirectory() as folder:
            source=Path(folder)/"synthetic.pdf"
            source.write_bytes(b"SYNTHETIC MOCK")
            with patch("withholding_reader.document_content",return_value=(
                    first+"\n"+different+fields,[],"PDF_TEXT")):
                report=extract(source)
            self.assertEqual(report["status"],"REQUIRES_REVIEW")
            self.assertIn(warn,report["warnings"])
            self.assertNotIn("mortgage_occupancy_year",report["fields"])
            bridge=Path(folder)/"result.tsv"
            write_bridge(report,bridge)
            self.assertNotIn("mortgage_occupancy_year\t",bridge.read_text(encoding="utf-8"))

    def test_native_pdf_n01_day_conflict_holds_but_repeated_or_n02_passes(self):
        fitz=pdf_fixture_library()
        for second_label,second_day,conflict in (("N01","16",True),("N01","15",False),("N02","16",False)):
            with self.subTest(label=second_label, day=second_day), TemporaryDirectory() as folder:
                source=Path(folder)/"synthetic-occupancy.pdf"
                with fitz.open() as doc:
                    page=doc.new_page()
                    for x,word in ((40,"令和"),(84,"7"),(103,"年分")):
                        page.insert_text((x,26),word,fontname="japan" if not word.isascii() else "helv")
                    for y,value in ((60,"G04 5,000,000"),(85,"G08 0"),(110,"G26 1,000,000")):
                        page.insert_text((40,y),value)
                    for y,label,day in ((160,"N01","15"),(200,second_label,second_day)):
                        for x,word in ((40,label),(62,"令和"),(90,"5"),(108,"7"),(130,day)):
                            page.insert_text((x,y),word,fontsize=9,
                                             fontname="japan" if not word.isascii() else "helv")
                    doc.save(source)
                report=extract(source)
                self.assertEqual(report["format"],"PDF_TEXT")
                self.assertEqual(report["status"],"REQUIRES_REVIEW" if conflict else "READY_FOR_EXCEL_CROSSCHECK")
                self.assertEqual(report["fields"].get("mortgage_occupancy_year"),None if conflict else 2023)

    def test_layered_pdf_mortgage_occupancy_n01_date_geometry(self):
        # The housing date must come from the N01 row, not the L01 title.
        house = [
            (226, 420, 239, 426, "1回目"),
            (242, 420, 253, 426, "N01"),
            (256, 419, 274, 428, "令和"),
            (288, 419, 297, 428, "6"),
            (308, 419, 322, 428, "12"),
            (330, 419, 343, 428, "22"),
        ]
        self.assertEqual(
            extract_occupancy_year("6\\n令和\\nN01", house),
            {"mortgage_occupancy_year": 2024},
        )
        self.assertEqual(extract_occupancy_year("6\\n令和", house[2:]), {})
        # Never choose an arbitrary winner from contradictory evidence.
        self.assertEqual(
            extract_occupancy_year("1回目 N01 令和 5", house), {},
        )

    def test_layered_pdf_blank_social_insurance_is_provisional(self):
        # A genuinely empty G26 box must not block transcription entirely
        # or be silently approved as a confirmed zero.
        words = [
            (77, 51, 85, 56, "L01"), (94, 47, 118, 59, "令和"),
            (141, 47, 152, 59, "7"), (169, 48, 193, 60, "年分"),
            (104, 218, 115, 223, "G04"), (178, 215, 233, 226, "5,000,000"),
            (452, 218, 463, 223, "G08"), (533, 215, 538, 224, "0"),
            (138, 308, 149, 314, "G26"),
        ]
        with TemporaryDirectory() as folder:
            source = Path(folder) / "synthetic-only.pdf"
            source.write_bytes(b"SYNTHETIC FIXTURE; DOCUMENT CONTENT MOCKED")
            with patch("withholding_reader.document_content",
                       return_value=("7\\n令和\\nL01 年分", words, "PDF_TEXT")):
                record = extract(source)
            self.assertEqual(record["year"], 2025)
            self.assertEqual(record["fields"]["social_insurance"], 0)
            self.assertEqual(record["fields"]["salary_gross"], 5_000_000)
            self.assertEqual(record["status"], "REQUIRES_REVIEW")
            self.assertIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",
                          record["warnings"])
            bridge = Path(folder) / "result.tsv"
            write_bridge(record, bridge)
            self.assertIn("YEAR\t2025", bridge.read_text(encoding="utf-8"))
            self.assertIn("social_insurance\t0", bridge.read_text(encoding="utf-8"))
            # A separately printed amount keeps the existing READY behavior.
            with patch("withholding_reader.document_content",
                       return_value=("7\\n令和\\nL01 年分",
                                     words + [(215, 305, 260, 314, "1,000,000")],
                                     "PDF_TEXT")):
                explicit = extract(source)
            self.assertEqual(explicit["fields"]["social_insurance"], 1_000_000)
            self.assertNotIn("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW",
                             explicit["warnings"])
            self.assertEqual(explicit["status"], "READY_FOR_EXCEL_CROSSCHECK")

    def test_native_pdf_fused_g26_never_approves_another_fragment(self):
        fitz = pdf_fixture_library()
        for suffix in ("---", "100", "(100)", "123円", "１，０００円", "1,2X3", ",0O0", "X"):
            with self.subTest(suffix=suffix), TemporaryDirectory() as folder:
                source = Path(folder)/"synthetic.pdf"
                with fitz.open() as doc:
                    page=doc.new_page()
                    page.insert_text((40,26),"令和",fontname="japan")
                    page.insert_text((84,26),"7")
                    page.insert_text((103,26),"年分",fontname="japan")
                    for y,value in ((60,"G04 5,000,000"), (90,"G08 0"),
                                    (120,"G26 1,000,000"), (150,"G26"+suffix)):
                        page.insert_text((40,y),value, fontname="japan" if y==150 and not value.isascii() else "helv")
                    doc.save(source)
                result=extract(source)
                if suffix == "X":
                    self.assertEqual(result["status"],"READY_FOR_EXCEL_CROSSCHECK")
                    self.assertEqual(result["fields"]["social_insurance"],1_000_000)
                else:
                    self.assertEqual(result["status"],"REQUIRES_REVIEW")
                    self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT",result["warnings"])
                    self.assertNotIn("social_insurance",result["fields"])
                    bridge=Path(folder)/"synthetic.tsv"
                    write_bridge(result,bridge)
                    self.assertNotIn("social_insurance\t",bridge.read_text(encoding="utf-8"))

    def test_fused_g26_stops_a_preceding_g_code_from_borrowing_a_number(self):
        words=[(40,60,52,68,"G04"), (78,60,111,68,"G26---"), (127,60,139,68,"800")]
        previous,_=extract_codes(words)
        self.assertEqual(previous["salary_gross"],800)  # OCR path remains unchanged.
        result,_=extract_codes(words, fused_g26_boundary=True)
        self.assertNotIn("salary_gross",result)
        fitz = pdf_fixture_library()
        with TemporaryDirectory() as folder:
            source=Path(folder)/"synthetic-boundary.pdf"
            with fitz.open() as doc:
                page=doc.new_page()
                for x,value in ((40,"G04"),(78,"G26---"),(127,"800")):
                    page.insert_text((x,60),value)
                page.insert_text((40,160),"ONLY A SYNTHETIC NATIVE PDF FIXTURE")
                doc.save(source)
            result=extract(source)
            self.assertEqual(result["format"],"PDF_TEXT")
            self.assertIn("UNSUPPORTED_G26_UNPARSED_AMOUNT",result["warnings"])
            self.assertNotIn("salary_gross",result["fields"])
        for offset,blocked in ((0,True),(30,False)):
            with self.subTest(offset=offset), TemporaryDirectory() as folder:
                source=Path(folder)/"synthetic-mixed-size.pdf"
                with fitz.open() as doc:
                    page=doc.new_page()
                    page.insert_text((40,60),"G08",fontsize=9)
                    page.insert_text((78,60+offset),"G26---",fontsize=20)
                    page.insert_text((160,60),"77",fontsize=9)
                    page.insert_text((40,160),"ONLY A SYNTHETIC NATIVE PDF FIXTURE")
                    doc.save(source)
                result=extract(source)
                self.assertEqual(result["format"],"PDF_TEXT")
                self.assertEqual("income_tax_withheld" not in result["fields"],blocked)
                bridge=Path(folder)/"synthetic.tsv"
                write_bridge(result,bridge)
                self.assertEqual("income_tax_withheld\t77" not in bridge.read_text(encoding="utf-8"),blocked)
                if not blocked:
                    self.assertEqual(result["fields"]["income_tax_withheld"],77)

    def test_native_g08_zero_is_retained_only_without_label_contradiction(self):
        words=[(40,60,55,68,"G04"),(70,60,100,68,"5,000,000"),
               (40,95,55,103,"G26"),(70,95,100,103,"1,000,000")]
        with TemporaryDirectory() as folder:
            source=Path(folder)/"synthetic.pdf"
            source.write_bytes(b"SYNTHETIC MOCK")
            for code,label,hold in (("0","0",False),("0","50",True),
                                    ("50","0",True),("0","?",True),
                                    ("0",None,False),(None,"0",True)):
                with self.subTest(code=code,label=label):
                    g=[(40,135,55,143,"G08")]
                    if code is not None:g.append((70,135,100,143,code))
                    text="令和 7年分"+("\n源泉徴収税額："+label if label is not None else "")
                    with patch("withholding_reader.document_content",return_value=(text,words+g,"PDF_TEXT")):
                        report=extract(source)
                    self.assertEqual(report["status"],"REQUIRES_REVIEW" if hold else "READY_FOR_EXCEL_CROSSCHECK")
                    self.assertEqual(report["fields"].get("income_tax_withheld"),None if hold else int(code))

    def test_g_codes_with_nearby_amounts(self):
        words=[
            (104,218,115,223,"G04"),(178,215,233,226,"5,000,000"),
            (231,209,242,215,"G05"),(289,207,344,218,"3,560,000"),
            (341,209,352,215,"G06"),(398,207,453,218,"3,956,000"),
            (138,308,149,314,"G26"),(215,305,260,314,"1,600,000"),
            (452,218,463,223,"G08"),(533,215,538,224,"0")]
        result,flags=extract_codes(words)
        self.assertEqual(flags,[])
        self.assertEqual(result["salary_gross"],5000000)
        self.assertEqual(result["salary_reference"],3560000)
        self.assertEqual(result["deductions_reference"],3956000)
        self.assertEqual(result["social_insurance"],1600000)
        self.assertEqual(result["income_tax_withheld"],0)

    def test_labelled(self):
        self.assertEqual(extract_labelled("支払金額：5,000,000\n社会保険料等の金額：1,000,000"),
                         {"salary_gross":5000000,"social_insurance":1000000})

    def test_structured_csv_does_not_leak_names(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"input.csv"
            p.write_text("field,value\nyear,2026\nsalary_gross,7000000\nsocial_insurance,1000000\nincome_tax_withheld,0\nname,private\n",encoding="utf-8")
            data=extract(p)
            self.assertEqual(data["status"],"READY_FOR_EXCEL_CROSSCHECK")
            self.assertNotIn("name",data["fields"])
            dest=Path(tmp)/"out.tsv"
            write_bridge(data,dest)
            self.assertNotIn("private",dest.read_text(encoding="utf-8"))
            self.assertFalse(dest.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_year_and_ocr_do_not_auto_approve(self):
        fields={"salary_gross":7000000,"social_insurance":1000000,"income_tax_withheld":0}
        self.assertEqual(finish(2027,fields,"PDF_TEXT")["status"],"REQUIRES_REVIEW")
        self.assertEqual(finish(2026,fields,"IMAGE_OCR")["status"],"REQUIRES_REVIEW")

    def test_noninteger_income_year_cannot_be_rounded_by_excel(self):
        # JSON numbers such as 2025.6 and numeric-looking strings must not
        # become 2026 or 2025 when VBA calls CLng on a provisional bridge.
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.json"
            fields={"salary_gross":5000000,
                    "social_insurance":1000000,"income_tax_withheld":0}
            for invalid_year in (2025.6,2026.0,"2026",True):
                path.write_text(json.dumps({"schema":"furusato-withholding/v1",
                    "year":invalid_year,"fields":fields}),encoding="utf-8")
                report=extract(path)
                self.assertIsNone(report["year"])
                self.assertEqual(report["status"],"REQUIRES_REVIEW")
                self.assertIn("YEAR_NOT_APPROVED",report["warnings"])
                output=Path(tmp)/"bridge.tsv"
                write_bridge(report,output)
                self.assertEqual(output.read_text(encoding="utf-8")
                                 .splitlines()[1],"YEAR\t")
            path.write_text(json.dumps({"schema":"furusato-withholding/v1",
                "year":2026,"fields":fields}),encoding="utf-8")
            correct=extract(path)
            self.assertEqual(correct["year"],2026)
            self.assertEqual(correct["status"],"READY_FOR_EXCEL_CROSSCHECK")

    def test_vba_skips_warning_metadata_for_numeric_import(self):
        code = (Path(__file__).resolve().parents[1] / "vba" / "TaxLawUpdater.bas").read_text(encoding="utf-8")
        # Both the validation and the application loop must skip the
        # nonnumeric WARNINGS metadata before calling CDbl.
        safe_loop = ('If key <> "STATUS" And key <> "YEAR" And key <> "WARNINGS" And _'
                     '\n           key <> "MUNI_CLASS" And key <> "MUNI_NAME_HEX" And _'
                     '\n           key <> "AUTO_STATUS" And key <> "AUTO_SCOPE" And _'
                     '\n           key <> "AUTO_LIMIT" And key <> "AUTO_YEAR" And _'
                     '\n           key <> "AUTO_WARNINGS" Then')
        self.assertEqual(code.count(safe_loop), 1)
        # Checked amounts, not raw metadata, are the sole numeric apply source.
        validation = code.split("Set checkedAmounts = CreateObject(\"Scripting.Dictionary\")", 1)[1].split("Next key", 1)[0]
        self.assertIn("For Each key In fields.Keys", validation)
        self.assertIn(safe_loop, validation)
        self.assertIn("checkedAmounts.Add CStr(key), CheckedSingleBridgeAmount(CStr(fields(key)))", validation)
        apply = code.split("For Each key In checkedAmounts.Keys", 1)[1].split("Next key", 1)[0]
        self.assertIn("value = checkedAmounts(key)", apply)
        self.assertNotIn("fields(", apply)
        self.assertNotIn("CDbl(", apply)
        self.assertNotIn("WARNINGS", apply)
        self.assertIn('extra.Range("B20").Value2 = status', code)
        self.assertIn('extra.Range("B32").Value2 = fields("WARNINGS")', code)
        self.assertIn('Case "spouse_income_reference": extra.Range("B40").Value2 = value', code)
        self.assertIn('ValidateSpouseSource home, extra', code)
        # The unsupported source cannot be accepted by user acknowledgement.
        self.assertIn('InStr(1, CStr(extra.Range("B32").Value2), "UNSUPPORTED_"', code)
        self.assertIn("vbObjectError + 275", code)
        self.assertIn("Public Sub ReviewWithholding()", code)
        self.assertIn('If Trim$(CStr(fields("YEAR"))) <> CStr(year) Then',code)

    def test_provisional_pdf_bridge_contains_only_status_and_warning_codes(self):
        with TemporaryDirectory() as tmp:
            fields={"salary_gross":5000000,"salary_reference":3560000,
                    "deductions_reference":1500000,"social_insurance":1600000,
                    "income_tax_withheld":0,"mortgage_possible_credit":300000,
                    "mortgage_claim_count":1,"mortgage_occupancy_year":2024}
            data=finish(2026,fields,"PDF_TEXT")
            self.assertEqual(data["status"],"REQUIRES_REVIEW")
            self.assertIn("MORTGAGE_APPLIED_CREDIT_MISSING",data["warnings"])
            dest=Path(tmp)/"bridge.tsv"
            write_bridge(data,dest)
            contents=dest.read_text(encoding="utf-8")
            self.assertIn("STATUS\tREQUIRES_REVIEW",contents)
            self.assertIn("WARNINGS\t",contents)
            self.assertIn("mortgage_possible_credit\t300000",contents)
            self.assertNotIn("山田",contents)

    def test_json_schema_and_identifier_rejection(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"input.json"
            p.write_text(json.dumps({"schema":"furusato-withholding/v1",
                "year":2025,"fields":{"salary_gross":7000000,
                "social_insurance":1000000,"income_tax_withheld":0,
                "full_name":"never_export"}}),encoding="utf-8")
            self.assertNotIn("full_name",extract(p)["fields"])

    def test_duplicate_structured_source_fields_fail_closed(self):
        # Entirely synthetic, no client PDF or identifying information in CI.
        with TemporaryDirectory() as tmp:
            for extension, header in ((".csv", "field,value"), (".tsv", "field\tvalue")):
                sep = "," if extension == ".csv" else "\t"
                for repeated in (7000000, 5000000):
                    source=Path(tmp)/("duplicate" + extension)
                    source.write_text(
                        header + "\n" +
                        "year" + sep + "2026\n" +
                        "salary_gross" + sep + "5000000\n" +
                        "salary_gross" + sep + str(repeated) + "\n" +
                        "social_insurance" + sep + "1000000\n" +
                        "income_tax_withheld" + sep + "0\n",encoding="utf-8")
                    with self.assertRaisesRegex(ValueError,"Duplicate structured field"):
                        extract(source)
            # A repeated year may otherwise switch to a different tax master.
            p=Path(tmp)/"duplicate-year.csv"
            p.write_text(
                "field,value\nyear,2025\nyear,2026\nsalary_gross,5000000\n"
                "social_insurance,1000000\nincome_tax_withheld,0\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Duplicate structured field"):
                extract(p)

            # Reject extra CSV columns and malformed row lengths instead of
            # ignoring an unreviewed value or transferring a partial record.
            p=Path(tmp)/"malformed.csv"
            p.write_text("field,value,unknown\nyear,2026,ignored\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Expected exactly field,value"):
                extract(p)
            p.write_text("field,value\nyear,2026,extra\n",encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Malformed structured row"):
                extract(p)

            # The shipped CLI must not emit a VBA bridge on rejected data.
            source=Path(tmp)/"duplicate.csv"
            source.write_text(
                "field,value\nyear,2026\nsalary_gross,5000000\n"
                "salary_gross,7000000\nsocial_insurance,1000000\n"
                "income_tax_withheld,0\n",encoding="utf-8")
            bridge=Path(tmp)/"provisional.tsv"
            output=Path(tmp)/"provisional.json"
            runner=subprocess.run(
                [sys.executable,str(Path(__file__).resolve().parent/
                 "withholding_reader.py"),"--input",str(source),
                 "--output",str(output),"--bridge",str(bridge)],
                capture_output=True,text=True)
            self.assertNotEqual(runner.returncode,0)
            self.assertIn("READ_ERROR_ValueError",runner.stderr)
            self.assertFalse(bridge.exists())
            self.assertFalse(output.exists())

    def test_duplicate_json_object_members_fail_closed(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"duplicate.json"
            cases=(
                '{"schema":"furusato-withholding/v1","year":2025,"year":2026,"fields":{}}',
                '{"schema":"furusato-withholding/v1","year":2026,"fields":'
                '{"salary_gross":5000000,"salary_gross":7000000}}',
                '{"schema":"furusato-withholding/v1","year":2026,"fields":{},'
                '"schema":"furusato-withholding/v1"}',
            )
            for source in cases:
                path.write_text(source,encoding="utf-8")
                with self.assertRaisesRegex(ValueError,"Duplicate JSON member"):
                    extract(path)

    def test_invalid_optional_structured_values_cannot_be_ignored(self):
        # Synthetic tax data only: invalid optional figures must fail closed,
        # not be silently omitted while the three required fields are valid.
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            good={"salary_gross":7000000,"social_insurance":1000000,
                  "income_tax_withheld":0}
            for invalid_field,value in (
                    ("life_deduction_reference","unknown"),
                    ("earthquake_deduction_reference",-1),
                    ("mortgage_credit",True),
                    ("salary_reference",7000000.5)):
                p=root/"input.json"
                p.write_text(json.dumps({"schema":"furusato-withholding/v1",
                    "year":2026,"fields":{**good,invalid_field:value}}),encoding="utf-8")
                parsed=extract(p)
                self.assertEqual(parsed["status"],"REQUIRES_REVIEW")
                self.assertIn("INVALID_STRUCTURED_FIELD",parsed["warnings"])
                self.assertNotIn(invalid_field,parsed["fields"])
                self.assertEqual(parsed["fields"]["salary_gross"],7000000)

            # JSON float year equals 2026 in Python comparisons, but is not
            # a valid integer tax-year attestation.
            p.write_text(json.dumps({"schema":"furusato-withholding/v1",
                "year":2026.0,"fields":good}),encoding="utf-8")
            parsed=extract(p)
            self.assertEqual(parsed["status"],"REQUIRES_REVIEW")
            self.assertIn("YEAR_NOT_APPROVED",parsed["warnings"])

            csv_path=root/"input.csv"
            csv_path.write_text(
                "field,value\nyear,2026\nsalary_gross,7000000\n"
                "social_insurance,1000000\nincome_tax_withheld,0\n"
                "life_deduction_reference,INVALID\n",encoding="utf-8")
            parsed=extract(csv_path)
            self.assertEqual(parsed["status"],"REQUIRES_REVIEW")
            self.assertIn("INVALID_STRUCTURED_FIELD",parsed["warnings"])
            self.assertNotIn("life_deduction_reference",parsed["fields"])
            bridge=root/"bridge.tsv"
            write_bridge(parsed,bridge)
            self.assertIn("STATUS\tREQUIRES_REVIEW",bridge.read_text(encoding="utf-8"))

    def test_invalid_labelled_optional_amount_never_disappears_silently(self):
        # A recognizable optional deduction may be illegible; this must
        # produce HOLD, not an apparently successful salary-only estimate.
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic-labelled.txt"
            base=("令和 8 年分 給与所得の源泉徴収票\n"
                  "支払金額：7,000,000\n"
                  "社会保険料等の金額：1,000,000\n"
                  "源泉徴収税額：0\n")
            for unreadable in ("金額不明","10,000円",""):
                path.write_text(base+
                    "地震保険料の支払額："+unreadable+"\n",encoding="utf-8")
                report=extract(path)
                self.assertEqual(report["status"],"REQUIRES_REVIEW")
                self.assertIn("INVALID_LABELLED_earthquake_paid",report["warnings"])
                self.assertNotIn("earthquake_paid",report["fields"])
                self.assertEqual(report["fields"]["salary_gross"],7000000)
                bridge=Path(tmp)/"bridge.tsv"
                write_bridge(report,bridge)
                content=bridge.read_text(encoding="ascii")
                self.assertIn("STATUS\tREQUIRES_REVIEW",content)
                self.assertNotIn("earthquake_paid\t",content)
            # Identical amounts in a fully numeric document remain eligible.
            path.write_text(base+"地震保険料の支払額：10,000\n",encoding="utf-8")
            report=extract(path)
            self.assertEqual(report["status"],"READY_FOR_EXCEL_CROSSCHECK")
            self.assertEqual(report["fields"]["earthquake_paid"],10000)
            # If a known label becomes illegible after a readable duplicate,
            # no earlier value may be silently retained.
            path.write_text(base+
                "地震保険料の支払額：10,000\n"+
                "地震保険料の支払額：不明\n",encoding="utf-8")
            report=extract(path)
            self.assertEqual(report["status"],"REQUIRES_REVIEW")
            self.assertIn("INVALID_LABELLED_earthquake_paid",report["warnings"])
            self.assertNotIn("earthquake_paid",report["fields"])

    def test_conflicting_labelled_amounts_require_review(self):
        # A plain-text source without G-codes previously selected the last
        # value for a repeated label, which could hide an earlier conflict.
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.txt"
            base=("令和 8 年分 給与所得の源泉徴収票\n"
                  "社会保険料等の金額：1,000,000\n"
                  "源泉徴収税額：0\n")
            path.write_text(base+
                            "支払金額：5,000,000\n"
                            "支払金額：7,000,000\n",encoding="utf-8")
            result=extract(path)
            self.assertEqual(result["status"],"REQUIRES_REVIEW")
            self.assertIn("CONFLICT_salary_gross",result["warnings"])
            self.assertNotIn("salary_gross",result["fields"])
            # Repeated identical data is not itself contradictory.
            path.write_text(base+
                            "支払金額：5,000,000\n"
                            "支払金額：5,000,000\n",encoding="utf-8")
            same=extract(path)
            self.assertEqual(same["status"],"READY_FOR_EXCEL_CROSSCHECK")
            self.assertEqual(same["fields"]["salary_gross"],5000000)
            self.assertNotIn("CONFLICT_salary_gross",same["warnings"])

    def test_verified_mortgage_applied_credit_zero_withholding_is_comparable(self):
        # SYNTHETIC source-only example. A mortgage credit is NOT a blanket
        # reason for withholding-tax reconciliation to fail closed. Its
        # current-year resident-tax / donation effects are separate checks.
        numbers = {
            "salary_gross": 7_000_000,
            "salary_reference": 5_200_000,
            "deductions_reference": 1_600_000,
            "social_insurance": 1_000_000,
            "income_tax_withheld": 0,
            "mortgage_credit": 292_500,
            "mortgage_possible_credit": 350_000,
            "mortgage_claim_count": 1,
            "mortgage_occupancy_year": 2024,
        }
        source = finish(2025, numbers, "PDF_TEXT")
        self.assertEqual(source["status"], "READY_FOR_EXCEL_CROSSCHECK")
        verified = reconcile(2025, source["fields"])
        self.assertEqual(verified["source_tax"], "MATCH")
        self.assertEqual(verified["donation_limit"], "NOT_VERIFIED")
        self.assertEqual(verified["reason"], "YEAR_END_SALARY_TAX_MODEL")
        # The applied credit (G29) cannot be guessed from the possible
        # credit (G36), nor reused as next year's applied credit.
        for missing in ("mortgage_credit", "mortgage_occupancy_year"):
            incomplete = dict(numbers)
            incomplete.pop(missing)
            with self.subTest(missing=missing):
                held = finish(2025, incomplete, "PDF_TEXT")
                self.assertEqual(held["status"], "REQUIRES_REVIEW")
        invalid = finish(2025, {**numbers, "mortgage_credit": 360_000}, "PDF_TEXT")
        self.assertEqual(invalid["status"], "REQUIRES_REVIEW")
        self.assertIn("MORTGAGE_APPLIED_EXCEEDS_POSSIBLE", invalid["warnings"])

    def test_housing_occupancy_and_credit_differ(self):
        self.assertEqual(extract_occupancy_year("控除の額の内訳 1回目N01 令和 6 1 1 1回目G37"),
                         {"mortgage_occupancy_year":2024})
        base={"salary_gross":5000000,"salary_reference":3560000,
              "deductions_reference":3956000,"social_insurance":1600000,
              "income_tax_withheld":0,"mortgage_claim_count":1,
              "mortgage_possible_credit":300000,"mortgage_occupancy_year":2024}
        flagged=finish(2026,base,"PDF_TEXT")
        self.assertEqual(flagged["status"],"READY_FOR_EXCEL_CROSSCHECK")
        self.assertIn("MORTGAGE_ZERO_FROM_ZERO_TAXABLE_INCOME",flagged["warnings"])
        self.assertEqual(flagged["fields"]["mortgage_credit"],0)
        self.assertEqual(flagged["fields"]["mortgage_possible_credit"],300000)
        safe=finish(2026,{**base,"mortgage_credit":50000},"PDF_TEXT")
        self.assertEqual(safe["status"],"READY_FOR_EXCEL_CROSSCHECK")
        too_high=finish(2026,{**base,"mortgage_credit":400000},"PDF_TEXT")
        self.assertIn("MORTGAGE_APPLIED_EXCEEDS_POSSIBLE",too_high["warnings"])
        self.assertEqual(finish(2026,{**base,"mortgage_credit":0,"mortgage_claim_count":2},
                                "PDF_TEXT")["status"],"REQUIRES_REVIEW")
        taxable={**base,"deductions_reference":1100000}
        self.assertIn("MORTGAGE_APPLIED_CREDIT_MISSING",
                      finish(2026,taxable,"PDF_TEXT")["warnings"])

    def test_reiwa8_g72_g73_g74_are_distinct(self):
        # Anonymous coordinates model the 2026 form, not any private document.
        words=[
            (380,265,391,271,"G72"),(395,264,402,271,"1"),
            (408,265,419,271,"G73"),
            (435,265,446,271,"G20"),(451,264,458,271,"2"),
            (33,300,44,305,"G74"),(102,296,138,305,"630,000"),
        ]
        self.assertEqual(CODE_MAP["G72"],"special_relative_count")
        self.assertEqual(CODE_MAP["G20"],"under16_count")
        self.assertNotIn("G73",CODE_MAP)
        self.assertEqual(CODE_MAP["G74"],"special_relative_deduction_reference")
        fields,flags=extract_codes(words)
        self.assertEqual(flags,[])
        self.assertEqual(fields,{
            "special_relative_count":1,
            "under16_count":2,
            "special_relative_deduction_reference":630000,
        })
        source={**fields,"salary_gross":5000000,
                "salary_reference":3560000,"deductions_reference":3956000,
                "social_insurance":1600000,"income_tax_withheld":0}
        report=finish(2026,source,"PDF_TEXT")
        self.assertEqual(report["status"],"REQUIRES_REVIEW")
        self.assertIn("SPECIAL_RELATIVE_REQUIRES_INCOME_DETAILS",report["warnings"])
        self.assertNotIn("SPECIAL_RELATIVE_COUNT_MISSING",report["warnings"])

    def test_2025_under16_and_special_relative_secondary_are_distinct(self):
        # Synthetic count data and anchor coordinates; never private originals.
        words=[
            (408,265,419,271,"G73"),
            (435,265,446,271,"G20"),(451,264,458,271,"4"),
        ]
        fields,flags=extract_codes(words)
        self.assertEqual(fields,{"under16_count":4})
        self.assertEqual(flags,[])
        words.insert(1,(423,264,430,271,"1"))
        fields,flags=extract_codes(words)
        self.assertEqual(fields,{"under16_count":4})
        self.assertIn("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT",flags)
        source={"salary_gross":5000000,
                "social_insurance":800000,"income_tax_withheld":0,**fields}
        report=finish(2025,source,"PDF_TEXT",flags)
        self.assertEqual(report["status"],"REQUIRES_REVIEW")
        self.assertIn("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT",
                      report["warnings"])
        self.assertNotIn("special_relative_subordinate_count",report["fields"])

    def test_special_relative_amount_without_count_requires_review(self):
        source={"salary_gross":5000000,"social_insurance":1000000,
                "income_tax_withheld":0,
                "special_relative_deduction_reference":630000}
        report=finish(2026,source,"PDF_TEXT")
        self.assertEqual(report["status"],"REQUIRES_REVIEW")
        self.assertIn("SPECIAL_RELATIVE_COUNT_MISSING",report["warnings"])
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"bridge.tsv"
            write_bridge(report,dest)
            payload=dest.read_text(encoding="utf-8")
            self.assertIn("special_relative_deduction_reference"+chr(9)+"630000",payload)
            self.assertNotIn("山田",payload)

    def test_four_special_relatives_require_personal_review_not_old_three_person_limit(self):
        values={"salary_gross":7000000,"income_tax_withheld":285800,
                "social_insurance":1000000,
                "special_relative_count":4,
                "special_relative_deduction_reference":1360000}
        report=finish(2026,values,"STRUCTURED_JSON")
        self.assertEqual(report["status"],"REQUIRES_REVIEW")
        self.assertIn("SPECIAL_RELATIVE_REQUIRES_INCOME_DETAILS",report["warnings"])
        self.assertNotIn("SPECIAL_RELATIVE_COUNT_EXCEEDS_UI",report["warnings"])
        values["special_relative_count"]=31
        report=finish(2026,values,"STRUCTURED_JSON")
        self.assertIn("SPECIAL_RELATIVE_COUNT_EXCEEDS_UI",report["warnings"])

    def test_special_relative_vba_bridge_contract(self):
        root=Path(__file__).resolve().parents[1]
        code=(root/"vba"/"TaxLawUpdater.bas").read_text(encoding="utf-8")
        self.assertIn('Case "special_relative_count": extra.Range("B38").Value2 = value',code)
        self.assertIn('Case "special_relative_deduction_reference": extra.Range("B39").Value2 = value',code)
        self.assertIn("Public Function SpecialRelativeTaxDeduction(",code)
        self.assertIn('extra.Range("B38:B40").ClearContents',code)
        self.assertIn('ValidateSpecialRelativeSource home, extra, relatives',code)
        self.assertIn('Public Function SpecialRelativeSourceCheckForTest() As String',code)
        self.assertIn('If actualCount <> sourceCount Then',code)
        self.assertIn('If actualAmount <> sourceAmount Then',code)
        self.assertIn('If statutory <> CDbl(relatives.Cells(row, "E").Value2) Then',code)
        self.assertIn('For row = 4 To 8',code)
        self.assertIn('If Not hasSourceCount And Not hasSourceAmount Then Exit Sub',code)
        self.assertIn('If sourceCount > 0 And Not hasSourceAmount Then',code)
        self.assertNotIn('If sourceCount = 0 Then Exit Sub',code)





class TwoUpLayoutTest(unittest.TestCase):
    """Invented geometry, not real taxpayer slips."""
    def test_independent_two_up_regions_and_explicit_zero(self):
        from two_up_withholding import extract_regions
        def put(items, shift, x, y, text, step=4):
            for i, char in enumerate(text):
                xx = shift+x+i*step
                items.append((xx, y, char, xx-1, xx+1))
        items = []
        expected = ((0, (3210000, 2150000, 1230000, 0)),
                    (418.1, (6540000, 4780000, 1910000, 54321)))
        for shift, values in expected:
            put(items, shift, 104, 19, "令和8年分給与所得の源泉徴収票", 8)
            for x, value in zip((120, 193, 265, 350), values):
                put(items, shift, x, 116, str(value))
            put(items, shift, 299, 324, "750000")
            put(items, shift, 150, 196, "123456")
        items.reverse()  # PDF storage order is not reading order.
        for shift, values in expected:
            year, fields, _, flags = extract_regions(items, shift)
            self.assertEqual(year, 2026)
            self.assertEqual(tuple(fields[k] for k in (
                "salary_gross", "salary_reference", "deductions_reference",
                "income_tax_withheld")), values)
            self.assertEqual(fields["social_insurance"], 123456)
            self.assertEqual(fields["under16_count"], 0)
            self.assertFalse(any(f.startswith("INVALID_") for f in flags))

    def test_two_up_modern_occupancy_strict_cells(self):
        from two_up_withholding import extract_modern_occupancy
        def fixture(shift=0, yy="6", mm="2", dd="29", cls="認", second=""):
            items = []
            def put(x, y, text, step=4):
                for i, char in enumerate(text):
                    xx = shift+x+i*step
                    items.append((xx, y, char, xx-1, xx+1))
            put(132, 273, "居住開始年月", 5)
            put(135, 278, "日(１回目)", 4)
            put(235, 278, "控除区分(1回目)", 3)
            for x, unit in ((188, "年"), (208, "月"), (228, "日")):
                put(x, 270, unit)
            put(184, 278, yy)
            put(203, 278, mm)
            put(223, 278, dd)
            put(284, 278, cls)
            put(188, 293, second)
            return items
        fields = {"mortgage_credit": 25000, "mortgage_claim_count": 1}
        both = fixture(0, yy="5", mm="3", dd="1", cls="住") + fixture(418.1)
        both.reverse()
        self.assertEqual(extract_modern_occupancy(both, 0, 2026, fields),
                         {"mortgage_occupancy_year": 2023})
        self.assertEqual(extract_modern_occupancy(both, 418.1, 2026, fields),
                         {"mortgage_occupancy_year": 2024})
        for kwargs in ({"yy": "4"}, {"yy": "8"}, {"yy": ""},
                       {"mm": "13"}, {"mm": "2", "dd": "30"},
                       {"dd": ""}, {"cls": ""}, {"cls": "認(特)"},
                       {"second": "7"}, {"yy": "66"}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(extract_modern_occupancy(
                    fixture(**kwargs), 0, 2026, fields), {})
        self.assertEqual(extract_modern_occupancy(
            fixture(), 0, 2026, {**fields, "mortgage_claim_count": 2}), {})
        self.assertEqual(extract_modern_occupancy(
            fixture(), 0, 2024, fields), {})
        missing_label = [x for x in fixture() if not 129 <= x[0] < 161]
        self.assertEqual(extract_modern_occupancy(missing_label, 0, 2026, fields), {})

    def test_ambiguous_multiple_titles_fail_closed(self):
        from two_up_withholding import detect, TITLE
        from unittest.mock import Mock
        page = Mock()
        page.get_size.return_value = (595, 842)
        text = Mock()
        text.count_chars.return_value = 100
        text.get_text_bounded.return_value = TITLE * 2
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_MULTIFORM_LAYOUT"):
            detect(page, text)


    def test_two_up_pdf_logical_slots_and_provisional_calculation(self):
        fitz = pdf_fixture_library()
        from recipient_name import decode
        # Independent PDF generator; all text, values and names are fictitious.
        with TemporaryDirectory() as td:
            path = Path(td) / "synthetic-two-up.pdf"
            doc = fitz.open()
            expected = []
            for physical in range(3):
                page = doc.new_page(width=841.89, height=595.28)
                for side, shift in enumerate((0, 418.1)):
                    def put(x, y, text, size=7, font="japan"):
                        page.insert_text((x+shift, y), text, fontsize=size,
                                         fontname=font)
                    put(103.5, 23, "令和　８年分", 13)
                    put(192.2, 23, "給与所得の源泉徴収票", 13)
                    put(106, 98, "支払金額")
                    put(180, 96, "給与所得控除後の金額", 5)
                    # Center glyphs well inside the printed label cells;
                    # PDFium CJK fallback font bounds vary by OS/version.
                    put(257, 98, "所得控除の額の合計額", 6)
                    put(338.7, 100, "源泉徴収税額", 7)
                    put(118.4, 178.7, "社会保険料等の金額", 7)
                    put(268, 322, "基礎控除の額", 3.8)
                    put(63, 259.5, "新生命保険料", 4)
                    put(135, 259.5, "旧生命保険料", 4)
                    put(71, 53, "東京都千代田区", 9)
                    name = ("試験甲", "試験乙", "試験丙", "試験丁", "試験戊", "試験己")[physical*2+side]
                    put(260, 89, name, 11)
                    gross = (3200000, 3600000, 4000000, 4400000,
                             3000000, 3800000)[physical*2+side]
                    # Choose known independent statutory salary values, not
                    # any amount appearing in the actual user's PDF.
                    salary = (2160000, 2440000, 2760000, 3080000,
                              2020000, 2600000)[physical*2+side]
                    social = 310000 + (physical*2+side)*10000
                    total = 1040000 + social
                    taxable = (salary-total)//1000*1000
                    tax = (taxable*5*1021//100000)//100*100
                    values = (gross, salary, total, tax)
                    for x, value in zip((125, 198, 270, 355), values):
                        put(x, 121, str(value), 11, "helv")
                    put(151, 200, str(social), 9, "helv")
                    put(299, 328, "1040000", 9, "helv")
                    # Printed employer-area number is not a checkbox.
                    put(75, 516, "123", 9, "helv")
                    expected.append((name, values))
            doc.save(path)
            doc.close()
            self.assertEqual(pdf_page_count(path), 6)
            self.assertEqual(extract(path)["fields"], {})
            for invalid in (0, 7):
                with self.assertRaises(ValueError):
                    extract(path, page_number=invalid)
            for number, (name, values) in enumerate(expected, 1):
                result = extract(path, page_number=number,
                                 include_recipient_name=True)
                self.assertEqual(result["year"], 2026)
                self.assertEqual(decode(result["recipient_name_hex"]), name)
                self.assertEqual(tuple(result["fields"][k] for k in (
                    "salary_gross", "salary_reference", "deductions_reference",
                    "income_tax_withheld")), values)
                self.assertFalse(any(w.startswith(("INVALID_", "UNSUPPORTED_"))
                                     for w in result["warnings"]), result["warnings"])
                self.assertEqual(result["municipality_hint"]["class"], "STANDARD")
            rows = all_page_rows(path, target_year=2026)
            self.assertEqual([row["PAGE"] for row in rows], list(range(1, 7)))
            self.assertEqual([row["STATUS"] for row in rows], ["PROVISIONAL"]*6)
            self.assertEqual([row["SALARY_GROSS"] for row in rows],
                             [x[1][0] for x in expected])
            self.assertEqual([decode(row["RECIPIENT_NAME_HEX"]) for row in rows],
                             [x[0] for x in expected])
            self.assertTrue(all(type(row["REFERENCE_LIMIT"]) is int for row in rows))
            # Opt-in only on the hosted Windows reader build. Test the exact
            # frozen executable using this independently generated fixture.
            # Never accept a document path from the environment.
            executable = os.environ.get("FURUSATO_TEST_PACKAGED_READER")
            if executable:
                reader = Path(executable).resolve(strict=True)
                self.assertEqual(reader.name, "FurusatoDocumentReader.exe")
                def run(*args):
                    subprocess.run([str(reader), "--input", str(path), *args],
                                   check=True, timeout=120, capture_output=True)
                count_output = Path(td) / "logical-count.txt"
                run("--output", str(count_output), "--page-count")
                self.assertEqual(count_output.read_text(encoding="ascii").strip(), "6")
                bridge = Path(td) / "six-slip-batch.tsv"
                run("--output", str(bridge), "--batch-bridge",
                    "--batch-target-year", "2026")
                with bridge.open(encoding="ascii", newline="") as stream:
                    frozen = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(len(frozen), 6)
                for index, (actual, (name, values)) in enumerate(zip(frozen, expected), 1):
                    self.assertEqual(actual["PAGE"], str(index))
                    self.assertEqual(actual["YEAR"], "2026")
                    self.assertEqual(tuple(int(actual[k]) for k in (
                        "SALARY_GROSS", "SALARY_INCOME", "TOTAL_DEDUCTIONS",
                        "SOURCE_TAX")), values)
                    self.assertEqual(decode(actual["RECIPIENT_NAME_HEX"]), name)
                    self.assertEqual(actual["STATUS"], "PROVISIONAL")
                    self.assertEqual(actual["REFERENCE_LIMIT"], str(rows[index-1]["REFERENCE_LIMIT"]))
                print("PACKAGED_READER_SIX_LOGICAL_SLIPS_PASS")


    def test_two_up_pdf_mixed_deductions_and_hold(self):
        """Six invented slips: independently calculated caps and fail-closed cases."""
        fitz = pdf_fixture_library()
        from recipient_name import decode
        # All amounts and names invented. Expected resident-tax references
        # are fixed, not copied from the production Python result.
        cases = [
            # gross, salary income, social (None=blank), life deduction,
            # new premium, care premium, under16, spouse, spouse income,
            # quake, applied mortgage, claim count, expected cap, reason
            (3240000, 2188000, 301000, 0, 0, 0, 0, 0, None, 0, 0, 0,
             35000, "AUTO_SOURCE_ASSUMPTION"),
            (3680000, 2504000, 332000, 0, 0, 0, 0, 0, None, 0, 25000, 1,
             "", "MORTGAGE_OCCUPANCY_CLASS_REVIEW"),
            (4040000, 2792000, 363000, 75000, 100000, 20000, 1, 0, None, 0, 0, 0,
             47000, "AUTO_SOURCE_ASSUMPTION"),
            (4480000, 3144000, 394000, 0, 0, 0, 0, 380000, 200000, 18000, 0, 0,
             47000, "AUTO_SOURCE_ASSUMPTION"),
            (820000, 80000, None, 0, 0, 0, 0, 0, None, 0, 0, 0,
             0, "AUTO_SOURCE_ASSUMPTION"),
            (3840000, 2632000, 425000, 0, 0, 0, 0, 0, None, 0, 0, 0,
             "", "SOURCE_TAX_NOT_RECONCILED"),
        ]
        names = ("架空甲", "架空乙", "架空丙", "架空丁", "架空戊", "架空己")
        with TemporaryDirectory() as td:
            path = Path(td) / "invented-mixed-two-up.pdf"
            doc = fitz.open()
            expected = []
            for i, case in enumerate(cases):
                (gross, income, social, life, new, care, child, spouse,
                 spouse_income, quake, mortgage, claim, limit, reason) = case
                if i % 2 == 0:
                    page = doc.new_page(width=841.89, height=595.28)
                shift = (i % 2) * 418.1

                def put(x, y, text, size=7, font="japan"):
                    page.insert_text((x+shift, y), str(text), fontsize=size,
                                     fontname=font)

                for x, y, label, size in (
                    (103.5, 23, "令和　８年分", 13),
                    (192.2, 23, "給与所得の源泉徴収票", 13),
                    (106, 98, "支払金額", 7),
                    (180, 96, "給与所得控除後の金額", 5),
                    (257, 98, "所得控除の額の合計額", 6),
                    (338.7, 100, "源泉徴収税額", 7),
                    (118.4, 178.7, "社会保険料等の金額", 7),
                    (268, 322, "基礎控除の額", 3.8),
                    (63, 259.5, "新生命保険料", 4),
                    (135, 259.5, "旧生命保険料", 4),
                    (71, 53, "東京都千代田区", 9),
                    (260, 89, names[i], 11),
                ):
                    put(x, y, label, size)
                total = 1040000 + (social or 0) + life + spouse + quake
                # All positive taxable incomes are in the 5% bracket.
                taxable = max(0, income-total)//1000*1000
                tax = ((taxable//20-mortgage)*1021//100000)*100
                if i == 5:
                    tax += 100  # Deliberate G08 mismatch, not a deduction mismatch.
                for x, value in zip((125, 198, 270, 355),
                                    (gross, income, total, tax)):
                    put(x, 121, value, 11, "helv")
                put(299, 328, 1040000, 9, "helv")
                # This mixed-deduction fixture represents an explicitly
                # printed under-16 entry, not an unlabeled numeral. Supply
                # its visible heading; keep all expected results unchanged.
                if child:
                    page.insert_font(fontname="g20fixture", fontbuffer=fitz.Font("cjk").buffer)
                    for row, piece in enumerate(("１６歳", "未満の", "扶養親", "族の数")):
                        put(309, 134+7*row, piece, 5, "g20fixture")
                optional = (
                    ("social_insurance", 151, 200, social),
                    ("life_deduction_reference", 205, 200, life or None),
                    ("earthquake_deduction_reference", 278, 200, quake or None),
                    ("mortgage_credit", 345, 200, mortgage or None),
                    ("life_new", 100, 267, new or None),
                    ("medical_care", 238, 267, care or None),
                    ("under16_count", 313, 169, child or None),
                    ("spouse_deduction_reference", 99, 169, spouse or None),
                    ("spouse_income_reference", 226, 328, spouse_income),
                    ("mortgage_claim_count", 120, 282, claim or None),
                )
                fields = {"salary_gross": gross, "salary_reference": income,
                          "deductions_reference": total, "income_tax_withheld": tax,
                          "basic_reference": 1040000,
                          "social_insurance": social or 0, "under16_count": child}
                for key, x, y, value in optional:
                    if value is not None:
                        put(x, y, value, 8, "helv")
                        fields[key] = value
                expected.append((fields, limit, reason))
            doc.save(path)
            doc.close()
            self.assertEqual(pdf_page_count(path), 6)
            rows = all_page_rows(path, target_year=2026)
            self.assertEqual(len(rows), 6)
            for i, (fields, limit, reason) in enumerate(expected, 1):
                with self.subTest(slot=i):
                    result = extract(path, page_number=i, include_recipient_name=True)
                    self.assertEqual(result["fields"], fields)
                    self.assertEqual(decode(result["recipient_name_hex"]), names[i-1])
                    row = rows[i-1]
                    self.assertEqual(row["PAGE"], i)
                    self.assertEqual(row["REFERENCE_LIMIT"], limit)
                    self.assertEqual(row["REASON"], reason)
                    self.assertEqual(row["STATUS"], "HOLD" if limit == "" else "PROVISIONAL")
                    self.assertEqual(reconcile(2026, fields)["source_tax"],
                                     "MISMATCH" if i == 6 else "MATCH")
                    if limit == "":
                        self.assertEqual(row["R_RESIDENT_LEVY"], "")
                        self.assertEqual(row["FILING_LIMIT"], "")
            executable = os.environ.get("FURUSATO_TEST_PACKAGED_READER")
            if executable:
                reader = Path(executable).resolve(strict=True)
                self.assertEqual(reader.name, "FurusatoDocumentReader.exe")
                bridge = Path(td) / "mixed-batch.tsv"
                subprocess.run([str(reader), "--input", str(path), "--output",
                                str(bridge), "--batch-bridge", "--batch-target-year", "2026"],
                               check=True, timeout=120, capture_output=True)
                with bridge.open(encoding="ascii", newline="") as stream:
                    frozen = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(len(frozen), 6)
                for actual, expected_row in zip(frozen, rows):
                    self.assertEqual(actual, {key: str(value) for key, value in expected_row.items()})
                print("PACKAGED_READER_MIXED_DEDUCTIONS_AND_HOLD_PASS")
            # Same independently generated fictional fixture, only its
            # second slot gains a valid, abbreviated modern occupancy row.
            # Keep the original missing-date HOLD test above intact.
            corrected = Path(td) / "invented-mixed-with-occupancy.pdf"
            updated = fitz.open(path)
            page = updated[0]
            # Embed the synthetic occupancy labels instead of depending on
            # the host's substituted Japanese Base14/CID font metrics.
            # This is a fixture-generation change, not a reader tolerance.
            page.insert_font(fontname="occ", fontbuffer=fitz.Font("cjk").buffer)
            for x, y, value, size, font in (
                (130, 275, "居住開始年月", 4.5, "occ"),
                (135, 280, "日(１回目)", 3.5, "occ"),
                (233, 280, "控除区分(1回目)", 3.5, "occ"),
                (186, 272, "年", 4, "occ"),
                (206, 272, "月", 4, "occ"),
                (226, 272, "日", 4, "occ"),
                (185, 281, "6", 8, "helv"),
                (200, 281, "11", 8, "helv"),
                (220, 281, "15", 8, "helv"),
                (281, 280, "認", 7, "occ"),
            ):
                page.insert_text((418.1+x, y), value, fontsize=size, fontname=font)
            updated.subset_fonts()
            updated.save(corrected)
            updated.close()
            result = extract(corrected, page_number=2)
            if result["fields"].get("mortgage_occupancy_year") != 2024:
                # Diagnostic only for this locally generated fictional PDF.
                # Never log text or values from a user-supplied document.
                import pypdfium2 as pdfium
                from two_up_withholding import detect, glyphs, region
                pdf = pdfium.PdfDocument(str(corrected))
                pg = pdf[0]
                tp = pg.get_textpage()
                try:
                    shift = detect(pg, tp)[1]
                    items = glyphs(tp, pg.get_size()[1])
                    boxes = ((113,276,134,284), (129,270,161,276),
                             (130,276,162,281), (231,276,268,282),
                             (178,268,197,273), (197,268,217,273),
                             (217,268,234,273), (162,274,197,283),
                             (197,274,217,283), (217,274,234,283),
                             (269,273,301,283), (162,289,234,298),
                             (269,288,301,298), (335,289,409,298))
                    print("SYNTHETIC_OCCUPANCY_CELLS",
                          [region(items, shift, box) for box in boxes])
                finally:
                    tp.close()
                    pg.close()
                    pdf.close()
            self.assertEqual(result["fields"].get("mortgage_occupancy_year"), 2024,
                             result["warnings"])
            fixed = all_page_rows(corrected, target_year=2026)
            self.assertEqual(fixed[1]["STATUS"], "PROVISIONAL", fixed[1]["REASON"])
            self.assertEqual(fixed[1]["REASON"], "AUTO_ONE_STOP_HOUSING")
            self.assertEqual(fixed[1]["REFERENCE_LIMIT"], 42000)
            self.assertEqual(fixed[1]["EDIT_MORTGAGE_OCCUPANCY_YEAR"], 2024)
            self.assertEqual(fixed[:1]+fixed[2:], rows[:1]+rows[2:])
            if executable:
                bridge = Path(td) / "mixed-batch-occupancy.tsv"
                subprocess.run([str(reader), "--input", str(corrected), "--output",
                                str(bridge), "--batch-bridge", "--batch-target-year", "2026"],
                               check=True, timeout=120, capture_output=True)
                with bridge.open(encoding="ascii", newline="") as stream:
                    frozen = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(frozen[1], {k: str(v) for k, v in fixed[1].items()})
                print("PACKAGED_READER_ABBREVIATED_OCCUPANCY_PASS")


def load_tests(loader, tests, pattern):
    # workbook.yml runs this file directly. Native discovery already finds
    # test_native_personal_relief.py, so append it only for explicit runs.
    if pattern is None:
        from test_bridge_numeric_contract import BridgeNumericContract
        tests.addTests(loader.loadTestsFromTestCase(BridgeNumericContract))
        from test_housing_g08_source_replay import HousingSourceTaxReplay
        tests.addTests(loader.loadTestsFromTestCase(HousingSourceTaxReplay))
        from test_report_year_binding import ReportYearBinding
        tests.addTests(loader.loadTestsFromTestCase(ReportYearBinding))
        from test_native_g13_amount_integrity import NativeSpouseAmountIntegrity
        from test_native_g43_amount_integrity import NativeSpouseIncomeIntegrity
        from test_native_g32_amount_integrity import NativeMedicalPremiumIntegrity
        tests.addTests(loader.loadTestsFromTestCase(NativeSpouseAmountIntegrity))
        from test_native_g13_label_conflict import NativeG13LabelConflict
        tests.addTests(loader.loadTestsFromTestCase(NativeG13LabelConflict))
        from test_native_label_only_g13 import NativeLabelOnlyG13
        tests.addTests(loader.loadTestsFromTestCase(NativeLabelOnlyG13))
        from test_native_life_g30_label import NativeLifeG30LabelConflict
        tests.addTests(loader.loadTestsFromTestCase(NativeLifeG30LabelConflict))
        from test_native_life_g31_g34_labels import NativeLifeG31G34Labels
        tests.addTests(loader.loadTestsFromTestCase(NativeLifeG31G34Labels))
        from test_native_basic_reimport import NativeBasicReimport
        tests.addTests(loader.loadTestsFromTestCase(NativeBasicReimport))
        tests.addTests(loader.loadTestsFromTestCase(NativeSpouseIncomeIntegrity))
        tests.addTests(loader.loadTestsFromTestCase(NativeMedicalPremiumIntegrity))
        from test_native_quake_amount_integrity import NativeQuakeAmountIntegrity
        tests.addTests(loader.loadTestsFromTestCase(NativeQuakeAmountIntegrity))
        from test_native_g29_edit_replay import G29Replay
        tests.addTests(loader.loadTestsFromTestCase(G29Replay))
        from test_audit_withholding_snapshot import AuditSnapshot
        tests.addTests(loader.loadTestsFromTestCase(AuditSnapshot))
        from test_native_l01_year import NativeL01SourceYear
        tests.addTests(loader.loadTestsFromTestCase(NativeL01SourceYear))
        from test_native_personal_relief import NativePersonalReliefMarks
        from test_native_g26_included import NativeG26Included
        from test_native_withholding_remarks import NativeWithholdingRemarks
        from test_native_font_profile import NativeFontProfile
        from test_terminal_single_spread import TerminalSingleSpread
        tests.addTests(loader.loadTestsFromTestCase(NativePersonalReliefMarks))
        tests.addTests(loader.loadTestsFromTestCase(NativeG26Included))
        tests.addTests(loader.loadTestsFromTestCase(NativeWithholdingRemarks))
        tests.addTests(loader.loadTestsFromTestCase(NativeFontProfile))
        tests.addTests(loader.loadTestsFromTestCase(TerminalSingleSpread))
        from test_batch_pdf_snapshot import BatchPdfSnapshotTests
        tests.addTests(loader.loadTestsFromTestCase(BatchPdfSnapshotTests))
        from test_vba_single_import_limit_preflight import Tests as SingleImportLimitPreflightTests
        tests.addTests(loader.loadTestsFromTestCase(SingleImportLimitPreflightTests))
        from test_vba_single_amount_bridge import AmountBridgeTests
        tests.addTests(loader.loadTestsFromTestCase(AmountBridgeTests))
        from test_vba_single_warning_bridge import WarningBridgeTests
        tests.addTests(loader.loadTestsFromTestCase(WarningBridgeTests))
        from test_two_up_spouse_flag import PrintedSpouseFlag
        from test_two_up_spouse_mark_boundary import SpouseMarkPhysicalBoundary
        tests.addTests(loader.loadTestsFromTestCase(PrintedSpouseFlag))
        tests.addTests(loader.loadTestsFromTestCase(SpouseMarkPhysicalBoundary))
    return tests


if __name__=="__main__":
    unittest.main(verbosity=2)
