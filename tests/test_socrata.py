import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from taxi.socrata import fetch

class ClientTests(unittest.TestCase):
    def test_retries_rate_limit(self):
        error = HTTPError('https://example.test', 429, 'rate limit', {'Retry-After': '3'}, None)
        with patch('taxi.socrata.urlopen', side_effect=[error, io.BytesIO(b'[{"trip_id":"a"}]')]) as open_url:
            with patch('taxi.socrata.time.sleep') as sleep:
                body, rows = fetch({'$limit': '1'}, attempts=2)
        self.assertEqual(rows, [{'trip_id': 'a'}])
        self.assertEqual(body, b'[{"trip_id":"a"}]')
        self.assertEqual(open_url.call_count, 2)
        sleep.assert_called_once_with(3)

    def test_nonretryable_and_bad_response(self):
        error = HTTPError('https://example.test', 400, 'bad request', {}, None)
        with patch('taxi.socrata.urlopen', side_effect=error) as open_url:
            with self.assertRaises(HTTPError):
                fetch({}, attempts=3)
        self.assertEqual(open_url.call_count, 1)
        with patch('taxi.socrata.urlopen', return_value=io.BytesIO(b'{}')):
            with self.assertRaises(ValueError):
                fetch({})

if __name__ == '__main__':
    unittest.main()
