"""Small, retrying client for the public Chicago Taxi Trips API."""
import json
import logging
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = 'https://data.cityofchicago.org/resource/ajtu-isnz.json'
RETRYABLE = {429, 500, 502, 503, 504}

def fetch(params, attempts=5, timeout=60):
    """Return response bytes and parsed array. Never log an app token."""
    if attempts < 1:
        raise ValueError('attempts must be positive')
    headers = {'User-Agent': 'chicago-taxi-operations-extension/0.1'}
    token = os.environ.get('SOCRATA_APP_TOKEN')
    if token:
        headers['X-App-Token'] = token
    request = Request(ENDPOINT + '?' + urlencode(params), headers=headers)
    for attempt in range(attempts):
        delay = min(2 ** attempt, 60)
        try:
            with urlopen(request, timeout=timeout) as response:
                body = response.read()
            rows = json.loads(body)
            if not isinstance(rows, list):
                raise ValueError('Socrata response is not an array')
            return body, rows
        except HTTPError as exc:
            if exc.code not in RETRYABLE or attempt + 1 == attempts:
                raise
            retry_after = exc.headers.get('Retry-After', '')
            if retry_after.isdigit():
                delay = max(delay, min(int(retry_after), 120))
            logging.warning('Socrata HTTP %s, retry %s in %ss', exc.code, attempt + 1, delay)
        except (URLError, TimeoutError) as exc:
            if attempt + 1 == attempts:
                raise
            logging.warning('Socrata network error %s, retry %s in %ss', type(exc).__name__, attempt + 1, delay)
        time.sleep(delay)
