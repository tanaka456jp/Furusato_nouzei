"""Offline, fail-closed CI contract tests for the pre-reader operator gate."""
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

class GateContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (ROOT / ".github/workflows/workbook.yml").read_text(encoding="utf-8")
        cls.gate = (ROOT / "tools/pc1_reader_operator_gate.ps1").read_text(encoding="utf-8-sig")
        cls.release = (ROOT / "tools/release_readiness.py").read_text(encoding="utf-8")

    def test_exact_branch_dispatch_does_not_depend_on_mobile_boolean(self):
        # Manual dispatch on the selected development branch must queue PC1.
        self.assertIn('workflow_dispatch:', self.workflow)
        self.assertNotIn('inputs.excel', self.workflow)
        self.assertNotIn('      excel:\n', self.workflow.split('permissions:', 1)[0])
        self.assertIn(
            "github.event_name == 'workflow_dispatch' &&\n"
            "       github.ref == 'refs/heads/fix/excel-2026-salary-nta-20261107'",
            self.workflow)
        self.assertIn(
            "'${{ github.ref }}' -ceq 'refs/heads/fix/excel-2026-salary-nta-20261107'",
            self.workflow)
    def test_pr9_manual_review_requires_owner_exact_branch_and_matching_open_pr(self):
        branch = "feature/excel-simulation-ux-20261215"
        job = self.workflow.split("\n  excel:", 1)[1].split("\n  ready_to_use_review:", 1)[0]
        self.assertIn(
            "github.event_name == 'workflow_dispatch' &&\n"
            "       github.repository == 'tanaka456jp/Furusato_nouzei' &&\n"
            "       github.actor == 'tanaka456jp' &&\n"
            f"       github.ref == 'refs/heads/{branch}'", job)
        apex = job.split("Apex One operator confirmation gate (reader EXE not started)", 1)[1].split(
            "Notify PC1 operator and require fresh pre-EXE readiness acknowledgment", 1)[0]
        for token in (f"-ceq 'refs/heads/{branch}'", "-ceq 'tanaka456jp/Furusato_nouzei'",
                      "-ceq 'tanaka456jp'", "-ceq 'workflow_dispatch'", "-ceq 'PC1-Furusato-Excel'"):
            self.assertIn(token, apex)
        self.assertIn(
            f"}} elseif ($env:GITHUB_REF -ceq 'refs/heads/{branch}') {{\n"
            f"    $branch = '{branch}'\n    $prNumber = 9", self.gate)
        self.assertIn("$null -eq $branch -or $prNumber -lt 1 -or", self.gate)
        self.assertIn("$pr.state -cne 'open'", self.gate)
        self.assertIn("$pr.head.ref -cne $branch", self.gate)
        self.assertIn("$pr.head.sha -cne $SourceHead", self.gate)
        self.assertIn("$pr.head.repo.full_name -cne $repo", self.gate)
        self.assertNotIn("GITHUB_REF -like", self.gate)
        package = self.workflow.split("\n  ready_to_use_review:", 1)[1]
        # PR9 may assemble a candidate, but only under the exact owner dispatch.
        expected = (
            "        if: >-\n"
            "          github.event_name == 'workflow_dispatch' &&\n"
            "          github.repository == 'tanaka456jp/Furusato_nouzei' &&\n"
            f"          github.ref == 'refs/heads/{branch}' &&\n"
            "          github.actor == 'tanaka456jp'\n"
        )
        for name in (
            "Download PC1 display acceptance",
            "Download PC1 Excel PDF export acceptance",
            "Assemble and verify scoped Excel release candidate",
            "Verify the extracted release bundle on Windows",
            "Upload scoped release candidate and anonymous checksums",
        ):
            self.assertEqual(package.count("- name: " + name + "\n" + expected), 1)
        self.assertEqual(package.count(branch), 5)
        self.assertNotIn("releases: write", package)
        self.assertNotIn("contents: write", package)
        self.assertIn("Furusato_ReadyToUse_REVIEW_HOLD_", package)

    def test_pr9_scoped_candidate_requires_compile_signing_same_owner_dispatch(self):
        branch = "feature/excel-simulation-ux-20261215"
        step = self.workflow.split(
            "Compile the source project and select a verified VBA signing route", 1
        )[1].split("Independent PC1 source-only full Excel acceptance (HOLD)", 1)[0]
        expected = (
            "github.event_name == 'workflow_dispatch' &&\n"
            "           github.repository == 'tanaka456jp/Furusato_nouzei' &&\n"
            "           github.actor == 'tanaka456jp' &&\n"
            f"           github.ref == 'refs/heads/{branch}'"
        )
        self.assertEqual(step.count(expected), 1)
        self.assertIn("$env:RUNNER_NAME -cne 'PC1-Furusato-Excel'", step)
        for receipt in ("compile_source.json", "compile_final.json",
                        "release_runner.json", "release_signing.json"):
            self.assertIn(receipt, step)
        self.assertIn('github.event.pull_request.number == 5', step)
        self.assertIn('verify_vbe_compile.ps1', step)
        self.assertIn('try_release_excel_signature.ps1', step)

    def test_saved_pdf_import_control_gate_precedes_final_publication(self):
        setup = (ROOT / "tools/setup.ps1").read_text(encoding="utf-8-sig")
        guard = setup.split("# Read-only, macros-disabled reopen of the SAVED bytes.", 1)[1]
        self.assertIn("$workbook = $excel.Workbooks.Open($tempBook, 0, $true)", guard)
        self.assertIn("if ($buttonName -ceq 'ImportWithholding')", guard)
        self.assertIn("$savedButton.Characters().Text -ceq '源泉票を取込'", guard)
        self.assertIn("[bool]$savedButton.Visible", guard)
        self.assertIn(".Range('B3')", guard)
        self.assertIn("SAVED_PDF_IMPORT_CONTROL_VISIBLE_AND_BOUND_PASS", guard)

    def test_excel_total_budget_includes_operator_and_staged_push(self):
        # Run 45042760144 exhausted the old 40-minute limit after
        # the Excel tax suite passed, while mandatory VBAUpdater staging
        # was still active. Consent must NEVER be removed to save time.
        block = self.workflow.split("\n  excel:", 1)[1].split("\n  ready_to_use_review:", 1)[0]
        self.assertEqual(block.count("    timeout-minutes: 1530"), 1)
        self.assertNotIn("    timeout-minutes: 40", block)
        self.assertLess(block.index("Notify PC1 operator and require fresh pre-EXE readiness acknowledgment"),
                        block.index("VBAUpdater staged project-push (mandatory acceptance)"))
        self.assertLess(block.index("Complete Excel functional and tax update acceptance"),
                        block.index("VBAUpdater staged project-push (mandatory acceptance)"))

    def test_notice_strictly_before_exe(self):
        check = "- name: Apex One operator confirmation gate (reader EXE not started)"
        notice = "- name: Notify PC1 operator and require fresh pre-EXE readiness acknowledgment"
        execute = "- name: Complete Excel functional and tax update acceptance"
        self.assertEqual(self.workflow.count(notice), 1)
        self.assertLess(self.workflow.index(check), self.workflow.index(notice))
        self.assertLess(self.workflow.index(notice), self.workflow.index(execute))
        self.assertIn("Notify PC1 operator and require fresh pre-EXE readiness acknowledgment", self.release)

    def test_owner_freshness_head_and_timeout(self):
        for phrase in (
            "GITHUB_EVENT_NAME -cne 'workflow_dispatch'",
            "GITHUB_SHA -cne $SourceHead",
            "RUNNER_NAME -cne 'PC1-Furusato-Excel'",
            "GITHUB_ACTOR -cne $owner",
            "Assert-PRHead", "Post-Notice $message",
            "[long]$comment.id -gt $afterId",
            "$comment.user.login -ceq $owner",
            "$comment.author_association -ceq 'OWNER'",
            "([string]$comment.body).Trim() -ceq $command",
            "AddHours(24)", "Start-Sleep -Seconds 30",
            "PC1_OPERATOR_READY_TIMEOUT_NO_EXE_EXECUTION_RELEASE_HOLD",
        ):
            self.assertIn(phrase, self.gate)
        for unsafe in ("Set-MpPreference", "Unblock-File", "DisableRealtimeMonitoring"):
            self.assertNotIn(unsafe, self.gate)

    def test_github_403_falls_back_to_explicit_local_pc1_ack(self):
        # A denied PR comment must neither be misreported as a sent
        # notification nor automatically pass the EXE release gate.
        self.assertIn("catch {", self.gate)
        self.assertIn("PC1_GITHUB_PR_COMMENT_REJECTED_USING_LOCAL_OPERATOR_DIALOG", self.gate)
        self.assertIn("[Environment]::UserInteractive", self.gate)
        self.assertIn("$currentSession -eq 0", self.gate)
        self.assertIn("PC1_OPERATOR_DIALOG_UNAVAILABLE_NO_EXE_EXECUTION_RELEASE_HOLD", self.gate)
        self.assertIn("New-Object -ComObject WScript.Shell", self.gate)
        self.assertIn("$shell.Popup($caption, 86400, $title, 308)", self.gate)
        self.assertIn("$answer -ne 6", self.gate)
        self.assertIn("$answer -eq -1", self.gate)
        self.assertIn("PC1_LOCAL_OPERATOR_DIALOG_WAITING", self.gate)
        self.assertIn("timeout_seconds=86400", self.gate)
        self.assertEqual(self.gate.count("AddHours(24)"), 1)
        self.assertEqual(self.gate.count("Assert-OperatorWindow\n"), 4)
        self.assertIn("[DateTime]::UtcNow -ge $deadline", self.gate)
        self.assertIn("PC1_OPERATOR_EXCEL_BUSY_RELEASE_HOLD", self.gate)
        self.assertIn("PC1_OPERATOR_EXCEL_BUSY_RELEASE_HOLD", self.workflow)
        self.assertIn("PC1_GITHUB_PR_COMMENT_HTTP_STATUS", self.gate)
        self.assertIn("FinalReleaseComObject($shell)", self.gate)
        self.assertNotIn("MessageBox]::Show", self.gate)
        self.assertIn("PC1_OPERATOR_DECLINED_NO_EXE_EXECUTION_RELEASE_HOLD", self.gate)
        self.assertIn("Start-Sleep -Seconds 30", self.gate)
        self.assertIn("Assert-PRHead", self.gate)

    def test_unsigned_internal_bundle_is_reachable_only_after_owner_manual_dispatch(self):
        # PR runs stop before the reader EXE; the exact owner dispatch is
        # the only route to an accepted unsigned internal evaluation bundle.
        block = self.workflow.split("\n  ready_to_use_review:", 1)[1]
        self.assertIn("needs: [static, windows_compat, excel, document_reader]", block)
        expected = (
            "        if: >-\n"
            "          github.event_name == 'workflow_dispatch' &&\n"
            "          github.ref == 'refs/heads/fix/excel-2026-salary-nta-20261107' &&\n"
            "          github.actor == 'tanaka456jp'\n"
        )
        for name in (
            "Assemble unsigned internal-use evaluation bundle (NOT a release)",
            "Upload clearly labeled unsigned internal-use candidate",
        ):
            self.assertEqual(block.count("- name: " + name + "\n" + expected), 1)
        self.assertIn("UNSIGNED_PRIVATE_INTERNAL_EVALUATION", block)
        self.assertIn("$out.release_decision -cne 'HOLD'", block)
        self.assertNotIn("github.event.pull_request.number == 5", block)
        self.assertIn("Furusato_ReadyToUse_CANDIDATE_", block)

    def test_token_scope(self):
        block = self.workflow.split("\n  excel:", 1)[1].split("\n  ready_to_use_review:", 1)[0]
        self.assertIn("      issues: write", block)
        self.assertIn("      pull-requests: read", block)
        self.assertIn("GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}", block)
        self.assertIn("pc1_reader_operator_gate.ps1", block)

if __name__ == "__main__":
    unittest.main(verbosity=2)
