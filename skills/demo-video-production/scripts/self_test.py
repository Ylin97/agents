#!/usr/bin/env python3
"""Exercise voice switching, caching and media evidence in an isolated temp project.

Uses only a local fake HTTP service and synthetic media; never calls a real TTS
or business system. Requires Python stdlib, ffmpeg and ffprobe.
"""
from array import array
import http.server
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave

SCRIPTS = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


def call(script, *args, ok=True, env=None):
    result = subprocess.run([sys.executable, '-X', 'utf8', str(SCRIPTS / script), *map(str, args)],
                            capture_output=True, encoding='utf-8', env=env)
    if ok and result.returncode:
        raise AssertionError(result.stderr)
    if not ok and not result.returncode:
        raise AssertionError('Command unexpectedly accepted invalid input')
    return result


class Stub(http.server.BaseHTTPRequestHandler):
    properties = {key: {} for key in ('text', 'speaker', 'language', 'instruct', 'seed', 'temperature', 'top_k', 'top_p')}

    def log_message(self, *args):
        pass

    def respond(self, value, status=200, content_type='application/json'):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        if status == 429:
            self.send_header('Retry-After', '0.01')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/health':
            self.respond({'status': 'ready', 'model': 'test-model'})
        elif self.path == '/voices':
            self.respond({'speakers': ['vivian', 'serena'], 'languages': ['chinese', 'english']})
        elif self.path == '/openapi.json':
            self.respond({'paths': {'/tts': {'post': {'requestBody': {'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Request'}}}}}}}, 'components': {'schemas': {'Request': {'properties': self.properties}}}})
        else:
            self.respond({}, 404)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.post_attempts += 1
        if self.server.busy:
            self.respond({}, 429)
            return
        if self.headers.get('Authorization') != 'Bearer FAKE_KEY_FOR_LOCAL_TEST':
            self.respond({}, 401)
            return
        self.server.generated.append(payload)
        frequency = 440 if payload['speaker'] == 'vivian' else 660
        samples = array('h', (int(2000 * math.sin(2 * math.pi * frequency * i / 24000)) for i in range(24000)))
        if sys.byteorder != 'little':
            samples.byteswap()
        data = io.BytesIO()
        with wave.open(data, 'wb') as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(24000); wav.writeframes(samples.tobytes())
        self.respond(data.getvalue(), content_type='audio/wav')


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='demo-skill-test-')
        self.root = Path(self.temp.name)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        self.server.generated = []; self.server.post_attempts = 0; self.server.busy = False
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.01), daemon=True)
        self.thread.start()
        self.config = {'output_dir': 'output', 'storyboard': 'storyboard.json', 'tts': {
            'provider': 'qwen-http', 'base_url': f'http://127.0.0.1:{self.server.server_port}',
            'voice': None, 'language': 'Chinese', 'style': '平稳讲述。', 'model_tag': 'model-1',
            'api_key_env': 'DEMO_SKILL_TEST_KEY', 'request_timeout_seconds': 5,
            'busy_timeout_seconds': .05, 'busy_retry_seconds': .01, 'sampling': {'seed': 42}}}
        self.story = {'chapters': [{'id': 'overview', 'title': '总览', 'narration': '这是一段完整解说。', 'max_seconds': 5},
                                   {'id': 'workflow', 'title': '操作', 'narration': '展示真实操作和结果。', 'max_seconds': 5}]}
        self.env = {**os.environ, 'DEMO_SKILL_TEST_KEY': 'FAKE_KEY_FOR_LOCAL_TEST'}
        self.config_path = self.root / 'config.json'
        self.manifest = self.root / 'output/narration/manifest.json'
        self.save()

    def save(self):
        write(self.config_path, self.config)
        write(self.root / 'storyboard.json', self.story)

    def cli(self, *args, ok=True):
        return call('tts_client.py', '--config', self.config_path, *args, ok=ok, env=self.env)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2); self.temp.cleanup()

    def test_voice_selection_cache_and_history(self):
        self.cli('--list-voices')
        self.assertEqual(len(self.server.generated), 0)
        self.cli(ok=False)  # No hidden default voice.
        self.cli('--voice', 'missing', ok=False)
        self.story['chapters'][0]['voice'] = 'serena'
        self.save()
        self.cli('--voice', 'VIVIAN')  # CLI overrides even a per-chapter voice.
        first = read(self.manifest)
        self.assertTrue(first['complete'])
        self.assertEqual([p['speaker'] for p in self.server.generated], ['vivian', 'vivian'])
        old_files = [self.manifest.parent / e['audio_file'] for e in first['chapters'].values()]
        self.cli('--voice', 'vivian')
        self.assertEqual(len(self.server.generated), 2)
        self.cli('--voice', 'serena', '--chapter', 'overview')
        partial = read(self.manifest)
        self.assertEqual(partial['chapter_order'], ['overview'])
        self.cli('--voice', 'serena')
        result = read(self.manifest)
        self.assertEqual(len(self.server.generated), 4)
        self.assertEqual(len(result['takes']), 4)
        self.assertTrue(all(p.exists() for p in old_files))
        self.assertTrue(all(e['voice'] == 'serena' for e in result['chapters'].values()))
        self.assertNotIn('FAKE_KEY_FOR_LOCAL_TEST', self.manifest.read_text())
        self.assertNotIn('Authorization', self.manifest.read_text())

    def test_config_voice_and_cache_invalidation(self):
        self.config['tts']['voice'] = 'serena'; self.save()
        self.cli('--chapter', 'overview')
        self.assertEqual(self.server.generated[-1]['speaker'], 'serena')
        self.story['chapters'][0]['title'] = '新标题'; self.save()
        self.cli('--chapter', 'overview')
        self.assertEqual(len(self.server.generated), 1)
        self.assertEqual(read(self.manifest)['chapters']['overview']['title'], '新标题')
        for change in ('sampling', 'style', 'model_tag', 'language', 'text'):
            if change == 'sampling': self.config['tts']['sampling']['temperature'] = .7
            elif change == 'style': self.config['tts']['style'] = '清晰技术讲述。'
            elif change == 'model_tag': self.config['tts']['model_tag'] = 'model-2'
            elif change == 'language': self.config['tts']['language'] = 'English'
            else: self.story['chapters'][0]['narration'] += '这是新正文。'
            self.save(); self.cli('--chapter', 'overview')
        self.assertEqual(len(self.server.generated), 6)

    def test_unsupported_controls_and_bounded_busy_wait(self):
        self.config['tts']['sampling']['temperatur'] = .3; self.save()
        self.cli('--voice', 'vivian', ok=False)
        self.assertEqual(self.server.post_attempts, 0)
        del self.config['tts']['sampling']['temperatur']; self.save()
        self.server.busy = True
        started = time.monotonic()
        self.cli('--voice', 'vivian', ok=False)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(len(self.server.generated), 0)
        self.assertFalse(read(self.manifest)['complete'])

    def test_bad_audio_not_accepted_or_reused(self):
        self.story['chapters'][0]['max_seconds'] = .25; self.save()
        self.cli('--voice', 'vivian', ok=False)
        self.assertEqual(len(self.server.generated), 1)  # Stops before the next chapter.
        manifest = read(self.manifest)
        self.assertFalse(manifest['complete'])
        take = next(iter(manifest['takes'].values()))
        self.assertEqual(take['status'], 'rejected')
        self.assertTrue((self.manifest.parent / take['audio_file']).exists())
        self.cli('--voice', 'vivian', ok=False)
        self.assertEqual(len(self.server.generated), 1)

    def test_master_integrity_and_tampered_source(self):
        self.cli('--voice', 'serena')
        assembled = call('assemble_narration.py', '--manifest', self.manifest, '--gap', .2)
        out = Path(json.loads(assembled.stdout)['output_dir'])
        report = read(out / 'assembly.json')
        self.assertAlmostEqual(report['seconds'], 2.2, places=3)
        self.assertTrue(report['aac_full_decode'])
        self.assertTrue(all(e['master_pcm_sha256'] == e['normalized_pcm_sha256'] for e in report['chapters']))
        take = read(self.manifest)['chapters']['overview']
        source = self.manifest.parent / take['audio_file']
        source.write_bytes(source.read_bytes()[:-2])
        call('assemble_narration.py', '--manifest', self.manifest, ok=False)

    def test_media_bounds_and_review_claims(self):
        target = self.root / '成片.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=30:duration=2',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=2',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(target)], check=True)
        timeline = {'fps': 30, 'frames': 60, 'scenes': [
            {'id': 'a', 'from': 0, 'frames': 30, 'captions': [{'text': '示例', 'startMs': 0, 'endMs': 900}]},
            {'id': 'b', 'from': 30, 'frames': 30}]}
        timeline_path = self.root / 'timeline.json'; write(timeline_path, timeline)
        checked = call('check_media.py', '--video', target, '--timeline', timeline_path,
                       '--out', self.root / 'evidence', '--size', '320x180', '--fps', 30)
        report_path = Path(json.loads(checked.stdout)['report']); report = read(report_path)
        self.assertTrue(report['full_decode_pass'])
        self.assertFalse(report['frames_visually_reviewed'])
        self.assertFalse(report['normal_speed_full_playback_performed'])
        indices = read(report_path.parent / 'frames_index.json')
        self.assertTrue({29, 30}.issubset({i['frame'] for i in indices}))
        timeline['scenes'][0]['captions'][0]['endMs'] = 1100; write(timeline_path, timeline)
        call('check_media.py', '--video', target, '--timeline', timeline_path, '--out', self.root / 'bad', ok=False)
        black = self.root / 'black.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=black:s=320x180:r=30:d=1',
                        '-c:v', 'libx264', '-an', str(black)], check=True)
        call('check_media.py', '--video', black, '--out', self.root / 'silent', ok=False)
        silent = call('check_media.py', '--video', black, '--out', self.root / 'silent', '--allow-silent',
                      '--motion-roi', '0:6:8:8:50:50')
        self.assertGreater(json.loads(silent.stdout)['black_candidates'], 0)
        silent_report = read(json.loads(silent.stdout)['report'])
        self.assertEqual(silent_report['motion_regions'][0]['identical_to_previous'], [1, 2, 3, 4, 5])

    def test_frame_clock_motion_and_shared_audio(self):
        target = self.root / 'master.mp4'
        remux = self.root / 'companion.mp4'
        altered = self.root / 'uneven.mp4'
        ffmpeg = ['ffmpeg', '-y', '-v', 'error']
        subprocess.run([*ffmpeg, '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=30:duration=1',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1',
                        '-c:v', 'libx264', '-c:a', 'aac', str(target)], check=True)
        subprocess.run([*ffmpeg, '-i', str(target), '-c', 'copy', str(remux)], check=True)
        subprocess.run([*ffmpeg, '-i', str(target), '-vf', r'select=not(eq(n\,4))',
                        '-fps_mode', 'vfr', '-c:a', 'copy', str(altered)], check=True)
        options = ['--video', target, '--out', self.root / 'check']
        checked = call('check_media.py', *options, '--check-cadence',
                       '--motion-roi', '0:10:0:0:320:180', '--compare-audio', remux)
        report = read(json.loads(checked.stdout)['report'])
        self.assertEqual(report['frame_clock']['frames'], 30)
        self.assertEqual(report['motion_regions'][0]['changed_pairs'], 9)
        self.assertEqual(len(report['shared_audio']['payload_sha256']), 64)
        bad_clock = call('check_media.py', '--video', altered, '--out', self.root / 'bad',
                         '--check-cadence', ok=False)
        self.assertIn('off the constant frame clock', bad_clock.stderr)
        bad_roi = call('check_media.py', *options, '--motion-roi', '27:35:0:0:320:180', ok=False)
        self.assertIn('Unable to read all frames', bad_roi.stderr)
        subprocess.run([*ffmpeg, '-i', str(target), '-c:v', 'copy', '-af', 'volume=0.5', str(remux)], check=True)
        bad_audio = call('check_media.py', *options, '--compare-audio', remux, ok=False)
        self.assertIn('audio stream payload differs', bad_audio.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
