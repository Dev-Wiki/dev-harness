# Resuming a long regression run

[English](long-regression.en.md) | [简体中文](long-regression.md)

Use this when an already selected check spans multiple processes or sessions. Establish its scope, environment, and entry point from the project contract first.

1. Export the selected case IDs from the project runner. Preserve parameter names, whitespace and Unicode exactly. Record the commit, relevant working-tree changes, dependencies, and configuration. Keep the actual command, exit status, and case outcomes for each segment at the project's evidence location.
2. On a pause request, stop the test processes started by this run, including their children. Confirm they exited. Record passed, failed, skipped, and unfinished cases. After interruption, rely only on persisted results.
3. On resumption, collect the target set again and check for changes in inputs and environment. Reuse valid passes and run outstanding, added, invalidated, and previously failed cases. A failure needs a passing rerun of the same case after the repair. When case-level coverage cannot be reconstructed, report the segments completed. Honor gates that explicitly require one uninterrupted run.
4. Reconcile evidence against the final set of case IDs. For example, start with A, B, C. A passed and B failed before the pause. D was added later. If A's evidence is still valid, resume with B, C, D. Report the effective outcome for each of the four cases and identify the retest. Summing segment totals can double-count a case.
5. Preserve required logs and failure evidence before applying project cleanup rules to this run's temporary files. Leave other runs' files and files of unknown ownership in place.
