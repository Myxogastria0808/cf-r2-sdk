# Dependency updates and releases

Dependency updates are merged automatically. When the version in `Cargo.toml` changes, a release is prepared automatically and published after approval.

## Flow

1. [Renovate](../renovate.json) opens a pull request for an update.
2. The [`test` workflow](workflows/test.yaml) runs `guard`, then `test` and the [Git hooks](#git-hooks).
3. Renovate merges the pull request if all of them pass. This includes major updates.
4. On `main`, they run again. If the version in `Cargo.toml` is not on crates.io yet, the [`release` workflow](workflows/release.yaml) waits for them and shows the difference to the published version in its run summary.
5. A maintainer checks the difference and approves the `crates-io` deployment in that run. Discord gets a message with the link when the approval is due. The workflow then publishes to crates.io and creates the GitHub release.

## When updates are merged

| Update                                             | Waits for                | Merged on | Release prepared   |
| -------------------------------------------------- | ------------------------ | --------- | ------------------ |
| Only `Cargo.lock` changes                          | 7 days after publication | Saturday  | No                 |
| Requirement in `[dependencies]` changes            | 7 days after publication | Saturday  | Yes, patch version |
| Major update of `aws-sdk-s3`                       | 7 days after publication | Saturday  | Yes, major version |
| Security fix of a direct dependency                | Nothing                  | Any day   | Yes, patch version |
| Weekly refresh of `Cargo.lock` (transitive crates) | 7 days after publication | Saturday  | No                 |

- Updates of `Cargo.lock` alone are not released, because users of a library do not use its `Cargo.lock`.
- A major update of `aws-sdk-s3` is a breaking change of this crate, because its types are part of the public API (`Operator::new` and `OperationError`).

## Updates of `flake.lock`

The [`flake-update` workflow](workflows/flake-update.yaml) runs `nix flake update` every Wednesday, separately from Renovate. It pushes the update to the branch `flake-update`, runs the `test` workflow there, and pushes the commit to `main` only if the tests pass. There is no pull request and no release. If it fails, `main` stays as it is and the next run tries again.

The 7 day wait does not apply here: the inputs are updated to their latest commits.

## What `guard` rejects

[`guard.py`](scripts/guard.py) runs before `test`, without secrets and without running any code of the dependencies. It rejects

- versions younger than 7 days, except those which fix a known vulnerability,
- yanked versions,
- crates which do not come from crates.io,
- new known vulnerabilities,
- a major update of `aws-sdk-s3` without a major version bump of this crate.

If a version is only too young, rerun the job once it is old enough. To skip the age check on `main`, run the `test` workflow by hand, then run the `release` workflow by hand.

## Release by hand

Change the version in `Cargo.toml`, run `cargo update --workspace`, and push both files to `main`. Then approve the release as above. Do not run `cargo publish` or create the tag or the release yourself: the workflow skips a version which is already on crates.io.

## Git hooks

[lefthook](https://github.com/evilmartians/lefthook) runs these commands before every commit. They are defined in [`lefthook.yml`](../lefthook.yml).

| Hook       | Runs                                |
| ---------- | ----------------------------------- |
| `fmt`      | `cargo fmt`, and stages the result  |
| `lint`     | `cargo clippy`, warnings are errors |
| `build`    | `cargo build`                       |
| `gitleaks` | `gitleaks protect --staged`         |

Entering the Nix dev shell (`nix develop` or direnv) in the root of the repository installs the hooks. Commit from there, because it also provides the tools.

Hooks can be skipped, and commits made on GitHub or by Renovate do not run them. So the [`lefthook` workflow](workflows/lefthook.yaml) runs them again on all files, fails if they change a file, and scans the whole history with gitleaks. It is called by the `test` workflow as the job `lefthook`. It waits for `guard`, because it builds the dependencies, and gets no secrets.

A new Rust version can add clippy warnings. Then the `lefthook` job fails, also in the `flake-update` workflow, until they are fixed.

## Setup

**Trusted Publisher.** crates.io accepts releases from this workflow without a stored API token. Registered at <https://crates.io/crates/cf-r2-sdk/settings>:

| Field             | Value             |
| ----------------- | ----------------- |
| Repository owner  | `Myxogastria0808` |
| Repository name   | `cf-r2-sdk`       |
| Workflow filename | `release.yaml`    |
| Environment       | `crates-io`       |

Renaming the workflow file or the environment breaks publishing until this is changed too.

**Environment `crates-io`.** Can only be used from `main`, and needs the approval of a maintainer.

**Ruleset `main`.** Requires `guard` and `test`, and forbids force pushes and deletion. Repository admins can bypass it. The `lefthook` job is not required by the ruleset, but Renovate does not merge while it fails.

**Discord.** The secret `DISCORD_WEBHOOK_URL` is the webhook URL without `/github` at the end. The webhook in the repository settings cannot announce pending approvals, because Discord does not support that event. Without the secret, releases work but are not announced.

**Dependabot alerts.** Enabled, because Renovate reads them to find security fixes. Dependabot itself does not open pull requests.

**Secrets.** `BUCKET_NAME`, `ACCESS_KEY_ID`, `SECRET_ACCESS_KEY`, `ENDPOINT_URL` and `REGION` are used by the tests, next to the code of the dependencies. Use an API token which can only access a bucket made for the tests.

## If a release fails

Fix the cause and rerun only the failed jobs. If publishing succeeded but the GitHub release is missing, this creates only the release.

