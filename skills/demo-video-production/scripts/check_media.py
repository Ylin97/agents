#!/usr/bin/env python3
"""Decode a video and extract timing evidence; does not claim human review."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

from tts_client import read_json, write_json


def command(argv):
    return subprocess.run(argv, capture_output=True, encoding='utf-8', errors='replace')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def check_frame_clock(video, stream, fps):
    probe = command(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames',
                     '-show_entries', 'frame=best_effort_timestamp', '-of', 'json', str(video)])
    if probe.returncode or probe.stderr.strip():
        raise ValueError('Frame timestamp probe failed: ' + probe.stderr[-1000:])
    timestamps = [int(frame['best_effort_timestamp']) for frame in json.loads(probe.stdout)['frames']]
    declared = stream.get('nb_frames', '')
    if not timestamps or (str(declared).isdigit() and len(timestamps) != int(declared)):
        raise ValueError('Decoded frame timestamps do not match the declared frame count')
    period = 1 / (fps * Fraction(stream['time_base']))
    tolerance = 0 if period.denominator == 1 else 1
    for index, tick in enumerate(timestamps):
        if (index and tick <= timestamps[index - 1]) or abs(tick - timestamps[0] - index * period) > tolerance:
            raise ValueError(f'Frame {index} is off the constant frame clock')
    return {'frames': len(timestamps), 'fps': str(fps), 'time_base': stream['time_base'],
            'first_timestamp_ticks': timestamps[0], 'tolerance_ticks': tolerance}


def audio_payload_hash(video):
    data = command(['ffmpeg', '-v', 'error', '-i', str(video), '-map', '0:a:0',
                    '-c:a', 'copy', '-f', 'hash', '-hash', 'sha256', '-'])
    match = re.fullmatch(r'SHA256=([0-9a-f]{64})', data.stdout.strip())
    if data.returncode or not match:
        raise ValueError(f'Unable to hash the first audio stream of {video}')
    return match[1]


def inspect_motion(video, stream, spec):
    try:
        first, end, x, y, width, height = map(int, spec.split(':'))
    except ValueError as error:
        raise ValueError('Motion region must be FIRST:END:X:Y:WIDTH:HEIGHT') from error
    if not (0 <= first < end - 1 and x >= 0 and y >= 0 and width > 0 and height > 0
            and x + width <= stream['width'] and y + height <= stream['height']):
        raise ValueError(f'Motion region is outside the timeline or frame: {spec}')
    filters = f'trim=start_frame={first}:end_frame={end},format=gray,crop={width}:{height}:{x}:{y}'
    result = command(['ffmpeg', '-v', 'error', '-i', str(video), '-map', '0:v:0',
                      '-vf', filters, '-fps_mode', 'passthrough', '-f', 'framemd5', '-'])
    hashes = [line.rsplit(',', 1)[-1].strip() for line in result.stdout.splitlines()
              if line and not line.startswith('#')]
    if result.returncode or len(hashes) != end - first:
        raise ValueError(f'Unable to read all frames in motion region {spec}')
    unchanged = [index for index in range(first + 1, end)
                 if hashes[index - first - 1] == hashes[index - first]]
    return {'first_frame': first, 'end_frame_exclusive': end, 'region_xywh': [x, y, width, height],
            'changed_pairs': len(hashes) - 1 - len(unchanged), 'identical_to_previous': unchanged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeline', type=Path)
    parser.add_argument('--size', help='Optional expected size, e.g. 1920x1080')
    parser.add_argument('--fps', type=float, help='Optional expected metadata frame rate')
    parser.add_argument('--allow-silent', action='store_true')
    parser.add_argument('--check-cadence', action='store_true', help='Verify all decoded timestamps against a constant frame clock')
    parser.add_argument('--motion-roi', metavar='FIRST:END:X:Y:WIDTH:HEIGHT', action='append', default=[],
                        help='Report consecutive identical frames in a selected region; END is exclusive')
    parser.add_argument('--compare-audio', type=Path, help='Require the first audio stream payload to match this file')
    args = parser.parse_args()
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise ValueError('ffmpeg and ffprobe are required')
    video = args.video.resolve()
    out = args.out.resolve() / video.stem
    out.mkdir(parents=True, exist_ok=True)
    probe = command(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(video)])
    if probe.returncode:
        raise ValueError('ffprobe could not read the media: ' + probe.stderr[-1000:])
    metadata = json.loads(probe.stdout)
    streams = metadata['streams']
    visual = next((s for s in streams if s['codec_type'] == 'video'), None)
    sound = next((s for s in streams if s['codec_type'] == 'audio'), None)
    if visual is None or (sound is None and not args.allow_silent):
        raise ValueError('Video and audio streams required; use --allow-silent only for an intentional silent video')
    fps_fraction = Fraction(visual.get('avg_frame_rate', '0/1'))
    fps = float(fps_fraction)
    duration = float(metadata['format']['duration'])
    if not math.isfinite(fps) or fps <= 0 or duration <= 0:
        raise ValueError('Invalid video duration or frame-rate metadata')
    if args.size:
        match = re.fullmatch(r'(\d+)x(\d+)', args.size)
        if not match or (visual['width'], visual['height']) != tuple(map(int, match.groups())):
            raise ValueError('Video size does not match --size')
    if args.fps is not None and (not math.isfinite(args.fps) or args.fps <= 0 or abs(fps - args.fps) > max(.001, args.fps * .0001)):
        raise ValueError('Video metadata frame rate does not match --fps')
    result = {'video': str(video), 'sha256': digest(video), 'metadata': metadata,
              'full_decode_pass': False, 'frames_visually_reviewed': False,
              'normal_speed_full_playback_performed': False, 'subjective_listening_performed': False}
    report_path = out / 'media_check.json'
    decode = command(['ffmpeg', '-v', 'error', '-i', str(video), '-f', 'null', '-'])
    (out / 'decode.txt').write_text(decode.stderr, encoding='utf-8')
    result['full_decode_pass'] = decode.returncode == 0 and not decode.stderr.strip()
    write_json(report_path, result)
    if not result['full_decode_pass']:
        raise ValueError('Full decode reported errors; inspect decode.txt')
    if args.check_cadence:
        result['frame_clock'] = check_frame_clock(video, visual, fps_fraction)
    if args.motion_roi:
        result['motion_regions'] = [inspect_motion(video, visual, spec) for spec in args.motion_roi]
    if args.compare_audio:
        companion = args.compare_audio.resolve()
        primary_hash, companion_hash = (audio_payload_hash(path) for path in (video, companion))
        if primary_hash != companion_hash:
            raise ValueError('The first audio stream payload differs between the media files')
        result['shared_audio'] = {'companion': str(companion), 'payload_sha256': primary_hash}
    black = command(['ffmpeg', '-hide_banner', '-i', str(video), '-an', '-vf',
                     'blackdetect=d=0.15:pix_th=0.03', '-f', 'null', '-'])
    (out / 'black_detect.txt').write_text('\n'.join(line.rstrip() for line in black.stderr.splitlines()) + '\n', encoding='utf-8')
    if black.returncode:
        raise ValueError('Black-frame detector failed')
    candidates = re.findall(r'black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)', black.stderr)
    result['black_candidates'] = [{'start_seconds': float(a), 'end_seconds': float(b), 'seconds': float(c)} for a, b, c in candidates]
    result['black_candidates_need_review'] = bool(candidates)
    if sound is not None:
        level = command(['ffmpeg', '-hide_banner', '-i', str(video), '-vn', '-af', 'volumedetect', '-f', 'null', '-'])
        (out / 'audio_signal.txt').write_text('\n'.join(line.rstrip() for line in level.stderr.splitlines()) + '\n', encoding='utf-8')
        if level.returncode:
            raise ValueError('Audio signal analysis failed')
        result['audio_levels_dbfs'] = {key: value for key, value in re.findall(r'(mean_volume|max_volume):\s*([-\w.]+) dB', level.stderr)}
    if args.timeline:
        timeline = read_json(args.timeline)
        clock = timeline['fps']
        if not isinstance(clock, (int, float)) or isinstance(clock, bool) or not math.isfinite(clock) or clock <= 0:
            raise ValueError('timeline.fps must be a positive number')
        if abs(clock - fps) > max(.001, fps * .0001):
            raise ValueError('Timeline and video metadata frame rates differ')
        count = visual.get('nb_frames', '')
        count = int(count) if str(count).isdigit() else math.ceil(float(visual.get('duration', duration)) * clock)
        if 'frames' in timeline and abs(timeline['frames'] - count) > 1:
            raise ValueError('Rendered video length does not match timeline.frames')
        selected = {0, count - 1}
        scene_ids = set()
        for scene in timeline.get('scenes', []):
            sid = scene['id']
            if sid in scene_ids:
                raise ValueError('Timeline scene IDs must be unique')
            scene_ids.add(sid)
            start, length = scene['from'], scene['frames']
            if (type(start) is not int or type(length) is not int or start < 0 or length <= 0
                    or start + length > count):
                raise ValueError(f'{sid}: scene outside the rendered video')
            selected.update((start, start + length // 2, start + length - 1))
            if start:
                selected.update((start - 1, start))
            for caption in scene.get('captions', []):
                begin, end = caption['startMs'], caption['endMs']
                if not (0 <= begin < end <= length / clock * 1000 + .001):
                    raise ValueError(f'{sid}: caption exceeds scene bounds')
        folder = out / 'frames'
        folder.mkdir(exist_ok=True)
        extracted = []
        for frame in sorted(selected):
            target = folder / f'f{frame:09}.jpg'
            capture = command(['ffmpeg', '-y', '-v', 'error', '-ss', str(frame / clock), '-i', str(video),
                               '-frames:v', '1', '-q:v', '2', str(target)])
            if capture.returncode or not target.is_file() or target.stat().st_size == 0:
                raise ValueError(f'Failed to extract frame {frame}')
            extracted.append({'frame': frame, 'seconds': frame / clock, 'file': target.relative_to(out).as_posix()})
        write_json(out / 'frames_index.json', extracted)
        result['timeline_bounds_pass'] = True
        result['sampled_frames'] = len(extracted)
        result['frames_index'] = 'frames_index.json'
    write_json(report_path, result)
    print(json.dumps({'report': str(report_path), 'decode_pass': True,
                      'black_candidates': len(result['black_candidates']),
                      'sampled_frames': result.get('sampled_frames', 0)}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        sys.exit(1)
