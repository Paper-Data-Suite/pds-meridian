# #134 G1 — isolated installed-wheel qualification

Accepted F: 7dbeccbad650fd8bc610eb7b0b61bb6bbf61effb (232 passed, no skips). G1 adds a runner only;
production modules and existing tests remain byte-identical to F.

Release metadata checked 2026-12-08. Official wheel digests:

| Distribution | Version | SHA-256 |
| --- | --- | --- |
| pds-core | 0.6.7 | f2e6cc3ce38683a9eb574782a6f61369be0f237ed4d19dd3e6a3fd55596dd0dd |
| scoreform | 0.13.0 | 4a4d158fda6e899f1835f3312ca8291622e2b1c7da219b349adf5e88b9b7c9b7 |
| quillan | 0.10.6 | 7dbe975c969e60cfda9a8489154450f95c4dc58a8d75afcfad92e7a3c026afbb |
| pds-concord | 0.3.4 | 35fbebf4338420c83047f0cb4a09d06b22bb493abf4d67e6082e59ae4fc35b23 |
| pds-meridian | 0.4.3 | 4ce73b90202e626f7772b77bdad7a63c1ba1b27709d51d2bebb41b0aaf9f2fed |

Three independent installed environments, common verified official producer
wheels and retained third-party wheelhouse:

1. Official Meridian 0.4.3: pre-#133 native configured-scale smoke.
2. Reconciled main d7ec7b2: source-built comparison wheel; immutable Batch A
   test asserts 27 represented scores and omission of the selected correction.
3. Exact G1 candidate: source-built, not an official release; positive native
   correction, H1 29-by-six, I2A 31 attempts, review denial, complete coverage,
   native Quillan/Concord, live planner and producer authority tests.

All five distribution origins and direct archive hashes are checked for each
composition, including Concord 0.3.4 rather than the development 0.3.2. No
source import path; stage only tests, fixtures and test-support scripts.
No skips may be counted as a pass. One isolated wheel resolution; test venvs
install offline from retained wheelhouse. Builder uses PEP 517 isolation.
No writes to source checkout or development venv. Sanitize private workspace,
profile and Python environment in a child PowerShell process. All synthetic
data and receipts remain under local PDS-Acceptance/Issue134.

G1 is not a release, Suite foreground launcher, physical scan or classroom
acceptance. G2 separately requires the retained exact candidate interpreter
and aggregate-only real classroom read-only preview. Do not export actual
student names, IDs or report files. G1's installed results are pending until
the maintainer executes the runner; no CI triggered by this gate.

## G1-R1 — harness isolation recovery

The first G1 execution on Windows AMD64 Python 3.14.1 verified all five
published hashes and all three installed origins. All 60 tests passed with
no skips: 2 official smoke, 3 reconciled-main gap, 28 candidate native,
19 candidate producer authority, 8 candidate planner. Final Git cleanliness
failed after receipt creation. The build logs identify pip wheel-cache paths
inside the checkout; actual status must be independently inspected before
attributing every change to that cache. The runner now explicitly disables
pip caching even under isolated mode, and starts build and download work
outside the checkout. Final status diagnostics are printed if dirty.

Do not rerun completed expensive tests or rebuild qualified wheels solely
for this harness repair. Retain their exact original commit/tree/archive
identities; verify the original receipts, logged counts, archive hashes,
known cache-only changes and restored clean source. Move confirmed untracked
cache data out of the checkout without deletion. Unexpected changes block
recovery. No production or test byte changed; the corrected runner itself
has not been executed. G2 uses the retained original qualified candidate
wheel, not a newly built artifact. Classroom acceptance remains pending.
