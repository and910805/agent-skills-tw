# Find the right checks for a project

[繁體中文](GUIDE.zh-TW.md) · **English** · [Skill overview](SKILL.md)

Reply in the user's language. Confirm the target directory and which changes to check. In a repository with multiple packages, inspect the root and each affected package separately.

1. Read the project instructions and CI workflows that apply to those directories. Follow the project's choices of working directory, tool versions, environment, and commands.
2. Run [preflight.py](scripts/preflight.py) with Python 3.11 or later. Replace `<skill-dir>` with the directory containing this guide. The first command inspects a single project. Use the second to list candidate checks by directory in a multi-package repository. Both modes read files without installing dependencies or running project commands.

   ```sh
   python "<skill-dir>/scripts/preflight.py" --lang en . --json
   python "<skill-dir>/scripts/preflight.py" --lang en . --depth 3 --json
   ```

   Omit `--json` for an English summary. Choose a depth from 1 to 5. Discovery visits up to 500 directories and skips dot directories, links, and common build outputs. Review warnings at the top level and in each project. A package may inherit a lockfile from a parent directory. Confirm that it belongs to that workspace. To infer the Python test runner, the script can sample imports in the first 20 files matching `tests/test*.py`. It may miss custom test entry points.

3. Each entry in `checks` lists a candidate command and its source. Verify the original configuration, especially Node.js pre- and post-scripts, environment variables, and test targets. If `warnings` mentions conflicting lockfiles, check which package manager CI uses. If no commands appear, read the README, Makefile, or CI workflows and flag anything you still cannot confirm.
4. Stop here if the user asked only for a plan. If they requested verification, check for side effects first, then run the checks relevant to the changes. For a single Rust crate, prefer `-p` to limit the scope. Confirm the intended tests actually ran and record any skips or environment limitations.

Report each command with its working directory, the evidence for choosing it, and its status. Distinguish **not run**, **failed**, and **passed**. A successful run of the discovery script means only that the plan is ready.
