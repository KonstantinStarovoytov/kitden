# Security

## Report a problem

Found a security problem in Kitden or its plugin? Please do not open a public issue. Report it
in private at https://github.com/KonstantinStarovoytov/kitden/security/advisories/new.

Say what you did, what happened and which version you run (`kitden --version`).

## Kit files

A Kit file (`kitden-kit.json`) comes from someone else. Kitden reads it on this computer with a
strict check: a file over 64 KiB, with a field it does not know, a repeated key or a value that
breaks a rule is refused whole, and the error never repeats a value from the file. Comparing a
Kit reads only this computer and changes nothing. A way around this check is a security
problem: report it as above.

## What happens next

Kitden has one maintainer. You get an answer within 7 days. A confirmed problem is fixed in a
new release, usually within 30 days, and the release notes say so. Please keep the problem
private until that release is out.

## Which version gets fixes

The latest release only. Update before you report.
