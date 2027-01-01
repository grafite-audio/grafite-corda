"""Check private datagram aggregation without a network or audio device."""

import os
import struct
import unittest

from output_meter import meter_link, read_meter


class MeterTests(unittest.TestCase):
    def test_windows(self):
        with meter_link() as (reader, options):
            fd, = options['pass_fds']
            self.assertIsNone(read_meter(reader))
            os.write(fd, b'short')
            os.write(fd, struct.pack('=fff', float('nan'), 1, 0))
            self.assertIsNone(read_meter(reader))
            os.write(fd, struct.pack('=fff', 0.5, 0, 0.25))
            os.write(fd, struct.pack('=fff', 0.125, 0.25, 1))
            self.assertEqual(read_meter(reader),
                             dict(left=-6.0, right=-12.0, reduction=12.0))
            self.assertIsNone(read_meter(reader))
            os.write(fd, struct.pack('=fff', 0, 0, 1))
            self.assertEqual(read_meter(reader),
                             dict(left=None, right=None, reduction=0))


if __name__ == '__main__':
    unittest.main()
