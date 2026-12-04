"""Repair the Reachy USB playback controls and play a stereo voice test."""
import audioop
import datetime
import json
from pathlib import Path
import subprocess
import tempfile
import time
import wave

from desktop_paths import SDK_ROOT as ROOT


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=12)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f'{args[0]} failed')
    return result.stdout.strip()


def usb_card():
    for path in Path('/proc/asound').glob('card[0-9]*/usbid'):
        if path.read_text().strip().lower() == '38fb:1001':
            return path.parent.name[4:]
    raise RuntimeError('Reachy audio USB card is missing.')


def stereo_voice(path):
    with wave.open('/usr/share/sounds/alsa/Front_Center.wav','rb') as src:
        samples = src.readframes(src.getnframes())
        assert src.getnchannels() == 1 and src.getsampwidth() == 2
        mono, _ = audioop.ratecv(samples,2,1,src.getframerate(),16000,None)
    # Give the USB amplifier time to wake, then repeat the phrase.
    stereo = audioop.tostereo(mono,2,1,1)
    silence = bytes(16000*2*2//2)
    with wave.open(str(path),'wb') as dst:
        dst.setparams((2,2,16000,0,'NONE','not compressed'))
        dst.writeframes(silence+stereo+silence+stereo)


def mixer_values(output):
    return next((line.strip() for line in output.splitlines() if line.strip().startswith(': values=')),output.strip())


def playback_probe(path, sink, stream, report):
    with subprocess.Popen(['paplay','--device='+sink,'--channel-map=front-left,front-right',str(path)],
                          stderr=subprocess.PIPE, text=True) as player:
        deadline = time.monotonic()+12
        report['usb_playback_observed'] = False
        while player.poll() is None:
            try:
                playback = stream.read_text().partition('Playback:')[2].partition('Capture:')[0]
                if 'Status: Running' in playback:
                    report['usb_playback_observed'] = True
            except OSError as exc:
                report['usb_status_error'] = str(exc)
            if time.monotonic() > deadline:
                player.kill()
                raise RuntimeError('Speaker playback timed out.')
            time.sleep(.1)
        if player.returncode:
            raise RuntimeError(player.stderr.read().strip() or 'Speaker playback failed.')


def repair():
    from desktop_media import audio_device
    report = {'time':datetime.datetime.now().astimezone().isoformat(),'steps':[]}
    try:
        card = usb_card()
        sink = audio_device('sinks')
        report.update(card=card,sink=sink)
        def mixer(control, index, value):
            key = f"name='PCM Playback {control}',index={index}"
            before = run('amixer','-c',card,'cget',key)
            step = {'control':key,'before':mixer_values(before)}
            report['steps'].append(step)
            step['after'] = mixer_values(run('amixer','-c',card,'cset',key,value))
        report['mute_before'] = run('pactl','get-sink-mute',sink)
        report['volume_before'] = run('pactl','get-sink-volume',sink)
        run('pactl','set-sink-volume',sink,'55%')
        # The XMOS board exposes one master gate and a separate stereo gate.
        # Enable master gain before unmuting, with stereo volume set by Pulse.
        mixer('Volume',1,'100%')
        mixer('Switch',1,'on')
        mixer('Switch',0,'on,on')
        run('pactl','set-sink-mute',sink,'0')
        report['volume_after'] = run('pactl','get-sink-volume',sink)
        report['mute_after'] = run('pactl','get-sink-mute',sink)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'voice.wav'
            stereo_voice(path)
            playback_probe(path,sink,Path('/proc/asound')/('card'+card)/'stream0',report)
        report['result'] = 'Ubuntu completed stereo playback.'
        return 'Speaker unmuted and tested at 55%. Did you hear “Front Center” twice?'
    except Exception as exc:
        report['error'] = str(exc)
        raise
    finally:
        dest = ROOT/'runtime'/'last-speaker-repair.json'
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(report,indent=2))
