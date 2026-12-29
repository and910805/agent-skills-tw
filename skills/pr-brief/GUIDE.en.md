# Draft a pull request

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Choose the comparison range before writing for reviewers. Follow the repository's PR template and use the language the user requested.

## Choose the scope

Check `git status --short --branch` and the branches available locally. Use the base the user specified. Otherwise, check `git symbolic-ref --short refs/remotes/origin/HEAD` and the project instructions. If the base is still unclear and the choice would change the draft, ask for clarification.

| Request | Comparison |
|---|---|
| Entire PR | Confirm the common ancestor with `git merge-base <base> HEAD`. Read `git diff <base>...HEAD` for the changes introduced by the branch and `git log --oneline <base>..HEAD` for context. |
| Staged changes | `git diff --cached` |
| All uncommitted changes | Start with `git diff HEAD`. List untracked files separately with `git ls-files --others --exclude-standard` and check each one for relevance. |
| One specific commit | `git show <sha>`. For a merge commit, first choose which parent to compare against. |

If a ref is missing or the branches have no common ancestor, explain the limitation. You can compare branches without switching between them. Exclude uncommitted changes from a full PR draft, even if they look relevant.

## List the changed files

Use [brief.py](scripts/brief.py) to build a local inventory. Replace `<skill-dir>` with the directory containing this guide. Choose one of the following modes. Each covers the entire repository, even when run from a subdirectory.

```sh
python "<skill-dir>/scripts/brief.py" --lang en --repo . --base main --json
python "<skill-dir>/scripts/brief.py" --lang en --repo . --staged
python "<skill-dir>/scripts/brief.py" --lang en --repo . --working
```

Branch mode records the commit SHAs for the merge base and HEAD. Text output shows up to 40 paths by default. JSON includes all paths and rename details. Working tree mode marks untracked files with `?`. The script groups files by path and omits file contents and test results. Report any ambiguity, unresolved merge conflicts, or empty diff before drafting.

## Gather the evidence reviewers need

- Review `--stat` and `--name-status` for the same comparison range. Read related code, configuration, and tests together. Check claims in commit messages against the actual changes.
- Explain which use case changed, how to reproduce it, and how the behavior differs before and after the change. If callers need to adapt or migrate data, identify who is affected and what they need to do. Group large batches of generated files by source.
- Mark a check as passed only if it ran against the selected changes or you can trace a passing CI run to that revision. If the working tree contains extra changes, state which version you tested. A new test file alone provides no evidence that the test passed.
- Keep raw logs, private paths, and credentials out of the description. Cite issue numbers only when you can verify the reference.

Deliver a title that describes the effect, a short explanation of the motivation and behavior change, verification results, and any points that need a reviewer's attention. If the diff is empty, report the scope and result directly. Drafting requires no commit, push, or PR creation.
