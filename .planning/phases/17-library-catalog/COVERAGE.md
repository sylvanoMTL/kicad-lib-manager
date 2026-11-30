# API Coverage — GitHub (REST API and git over HTTPS)

> Full coverage by default. Opt-outs are explicit, reasoned decisions.

Phase 17 integrates two GitHub surfaces: one unauthenticated REST endpoint (repository metadata for Add by URL, D-04) and git's smart HTTP protocol against github.com (clone, fetch, ls-remote through the hardened runner, CAT-11). The capability surface below is the part of GitHub a library catalog could use.

| capability | decision | reason |
|---|---|---|
| repos.get (size, default branch, licence, private, archived) | INTEGRATE | |
| git ls-remote (branch heads, default branch through --symref) | INTEGRATE | |
| git shallow clone (depth 1, single branch, no tags) | INTEGRATE | |
| git shallow fetch of the recorded branch | INTEGRATE | |
| repos.getLicense (licence text through the API) | OPT-OUT | not needed: the licence file is read from the downloaded copy (D-04), which saves a call against the 60 per hour limit |
| repos.getContent and the git trees API (browse files before download) | OPT-OUT | not needed: every check runs on the staging download (D-04, D-23) |
| repos.listBranches and getBranch | OPT-OUT | not needed: ls-remote gives the branch head without the API rate limit (D-12) |
| repos.listCommits and compareCommits (changes between versions) | OPT-OUT | not needed: the Update preview is computed locally from the fetched commit (D-08) |
| repos.listTags and releases (pin a library to a tag or release) | OPT-OUT | explicitly out of scope: pinning to a tag or commit is a deferred idea in 17-CONTEXT.md |
| search.repos (discover KiCad libraries) | OPT-OUT | not needed: the curated list plus Add by URL cover CAT-01 and CAT-03; a remote list is FUT-04 |
| conditional requests (ETag, 304) | OPT-OUT | not needed: the update check uses ls-remote, not the API (D-12) |
| rate_limit endpoint | OPT-OUT | not needed: a rate-limited answer is shown as unknown and never blocks an Add (D-04) |
| authentication (tokens, OAuth, GitHub Apps, credential helpers) | OPT-OUT | explicitly out of scope: public repositories only, credentials are refused (CAT-03, CAT-11) |
| private repositories | OPT-OUT | explicitly out of scope: refused with a message (CAT-03) |
| Git LFS batch API | OPT-OUT | explicitly out of scope: libraries that keep files in Git LFS are refused (D-13) |
| write operations (push, issues, forks, pull requests) | OPT-OUT | not needed: catalog libraries are read-only managed copies (D-07) |
| other hosts (GitLab, plain git URLs) | OPT-OUT | explicitly out of scope: FUT-03 |

# API Coverage — KiCad's add-on repository and KiCad's add-on files (D-33, D-36, D-38 to D-49)

> Added 2026-11-30 with plans 17-28 to 17-38. KiCad's official repository (repository.kicad.org) is read over https; KiCad's own add-on files are read and written on disk the way KiCad's Plugin and Content Manager does.

| capability | decision | reason |
|---|---|---|
| repository.json (packages address and published SHA-256) | INTEGRATE | |
| packages file read, SHA-256 checked, kept copy for offline use | INTEGRATE | |
| package zip download (download_url, SHA-256 checked) | INTEGRATE | |
| version choice (kicad_version, kicad_version_max, platforms, status, epoch) | INTEGRATE | |
| installed_packages.json read and write in KiCad's format | INTEGRATE | |
| add-on folder install, update and remove (kind/identifier folders) | INTEGRATE | |
| kicad.json add-on settings (lib_auto_add, lib_auto_remove, lib_prefix) | INTEGRATE | |
| resources file and resource archive of the repository (list icons) | OPT-OUT | not needed: the catalog shows no package icons; each package's own resources folder is unpacked, so KiCad's window shows its icon |
| other repositories configured in kicad.json | OPT-OUT | explicitly out of scope: D-40 reads KiCad's official list only; packages of other repositories show read-only as Installed in KiCad |
| plugin, colour theme and other package types | OPT-OUT | explicitly out of scope: D-40 and D-48, library packages only because plugins run code |
| plugins, colors, templates and scripts folders inside a library zip | OPT-OUT | explicitly out of scope: D-48 refuses such a package whole |
| pin and unpin a package | OPT-OUT | not needed: the app reads the pinned flag and never updates a pinned package (D-40); pinning stays in KiCad |
| library-table rows of installed packages | OPT-OUT | not needed: KiCad adds and removes them itself at its next start, following lib_auto_add and lib_auto_remove (D-46) |
| keep_on_update file rules on update | OPT-OUT | not needed yet: no listed library uses them; an update of such a package is refused with a pointer to KiCad's manager (plan 17-33) |
| versions without download_sha256 | OPT-OUT | explicitly out of scope: refused for integrity (D-47) |
| KiCad's own download cache folder | OPT-OUT | not needed: the app downloads into its own folder inside the add-on folder and deletes the zip after the check |
