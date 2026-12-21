# The IVX console: ivx-shell in place of AGL's portrait demo homescreen and launcher
# (fixed 216 px panels and a 1080-wide grid, for a 1080x1920 portrait screen).
RDEPENDS:${PN}:remove = "homescreen launcher"
RDEPENDS:${PN}:append = " ivx-shell"
