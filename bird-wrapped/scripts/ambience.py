"""Find persistent tones in 24 kHz background audio. No audio leaves this process tree."""
import array
from collections import namedtuple
import math
from statistics import median
import subprocess
import sys

RATE = 24000
HALF = RATE//2
# The measured peaks drift slightly above multiples of 60 Hz.
SPACING = 60.03


def power(frame, hz):
    """Goertzel power at a single frequency, without a numerical library."""
    coefficient = 2*math.cos(2*math.pi*hz/RATE)
    u = v = 0.
    for x in frame:
        u, v = x+coefficient*u-v, u
    return u*u+v*v-coefficient*u*v


def windows(samples, scale, channels, quiet, limit):
    """Sample complete half-second windows across only the supplied intervals."""
    starts = [i for a,b in quiet for i in range(a, b-HALF+1, HALF)]
    count = min(limit, len(starts))
    if count < 6:
        return []
    window = [math.sin(math.pi*i/(HALF-1))**2/scale for i in range(HALF)]
    frames = []
    for j in range(count):
        pos = starts[(2*j+1)*len(starts)//(2*count)]*channels
        for ch in range(channels):
            segment = samples[pos+ch:pos+HALF*channels:channels]
            frames.append([a*w for a,w in zip(segment,window,strict=True)])
    return frames


def persistent(frames, channels, hz):
    # Require ~6 dB over the two nearby sidebands in most windows of one channel.
    hits = [0]*channels
    for i,frame in enumerate(frames):
        peak = power(frame,hz)
        if peak > .001 and peak > 2*(power(frame,hz-11)+power(frame,hz+11)):
            hits[i%channels] += 1
            if hits[i%channels] > len(frames)/(2*channels):
                return True
    return False


def tones(samples, scale, channels, quiet):
    frames = windows(samples, scale, channels, quiet, 16)
    ring = persistent(frames, channels, 367)
    # A lone pitched sound does not establish an electrical harmonic series.
    harmonics = 0
    for n in range(16,51):
        if persistent(frames, channels, n*SPACING):
            harmonics += 1
            if harmonics == 4:
                return ring, True
    return ring, False


# Centre (Hz), maximum reduction (dB) and width (Hz) for the dawn background.
DAWN_LINES = ((430.6,16.5,2.45), (1182.0,16.0,2.65))
Dawn = namedtuple("Dawn", "low high rumble wash")


def dawn_profile(samples, scale, channels, quiet):
    """Require sustained evidence for each correction. Silence and brief calls pass."""
    frames = windows(samples, scale, channels, quiet, 32)
    low,high = (persistent(frames,channels,hz) for hz,_,_ in DAWN_LINES)
    rumble = [0]*channels
    wash = [0]*channels
    for i,frame in enumerate(frames):
        # Sparse evidence in one bin cannot establish a diffuse low-mid wash.
        bass = sum(power(frame,hz) for hz in range(36,116,4))/20
        mid = median(power(frame,hz) for hz in (192,284,373,510,665,811,990,1151,1335))
        upper = median(power(frame,hz) for hz in (1880,2090,2510,3220,3790))
        # Power thresholds use the same normalized Hann window as the line test.
        if bass > .04 and (bass > 4*mid or (low and high)):
            rumble[i%channels] += 1
        if mid > .04 and mid > 3*upper:
            wash[i%channels] += 1
    half = len(frames)/(2*channels)
    return Dawn(low,high,max(rumble)>half,max(wash)>half)


def dawn_filters(profile):
    """Only for a reviewed background layer, before mixing any calls."""
    for enabled,(hz,depth,width) in zip(profile[:2],DAWN_LINES,strict=True):
        if enabled:
            yield f"-{depth}*exp(-0.5*pow((f-{hz})/{width},2))"
    if profile.rumble:
        yield "-10/(1+pow(f/133,10))"
    if profile.wash:
        yield ("-2.9*pow(sin(PI/2*clip((f-95)/125,0,1)),2)"
               "*pow(sin(PI/2*clip((1690-f)/370,0,1)),2)")


def clean(pcm, *, channels=1, floating=False, quiet=None, loop=False, dawn=False):
    """Return aligned PCM or the original bytes on a clean bed. Mix calls separately."""
    kind, fmt, scale = ("f", "f32le", 1) if floating else ("h", "s16le", 32768)
    samples = array.array(kind, pcm)
    if sys.byteorder != "little":
        samples.byteswap()
    if channels not in (1,2) or len(samples)%channels:
        raise ValueError("Expected complete mono or stereo frames")
    if quiet is None:
        quiet = [(0,len(samples)//channels)]
    ring,buzz = tones(samples,scale,channels,quiet)
    # Keep the stereo image aligned and correct FFmpeg's FIR delay in samples.
    dips = list(dawn_filters(dawn_profile(samples,scale,channels,quiet))) if dawn else []
    if not (ring or buzz or dips):
        return pcm
    if ring:
        dips.append("-24*exp(-0.5*pow((f-367)/2.4,2))")
    if buzz:
        dips.append("if(between(f,950,8180),-23*exp(-0.5*pow("
                    f"(f-{SPACING}*round(f/{SPACING}))/min(2.9,1.2+0.0004*f),2)),0)")
    effect = "firequalizer=gain='"+"+".join(dips)+"':delay=0.5:accuracy=0.5"
    delay = HALF*channels*samples.itemsize
    if loop:
        pcm = pcm[-delay:]+pcm+pcm[:delay]
    args = ["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","pipe",
            "-f",fmt,"-ar",str(RATE),"-ac",str(channels),"-i","pipe:0",
            "-af",effect,"-f",fmt,"pipe:1"]
    try:
        data = subprocess.run(args,input=pcm,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              check=True,timeout=120).stdout
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError("Background cleanup needs local FFmpeg with firequalizer support") from exc
    if len(data) != len(pcm)+2*delay:
        raise ValueError("Unexpected delay while cleaning the background")
    trim = 2*delay if loop else delay
    return data[trim:-trim]
