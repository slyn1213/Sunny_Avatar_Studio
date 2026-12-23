"""Short release cues on the same 960-sample clock as the driving signal."""
import wave

import numpy as np


def _bands(wav, n):
    with wave.open(str(wav), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getnframes()) != (24000, 1, 2, n * 960):
            raise ValueError("Expected one 24 kHz mono PCM tick per video frame")
        frames = np.frombuffer(f.readframes(n * 960), "<i2").reshape(n, 960)
    spec = np.abs(np.fft.rfft(frames * np.hanning(960), axis=1)) / (32768 * 480)

    def band(lo, hi):
        return 20 * np.log10(np.linalg.norm(spec[:, lo:hi], axis=1).clip(1e-6))

    return band(15, 65), band(75, 220)


def release_cues(wav, probability, cut):
    """Require both a local contact peak and a subsequent rise in speech.

    Do not equate all low-energy frames with closed lips. The separate
    rest pass owns sustained silence. No phone labels or text are needed.
    """
    n = len(probability)
    speech, hiss = _bands(wav, n)
    p = np.asarray(probability, dtype=float)
    if not np.isfinite(p).all() or p.ndim != 1:
        raise ValueError("Invalid contact prediction")
    # Use both the held-out decision boundary and local prominence. Do
    # not rescale a nearly constant prediction into a series of stops.
    candidates = []
    for i in range(2, n - 2):
        if p[i] < max(.40, cut - .075) or p[i] < p[i-1] or p[i] <= p[i+1]:
            continue
        j = i + 1 + int(np.argmax(speech[i+1:i+4]))
        rise = speech[j] - speech[i]
        relief = p[i] - min(p[i+1:i+4])
        if speech[j] < -45 or rise < 6 or relief < .075 or hiss[i] > speech[j] + 2:
            continue
        confidence = min(1., .55 + (rise-6)/32 + (p[i]-cut)*2 + relief*.65)
        candidates.append((confidence, rise, i))
    cues = np.zeros(n, dtype="f")
    for strength, _, i in sorted(candidates, reverse=True):
        if not np.any(cues[i-2:i+3]):
            cues[i] = strength
    return cues


def initial_hold(db, cues, quiet_end):
    """Bridge a quiet pre-burst breath to a plosive, never across speech."""
    stops = np.flatnonzero(cues == 1)
    if len(stops) and quiet_end <= stops[0] <= quiet_end + 2:
        if quiet_end >= 5 and np.max(db[:stops[0]]) < -32:
            return int(stops[0]) + 1
    return 0


def release_edges(cues):
    """Weight edges entering contact and the first two steps out of it.

    An edge at i connects i-1 to i. Overlapping detections must not
    double the cost, or prevent the next syllable from opening.
    """
    edges = np.zeros(len(cues), dtype='f')
    for delay in range(min(3, len(cues))):
        np.maximum(edges[delay:], cues[:len(cues)-delay], out=edges[delay:])
    if len(edges):
        edges[0] = 0
    return edges


def opening_edges(speech, cues):
    """Mark the release only when the dry voice rises after a strong stop."""
    phase = np.zeros(len(cues), bool)
    for i in np.flatnonzero(cues > .8):
        if (i+2 < len(cues) and speech[i+2]-speech[i] > 6
                and speech[i+2] > -40 and not cues[i+1:i+3].any()):
            phase[i+1:i+3] = True
    return phase


def replay_cost(history, back, now, *, lookback=12):
    """Follow each active path, not another candidate at the same index."""
    prev = np.arange(len(history[-1]))
    cost = np.zeros((len(prev), len(now)), dtype='f')
    depth = min(lookback, len(history))
    for k in range(1, depth+1):
        if k <= 4:
            cost += 24 * (history[-k][prev,None] == now[None,:])
        elif k < len(history):
            # A single lip shape may recur. Do not replay the same movement.
            prior = history[-k-1][back[-k][prev]]
            repeated = np.flatnonzero(history[-1] == prior)
            if len(repeated):
                cost[repeated] += 18 * (history[-k][prev[repeated],None] == now[None,:])
        if k < depth:
            prev = back[-k][prev]
    return cost


def photographed_closures(patches, gap, teeth):
    """Rank near contacts within this recording, never across speakers.

    Even a small predicted gap can expose the mouth cavity. A dark slit
    lowers the weakest horizontal red band across the central vermilion.
    Exclude bright teeth separately. Leave sparse libraries unconstrained.
    """
    near = (gap < .013) & (teeth < .02)
    if near.sum() < 48:
        return None
    red = patches[:,42:79,75:117,2].astype('f')
    shade = np.percentile(red,10,axis=1).mean(1)
    line = red.mean(2)
    center = np.min((line[:,2:] + line[:,1:-1] + line[:,:-2])/3,1)
    seal = .35*shade + .65*center
    return near & (seal >= np.percentile(seal[near],75))


def pause_contact_cost(loss, pool, cue, quiet, cut_cost):
    """Keep verified contacts when the pause search replaces an entire unit."""
    if pool is None or not np.any(pool):
        return
    # A labelled contact must survive the second search. Its neighbours
    # may trade a softer seal for the continuity of a single real gesture.
    if cue == 1:
        loss[~pool] = np.inf
    else:
        loss[~pool] += quiet * cut_cost


def constrain(target, contact, gap, cues):
    """Taper into an observed close shape; do not synthesize a missing shape."""
    closed = float(np.quantile(gap, .045))
    if closed >= .016:
        return target, contact
    weight = cues.copy()
    # Keep the release side free to open. Reducing both neighbours too
    # makes several adjoining consonants look like a sustained closure.
    weight[:-1] = np.maximum(weight[:-1], .18*cues[1:])
    limit = target - weight * np.maximum(0., target - closed)
    return limit, np.maximum(contact, weight)


def aligned_cues(wav, prob, marks):
    """Place short closures on the actual consonant, not a fixed syllable grid."""
    speech, _ = _bands(wav, len(prob))
    cues = np.zeros(len(prob),'f')
    for index, event in enumerate(marks):
        initial, ms = event['initial'], event['ms']
        if initial not in ('b','p','m'):
            continue
        # Chinese alignment locates a syllable. Locate its low-energy
        # consonant near the onset using the original, unpadded clock.
        center = ms[0]/40 - .5
        indices = np.arange(max(0,int(np.floor(center-1.5))),min(len(prob),int(np.ceil(center+1.5))+1))
        if len(indices)==0:
            continue
        v = speech[indices]
        score = 6*prob[indices] - .7*np.square(indices-center)
        score += np.clip((np.max(v)-v)/6,0,3)
        i=indices[np.argmax(score)]
        cues[i]=1.
        # When the clip starts on a bilabial there is no preceding
        # vowel. Avoid a one-frame flash of teeth before the first stop.
        if index == 0 and i <= 2:
            cues[:i] = 1.
        if initial=='m' and i+1<len(cues) and speech[i+1]<speech[i]+4:
            cues[i+1]=max(cues[i+1],.72)
    return cues
