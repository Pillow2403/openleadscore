# Security policy

## Supported versions

openleadscore is pre-alpha. Only the latest commit on `main` receives security fixes.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report vulnerabilities privately through GitHub private vulnerability reporting: open the
repository's **Security** tab and choose **Report a vulnerability**. See
[GitHub's documentation](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability).

If that is not available, email ngovanduyphuong.work@gmail.com with "openleadscore security" in
the subject, and do not put details of the problem in the first message: we will agree a private
way to share them.

Please include:

- affected version or commit,
- steps to reproduce or a proof of concept,
- the impact you expect.

Do not include real customer data, credentials or tokens in a report. If a secret was exposed, say
where, not what it is.

We aim to acknowledge reports within 7 days and to agree a disclosure timeline with the reporter.

## Scope notes

Areas that are security-sensitive by design:

- CRM writeback (separate write token, field allowlist, backup, undo, guardrail; ADR-0007),
- website text sent to an LLM (treated as untrusted data; prompt-injection defense),
- handling of provider credentials (never logged, never passed as plain arguments).
