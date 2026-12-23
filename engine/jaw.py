"""Separate the original speaker's jaw beat from the incoming articulation.

All distances are measured at a normalised outer-eye span of 200 px. Keep
the shot, slow pose and lip pixels intact. No temporal blending of pictures.
"""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d


def _runs(valid):
    edges = np.flatnonzero(np.diff(np.r_[False, valid, False]))
    return (slice(a, b) for a, b in edges.reshape(-1, 2))


def patch_origins(q):
    """Do not let a missing face poison neighbouring valid transforms."""
    shift = np.stack([q[:,[61,291,13,14],0].mean(1)*.66,
                      .255+(.5*(q[:,13,1]+q[:,0,1])-.21)*.55],1)
    for run in _runs(np.isfinite(shift).all(1)):
        shift[run] = gaussian_filter1d(shift[run], 1.35, axis=0)
    return np.array([96,58])-200*shift


def _grid(xs, ys):
    return np.array([(x, y) for x in xs for y in ys], np.float32)


def plate_start(velocity, valid, length):
    """Pick one uninterrupted interval, independently of the new speech."""
    speed = np.asarray(velocity, dtype=float)
    good = np.asarray(valid, bool)
    if (speed.ndim != 1 or speed.shape != good.shape or not 1 <= length <= len(speed)
            or not np.isfinite(speed).all()):
        raise ValueError("Invalid plate motion track")
    view = np.lib.stride_tricks.sliding_window_view
    missed = view(~good, length).sum(1)
    rms = np.sqrt(np.mean(view(speed, length)**2, axis=1))
    # A low average can conceal a single stroke outside the warp budget.
    # Avoid such a shot when a fully tracked alternative fits the budget.
    track = np.cumsum(speed)
    need = np.abs(gaussian_filter1d(track,4.5)-track)
    excess = view(need,length).max(1) > 9.
    if np.any((missed==0) & ~excess):
        missed = missed + excess
    return int(np.lexsort((rms, missed))[0])


def _motion(prev, cur, points, split, window=25):
    kw = dict(winSize=(window, window), maxLevel=2, minEigThreshold=5e-6)
    dst, ok, err = cv2.calcOpticalFlowPyrLK(prev, cur, points, None, **kw)
    back, valid, _ = cv2.calcOpticalFlowPyrLK(cur, prev, dst, None, **kw)
    good = ((ok.ravel() > 0) & (valid.ravel() > 0) & (err.ravel() < 11)
            & (np.linalg.norm(back - points, axis=1) < 1.35))
    dy = (dst - points)[:, 1]
    head = dy[:split][good[:split]]
    jaw = dy[split:][good[split:]]
    if len(head) < split * .35 or len(jaw) < (len(points)-split) * .38:
        return 0., False
    v = float(np.median(jaw) - np.median(head))
    return (v, True) if abs(v) <= 13 else (0., False)


def _clear_chin(img, center, reach=20):
    # Be conservative around a high collar or a hand crossing the chin.
    # A strong transverse edge within the support is unsafe to warp.
    x, y = np.rint(center).astype(int)
    band = img[y-16:y+reach+3, x-62:x+63]
    if band.shape != (reach+19,125) or np.min(band) == 0:
        return False
    diff = cv2.absdiff(band[4:], band[:-4])
    return not any(np.mean(np.max(cols, axis=0) > 48) > .68
                   for cols in np.array_split(diff, 3, axis=1))


def _coupling(velocity, reliable, native):
    """Estimate chin travel per unit of lower-lip travel on the unedited shot."""
    dx = np.diff(native)
    dy = np.asarray(velocity, float)[1:]
    ok = np.asarray(reliable, bool)
    use = ok[:-1] & ok[1:] & np.isfinite(dx + dy) & (abs(dx) > 1.)
    if use.sum() < 12:
        return .58
    # A single bad track or a swallow must not set the gain of the whole take.
    x, y = dx[use], dy[use]
    slope = .58
    for _ in range(3):
        w = 1 / (np.maximum(1., abs(y - slope*x)/1.5) * np.maximum(1., (x/6.)**2))
        slope = np.dot(w*x, y) / np.dot(w*x, x)
    return float(np.clip(slope, .38, .75))


def _lip_step(previous, current, previous_y, current_y):
    """Return vertical patch-space motion and confidence for one transition."""
    height, width = previous.shape
    x0, x1 = width//2-34, width//2+35
    y0, y1 = int(round(previous_y))-7, int(round(previous_y))+9
    if y0 < 4 or y1 > height-4 or not 7 <= current_y < height-7:
        return 0., 0.
    predicted = current_y - previous_y
    if abs(predicted) > 12:
        return 0., 0.
    points = cv2.goodFeaturesToTrack(previous[y0:y1, x0:x1], 28, .012, 3, blockSize=5)
    if points is None or len(points) < 5:
        return 0., 0.
    points += np.array([x0, y0], np.float32)
    guess = points + np.array([0., predicted], np.float32)
    options = dict(winSize=(15, 15), maxLevel=1,
                   criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 20, .02))
    dest, forward, error = cv2.calcOpticalFlowPyrLK(previous, current, points, guess,
                                                  flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **options)
    if dest is None:
        return 0., 0.
    back, reverse, _ = cv2.calcOpticalFlowPyrLK(current, previous, dest, None, **options)
    if back is None:
        return 0., 0.
    steps = (dest-points)[:, 0]
    fb = np.linalg.norm((back-points)[:, 0], axis=1)
    keep = ((forward.ravel() > 0) & (reverse.ravel() > 0) & (error.ravel() < 18) &
            (fb < .75) & (abs(steps[:, 0]) < 7) & (abs(steps[:, 1]-predicted) < 4.))
    if keep.sum() < 5:
        return 0., 0.
    center = np.median(steps[keep, 1])
    keep &= abs(steps[:, 1]-center) <= 1.8
    if keep.sum() < 5 or np.ptp(points[keep, 0, 0]) < 19:
        return 0., 0.
    center = float(np.median(steps[keep, 1]))
    deviation = abs(center-predicted)
    if deviation > 3. or (abs(predicted) > 1.5 and center*predicted < 0):
        return 0., 0.
    confidence = min(1., float(keep.sum())/12) * (1.-deviation/3.)
    return center, confidence


def _fit_skin(anchor, velocity, confidence):
    """Constrain drift with positions and lightly regularize acceleration."""
    from scipy.sparse import diags
    from scipy.sparse.linalg import spsolve

    n = len(anchor)
    if n < 3 or not confidence.any():
        return anchor.copy()
    delta = diags((-np.ones(n-1), np.ones(n-1)), (0, 1), shape=(n-1, n), format='csr')
    accel = delta[1:]-delta[:-1]
    residual = np.clip(velocity-np.diff(anchor), -1.5, 1.5)
    weight = 1.65*confidence
    # Solve a correction to the absolute track. Weak texture cannot accumulate drift.
    system = diags(np.ones(n)) + delta.T @ diags(weight) @ delta + .14*(accel.T @ accel)
    correction = spsolve(system.tocsc(), delta.T @ (weight*residual))
    return anchor + correction


def _skin_shift(native, target, valid, offset, origin_y, source, selected):
    """Match the nearer skin to relative lip motion, independently of the rim."""
    move = np.zeros(len(native))
    for run in _runs(valid):
        delta = target[run] - native[run]
        slow = gaussian_filter1d(delta, 10.)
        # The filmed chin stays put at rest. Never transfer face length.
        anchor = .9*(gaussian_filter1d(target[run], .45)-native[run]-slow)
        if source is None or selected is None:
            move[run] = anchor
            continue
        velocity = np.zeros(len(anchor)-1)
        confidence = np.zeros_like(velocity)
        old = cv2.cvtColor(source[run.start], cv2.COLOR_BGR2GRAY)
        new = cv2.cvtColor(selected[run.start], cv2.COLOR_BGR2GRAY)
        for local, i in enumerate(range(run.start+1, run.stop)):
            old_next = cv2.cvtColor(source[i], cv2.COLOR_BGR2GRAY)
            new_next = cv2.cvtColor(selected[i], cv2.COLOR_BGR2GRAY)
            y0, y1 = origin_y[i-1], origin_y[i]
            a, aw = _lip_step(old, old_next, native[i-1]+y0, native[i]+y1)
            b, bw = _lip_step(new, new_next, target[i-1]+y0, target[i]+y1)
            velocity[local] = .9*(b-a-(slow[local+1]-slow[local]))
            confidence[local] = min(aw, bw)
            old, new = old_next, new_next
        move[run] = _fit_skin(anchor, velocity, confidence)
    trust = np.clip(1.-4.*gaussian_filter1d((~np.asarray(valid,bool)).astype(float), 1.6), 0., 1.)
    return np.clip(move*trust, np.maximum(-9., offset-5.), np.minimum(9., offset+5.))


def trajectory(velocity, reliable, lip, *, native=None, gain=None, drive=None):
    # Remove only fast motion relative to the rigid face. Symmetric filters
    # avoid a causal lag. Suppress isolated spikes at donor switches.
    reliable = np.asarray(reliable, bool)
    offset = np.zeros(len(reliable))
    def low(a, scale):
        return gaussian_filter1d(np.asarray(a, float), scale, mode='reflect')
    for run in _runs(reliable):
        track = np.cumsum(velocity[run])
        if native is None:
            intended = .58 * (low(lip[run], 1.15) - low(lip[run], 4.5))
        else:
            # Compare both lips in the same nose-relative coordinates. Remove
            # the old syllable from the plate, preserving pose and slow drift.
            # A symmetric sub-frame filter keeps rapid releases in time.
            target, old = lip[run], native[run]
            signal = low(target, .5) - low(old, 4.5) - low(target-old, 10.)
            intended = gain * signal
            drive[run] = intended
        want = low(track, 4.5) - track + intended
        # Distribute the uncorrectable residual over neighbouring frames
        # instead of leaving a sharp bounce where displacement saturates.
        residual = np.zeros_like(want)
        if np.max(np.abs(want)) > 9.:
            for _ in range(40):
                prior = low(residual, 1.)
                residual = np.clip(.94 * prior, -9.-want, 9.-want)
        offset[run] = want + residual
    # Invalid optical measurements cannot authorise a large deformation.
    weight = np.clip(1 - 4*low(~reliable, 1.6), 0, 1)
    return np.clip(offset, -9., 9.) * weight


class JawTrack:
    def __init__(self, q, start, donors, *, coupled=False):
        rows = q[start:start+len(donors)]
        # Same alignment as atlas.map_video, in canonical patch coordinates.
        origin = patch_origins(q)
        self.centers = origin[start:start+len(donors)] + rows[:,152]*200
        self.coupled = coupled
        if coupled:
            self.native = 200*rows[:,17,1]
            self.origin_y = origin[start:start+len(donors),1]
            self.lip = (200*q[donors,17,1] + origin[donors,1]
                        - origin[start:start+len(donors),1])
            self.drive = np.zeros(len(rows))
        else:
            self.lip = 200*(q[donors,17,1]-q[donors,0,1])
        self.head = _grid(range(55,246,16), [24,45,69])
        self.vel, self.valid = [], []
        self.room = []
        self.reach = np.full(len(rows), 20.)
        self.fine = np.zeros(len(rows))
        self.last = None
        self.good = False
        self.chin = _grid(range(-40,41,7),range(-20,19,7))

    def observe(self, frame, matrix, *, retry=False):
        i = len(self.vel)
        tr = matrix.copy()
        tr[:,2] += [54,70]
        cyx = self.centers[i]
        ok = bool(58 < cyx[0] < 134 and 124 < cyx[1] < 174)
        img = cv2.warpAffine(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),tr,(300,300))
        height, width = frame.shape[:2]
        x,y = cv2.invertAffineTransform(matrix) @ np.r_[cyx,1.]
        ok = ok and 60 < x < width-60 and 50 < y < height-40
        ok = ok and _clear_chin(img, cyx+[54,70])
        self.room.append(ok and _clear_chin(img, cyx+[54,70], 43))
        v, trust = 0., ok and i==0
        if ok and self.good:
            zone = self.chin+self.centers[i-1]+[54,70]
            pts = np.vstack([self.head,zone]).astype('f')
            v, trust = _motion(self.last,img,pts,len(self.head))
            if retry and not trust and self.room[-1] and self.room[-2]:
                # A larger search is safe only on two unobstructed frames.
                # Keep the same round-trip and point-count checks.
                v, trust = _motion(self.last,img,pts,len(self.head),49)
        self.last, self.good = img, ok
        self.vel.append(v)
        self.valid.append(trust)

    def solve(self, source=None, selected=None):
        options = {}
        if self.coupled:
            self.gain = _coupling(self.vel, self.valid, self.native)
            options.update(native=self.native, gain=self.gain, drive=self.drive)
        self.offset = trajectory(self.vel, self.valid, self.lip, **options)
        self.offset[~np.array(self.valid)] = 0
        # Shorten the taper before an obstruction. Restore the full, gentle
        # taper only after several clear frames to avoid a flickering edge.
        for run in _runs(self.room):
            ramp = np.arange(run.stop-run.start)
            self.reach[run] += 23*np.minimum(1, np.minimum(ramp,ramp[::-1])/5)
        audit = dict(jaw_offset=self.offset,jaw_reliable=self.valid,jaw_velocity=self.vel,
                     jaw_reach=self.reach)
        if self.coupled:
            self.skin = _skin_shift(self.native, self.lip, self.valid, self.offset,
                                    self.origin_y, source, selected)
            audit.update(jaw_gain=self.gain, jaw_drive=self.drive, lip_track=self.lip,
                         jaw_skin=self.skin)
        return audit

    def apply(self, frame, matrix, i):
        # Inverse map a small band below the lip. Fade out BEFORE the sides
        # of the neck. Never pull the face, collar or camera as a whole.
        cx,cy = self.centers[i]
        inv = cv2.invertAffineTransform(matrix)
        delta = self.offset[i]
        mask = np.zeros(frame.shape[:2],bool)
        fine = self.fine[i]
        if abs(delta) < .05:
            delta = 0.
        skin = self.skin[i] if self.coupled else delta
        if delta == 0. and abs(fine)<.025 and abs(skin)<.025:
            # The compositor writes the lips in place. Keep the reference
            # independent even when the jaw itself needs no correction.
            return frame.copy(), mask
        x,y = inv @ np.r_[cx,cy,1.]
        radius = int(np.ceil(110*np.linalg.norm(inv[:,1])))
        h,w = frame.shape[:2]
        roi = np.s_[max(0,int(y)-radius):min(h,int(y)+radius+1),
                    max(0,int(x)-radius):min(w,int(x)+radius+1)]
        yy,xx = np.mgrid[roi].astype('f')
        u = matrix[0,0]*xx+matrix[0,1]*yy+matrix[0,2]-cx
        v = matrix[1,0]*xx+matrix[1,1]*yy+matrix[1,2]
        def smooth(t):
            t = np.clip(t,0,1)
            return t*t*(3-2*t)
        # The opaque lip is composited last. Join the skin under the centre
        # of the lower lip to the independently tracked edge in one remap.
        rise = smooth((v-96)/max(cy-106,26))
        reach = self.reach[i]
        fall = smooth((cy+reach-v)/(24+11*(reach-20)/23))
        width = 86-22*smooth((v-cy+22)/41)
        flow = delta*rise*fall*smooth((width-abs(u))/42)
        if self.coupled:
            near = smooth((v-82)/22)
            to_edge = smooth((v-cy+29)/27)
            centre = (skin+(delta-skin)*to_edge)*near*fall
            flow += (centre-flow)*smooth((52-abs(u))/24)
        if fine:
            # The lip compositor extends to row 108. Keep a guard band.
            flow += fine*smooth((v-112)/max(cy-119,12))*fall*smooth((width-abs(u))/42)
        active = abs(flow) > .025
        # NumPy 2 promotes arrays combined with float64 scalars. OpenCV
        # requires both single-channel remap coordinates to be float32.
        warped = cv2.remap(frame, (xx-inv[0,1]*flow).astype('f',copy=False),
                           (yy-inv[1,1]*flow).astype('f',copy=False),
                           cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        result = frame.copy()
        result[roi][active] = warped[active]
        mask[roi] = active
        return result, mask


def _nose_step(prev, gray, center, eye):
    # Track the rigid skin around the nose, excluding the lips and chin.
    grid = np.mgrid[-.70:.71:.049,-.345:.25:.049].reshape(2,-1).T
    x,y = grid.T
    use = ((y<.065)&(abs(x)<.42)) | ((abs(x)>.434)&(y>.02)&(abs(x)<.62))
    points = (center + grid[use] @ np.array([eye,[-eye[1],eye[0]]])).astype('f')
    opt = dict(winSize=(17,17),maxLevel=2,criteria=(cv2.TERM_CRITERIA_COUNT|cv2.TERM_CRITERIA_EPS,25,.008))
    dst,ok,err = cv2.calcOpticalFlowPyrLK(prev,gray,points,None,**opt)
    back,valid,_ = cv2.calcOpticalFlowPyrLK(gray,prev,dst,None,**opt)
    good = ((ok.ravel()>0)&(valid.ravel()>0)&(err.ravel()<11)&
            (np.linalg.norm(points-back,axis=1)<.5))
    if good.sum()<18:
        return None
    matrix,inlier = cv2.estimateAffinePartial2D(points[good],dst[good],
                  method=cv2.RANSAC,ransacReprojThreshold=.92,refineIters=6)
    if matrix is None or inlier.sum()<12:
        return None
    return (matrix[:,:2]-np.eye(2))@center+matrix[:,2]


def _chin_edge(img, guide):
    # Measure the lit chin contour at an eye span of 142, as in the studio shot.
    x = np.arange(-34,11)
    cols = int(np.rint(guide[0]))+x
    arc = .009*x*x
    rows = np.rint(guide[1]+6-arc).astype(int)[:,None]+np.arange(-9,10)
    if cols.min()<0 or cols.max()>=img.shape[1] or rows.min()<0 or rows.max()>=img.shape[0]:
        return None
    grad = gaussian_filter1d(img.astype('f'),1.18,axis=0,order=1)
    scores = gaussian_filter1d(grad,1.2,axis=1)[rows,cols[:,None]]
    i = np.arange(len(x))
    peak = scores.argmax(1)
    m = peak.clip(1,17)
    mid = scores[i,m]
    l,r = scores[i,m-1],scores[i,m+1]
    sub = np.clip(.5*(r-l)/np.maximum(.001,2*mid-l-r),-.5,.5)
    line = rows[i,m]+sub+arc
    good = (mid>2.5)&(peak==m)
    if good.sum()<16:
        return None
    good &= abs(line-np.median(line[good]))<3
    if good.sum()<16:
        return None
    return np.median(line[good]), int(good.sum())


def refine_chin(jaw, matrices, points, shift, capture):
    """Measure residual edge vibration after coarse correction. Never move speech."""
    n = len(matrices)
    zeros = np.zeros(n)
    if n<5 or len(jaw.valid)!=n or not all(jaw.valid):
        return zeros
    transform = np.array([cv2.invertAffineTransform(m) for m in matrices])
    def project(p):
        return (transform[:,:,:2] @ p[:,:,None])[:,:,0]+transform[:,:,2]
    nose = project(shift)
    eyes = transform[:,:,0]*200
    track = [nose[0]]
    crops = []
    last = None
    for i,m in enumerate(matrices):
        ok,frame = capture.read()
        if not ok:
            raise ValueError('出镜录像解码不完整。')
        gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        if i:
            step = _nose_step(last,gray,nose[i-1],eyes[i-1])
            if step is None:
                return zeros
            track.append(track[-1]+step)
        last = gray
        new,_ = jaw.apply(frame,m,i)
        # Keep just the working rectangle for the second measurement.
        x,y = np.rint(transform[i] @ np.r_[jaw.centers[i],1.]).astype(int)
        x,y = max(x-135,0),max(y-90,0)
        crops.append((x,y,cv2.cvtColor(new[y:y+180,x:x+270],cv2.COLOR_BGR2GRAY)))
    def smooth(arr,sigma):
        return gaussian_filter1d(arr,sigma,axis=0,mode='nearest')
    center = track+smooth(nose-track,2.2)
    rad = smooth(np.unwrap(np.arctan2(eyes[:,1],eyes[:,0])),1.)
    scale = smooth(np.linalg.norm(eyes,axis=1)/142,1.6)
    c,s = np.cos(rad),np.sin(rad)
    rot = np.stack([c,s,-s,c],axis=1).reshape(n,2,2)/scale[:,None,None]
    chin = project(shift+200*points[:,152])
    trace = []
    for i,(x,y,gray) in enumerate(crops):
        origin = np.array([100.,0.])
        mat = np.column_stack([rot[i],origin+rot[i]@([x,y]-center[i])])
        img = cv2.warpAffine(gray,mat,(200,165),flags=cv2.INTER_CUBIC)
        edge = _chin_edge(img,origin+rot[i]@(chin[i]-center[i]))
        if edge is None:
            return zeros
        trace.append(edge)
    line,confidence = np.array(trace).T
    # Same subpixel limit as the reference. Smooth only the residual edge.
    if jaw.coupled:
        # The edge was measured at a 142 px eye span; drive is in 200 px units.
        line = line - jaw.drive*(142/200)
    delta = (smooth(line,.95)-line)*.72*np.clip((confidence-15)/12,0,1)
    limit = .65/np.linalg.norm(transform[:,:,1],axis=1)
    correction = np.clip(delta*200/142,-limit,limit)
    return np.clip(correction, -9.-jaw.offset, 9.-jaw.offset)
