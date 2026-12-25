# Dependency updates and releases

Dependency updates are merged automatically, and a new version is published automatically when the version in `Cargo.toml` changes.

## Flow

1. [Renovate](../renovate.json) opens a pull request for an update.
2. The [`test` workflow](workflows/test.yaml) runs `guard`, then `test`.
3. Renovate merges the pull request if both pass. This includes major updates.
4. On `main`, `guard` and `test` run again. If the version in `Cargo.toml` has no git tag yet, the workflow publishes it to crates.io and creates the GitHub release.

## When updates are merged

| Update | Waits for | Merged on | Released |
|---|---|---|---|
| Only `Cargo.lock` changes | 7 days after publication | Saturday | No |
| Requirement in `[dependencies]` changes | 7 days after publication | Saturday | Yes, patch version |
| Major update of `aws-sdk-s3` | 7 days after publication | Saturday | Yes, major version |
| Security fix of a direct dependency | Nothing | Any day | Yes, patch version |
| Weekly refresh of `Cargo.lock` (transitive crates) | 7 days after publication | Saturday | No |

- Updates of `Cargo.lock` alone are not released, because users of a library do not use its `Cargo.lock`.
- A major update of `aws-sdk-s3` is a breaking change of this crate, because its types are part of the public API (`Operator::new` and `OperationError`).

## What `guard` rejects

[`guard.py`](scripts/guard.py) runs before `test`, without secrets and without running any code of the dependencies. It rejects

- versions younger than 7 days, except those which fix a known vulnerability,
- yanked versions,
- crates which do not come from crates.io,
- new known vulnerabilities,
- a major update of `aws-sdk-s3` without a major version bump of this crate.

If a version is only too young, rerun the job once it is old enough. To skip the age check on `main`, run the `test` workflow by hand. This also publishes a version which is not released yet.

## Release by hand

Change the version in `Cargo.toml`, run `cargo update --workspace`, and push both files to `main`. Do not run `cargo publish` or create the tag or the release yourself: the workflow skips a version which already has a tag.

## Setup

**Trusted Publisher.** crates.io accepts releases from this workflow without a stored API token. Registered at <https://crates.io/crates/cf-r2-sdk/settings>:

| Field | Value |
|---|---|
| Repository owner | `Myxogastria0808` |
| Repository name | `cf-r2-sdk` |
| Workflow filename | `test.yaml` |
| Environment | `crates-io` |

Renaming the workflow file or the environment breaks publishing until this is changed too.

**Environment `crates-io`.** Can only be used from `main`.

**Ruleset `main`.** Requires `guard` and `test`, and forbids force pushes and deletion. Repository admins can bypass it.

**Secrets.** `BUCKET_NAME`, `ACCESS_KEY_ID`, `SECRET_ACCESS_KEY`, `ENDPOINT_URL` and `REGION` are used by the tests, next to the code of the dependencies. Use an API token which can only access a bucket made for the tests.

## If a release fails

Fix the cause and rerun the failed jobs. A version which is already on crates.io is not published again, and only the missing GitHub release is created.
