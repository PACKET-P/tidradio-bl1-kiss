<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# Releasing

Push a tag, and GitHub builds the firmware, makes a release and puts it on the [web page](https://packet-p.github.io/tidradio-bl1-kiss/):

    git tag v0.2.0 && git push origin v0.2.0

| Tag | |
|---|---|
| `v0.2.0` | a stable release. The page suggests the newest one |
| `v0.2.0-beta01` | a beta, marked as such. The page lists it but never suggests it |
| any other `v...` | stops with an error |

The version comes from the tag: there is no number to change in the code. The page keeps every release, so people can go back.
To take a release away, delete it on GitHub and run the *Web page* workflow. It also runs by itself when the page changes on `main`.

To try the build on GitHub without publishing anything, run the *Release* workflow by hand (*Actions, Release, Run workflow*).

**Before tagging**, run what GitHub can't, as it needs a private dump: `tests/run.sh`, `web/tests/run.py`, `web/tests/ui.py`, and
`tests/hardware/` on a BL-1. To try the version itself: `VERSION=0.2.0 ./build.sh && web/build.sh`.

## Setting it up, once

1. **The toolchain image** must stay private: it holds JieLi's tools, for which we found no licence.
   - Make a **private** repository with `docker/toolchain-repo.yml` as `.github/workflows/toolchain.yml`, and run that workflow. An image
     gets the visibility of the repository that makes it, so never do this in this one.
   - Make a classic token with only `read:packages`, and save it here as the Actions secret `TOOLCHAIN_TOKEN`.
   - Don't give this repository access to the image in the package's settings: forks of a public repository may then get it too.

   The release workflow stops if the image is public or the token is missing. When the token expires, make a new one.
2. **The page:** in the repository's *Settings, Pages*, choose *GitHub Actions* as the source.

If the toolchain changes, give the image a new tag in `docker/IMAGE` and `build.sh`, and run the private repository's workflow again.
