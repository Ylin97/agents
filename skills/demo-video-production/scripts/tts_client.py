#!/usr/bin/env python3
"""Portable, voice-selectable client for the documented Qwen HTTP wrapper."""
import argparse
from array import array
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def fingerprint(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def number(value, name, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f'{name} must be positive' if not allow_zero else f'{name} must be nonnegative')
    return value


def pcm_info(data, max_seconds=None):
    try:
        with wave.open(io.BytesIO(data)) as wav:
            frames, rate = wav.getnframes(), wav.getframerate()
            channels, width = wav.getnchannels(), wav.getsampwidth()
            pcm = wav.readframes(frames)
    except (wave.Error, EOFError) as error:
        raise ValueError('Response is not a readable PCM WAV') from error
    if width != 2 or rate <= 0 or channels not in (1, 2) or len(pcm) != frames * width * channels:
        raise ValueError('Expected a complete mono/stereo PCM16 WAV')
    seconds = frames / rate
    values = array('h', pcm)
    if sys.byteorder != 'little':
        values.byteswap()
    if seconds < 0.1 or not values or max(abs(v) for v in values) == 0:
        raise ValueError('Audio is empty, too short, or entirely silent')
    info = {'seconds': seconds, 'sample_rate': rate, 'channels': channels,
            'peak_dbfs': 20 * math.log10(max(abs(v) for v in values) / 32768),
            'rms_dbfs': 20 * math.log10(math.sqrt(sum(v * v for v in values) / len(values)) / 32768),
            'full_scale_samples': sum(abs(v) >= 32767 for v in values)}
    if max_seconds is not None and seconds > max_seconds:
        raise ValueError(f'Audio exceeds the chapter limit: {seconds:.3f}s > {max_seconds:.3f}s')
    return info


class Client:
    def __init__(self, settings):
        allowed = {'provider', 'base_url', 'voice', 'language', 'style', 'model_tag', 'api_key_env',
                   'request_timeout_seconds', 'busy_timeout_seconds', 'busy_retry_seconds', 'sampling'}
        unknown = set(settings) - allowed
        if unknown:
            raise ValueError('Unknown tts config fields: ' + ', '.join(sorted(unknown)))
        if settings.get('provider') != 'qwen-http':
            raise ValueError('This helper only supports provider=qwen-http; use a real adapter for other APIs')
        self.base = settings.get('base_url', '').rstrip('/')
        parsed = urllib.parse.urlsplit(self.base)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ValueError('base_url must be HTTP(S), without credentials, query, or fragment')
        self.timeout = number(settings.get('request_timeout_seconds', 600), 'request_timeout_seconds')
        self.busy_timeout = number(settings.get('busy_timeout_seconds', 180), 'busy_timeout_seconds', True)
        self.retry = number(settings.get('busy_retry_seconds', 5), 'busy_retry_seconds')
        self.headers = {'Content-Type': 'application/json'}
        key_name = settings.get('api_key_env')
        if key_name:
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key_name):
                raise ValueError('api_key_env must be an environment variable name')
            key = os.environ.get(key_name)
            if key:
                self.headers['Authorization'] = 'Bearer ' + key

    def request(self, route, payload=None):
        encoded = None if payload is None else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        deadline = time.monotonic() + self.busy_timeout
        while True:
            request = urllib.request.Request(self.base + route, data=encoded, headers=self.headers)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return response.read(), response.headers.get_content_type()
            except urllib.error.HTTPError as error:
                if error.code != 429:
                    raise RuntimeError(f'HTTP {error.code} from {route}; no automatic resubmission') from None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError(f'TTS remained busy beyond {self.busy_timeout:g}s') from None
                try:
                    delay = float(error.headers.get('Retry-After', self.retry))
                except (TypeError, ValueError):
                    delay = self.retry
                if not math.isfinite(delay) or delay <= 0:
                    delay = self.retry
                time.sleep(min(delay, 15, remaining))
            except (urllib.error.URLError, TimeoutError, OSError):
                raise RuntimeError(f'Transport failure at {route}; check whether server inference is still running before retrying') from None

    def get(self, route):
        return json.loads(self.request(route)[0])


def canonical(value, choices, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'Explicit {label} required; query available voices/languages first')
    found = next((s for s in choices if isinstance(s, str) and s.casefold() == value.strip().casefold()), None)
    if found is None:
        raise ValueError(f'Unsupported {label}: {value}; available: {", ".join(choices)}')
    return found


def schema_properties(document):
    schema = document['paths']['/tts']['post']['requestBody']['content']['application/json']['schema']
    if '$ref' in schema:
        ref = schema['$ref']
        if not ref.startswith('#/'):
            raise ValueError('External request schema references are not supported')
        schema = document
        for key in ref[2:].split('/'):
            schema = schema[key]
    return schema['properties']


def chapters_from(storyboard):
    chapters = storyboard.get('chapters', [])
    if not chapters:
        raise ValueError('storyboard.chapters must not be empty')
    seen, scene_ids, result = set(), set(), []
    for chapter in chapters:
        cid = chapter.get('id', '')
        if not re.fullmatch(r'[A-Za-z0-9_-]+', cid) or cid in seen:
            raise ValueError('Chapter IDs must be unique ASCII letters, digits, underscores or hyphens')
        seen.add(cid)
        if 'narration' in chapter and 'scenes' in chapter:
            raise ValueError(f'{cid}: maintain one source of narration, not both narration and scenes')
        if 'scenes' in chapter:
            texts = []
            for scene in chapter['scenes']:
                sid = scene.get('id', '')
                if not isinstance(sid, str) or not sid or sid in scene_ids:
                    raise ValueError('Scene IDs must be nonempty and globally unique')
                scene_ids.add(sid)
                text = scene.get('narration')
                if not isinstance(text, str) or not text.strip():
                    raise ValueError(f'{sid}: narration required')
                texts.append(text.strip())
            text = '\n'.join(texts)
        else:
            text = chapter.get('narration', '')
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f'{cid}: narration required')
        limit = chapter.get('max_seconds')
        if limit is not None:
            number(limit, f'{cid}.max_seconds')
        result.append({**chapter, 'text': text.strip(), 'max_seconds': limit})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--storyboard', type=Path)
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--voice', help='Override the voice for every selected chapter')
    parser.add_argument('--language')
    parser.add_argument('--style')
    parser.add_argument('--chapter', action='append', help='Select chapter ID; repeat to select several')
    parser.add_argument('--list-voices', action='store_true')
    parser.add_argument('--dry-run', action='store_true', help='Validate live capabilities and print a plan without synthesizing')
    parser.add_argument('--force', action='store_true', help='Explicitly regenerate even an accepted or rejected cached take')
    args = parser.parse_args()
    config_path = args.config.resolve()
    config = read_json(config_path)
    settings = config['tts']
    client = Client(settings)
    voices = client.get('/voices')
    if args.list_voices:
        print(json.dumps(voices, ensure_ascii=False, indent=2))
        return
    health = client.get('/health')
    if health.get('status') != 'ready':
        raise ValueError('TTS is not ready')
    properties = schema_properties(client.get('/openapi.json'))
    sampling = settings.get('sampling', {})
    if not isinstance(sampling, dict):
        raise ValueError('tts.sampling must be an object')
    reserved = {'text', 'speaker', 'language', 'instruct'}
    invalid = set(sampling) - set(properties) | (set(sampling) & reserved)
    if invalid:
        raise ValueError('Unsupported or reserved sampling fields: ' + ', '.join(sorted(invalid)))
    storyboard_path = args.storyboard or Path(config['storyboard'])
    if not storyboard_path.is_absolute():
        storyboard_path = config_path.parent / storyboard_path
    chapters = chapters_from(read_json(storyboard_path))
    if args.chapter:
        unknown = set(args.chapter) - {c['id'] for c in chapters}
        if unknown:
            raise ValueError('Unknown chapters: ' + ', '.join(sorted(unknown)))
        chapters = [c for c in chapters if c['id'] in args.chapter]
    model_tag = settings.get('model_tag') or health.get('model')
    if not isinstance(model_tag, str) or not model_tag.strip():
        raise ValueError('tts.model_tag required when the service does not identify its model')
    plan = []
    for chapter in chapters:
        voice = canonical(args.voice or chapter.get('voice') or settings.get('voice'), voices['speakers'], 'voice')
        language = canonical(args.language or settings.get('language'), voices['languages'], 'language')
        style = args.style if args.style is not None else settings.get('style', '')
        if not isinstance(style, str):
            raise ValueError('tts.style must be text')
        payload = {'text': chapter['text'], 'speaker': voice, 'language': language, 'instruct': style, **sampling}
        if set(payload) - set(properties):
            raise ValueError('The live /tts schema does not support the required narration fields')
        identity = {'chapter': chapter['id'], 'provider': 'qwen-http', 'endpoint': client.base,
                    'model_tag': model_tag, 'request': payload, 'max_seconds': chapter['max_seconds']}
        plan.append((chapter, payload, fingerprint(identity)))
    if args.dry_run:
        print(json.dumps([{'chapter': c['id'], 'voice': p['speaker'], 'fingerprint': f,
                           'characters': len(p['text']), 'max_seconds': c['max_seconds']} for c, p, f in plan], ensure_ascii=False, indent=2))
        return
    destination = args.output_dir or Path(config.get('output_dir', 'demo_output')) / 'narration'
    if not destination.is_absolute():
        destination = config_path.parent / destination
    destination.mkdir(parents=True, exist_ok=True)
    manifest_path = destination / 'manifest.json'
    previous = read_json(manifest_path) if manifest_path.exists() else {}
    if previous and previous.get('schema_version') != 1:
        raise ValueError('Unsupported existing manifest version; use a separate output directory')
    manifest = {'schema_version': 1, 'provider': 'qwen-http', 'endpoint': client.base, 'model_tag': model_tag,
                'chapter_order': [c['id'] for c in chapters], 'chapters': {},
                'takes': previous.get('takes', {}), 'complete': False}
    write_json(manifest_path, manifest)
    for chapter, payload, key in plan:
        cached = manifest['takes'].get(key)
        if cached and not args.force:
            if cached['status'] != 'accepted':
                raise ValueError(f"{chapter['id']}: previous take rejected; inspect it and change parameters or explicitly --force")
            path = destination / cached['audio_file']
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == cached['wav_sha256']:
                pcm_info(path.read_bytes(), chapter['max_seconds'])
                cached = {**cached, 'title': chapter.get('title', chapter['id'])}
                manifest['takes'][key] = cached
                manifest['chapters'][chapter['id']] = cached
                write_json(manifest_path, manifest)
                print(chapter['id'], payload['speaker'], 'cached', flush=True)
                continue
        relative = Path('chapters') / f"{chapter['id']}__{key[:16]}.wav"
        path = destination / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {'id': chapter['id'], 'title': chapter.get('title', chapter['id']), 'voice': payload['speaker'],
                 'fingerprint': key, 'request': payload, 'max_seconds': chapter['max_seconds'],
                 'audio_file': relative.as_posix(), 'status': 'pending'}
        started = time.monotonic()
        try:
            data, content_type = client.request('/tts', payload)
            path.write_bytes(data)
            entry['wav_sha256'] = hashlib.sha256(data).hexdigest()
            if content_type not in ('audio/wav', 'audio/x-wav', 'audio/wave'):
                raise ValueError('Successful response did not declare WAV audio')
            entry.update(pcm_info(data, chapter['max_seconds']))
            entry['status'] = 'accepted'
        except (ValueError, RuntimeError) as error:
            entry.update(status='rejected', error=str(error))
            raise
        finally:
            entry['generation_seconds'] = round(time.monotonic() - started, 3)
            manifest['takes'][key] = entry
            manifest['chapters'][chapter['id']] = entry
            write_json(manifest_path, manifest)
        print(chapter['id'], payload['speaker'], f"{entry['seconds']:.3f}s", flush=True)
    manifest['complete'] = True
    write_json(manifest_path, manifest)
    print(manifest_path, flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, KeyError, OSError) as error:
        print(f'Error: {error}', file=sys.stderr)
        sys.exit(1)
