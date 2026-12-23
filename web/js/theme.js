// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// Bootstrap's light or dark theme, as the system has it. Not a module: it runs before the page is drawn
{ const m = matchMedia("(prefers-color-scheme: dark)"), set = () => { document.documentElement.dataset.bsTheme = m.matches ? "dark" : "light"; }; m.addEventListener("change", set); set(); }
