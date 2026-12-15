# Legacy WebKit stability: diagnostic control (2026-12-07)

Scope: synthetic only; release HOLD. No production loader, browser compatibility gate, or private data change.

Evidence: push run 47836660982, head 52bb6fa6c03d98a129e3f71800577691a3e60730. Each independent memory arm completed 30 synthetic cases (14 exact positive, 16 expected HOLD) and two batch tests with zero external requests. All reported option and served-core verification succeeded. The default 16/2048 MiB arm also passed. Ordinary legacy format and local mobile jobs failed on 26-jpeg-minus and fixture 12 respectively. Earlier reverse-order format study 47816483882 failed in all three arms. Thus the data do not establish a memory cap as a reliable remedy.

PR run 47836671605 also failed in the legacy remote job and one 1.59.1 format job (08-positive-image.png). PR runs use a merge revision; do not conflate their build hashes with the push head.

Next controlled experiment: identical original loader and mobile harness in four independent containers, two quiet and two with the research diagnostic logging bundle (DEBUG=pw:browser, DEBUG_COLORS=0, JSC_dumpOptions=2). Both modes verify the package and the served original core hash. Ordinary acceptance jobs remain mandatory. Neither quiet nor diagnostic outcome alone proves causation or physical-device reliability. Compare all four outcomes, failure phase and resource measurements; a failed read remains a failed test, not an expected HOLD. No production settings are adopted from this experiment.
