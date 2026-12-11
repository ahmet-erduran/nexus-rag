# v0.1.0 release checklist

- [x] Initialize the local repository and confirm local credentials and environments are ignored.
- [x] Provide a synthetic English benchmark and a separate original Turkish fixture.
- [x] Document local installation, the five-minute demonstration, architecture and security limits.
- [x] Run local application dependency advisory scans and verify both rebuilt images with an isolated Compose smoke test.
- [x] Add scoped BM25 and upload deduplication regressions, including preservation of indexed passages during schema upgrade 0002.
- [ ] Review the pending files and create the first commit on main.
- [ ] Build both images from a clean checkout, scan their base images and verify GitHub Actions on the remote runner.
- [ ] Confirm TLS and registration settings for any deployment beyond loopback. Review retention, external provider egress, backups and dependency advisories before using confidential documents.
- [ ] Review the remaining isolation and generation risks in [AUDIT_REPORT.md](AUDIT_REPORT.md).
- [ ] Obtain explicit approval before pushing, releasing, or deploying publicly.
