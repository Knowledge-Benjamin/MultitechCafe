import unittest
from unittest.mock import patch

from multitech_cafe.ui import _local_address


class LocalAddressTests(unittest.TestCase):
    @patch("multitech_cafe.ui.socket.socket")
    def test_prefers_address_selected_by_default_network_route(self, socket_factory):
        probe = socket_factory.return_value.__enter__.return_value
        probe.getsockname.return_value = ("192.168.43.109", 0)

        self.assertEqual(_local_address(), "192.168.43.109")
        probe.connect.assert_called_once_with(("1.1.1.1", 53))

    @patch("multitech_cafe.ui.socket.getaddrinfo")
    @patch("multitech_cafe.ui.socket.socket")
    def test_fallback_skips_link_local_addresses(self, socket_factory, getaddrinfo):
        probe = socket_factory.return_value.__enter__.return_value
        probe.connect.side_effect = OSError("no default route")
        getaddrinfo.return_value = [
            (None, None, None, None, ("169.254.85.99", 0)),
            (None, None, None, None, ("192.168.43.109", 0)),
        ]

        self.assertEqual(_local_address(), "192.168.43.109")


if __name__ == "__main__":
    unittest.main()
