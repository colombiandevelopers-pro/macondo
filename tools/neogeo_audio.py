# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Original YM2610 ADPCM-A encoder and deterministic V-ROM/table builder.

Codec arithmetic is the documented 12-bit Yamaha variant of IMA ADPCM; no
third-party sound runtime or encoder is linked/embedded. GPL-2.0.
"""
from pathlib import Path

RATE=18518
STEPS=(16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,
       173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552)
ADJUST=(-1,-1,-1,-1,2,5,7,9)


def resample(samples,rate):
    if not samples or not 1000<=rate<=48000:
        raise ValueError('ADPCM conversion needs nonempty 1-48 kHz PCM')
    count=(len(samples)*RATE+rate-1)//rate
    count=(count+511)//512*512
    if count>2*1024*1024:
        raise ValueError('A Neo Geo ADPCM-A sample must fit a 1 MiB ROM page (about 113 seconds).')
    result=[]
    for i in range(count):
        position=i*rate
        index,fraction=divmod(position,RATE)
        if index>=len(samples):
            value=0
        else:
            a=samples[index]; b=samples[min(index+1,len(samples)-1)]
            value=(a*(RATE-fraction)+b*fraction)//RATE
        result.append(value)
    return result


def encode(samples):
    predictor=0; step_index=0; result=bytearray(); high=None
    for sample in samples:
        difference=(sample>>4)-predictor
        sign=8 if difference<0 else 0
        distance=abs(difference); step=STEPS[step_index]
        magnitude=0
        for flag,threshold in ((4,step),(2,step>>1),(1,step>>2)):
            if distance>=threshold:
                distance-=threshold; magnitude|=flag
        nibble=sign|magnitude
        delta=((2*magnitude+1)*step)>>3
        predictor=max(-2048,min(2047,predictor+(-delta if sign else delta)))
        step_index=max(0,min(48,step_index+ADJUST[magnitude]))
        if high is None: high=nibble<<4
        else: result.append(high|nibble); high=None
    if high is not None: result.append(high)
    return bytes(result)


def build(assets,project):
    if len(assets)>64:
        raise ValueError('Neo Geo sound driver supports at most 64 sound/music assets.')
    data=bytearray(); table=[]; metadata=[]
    for asset in assets:
        samples=resample(asset['samples'],asset['rate'])
        encoded=encode(samples)
        # ADPCM-A's stop comparison wraps at the 1 MiB page boundary.
        if len(data)//0x100000!=(len(data)+len(encoded)-1)//0x100000:
            data.extend(bytes((-len(data))%0x100000))
        begin=len(data); data.extend(encoded)
        if len(data)>16*1024*1024:
            raise ValueError('Neo Geo ADPCM ROM exceeds 16 MiB.')
        table.append((begin//256,(len(data)-1)//256))
        metadata.append({'id':asset['id'],'type':asset['type'],'rate':RATE,'count':len(samples)})
    size=128*1024
    while size<len(data): size*=2
    (project/'macondo-v1.bin').write_bytes(bytes(data).ljust(size,b'\0'))
    lines=[f'sample_count equ {len(table)}','sample_table:']
    lines.extend(f'        dw ${start:04x},${end:04x}' for start,end in table)
    if not table: lines.append('        dw 0,0')
    (project/'sound_table.inc').write_text('\n'.join(lines)+'\n',encoding='ascii')
    return metadata
