import os
import sys
import unittest
from unittest.mock import patch
import urllib.parse

LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..',
    'src', 'plugin.video.websharecinema', 'resources', 'lib'))
sys.path.insert(0, LIB)

from webshare_broker import WebshareBroker, validate_stream_link, WebshareError


class FakeResponse:
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body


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


class DirectWebshareResolutionTest(unittest.TestCase):
    def setUp(self):
        self.broker = WebshareBroker('a' * 64, force_https=True)
        self.broker.client_token = lambda: 'session-token-for-test'

    @patch('urllib.request.urlopen')
    def test_requests_file_link_from_kodi_device(self, urlopen):
        urlopen.return_value = FakeResponse(
            b'<response><status>OK</status><link><![CDATA[https://cdn.wsfiles.cz/video.mkv?sig=abc]]></link></response>'
        )
        link = self.broker.file_link('file-ident')
        self.assertEqual(link, 'https://cdn.wsfiles.cz/video.mkv?sig=abc')
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, 'https://webshare.cz/api/file_link/')
        params = urllib.parse.parse_qs(request.data.decode('utf-8'))
        self.assertEqual(params['ident'], ['file-ident'])
        self.assertEqual(params['wst'], ['session-token-for-test'])
        self.assertEqual(params['download_type'], ['video_stream'])
        self.assertEqual(params['force_https'], ['1'])
        self.assertEqual(request.get_header('Referer'), 'https://webshare.cz/')

    @patch('urllib.request.urlopen')
    def test_honors_force_https_setting(self, urlopen):
        self.broker.force_https = False
        urlopen.return_value = FakeResponse(
            b'<response><status>OK</status><link>https://cdn.wsfiles.cz/video.mkv</link></response>'
        )
        self.broker.file_link('file-ident')
        params = urllib.parse.parse_qs(urlopen.call_args.args[0].data.decode('utf-8'))
        self.assertEqual(params['force_https'], ['0'])

    @patch('urllib.request.urlopen')
    def test_reports_webshare_api_error(self, urlopen):
        urlopen.return_value = FakeResponse(
            b'<response><status>ERROR</status><message>File not found</message></response>'
        )
        with self.assertRaisesRegex(WebshareError, 'File not found'):
            self.broker.file_link('file-ident')

    @patch('urllib.request.urlopen')
    def test_rejects_non_https_api_link(self, urlopen):
        urlopen.return_value = FakeResponse(
            b'<response><status>OK</status><link>http://cdn.wsfiles.cz/video.mkv</link></response>'
        )
        with self.assertRaises(WebshareError):
            self.broker.file_link('file-ident')


if __name__ == '__main__':
    unittest.main()
