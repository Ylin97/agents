#!/usr/bin/env python3
"""Master accepted whole chapters, keeping their processed PCM uninterrupted."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import wave

from tts_client import fingerprint, pcm_info, read_json, write_json


def run(command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        raise ValueError('Media command failed: ' + result.stderr[-1500:])
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--gap', type=float, default=0.6, help='Silence between chapters, in seconds')
    parser.add_argument('--sample-rate', type=int, default=48000)
    parser.add_argument('--lufs', type=float, default=-18)
    parser.add_argument('--true-peak', type=float, default=-2)
    parser.add_argument('--lra', type=float, default=7)
    args = parser.parse_args()
    if not shutil.which('ffmpeg'):
        raise ValueError('ffmpeg is required')
    if args.sample_rate <= 0 or not all(math.isfinite(x) for x in (args.gap, args.lufs, args.true_peak, args.lra)) or args.gap < 0:
        raise ValueError('Use a positive sample rate, nonnegative gap, and finite audio settings')
    source_manifest = args.manifest.resolve()
    manifest = read_json(source_manifest)
    order = manifest.get('chapter_order', [])
    if not manifest.get('complete') or not order or len(order) != len(set(order)):
        raise ValueError('Manifest must be complete for a nonempty, unique chapter order')
    entries = []
    for cid in order:
        entry = manifest['chapters'][cid]
        if not re.fullmatch(r'[A-Za-z0-9_-]+', cid) or entry.get('status') != 'accepted':
            raise ValueError('Only accepted chapters with safe IDs may be assembled')
        path = source_manifest.parent / entry['audio_file']
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != entry['wav_sha256']:
            raise ValueError(f'{cid}: source WAV hash changed; inspect or regenerate the take')
        pcm_info(data)
        entries.append((cid, entry, path))
    settings = {'gap_seconds': args.gap, 'sample_rate': args.sample_rate, 'channels': 1,
                'lufs': args.lufs, 'true_peak': args.true_peak, 'lra': args.lra}
    profile = fingerprint({'settings': settings, 'chapters': [(cid, e['wav_sha256']) for cid, e, _ in entries]})
    out = args.out.resolve() if args.out else source_manifest.parent / 'assembled' / profile[:16]
    out.mkdir(parents=True, exist_ok=True)
    (out / 'chapters').mkdir(exist_ok=True)
    records = []
    gap_frames = round(args.gap * args.sample_rate)
    master_path = out / 'narration.wav'
    with wave.open(str(master_path), 'wb') as master:
        master.setnchannels(1)
        master.setsampwidth(2)
        master.setframerate(args.sample_rate)
        position = 0
        for index, (cid, entry, path) in enumerate(entries):
            normalized = out / 'chapters' / f'{cid}.wav'
            filters = f'aformat=channel_layouts=mono,loudnorm=I={args.lufs}:TP={args.true_peak}:LRA={args.lra}'
            run(['ffmpeg', '-y', '-v', 'error', '-i', str(path), '-af', filters,
                 '-ar', str(args.sample_rate), '-ac', '1', '-c:a', 'pcm_s16le', str(normalized)])
            if index:
                left = gap_frames
                while left:
                    count = min(left, args.sample_rate)
                    master.writeframesraw(b'\0' * count * 2)
                    left -= count
                position += gap_frames
            digest = hashlib.sha256()
            with wave.open(str(normalized)) as chapter:
                if (chapter.getnchannels(), chapter.getsampwidth(), chapter.getframerate()) != (1, 2, args.sample_rate):
                    raise ValueError('Normalized chapter has unexpected PCM format')
                frames = chapter.getnframes()
                while True:
                    data = chapter.readframes(args.sample_rate)
                    if not data:
                        break
                    digest.update(data)
                    master.writeframesraw(data)
            records.append({'id': cid, 'title': entry.get('title', cid), 'voice': entry['voice'],
                            'source_wav_sha256': entry['wav_sha256'], 'start_sample': position,
                            'samples': frames, 'start_seconds': position / args.sample_rate,
                            'seconds': frames / args.sample_rate,
                            'normalized_audio': normalized.relative_to(out).as_posix(),
                            'normalized_pcm_sha256': digest.hexdigest()})
            position += frames
    with wave.open(str(master_path)) as master:
        if master.getnframes() != position:
            raise ValueError('Written master length does not match the chapter layout')
        for record in records:
            master.setpos(record['start_sample'])
            digest = hashlib.sha256()
            left = record['samples']
            while left:
                data = master.readframes(min(left, args.sample_rate))
                if not data:
                    raise ValueError('Master ended inside a chapter')
                digest.update(data)
                left -= len(data) // 2
            record['master_pcm_sha256'] = digest.hexdigest()
            if record['master_pcm_sha256'] != record['normalized_pcm_sha256']:
                raise ValueError('A chapter was altered or interrupted in the written master')
    aac = out / 'narration.m4a'
    run(['ffmpeg', '-y', '-v', 'error', '-i', str(master_path), '-c:a', 'aac', '-b:a', '192k', str(aac)])
    run(['ffmpeg', '-v', 'error', '-i', str(aac), '-f', 'null', '-'])
    result = {'source_manifest': str(source_manifest), 'profile': profile, 'settings': settings,
              'chapters': records, 'seconds': position / args.sample_rate,
              'master_wav': master_path.name, 'master_aac': aac.name, 'aac_full_decode': True,
              'chapter_pcm_integrity_checked': True, 'subjective_listening_performed': False}
    write_json(out / 'assembly.json', result)
    print(json.dumps({'output_dir': str(out), 'seconds': result['seconds'], 'chapters': len(records)}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, wave.Error) as error:
        print(f'Error: {error}', file=sys.stderr)
        sys.exit(1)
