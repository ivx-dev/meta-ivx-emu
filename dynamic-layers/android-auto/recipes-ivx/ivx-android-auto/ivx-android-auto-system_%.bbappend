# The decoder that the bridge names, avdec_h264, is ffmpeg's. Asked for here and not by the bridge, whose program is in the plugin's package:
# that one brings only its own files, and this one is what the car has for it.
RDEPENDS:${PN}:append:qemux86-64 = " gstreamer1.0-libav"
PR = "r1"
