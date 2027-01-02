#!/usr/bin/env python3
"""The emulator's own ExecStart of ivx-audiod keeps meta-ivx's switch: else the package ivx-audio-capture would switch
Nina's core and the hook here, and not the service."""
import pathlib
import re
import unittest

CONF = pathlib.Path(__file__).parents[1] / "recipes-ivx/ivx-hmi/files/heard-from-standin.conf"


class Switch(unittest.TestCase):
    def test_the_standins_command_keeps_the_switch(self):
        lines = re.findall(r"^ExecStart=(.+)$", CONF.read_text(), re.M)
        assert len(lines) == 1 and "$IVX_AUDIOD_CAPTURE" in lines[0].split(), lines


if __name__ == "__main__":
    unittest.main()
