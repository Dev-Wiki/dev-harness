---
name: dev-harness-docs
description: Organize and maintain project documentation, including current-function catalogs, initial feature inventories, incremental updates, and repeated full reconciliation against implementation evidence. Use for documentation navigation, SSOT, verified-fact updates, and read-only retention reviews of old planning and audit files.
---

# dev-harness-docs

Organize project documentation without inventing a second documentation root or duplicating facts. Preserve project-owned conventions and separate documentation structure from documentation content generation.

## Output Language

- If the user explicitly requests English, write new documents and task-facing reports in natural English.
- Otherwise, use Simplified Chinese for a Chinese repository and for newly initialized documentation whose language is not specified. When refreshing an existing document, follow its primary language and established terminology.
- In Chinese output, write titles, table headings, acceptance or verification statements, navigation text, and final reports in natural Chinese. Preserve paths, commands, code symbols, API or protocol names, product names, necessary abbreviations, and internal enum values.
- When an internal English enum or schema field must be exposed to readers, introduce it with a natural Chinese meaning first, such as `支持状态（SupportStatus）`; use the Chinese meaning in later prose unless exact field matching is required.
- Translate by meaning, not word by word. Edit only text created or updated for the current task; do not opportunistically translate an existing document in full.

## Boundaries

Keep these responsibilities separate:

- Let `dev-harness-context` own root `README.md`, `AGENTS.md`, `ARCHITECTURE.md`, and `HARNESS.md` managed sections.
- Let `dev-harness-planning` own content under `<docs-root>/plan/`, including the active Dashboard, task index, task-scoped details, and milestone task archives. Docs owns only their placement, navigation, link, and repository-wide archive governance.
- Let `dev-harness-git-workflow` own release, CHANGELOG, tag, and commit conventions.
- Let `dev-harness-retro` own explicit retrospective history and promotion candidates in `LESSONS.md`.
- Let `dev-harness-codebase-audit` own content under `<docs-root>/audit/`; Docs owns only its navigation, links, placement, and archive governance.
- Own the documentation root, index, navigation, placement, SSOT, discoverability, and archive rules here.
- Own the verified-fact update discipline: only facts proven by code, configuration, or successful validation may be written; task logs, commit summaries, one-off paths, failed attempts, and personal preferences never enter project documentation.
- Do not generate a full tutorial, API reference, or feature explanation unless the user explicitly requests content authoring. Organize and route those documents instead.

## Select the Operation

Infer the operation from the request:

- **Documentation Audit**: inspect documentation structure, duplicate ownership, orphaned documents, and broken navigation; do not confuse this operation with repository-wide codebase auditing and do not edit files.
- **Initialize**: create the minimum index and documentation rules for a repository without an established documentation system.
- **Organize**: propose and, when authorized, apply a safer information architecture to existing documents.
- **Refresh**: update indexes, navigation, placement rules, and archive links after documents change.
- **Update**: after code or validation changes, sink only verified, reusable project facts into existing documents; produce a minimal add/correct/delete plan with evidence, preserve human-owned prose and structure, and leave unverified items as `待确认` instead of facts.
- **Capability maintenance**: establish or reconcile what the product supports now. Select initial full inventory, incremental sync, or repeated full reconciliation from the request; read [references/capability-maintenance.md](references/capability-maintenance.md). A request to scan implemented functions belongs here, not to Codebase Audit.
- **Release handoff**: when the source version changes or the project records a deployment, use the incremental version check in [capability maintenance](references/capability-maintenance.md#version-handoff). Compare only present-tense version claims in the existing catalog with their respective authorities. Record any missing receipt or conflicting source.
- **Archive**: move completed or superseded documents only after confirming the exact move map and link impact.
- **Retention review**: when asked to clean up old plans or audits, run `python3 <docs-skill-dir>/retention.py <repo> --docs-root <doc-or-docs> --json` for a read-only inventory of ownership, visible Markdown links and recoverability. Use the [archive lifecycle](references/information-architecture.md#retention-preview) to evaluate individual candidates. Route task closure to Planning and cross-run handoff to Audit before considering file removal.

Treat review, explanation, and audit requests as read-only, including questions about whether feature inventory is supported. An explicit request to inventory, reconcile, or update the feature catalog authorizes the corresponding documentation edits. Treat initialize, organize, refresh, update, and archive requests as authorization to edit only the documentation files in scope. Update requires validation evidence for every fact written. Ask before broad file moves, deletions, or replacing an established documentation convention unless that change is already authorized.

## Resolve the Documentation Root

Resolve one documentation root before creating files:

1. Honor a path explicitly named by the user.
2. Prefer the root containing an existing documentation index, governance file, or active plan.
3. If only `doc/` exists, use `doc/`.
4. If only `docs/` exists, use `docs/`.
5. If both exist, determine whether one is generated, vendor-owned, historical, or narrowly scoped. Stop and report ambiguity if both appear project-owned.
6. If neither exists, default to `docs/`.

Never rename an established root or create a second root merely to match a template. Record the resolved value as `<docs-root>` and use it consistently, including `<docs-root>/plan`.

## Read Evidence Progressively

Read repository instructions before proposing changes:

1. Read `AGENTS.md`, root `README.md`, and `ARCHITECTURE.md` when present. Read `LESSONS.md` only when the user explicitly includes retrospective history in scope.
2. Inventory Markdown and documentation-framework files with `rg --files`; exclude generated, dependency, cache, build, and vendor directories.
3. Read the current documentation index and navigation files first.
4. Read representative or directly affected documents next. Do not recursively load a large documentation tree into context.
5. Read [references/information-architecture.md](references/information-architecture.md) when creating navigation, defining SSOT ownership, planning moves, or updating verified facts.

Base every classification on a document's actual audience and purpose. Do not classify by filename alone.

## Design the Structure

Create only directories justified by existing or requested content. Use these common destinations as options, not a mandatory skeleton:

- `product/` for requirements, manuals, roadmaps, and product boundaries
- `arch/` for architecture and design rationale
- `plan/` for active planning indexes, topics, projects, and archives
- `how-to/` for task-oriented procedures
- `reference/` for factual APIs, configuration, schemas, and command references
- `integration/` for third-party platform documentation
- `standards/` for project-owned engineering or interaction rules
- `deployment/` for deployment, operations, backup, and delivery procedures
- `troubleshooting/` for reproducible solved problems
- `archive/` only for material that is no longer actively maintained

Create `<docs-root>/README.md` as the default documentation hub. Use [assets/docs-index.template.md](assets/docs-index.template.md) as a starting point, but adapt its sections to the repository.

Create `<docs-root>/DOCUMENTATION.md` for placement, SSOT, navigation, and archive rules when the project needs a durable maintenance contract. Use [assets/documentation-rules.template.md](assets/documentation-rules.template.md).

Create `nav/` only when the documentation has at least three stable reader or task routes and a single index has become difficult to scan. Use [assets/nav.template.md](assets/nav.template.md) for each justified route. Do not copy another project's route names blindly.

## Govern a Capability Catalog

A Capability Catalog answers **what the product supports now**. Treat it as a conditional product-scope SSOT, not as a mandatory file for every repository.

Require a catalog or an existing document with the same current-function scope when any of these conditions applies:

- current product-function facts are spread across multiple active documents;
- support differs by role, platform, vehicle, firmware, provider, deployment mode, or released version;
- plans, release history, menus, routes, or implementation notes are being used as a proxy for current support;
- the repository cannot reliably answer which independently verifiable product functions are supported now, or how many there are.

Do not split out a catalog when a small project's existing current-scope document already answers those questions clearly. Reuse an equivalent SSOT regardless of filename and link to it instead of creating a duplicate merely to match this contract.

When no such current-function document exists, resolve the path without creating a directory only for the template:

1. If an established product documentation directory exists, use `<docs-root>/product/CAPABILITIES.md`.
2. Otherwise use `<docs-root>/CAPABILITIES.md`.

Use [assets/capabilities.template.md](assets/capabilities.template.md) as the semantic contract while preserving the project's language and local conventions. Lead with user-facing names, purpose, support, limitations, and usage links; keep IDs, implementation details, and verification evidence in expandable details or an equivalent local presentation. Maintain one feature record rather than separate PM and engineering catalogs. Keep support status, applicability, version placement, and verification method separate. Count one stable ID per independently verifiable function item, not per functional area, page, route, API, module, task, or test. Derive summary counts from the feature records whenever they change.

Catalog maintenance connects initial full inventory, per-delivery incremental sync, and repeated full reconciliation. Preserve IDs across reruns; an unchanged rerun must not add duplicate features or renumber them. Follow the coverage, drift, pending, and completion rules in [references/capability-maintenance.md](references/capability-maintenance.md). Do not present a partial inventory as a full reconciliation or claim to have found every possible unknown feature.

Localize headings and prose by meaning instead of translating the English words one by one. For a zh-CN repository, prefer this vocabulary:

| Meaning | Natural zh-CN |
|---|---|
| Current functions | 当前已支持功能 |
| Independently verifiable function item | 可独立验证的功能项 |
| Functional area | 功能分类 |
| Function | 功能说明 |
| Support status | 支持状态 |
| Applicability | 适用范围 |
| Version placement | 版本归属 |
| Verification method | 验证方式 |
| Current development version | 当前开发版本 |
| Authoritative maintenance document | 权威维护文档 |
| Existing current-function document | 已有同类功能说明文档 |

Reserve observability terminology (`可观测性`) for logs, metrics, and distributed traces; do not use it to describe product functions. An English repository may keep natural English headings and prose.

Operation boundaries:

- **Documentation Audit** reports a missing, duplicated, or uncountable current-function authority; it does not create the catalog.
- **Organize** may establish the authoritative document and navigation when the user authorized documentation organization.
- **Update** may add or change only function items backed by current code, configuration, successful tests, runtime validation, or target-environment validation.
- Never infer product support from route, menu, endpoint, file, or test counts alone.
- Put unverified candidates under `Pending confirmation / 待确认`; do not include them in supported totals.

The catalog is authoritative only for current function support. Planning owns future work and task status; CHANGELOG owns released deltas; architecture, implementation, integration, and reference documents own their local detail. Link those authorities from the catalog instead of copying their bodies. Add the selected current-function document to `<docs-root>/README.md` or one justified route index; root `README.md` may contain only a short summary and link.

## Enforce SSOT

Designate exactly one authoritative maintenance document for each changing fact:

- Keep index documents concise: status summary, one-line description, and links.
- Keep topic documents authoritative for cross-task status and decisions.
- Keep implementation, requirement, or reference documents authoritative for their local detail.
- Link to an existing fact instead of restating it in another document.
- Mark superseded or completed documents clearly, link to the current authority, and stop maintaining their body.
- Preserve historical decisions in an archive when they remain useful for audit or rationale.

Do not claim that duplicated prose is synchronized merely because it currently matches.

## Update Verified Facts

After code or validation changes, update existing documents with verified facts only.

Admission gate — a fact qualifies only when it satisfies all of:

- proven by current code, configuration, or a successful validation;
- something future developers will repeatedly need;
- a clear owning document and stable scope.

Excluded by default: task logs, commit summaries, one-off paths, failed attempts, and personal preferences.

Workflow:

1. Read the current diff, design or review artifacts, and validation evidence.
2. Locate the existing SSOT owner (root README, AGENTS, ARCHITECTURE, HARNESS, module docs, or docs index); do not create a second authority to host a fact.
3. Produce a minimal update plan: for every add, correction, or deletion, name the fact and its evidence; no opportunistic full rewrites.
4. Preserve human-authored sections, encoding/BOM, heading levels, line endings, style, and framework metadata; keep the edit surgical.
5. Check links, commands, versions, examples, and duplicates; put unverified items into `待确认` instead of rendering them as facts.
6. Report modified files, how each fact was verified, and the remaining documentation gaps.

Do not re-implement owned boundaries: managed `README.md` / `AGENTS.md` / `ARCHITECTURE.md` / `HARNESS.md` sections are refreshed by `dev-harness-context`, and release / CHANGELOG facts belong to `dev-harness-git-workflow`.
Codebase Audit findings and task results belong to `<docs-root>/audit/`; this Skill may index or archive them but must not rewrite their claims or evidence.

## Apply Changes Safely

Before editing:

1. Capture `git status --short` and preserve unrelated user changes.
2. Produce an explicit proposed map for every create, move, rename, archive, and index update.
3. Identify incoming links to files that would move.
4. Stop for confirmation when the map contains broad moves, removals, generated documentation, or ambiguous ownership.

When editing:

1. Create the minimum missing structure; do not create empty category directories.
2. Update relative links affected by approved moves.
3. Add new documents to the nearest index and ensure the documentation hub reaches them.
4. Add only lightweight documentation links to root `README.md` or `AGENTS.md`; do not copy deep content there.
5. Preserve encoding, line endings, frontmatter, framework-specific metadata, and user-owned prose.
6. Keep existing `doc/` versus `docs/` naming and local language conventions.

## Publish Codebase Audit Navigation

Codebase Audit owns the claims and evidence under `<docs-root>/audit/**`; Docs owns the route that makes those artifacts discoverable.

During **Refresh**, **Organize**, or **Update**:

1. If `<docs-root>/audit/Report.md` exists, or an explicit Audit discoverability handoff identifies that stable target, check whether `<docs-root>/README.md` or one justified route index already links to it.
2. When the link is missing, add one concise, project-style entry such as `Codebase Audit` or `代码库审计`; do not copy finding counts, conclusions, or evidence into the index.
3. Make the update idempotent: preserve an equivalent existing entry and never add duplicate links.
4. Do not modify `audit/Report.md`, `audit/Findings.md`, Audit tasks, results, or private state while performing the navigation refresh.
5. A root `README.md` shortcut is optional when it already reaches the documentation hub.

For a paired new Audit run, perform the Docs navigation update after read-only Audit preflight resolves the stable paths but **before** Audit initializes its snapshot. Modifying the hub during an active Audit run would be workspace drift. If a run is already active, report the exact Docs handoff instead of editing the hub silently.

## Coordinate with Planning

Resolve the same `<docs-root>` before invoking or following `dev-harness-planning`:

- Write the active dashboard to `<docs-root>/plan/Dashboard.md`.
- Keep authoritative active execution packets under `<docs-root>/plan/tasks/` and completed task snapshots under `<docs-root>/plan/archive/<milestone>/`.
- Keep Dashboard as the sole bounded active planning gateway; do not copy archived task bodies or implementation detail back into it.
- Treat an existing `<docs-root>/plan/TaskDetails.md` only as a legacy migration source or a compatibility redirect to Dashboard, never as a second mutable index.
- Planning owns task lifecycle and archive content. Docs validates placement, navigation, and links without rewriting task state or evidence.
- Before a task is ready, Planning identifies the catalog, affected feature IDs or prospective new behavior, and documentation scope. After validation, Docs performs incremental sync; the execution owner records `updated`, `no-impact`, or `not-applicable` with a reason and evidence before completion. A missing or blocked check prevents successful closure. Keep the result in task evidence / the completion record, not as a second feature registry in Dashboard. Runtime integrations must include catalog paths and this check in the frozen scope and acceptance plan before execution; Docs does not expand authorization or rewrite frozen requirements.

## Verify

Run checks proportionate to the change:

```bash
DOCS_ROOT="<resolved-docs-root>"
git status --short
rg --files "$DOCS_ROOT"
rg -n 'TBD|TODO|FIXME|待补|占位' "$DOCS_ROOT"
```

Also verify:

- every new or moved document is reachable from `<docs-root>/README.md` or one justified navigation route;
- every established Capability Catalog is reachable from the documentation hub, uses stable IDs for independently verifiable function items, and keeps current support separate from plans and released deltas;
- initial/full inventories record a baseline and explicit coverage, reconcile all existing IDs, and disclose unchecked scopes; incremental updates record their documentation-impact result before task completion;
- user-facing descriptions explain the benefit, scope, limitations, and entry point; technical evidence remains attached to the same stable feature record;
- every existing `<docs-root>/audit/Report.md` is reachable from the documentation hub or has an explicit pending Docs Refresh handoff;
- every relative Markdown link changed by the task resolves to an existing target or valid anchor;
- only one project-owned documentation root is active;
- index documents do not repeat detailed status or implementation notes;
- archived documents link to the current authority and are not presented as active;
- every fact written by an Update is backed by diff or validation evidence, never by speculation;
- commands and links written by an Update resolve to real targets;
- unverified claims appear only under a `待确认` heading, never as facts;
- no unrelated file was modified.

Treat intentional TODO registers as an explicit exception to the placeholder scan. Report the exception instead of silently deleting valid backlog content.

## Report

Use natural labels that follow the output-language rules above. For Simplified Chinese output, report:

- 执行操作和确定的文档根目录；
- 已读取的证据和项目约定；
- 新建、更新、移动或保持不变的文件；
- 权威事实来源和导航决策；
- 验证命令和结果；
- 尚未解决的歧义、主动推迟的移动、移入`待确认`的未验证内容，或可选的内容编写缺口。
