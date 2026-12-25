# V4 optional proposal — off-column ownership is insufficient
Do not silently apply. This review-only increment is **not** part of the independently pinned V3 reader or existing root integration.

Exact input V3 reader 1a233825ae7525bf5c0f214769200b77e5c0d1a9 / focused test b94477b0e298b491e9c1272f2d54ca66827293c4. Proposed target reader 9d1287c6278584489af9dbc1b047fbe165267100, test a3d3343bad0ff942ac9cbd0cb34925b311cea5c7. Proposal NATIVE_UNASSIGNED_COUNT_V4_PROPOSAL.patch SHA256 d5e6042c7558ed9b90f614d66fb7404f81226e47b26a0d584e4f4bd0b036337c passes git apply --check against V3.

Actual synthetic native PDFium reproduction (DISLOCATED.log): same six independent scalar rows have label x64, value x128. On next plausible row a visible bare count 1人, with no G20, causes V3 HOLD when no label. Explicit neighboring G21 and N18 at x64 cause normal 7000. But moving those sources to a distinct label column (x30/x18), or using G99 x2, retains 7000: the previous generic 125pt amount span can reach the orphan number. This does not prove the figure really is G20, nor prove it is unrelated: assignment is ambiguous and should not be inferred solely from distance.

V4 narrower exemption only: a visible unique code owner must share the label column of at least one of the matching source-witnessed value strips. Existing scale-derived tolerance is reused. A regular owner and a slight glyph-coordinate offset remain normal; a dislocated code is an input-review question, not assigned count. Genuine atypically laid-out figures may conservatively HOLD; no universal template or source authenticity is asserted; unrelated neighboring words at a different value lane remain out of scope.

Additional native synthetic test on this exact source geometry checks G21/N18/E12 at x64, G21 slight x68, and wide off-column G21 x30/N18 x18/G99 x2. Final log V4_FINAL_TEST.log. No changes to tax arithmetic/normal G20-labeled behavior; no PC1/2 or actual slips; no GitHub write. Formal adoption requires independent review with representative layout controls.

Final focused V4 run: 7/7 PASS (49 fictional cases/pages), measured 60.824s. Broad/GitHub/release/independent review of V4 remains unverified.
