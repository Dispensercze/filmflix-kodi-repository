import os
import sys
import unittest
import hashlib
from unittest.mock import patch
import urllib.parse

LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..',
    'src', 'plugin.video.websharecinema', 'resources', 'lib'))
sys.path.insert(0, LIB)

from webshare_broker import WebshareBroker, validate_stream_link, kodi_stream_url, WebshareError

ADDON_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..',
    'src', 'plugin.video.websharecinema'))
sys.path.insert(0, ADDON_ROOT)
from resources.lib.webshare import Webshare as LocalWebshare, WebshareError as LocalWebshareError


class FakeResponse:
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body


class LocalWebsharePlaybackTest(unittest.TestCase):
    @patch('resources.lib.webshare.urllib.request.urlopen')
    def test_local_login_verification_and_file_link_use_same_session(self, urlopen):
        urlopen.side_effect = [
            FakeResponse(b'<response><status>OK</status><salt>saltvalue</salt></response>'),
            FakeResponse(b'<response><status>OK</status><token>local-session</token></response>'),
            FakeResponse(b'<response><status>OK</status><id>904046</id><vip>1</vip></response>'),
            FakeResponse(
                b'<response><status>OK</status><link><![CDATA[https://vip.19.dl.wsfiles.cz/path/movie.mkv?sig=x]]></link></response>'
            ),
        ]
        api = LocalWebshare('test-user', 'test-password', keep=True, force_https=True)

        self.assertTrue(api.login())
        profile = api.user_data()
        self.assertEqual(profile.findtext('vip'), '1')
        self.assertEqual(
            api.file_link('file-ident'),
            'https://vip.19.dl.wsfiles.cz/path/movie.mkv?sig=x'
        )

        login_request = urlopen.call_args_list[1].args[0]
        login_params = urllib.parse.parse_qs(login_request.data.decode('utf-8'))
        expected_digest = hashlib.md5(
            b'test-user:Webshare:test-password'
        ).hexdigest()
        self.assertEqual(login_params['digest'], [expected_digest])
        self.assertEqual(login_params['keep_logged_in'], ['1'])

        profile_request = urlopen.call_args_list[2].args[0]
        profile_params = urllib.parse.parse_qs(profile_request.data.decode('utf-8'))
        self.assertEqual(profile_params['wst'], ['local-session'])

        file_request = urlopen.call_args_list[3].args[0]
        file_params = urllib.parse.parse_qs(file_request.data.decode('utf-8'))
        self.assertEqual(file_params['ident'], ['file-ident'])
        self.assertEqual(file_params['wst'], ['local-session'])
        self.assertEqual(file_params['download_type'], ['file_download'])
        self.assertEqual(file_params['force_https'], ['1'])
        self.assertEqual(file_request.get_header('Referer'), 'https://webshare.cz/')
        self.assertEqual(file_request.get_header('Accept-encoding'), 'identity')


    @patch('resources.lib.webshare.urllib.request.urlopen')
    def test_retries_a_transient_read_timeout_once(self, urlopen):
        urlopen.side_effect = [
            TimeoutError('The read operation timed out'),
            FakeResponse(b'<response><status>OK</status><id>904046</id><vip>1</vip></response>')
        ]
        api = LocalWebshare('test-user', 'test-password')
        api.token = 'local-session'

        with patch('resources.lib.webshare.time.sleep'):
            profile = api.user_data()

        self.assertEqual(profile.findtext('vip'), '1')
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(urlopen.call_args.kwargs['timeout'], 45)

    @patch('resources.lib.webshare.urllib.request.urlopen')
    def test_reports_api_method_after_retry_is_exhausted(self, urlopen):
        urlopen.side_effect = [
            TimeoutError('The read operation timed out'),
            TimeoutError('The read operation timed out')
        ]
        api = LocalWebshare('test-user', 'test-password')
        api.token = 'local-session'

        with patch('resources.lib.webshare.time.sleep'):
            with self.assertRaisesRegex(LocalWebshareError, r'\[user_data\]'):
                api.user_data()

        self.assertEqual(urlopen.call_count, 2)


class BrokerSessionReuseTest(unittest.TestCase):
    def setUp(self):
        self.broker = WebshareBroker('a' * 64, force_https=True)

    def test_reuses_saved_session_without_requiring_credentials(self):
        self.broker.status = lambda: {'connected': True}
        self.broker.connect = lambda username, password: self.fail(
            'connect must not run when a saved session exists'
        )
        self.assertTrue(self.broker.ensure_connected('', ''))

    def test_connects_when_no_saved_session_exists(self):
        calls = []
        self.broker.status = lambda: {'connected': False}
        self.broker.connect = lambda username, password: calls.append((username, password))
        self.assertTrue(self.broker.ensure_connected('user@example.com', 'secret'))
        self.assertEqual(calls, [('user@example.com', 'secret')])

    def test_missing_credentials_are_reported_only_when_session_is_missing(self):
        self.broker.status = lambda: {'connected': False}
        with self.assertRaisesRegex(WebshareError, 'chybí přihlašovací údaje'):
            self.broker.ensure_connected('', '')

    def test_force_login_refreshes_an_existing_session(self):
        calls = []
        self.broker.status = lambda: {'connected': True}
        self.broker.connect = lambda username, password: calls.append((username, password))
        self.assertTrue(self.broker.ensure_connected('user@example.com', 'secret', force_login=True))
        self.assertEqual(calls, [('user@example.com', 'secret')])


class StreamLinkValidationTest(unittest.TestCase):
    def test_accepts_standard_https_url(self):
        self.assertEqual(validate_stream_link('https://cdn.example/video.mkv'),
                         'https://cdn.example/video.mkv')

    def test_preserves_free_webshare_host_and_signed_url(self):
        source = 'https://free.4.dl.wsfiles.cz/path/movie.mkv?token=abc&expires=123'
        self.assertEqual(validate_stream_link(source), source)

    def test_preserves_free_webshare_host_and_port(self):
        source = 'https://free.4.dl.wsfiles.cz:8443/movie.mkv?sig=x'
        self.assertEqual(validate_stream_link(source), source)

    def test_does_not_rewrite_non_webshare_hosts(self):
        source = 'https://free.example.com/movie.mkv?sig=x'
        self.assertEqual(validate_stream_link(source), source)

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


class KodiStreamHeaderTest(unittest.TestCase):
    def test_adds_browser_user_agent_and_webshare_referer_to_wsfiles_url(self):
        raw = 'https://vip.19.dl.wsfiles.cz/path/movie.mkv?sig=abc&expires=123'
        result = kodi_stream_url(raw)
        url, options = result.split('|', 1)
        self.assertEqual(url, raw)
        headers = urllib.parse.parse_qs(options)
        self.assertEqual(headers['User-Agent'], ['Webshare-Cinema-Filmflix/2.2.2'])
        self.assertEqual(headers['Referer'], ['https://webshare.cz/'])

    def test_preserves_signed_free_host_before_attaching_headers(self):
        raw = 'https://free.4.dl.wsfiles.cz/movie.mkv?sig=x'
        result = kodi_stream_url(raw)
        url, options = result.split('|', 1)
        self.assertEqual(url, raw)
        self.assertEqual(
            urllib.parse.parse_qs(options)['Referer'],
            ['https://webshare.cz/']
        )

    def test_does_not_add_webshare_headers_to_unrelated_hosts(self):
        raw = 'https://cdn.example.com/movie.mkv?sig=x'
        self.assertEqual(kodi_stream_url(raw), raw)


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


class PlaybackWiringTest(unittest.TestCase):
    def test_playback_uses_the_verified_local_webshare_flow(self):
        default_path = os.path.join(ADDON_ROOT, 'default.py')
        with open(default_path, encoding='utf-8') as stream:
            source = stream.read()
        start = source.index('def webshare_local_playback():')
        end = source.index('\ndef params():', start)
        playback_helper = source[start:end]

        self.assertIn('LocalWebshare(', playback_helper)
        self.assertIn('api.login()', playback_helper)
        self.assertIn('api.user_data()', playback_helper)
        self.assertNotIn('api = webshare()', playback_helper)
