import os
import sys
import unittest
import datetime

LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..',
    'src', 'plugin.video.websharecinema', 'resources', 'lib'))
sys.path.insert(0, LIB)

from catalog import parse_episode_file, quality_label, canonical_genre, genres_from_entry, audio_languages_from_filename, recent_release_cutoff, recommended_movies, manual_series_files


class CatalogHelpersTest(unittest.TestCase):
    def test_recommended_movies_filter_and_order(self):
        items = [
            {'media_type': 'movie', 'vote_average': 7.2, 'title': 'Below threshold'},
            {'media_type': 'movie', 'vote_average': 7.3, 'title': 'Threshold'},
            {'media_type': 'movie', 'vote_average': 8.6, 'title': 'Top rated'},
            {'media_type': 'tv', 'vote_average': 9.9, 'title': 'Series'},
            {'media_type': 'movie', 'vote_average': None, 'title': 'No rating'},
        ]
        result = recommended_movies(items)
        self.assertEqual([x['title'] for x in result], ['Top rated', 'Threshold'])

    def test_recent_release_cutoff_six_calendar_months(self):
        self.assertEqual(recent_release_cutoff(datetime.date(2026, 12, 15), 6),
                         datetime.date(2026, 6, 15))
        self.assertEqual(recent_release_cutoff(datetime.date(2026, 8, 31), 6),
                         datetime.date(2026, 2, 28))

    def test_sxxexx(self):
        self.assertEqual(parse_episode_file('Example.Show.S01E03.Title.1080p.mkv')[:2], (1, 3))

    def test_x_format(self):
        self.assertEqual(parse_episode_file('Example.Show.2x11.Title.720p.mkv')[:2], (2, 11))

    def test_season_episode_words(self):
        self.assertEqual(parse_episode_file('Show Season 3 Episode 8.mkv')[:2], (3, 8))

    def test_czech_season_episode(self):
        self.assertEqual(parse_episode_file('Seriál 1. řada 4. díl.mkv')[:2], (1, 4))

    def test_quality_priority(self):
        self.assertEqual(quality_label('Movie.2160p.WEB-DL.mkv'), '4K UHD')
        self.assertEqual(quality_label('Movie.1080p.BluRay.mkv'), '1080p Full HD')
        self.assertEqual(quality_label('Movie.720p.mkv'), '720p HD')
        self.assertEqual(quality_label('Movie.avi'), 'Neurčeno')

    def test_genre_aliases(self):
        self.assertEqual(canonical_genre('Science Fiction'), 'Sci-fi')
        self.assertEqual(canonical_genre('Vědeckofantastický'), 'Sci-fi')
        self.assertEqual(canonical_genre('Comedy'), 'Komedie')

    def test_genre_json_array(self):
        self.assertEqual(genres_from_entry({'genres': ['Akční', 'Drama']}), ['Akční', 'Drama'])

    def test_manual_series_files_keep_only_curated_episodes_and_variants(self):
        episodes = [
            {
                'season_number': 1, 'episode_number': 1, 'name': 'Pilot',
                'sources': [
                    {'webshare_ident': 'ABC123', 'quality': '1080p Full HD',
                     'language': 'CZ/SK'},
                    {'webshare_ident': 'DEF456', 'quality': '4K UHD',
                     'language': 'CZ/SK'},
                ]
            },
            {
                'season_number': 1, 'episode_number': 2, 'name': 'Druhá epizoda',
                'sources': [
                    {'webshare_url': 'https://webshare.cz/#/file/GHI789/name',
                     'quality': '1080p Full HD', 'language': 'Čeština'},
                ]
            },
        ]
        files = manual_series_files('Testovací seriál', episodes, 'cz', '/poster.jpg')
        self.assertEqual(len(files), 3)
        self.assertEqual({x['ident'] for x in files}, {'ABC123', 'DEF456', 'GHI789'})
        self.assertEqual({tuple(x['_episode'][:2]) for x in files}, {(1, 1), (1, 2)})
        self.assertTrue(all(x['_manual'] for x in files))
        self.assertEqual(quality_label(next(x['name'] for x in files if x['ident'] == 'DEF456')),
                         '4K UHD')
        self.assertEqual(len(manual_series_files('Testovací seriál', episodes, 'en')), 0)

    def test_manual_series_files_support_legacy_single_link(self):
        episodes = [{
            'season_number': 2, 'episode_number': 3, 'name': 'Návrat',
            'webshare_url': 'https://webshare.cz/#/file/XYZ987/name',
            'webshare_ident': 'XYZ987'
        }]
        files = manual_series_files('Seriál', episodes, 'cz')
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]['ident'], 'XYZ987')
        self.assertEqual(files[0]['_episode'][:2], [2, 3])

    def test_audio_language_and_subtitles_are_distinguished(self):
        self.assertEqual(audio_languages_from_filename('Movie.CZ.EN.1080p.mkv'), ['cz', 'en'])
        self.assertEqual(audio_languages_from_filename('Movie.CZ.titulky.1080p.mkv'), [])
        self.assertEqual(audio_languages_from_filename('Movie.English.Audio.mkv'), ['en'])


if __name__ == '__main__':
    unittest.main()
