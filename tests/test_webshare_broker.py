import os
import sys
import unittest

LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..',
    'src', 'plugin.video.websharecinema', 'resources', 'lib'))
sys.path.insert(0, LIB)

from webshare_broker import validate_stream_link, WebshareError


class StreamLinkValidationTest(unittest.TestCase):
    def test_accepts_standard_https_url(self):
        self.assertEqual(validate_stream_link('https://cdn.example/video.mkv'),
                         'https://cdn.example/video.mkv')

    def test_accepts_uppercase_scheme(self):
        self.assertEqual(validate_stream_link('HTTPS://cdn.example/video.mkv'),
                         'HTTPS://cdn.example/video.mkv')

    def test_trims_surrounding_whitespace(self):
        self.assertEqual(validate_stream_link('  https://cdn.example/video.mkv  '),
                         'https://cdn.example/video.mkv')

    def test_rejects_empty_or_non_string_values(self):
        for value in ('', None, 123):
            with self.subTest(value=value):
                with self.assertRaises(WebshareError):
                    validate_stream_link(value)

    def test_rejects_http_and_missing_host(self):
        for value in ('http://cdn.example/video.mkv', 'https:///video.mkv',
                      'not-a-url'):
            with self.subTest(value=value):
                with self.assertRaises(WebshareError):
                    validate_stream_link(value)


if __name__ == '__main__':
    unittest.main()
