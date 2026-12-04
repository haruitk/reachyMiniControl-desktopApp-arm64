"""Browse the public Reachy catalogs independently of the local motor service."""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OFFICIAL = 'https://huggingface.co/datasets/pollen-robotics/reachy-mini-official-app-store/resolve/main/app-list.json'
SPACES = 'https://huggingface.co/api/spaces'
BUNDLED = ('cdeplanne/wake_me_up', 'pollen-robotics/reachy_mini_conversation_app',
           'pollen-robotics/reachy_mini_radio', 'pollen-robotics/red_light_green_light',
           'dlouapre/coding_lab', 'RemiFabre/marionette', 'RemiFabre/marionette-js',
           'Boopster/reachy_mini_metronome', 'pollen-robotics/reachy_mini_testbench',
           'tfrere/emotions', 'tfrere/telepresence')


COMMUNITY_STARTER = ('djhui5710/reachy_mini_home_assistant', 'ryanbgb/reachy_gpt_realtime',
                     'gsalmon/dance_dance_reachy', 'TwinPeaksTownie/reachy-dance-duo',
                     'Anne-Charlotte/reachy-stories', 'Boopster/reachy_mini_minder',
                     'jyvet/reachy-persona-experience')


def page(url):
    with urlopen(Request(url, headers={'Accept': 'application/json'}), timeout=12) as response:
        link = re.search(r'<([^>]+)>;\s*rel="next"', response.headers.get('Link', ''))
        return json.load(response), link.group(1) if link else None


def space_row(space_id, extra):
    if not isinstance(space_id, str) or not re.fullmatch(r'[\w.-]+/[\w.-]+', space_id):
        raise ValueError('Unexpected Space identifier.')
    return {'name': space_id.split('/')[1], 'url': 'https://huggingface.co/spaces/' + space_id,
            'source_kind': 'hf_space', 'extra': {'id': space_id, **extra},
            'description': (extra.get('cardData') or {}).get('short_description', '')}


def public_catalog(section):
    if section == 'Official':
        ids, _ = page(OFFICIAL)
        return [space_row(i, {}) for i in ids]
    rows = {}
    for tag in ('reachy_mini_python_app', 'reachy_mini_js_app'):
        query = urlencode({'filter': tag, 'sort': 'likes', 'limit': 500,
                           'expand': ['tags', 'cardData']}, doseq=True)
        url = SPACES + '?' + query
        seen = set()
        while url:
            if url in seen or not url.startswith(SPACES + '?'):
                raise ValueError('Unexpected catalog pagination link.')
            seen.add(url)
            spaces, url = page(url)
            for info in spaces:
                rows[info['id']] = space_row(info['id'], info)
    return list(rows.values())


def load_catalog(section):
    cache_dir = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'reachy-mini-controls'
    cache = cache_dir / (section.lower() + '.json')
    try:
        rows = public_catalog(section)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        try:
            rows = json.loads(cache.read_text())
            if not isinstance(rows, list) or not all(isinstance(r, dict) and 'name' in r for r in rows):
                raise ValueError
            return rows, f'Live catalog unavailable ({exc}). Showing {len(rows)} saved apps.'
        except (OSError, ValueError):
            if section == 'Official':
                return [space_row(i, {}) for i in BUNDLED], f'Live catalog unavailable ({exc}). Showing bundled official selection.'
            return [space_row(i, {}) for i in COMMUNITY_STARTER], f'Live catalog unavailable ({exc}). Showing seven bundled community examples.'
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', dir=cache_dir, delete=False) as tmp:
            json.dump(rows, tmp)
        os.replace(tmp.name, cache)
    except OSError:
        pass
    return rows, f'{len(rows)} apps'
