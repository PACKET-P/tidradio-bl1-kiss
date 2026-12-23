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

**Before tagging**, run what GitHub can't, as it needs a private dump: `tests/run.sh`, `web/tests/run.py`, `web/tests/ui.py`, and
`tests/hardware/` on a BL-1. To try the version itself: `VERSION=0.2.0 ./build.sh && web/build.sh`.

## Setting it up, once

1. **The toolchain image**, which must stay private: it holds JieLi's tools, for which we found no licence. On a computer with Docker, with
   a (classic) token that has `write:packages`:

       ./build.sh                                      # makes bl1-toolchain
       docker login ghcr.io -u USER
       docker tag bl1-toolchain:sdk2.3.0-1 "$(cat docker/IMAGE)" && docker push "$(cat docker/IMAGE)"

   A pushed image is private unless it is made public, which can't be undone. In its *Package settings*, under *Manage Actions access*, add
   this repository with the role *Read*. Don't connect it to the repository in any other way: access would then follow the
   repository's, which everyone can read. The release workflow stops if the image is public.
2. **The page:** in the repository's *Settings, Pages*, choose *GitHub Actions* as the source.

If the toolchain changes, give the image a new tag in `docker/IMAGE` and `build.sh`, and push it again.
