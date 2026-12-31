# Baseline dependency reconciliation

The 17 OSV observations in the historical mixed run remain unchanged in
the original evidence. Fifteen referenced the C++ SPDX source package.
The sandbox reports Debian zlib version `1:1.3.dfsg+really1.3.1-1+deb13u1`
via dpkg-query. The source package and the PURL had lost the Debian epoch.
Both profile copies now preserve it, with percent encoding in the PURL.
The binary and checksum pins remain unchanged. See the
[Debian tracker](https://security-tracker.debian.org/tracker/source-package/zlib).
No advisory exclusions were added.

Frontend fixes address GHSA-hrxw-jjj6-2g2j in DOMPurify 3.5.0 and
GHSA-p4f5-76q4-ffq7 in Vite 8.3.7. npm audit also detected
GHSA-2xrw-5p2q-h55j in a nested js-yaml, updated to 4.3.3.
Run npm audit in frontend and scan both files with the offline OSV
cache used for the original evidence. Both scans completed with zero
observations on that cache. Recheck against updated advisories before release.
