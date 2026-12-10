import unittest

from verification import abi


class EncodeWordTests(unittest.TestCase):
    def test_uint256_accepts_decimal(self):
        self.assertEqual(abi.encode_word("uint256", "5"), format(5, "064x"))

    def test_uint256_address_string_is_abi_error(self):
        # an address passed where a uint256 is expected must reject the step, not crash the attempt
        with self.assertRaises(abi.AbiError):
            abi.encode_word("uint256", "0x82323fc5d325fd382c4004ed0c166b58cae52ca2")

    def test_uint256_non_numeric_and_none(self):
        for v in ("abc", None, [1], True):
            with self.assertRaises(abi.AbiError):
                abi.encode_word("uint256", v)

    def test_uint256_range(self):
        with self.assertRaises(abi.AbiError):
            abi.encode_word("uint256", -1)


if __name__ == "__main__":
    unittest.main()
