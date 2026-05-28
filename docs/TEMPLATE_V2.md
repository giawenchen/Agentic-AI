# Arena Rule Template Cloner (v2) — Product Guide

This document explains the tool **end-to-end**: what it is, what it solves, how you use it daily, and what the underlying concepts mean. “Canvas” and “Node” are included as runtime context, but they are not the product’s core value by themselves.

## What this tool does (in one sentence)

It lets you clone a reference **Rule Group + its Rules** into a reusable **template**, then **batch-create** many new groups by changing only a few identifiers (e.g. policy code / group name) while copying everything else exactly.

## The problem it solves

Arena configs are repetitive:
- Many Rule Groups share the same structure (Conditions, Expressions, Actions, branches)
- Only a small set of identifiers change from one group to another
- Manual copy/paste is slow and error-prone

This tool turns that into:
1) Import once as a template → 2) Choose what changes → 3) Batch-generate.

## Quick start

Run:

```bash
./run_template.sh
```

You will:
1) Confirm **Owner email** (locked for the session)
2) Choose **TARGET Canvas** + **TARGET Node** (creation destination)
3) Use the main menu to create/import templates or batch-create from templates

## Workflow diagram (end-to-end)

```mermaid
flowchart TD
  A[Start: ./run_template.sh] --> B[Resolve Owner email (locked for session)]
  B --> C[Pick TARGET Canvas]
  C --> D[Pick TARGET Node (CanvasNodeCode)]
  D --> E{Main menu}

  E -->|Use existing template| F[Pick template]
  F --> G[Pick batch variables]
  G --> H[Enter batch rows]
  H --> I[Render each row: clone + apply variables + inject Owner]
  I --> J[Validate with checkExpression]
  J --> K[Create via API on TARGET: saveRuleGroup + saveRule×N]
  K --> E

  E -->|Create new template| L[Pick SOURCE Canvas]
  L --> M[Pick SOURCE Node]
  M --> N[List Rule Groups]
  N --> O[Pick one Rule Group]
  O --> P[List Rules in group]
  P --> Q[Select rules to include]
  Q --> R[Name + save template]
  R --> S{After saving}
  S -->|Batch with this template| G
  S -->|Batch with another template| F
  S -->|Back| E

  E -->|Change TARGET Canvas/Node| C
  E -->|Exit| Z[Done]
```

## The two workflows you will use

### Workflow A — Use an existing template to batch-create

1. Main menu → **Use existing template**
2. Pick a template
3. Pick batch variables (defaults to `policy_code` + `group_name`)
4. Enter batch rows (one row = one new Rule Group to create)
5. Confirm and create

### Workflow B — Create a new template (import) then batch-create

1. Main menu → **Create new template**
2. Pick **SOURCE Canvas** + **SOURCE Node** (read-only import source)
3. Pick a Rule Group
4. Select which rules to include (all rules, or only a subset)
5. Name and save the template
6. Choose whether to batch-create with this template immediately

## Mental model (the product in 4 concepts)

### 1) Template

A template is a saved snapshot of:
- one Rule Group
- N Rules under that group
with platform-generated IDs stripped out.

Templates can represent any composition:
- 1 Group + 3 Rules
- 1 Group + 2 Rules
- 1 Group + N Rules

### 2) Variables (what you change)

Variables are the only fields you edit per batch row. Everything else is cloned.

Two variable types:
- **global_replace**: replace a token everywhere (typically policy code substring inside FeatureCode/RuleName)
- **path**: set one exact field (e.g. `rule_group.RuleGroupName`, `rules[0].ConditionList[2].Value`)

### 3) Render (build one instance)

For each batch row, the tool:
- copies the template
- applies variables
- normalizes the payload (IDs removed, owner injected, etc.)

### 4) Execute (create in Arena)

Using Playwright with your logged-in cookies, the tool calls:
- `saveRuleGroup` (create the group)
- `saveRule` × N (create the rules)

## Runtime context (where creation happens)

### Owner email (always the logged-in user)

Owner is NOT cloned from the template.
- resolved once at session start
- applied to Rule Group, Rules, and Action branches

Cache: `~/.arena_rule_cloner/session.json`

### TARGET Canvas (CanvasID)

- CanvasID = URL param `activeCanvasID` (a long number)
- This decides which Canvas receives the new groups/rules

### TARGET Node (CanvasNodeCode)

- Node code = URL param `activeProcessID` (e.g. `machine_filter`, `sentence_filter`, `sentence`)
- This is passed as API `CanvasNodeCode`
- This decides which node’s Rule Group list you’re creating under

## Batch input format

Batch rows are pipe-separated, following the order of selected variables.

Example for variables `policy_code | group_name`:

```
f760c891 | Shallow Engagement_Physical Absence
852ea79f | Shallow Engagement_Minimal or Aimless Movement
```

Empty line finishes input.

## Common failure modes & fixes

### “feature[...] not found”

Your template’s FeatureCode naming does not exist in the TARGET Canvas/Node.
- The tool can map some common patterns (e.g. `room_spam_policy_detected_count_*` vs `room_policy_detected_count_*`)
- It also runs `checkExpression` to validate conditions before creating

Fix by importing a template that matches the destination node type, or ensure the target Canvas/node has the relevant policy features.

### Created under the wrong node

Re-check TARGET Node selection: URL must contain the correct `activeProcessID`, and the tool must show the chosen TARGET Node in the main menu.

## File layout (for maintainers)

```
arena_template.py                      # entrypoint (recommended)
run_template.sh                        # launcher
docs/TEMPLATE_V2.md                    # this doc

templates/v2/
  registry.json                        # template registry
  template_1_shallow.json              # built-in Template #1

src/arena_rule_cloner/
  template_workflow.py                 # CLI workflow
  flex_template.py                     # template IO + rendering
  canvas_context.py                    # Canvas/Node selection
  canvas_template_import.py            # import from SOURCE Canvas/Node
  session_context.py                   # owner email detection/lock
  arena_api.py                         # API calls (save/query/check)
  policy_features.py                   # feature naming alignment helpers
```

## Legacy

- `run_autofill.sh`: legacy fixed Shallow workflow (Template #1 shortcut)
- `run_template.sh`: recommended, supports multi-template and any rule count
