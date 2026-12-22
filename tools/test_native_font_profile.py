"""Keep missing-CJK regressions deterministic in an isolated test process.

Only synthetic reader tests are run here. Never reconfigure the parent
PDFium instance, install fonts, read operating-system font directories,
or change the production reader's font environment.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import ctypes
import os
import subprocess
import sys
import unittest


# These methods deliberately produce a missing-font negative-control PDF.
# The positive fixtures embed their independent fixture writer's CJK font.
NEGATIVE_TESTS = (
    "test_native_g26_included.NativeG26Included."
    "test_deliberately_unembedded_inner_on_inverted_row_cannot_become_ready",
    "test_native_g26_included.NativeG26Included."
    "test_two_up_lower_label_loss_cannot_adopt_the_unqualified_total",
    "test_native_g26_included.NativeG26Included."
    "test_two_up_qualified_amount_remains_held_across_its_source_cell",
    "test_native_g26_included.NativeG26Included."
    "check_missing_lower_origin_half_open_edges",
    "test_native_withholding_remarks.NativeWithholdingRemarks."
    "test_unembedded_separate_character_objects_do_not_clear_an_exception",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_single_owned_missing_sign_cannot_become_an_unsigned_number",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_single_other_owned_row_or_next_code_cannot_veto_the_target",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_spread_only_affected_slip_and_amount_are_unavailable",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_spread_leading_edge_in_missing_font_profile",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_owned_digit_baseline_can_differ_from_the_label_or_center_region",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_sign_origin_below_cell_is_not_proof_that_its_ink_is_outside",
    "test_native_amount_unavailable.NativeMissingAmountGlyph."
    "test_form_scale_changes_possible_ink_not_the_other_slip",
)


def run_isolated():
    import pypdfium2._library_scope as scope
    import pypdfium2.raw as raw
    import pypdfium2.internal as internal

    with TemporaryDirectory(prefix="furusato-test-empty-fonts-") as empty:
        if list(Path(empty).iterdir()):
            raise RuntimeError("TEST_FONT_DIRECTORY_NOT_EMPTY")
        # PDFium's native configuration applies to this worker only. Do
        # not change fontconfig or the Python interpreter used by the parent.
        scope.destroy_lib()
        paths = (ctypes.c_char_p * 2)(os.fsencode(empty), None)
        config = raw.FPDF_LIBRARY_CONFIG(
            version=2,
            m_pUserFontPaths=ctypes.cast(
                paths, dict(raw.FPDF_LIBRARY_CONFIG._fields_)["m_pUserFontPaths"]
            ),
            m_pIsolate=None,
            m_v8EmbedderSlot=0,
        )
        raw.FPDF_InitLibraryWithConfig(config)
        # PDFium 5.13 uses a mutable flag; 5.15.2 moved the flag to
        # internal.bases as a Python bool. Restore only this test child's
        # library lifecycle flag after the native configuration call.
        from pypdfium2.internal import bases
        flag = bases.LIBRARY_AVAILABLE
        if type(flag) is bool:
            bases.LIBRARY_AVAILABLE = True
        else:
            flag.value = True
        import fitz
        import pypdfium2

        # Prove the negative profile really loses a nonembedded glyph, and
        # that a positive embedded twin retains it, before reporting PASS.
        for is_embedded in (False, True):
            with fitz.open() as doc:
                page = doc.new_page()
                font = "japan"
                if is_embedded:
                    font = "FixtureCJK"
                    page.insert_font(fontname=font, fontbuffer=fitz.Font("cjk").buffer)
                page.insert_text((40, 40), "内", fontsize=7, fontname=font)
                data = doc.tobytes()
            with pypdfium2.PdfDocument(data) as pdf:
                page = pdf[0]
                try:
                    text_page = page.get_textpage()
                    try:
                        actual = text_page.get_text_range()
                    finally:
                        text_page.close()
                finally:
                    page.close()
            if ("内" in actual) != is_embedded:
                raise RuntimeError("MISSING_CJK_PROFILE_NOT_ESTABLISHED")

        suite = unittest.defaultTestLoader.loadTestsFromNames(NEGATIVE_TESTS)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if result.testsRun != len(NEGATIVE_TESTS) or result.skipped or not result.wasSuccessful():
            return 1
        from test_native_personal_relief_unavailable import run_negative_controls
        if run_negative_controls() != 62:
            return 1
        from test_native_form_frontiers import run_current_font_matrix
        if not run_current_font_matrix():
            return 1
        print("MISSING_CJK_VETO_PROFILE_PASS")
        return 0


class NativeFontProfile(unittest.TestCase):
    def test_nonembedded_cjk_loss_cannot_become_ready(self):
        proc = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--worker"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True, text=True, timeout=180, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-6000:])
        self.assertIn("MISSING_CJK_VETO_PROFILE_PASS", proc.stdout)


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        raise SystemExit(run_isolated())
    unittest.main()
