# Operator guide

Run commands from the checkout root with the Python environment from the README active. Keep the Compose stack on loopback. Use the complete incident UUID from **Copy JSON** or the Repair view. Substitute that UUID for INCIDENT below.

## Optional Codex proposal

On a freshly diagnosed run, before using **Validate repair**, use a signed-in [Codex CLI](https://developers.openai.com/codex/noninteractive/).

```sh
python -m scripts.remediate INCIDENT --codex
```

The operator reconstructs the expected facts and checks that the local fixture reproduces the issue. It sends the four normalized facts and a case-specific repair instruction to Codex in an empty temporary directory. Only use this option if sending those synthetic facts to the configured model is acceptable. The CLI uses its own account settings and may incur usage. The subprocess receives a restricted set of environment variables, read-only sandbox mode, an output schema and a 120-second timeout. Use a trusted CLI profile with unnecessary integrations disabled.

The proposal is a replacement and supporting citation numbers. The API independently tests a known-safe candidate and compares both the replacement and citations. A different proposal is refused even if it might otherwise work. No model text becomes a shell command or SQL query. A matching submission records origin **supplied**. This distinguishes the ingestion channel without claiming independent model provenance. Refresh the dashboard after the command. If Codex is unavailable, use **Validate repair** for the local path.

## Read-only draft preview

After inspecting a verified patch, select **Approve for draft** and confirm. The default command performs GET requests only.

```sh
python -m scripts.remediate INCIDENT
```

The operator rechecks the evidence and reviewed digest, reruns local controls, reads the main branch revision from Navaneeth-007/TraceRoot-AI and compares the relevant GitHub file contents at that revision with the local sources. Schema edits require an existing PostgreSQL proof. The command displays the destination, base revision, branch, diff and an approval token. A changed base or mismatched source requires another preview. The token binds the review to the plan. It is not an authentication credential.

## Publish only with explicit authorization

An operator with permission for this exact draft may supply a fine-grained GitHub token restricted to this repository through the terminal environment variable TRACEROOT_GITHUB_TOKEN. Contents and pull request write permissions are needed. Do not put this token in browser storage, a checked-in file, the Compose service or a shell command saved in history.

```sh
python -m scripts.remediate INCIDENT --publish REVIEW_TOKEN
```

Use the reviewed token printed by the preview. This command creates a Git tree, a commit, a new branch named traceroot/INCIDENT and a [draft pull request](https://docs.github.com/en/rest/pulls/pulls#create-a-pull-request). It cannot update an existing branch. If GitHub fails after branch creation, inspect the branch and existing PRs before any retry. The flow has no automatic delete, merge or deployment. Clear the environment variable when finished.

The schema proposal is a separate offline Alembic revision for the example orders service. The other proposals change deliberately broken fixture settings. Review these as demonstration diffs. Merging a change to an intentionally failing case would change the baseline and its expected tests. Transfer any real fix through a separate service owner's review.
