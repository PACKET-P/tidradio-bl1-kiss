# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Everything needed to build BL-1 firmware offline: JieLi's q32s compiler and packaging tools, and their AC63 SDK v2.3.0 (the
# release the stock firmware was built on), all pinned. JieLi's tools came with no licence we found: never make this image public.
# GitHub's builds use a private copy, see docs/RELEASING.md. Don't label it with this repository: that would let everyone read it.
FROM ubuntu:22.04 AS fetch
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git xz-utils
WORKDIR /f
RUN U=https://jl-update.oss-cn-shenzhen.aliyuncs.com; \
    curl -fsSL -o toolchain.tar.xz $U/jieli-linux-toolchains-20260730.1.tar.xz && \
    curl -fsSL -o postbuild.tar.xz $U/jieli-linux-post-build-tools-20261215.1.tar.xz && \
    printf '%s  %s\n' a1545cddbc451a06bac43eb5cd96d831470c42a97c5c0b1f98879a20fc7647bd toolchain.tar.xz \
      eef685b78c3513b5241144bd42345002d6d5014a894c8c639584192896c66b5b postbuild.tar.xz | sha256sum -c && \
    mkdir -p /opt/jieli /opt/jieli-post && \
    tar xJf toolchain.tar.xz -C /opt/jieli --strip-components=1 --no-same-owner && \
    tar xJf postbuild.tar.xz -C /opt/jieli-post --strip-components=1 --no-same-owner && \
    rm -rf /opt/jieli/pi32 /opt/jieli/pi32v2
RUN git clone -q --depth 1 -b ac63_bt_sdk_release_v2.3.0 https://github.com/Jieli-Tech/fw-AC63_BT_SDK.git /opt/ac63-sdk && \
    cd /opt/ac63-sdk && [ "$(git rev-parse HEAD)" = 97114708aa476b5f30eebbe5877bda91f187bcb6 ] && \
    rm -rf .git doc sdk_tools apps/hid apps/mesh cpu/br23 cpu/br25 cpu/br30 cpu/br34 cpu/bd29

FROM ubuntu:22.04
# the packaging tools are Qt programs and want desktop libraries even without a screen
RUN apt-get update && apt-get install -y --no-install-recommends make python3 libsm6 libice6 libxcb1 libxkbcommon0 \
      libfontconfig1 libfreetype6 libgl1 libgbm1 libdrm2 libegl1 libglib2.0-0 libxrender1 && rm -rf /var/lib/apt/lists/*
COPY --from=fetch /opt /opt
ENV PATH=/opt/jieli/q32s/bin:$PATH QT_QPA_PLATFORM=offscreen HOME=/tmp
WORKDIR /src
CMD ["/src/docker/build.sh"]
