export interface LandmarkPoint {
  x: number;
  y: number;
  z?: number;
}

export type GestureLabel =
  | 'NO_HAND'
  | 'OPEN_PALM'
  | 'CLOSED_FIST'
  | 'TURN_RIGHT'
  | 'TURN_LEFT'
  | 'HAND_ROTATION'
  | 'HAND_WAVE'
  | 'ONE_FINGER'
  | 'TWO_FINGERS'
  | 'THREE_FINGERS'
  | 'FOUR_FINGERS'
  | 'PINCH_IN'
  | 'PINCH_OUT'
  | 'THUMBS_UP'
  | 'THUMBS_DOWN'
  | 'POINT'
  | 'POINT_RIGHT'
  | 'POINT_LEFT'
  | 'V_SIGN'
  | 'PINCH'
  | 'PARTIAL'
  | 'UNKNOWN';

export type GestureAction =
  | 'OPEN_ANTIGRAVITY'
  | 'STOP_SPEECH'
  | 'START_VOICE_LISTENING'
  | 'TAKE_SCREENSHOT'
  | 'MINIMIZE_WINDOWS'
  | 'OPEN_AI_WORKSPACE'
  | 'LOCK_SCREEN'
  | 'VOLUME_UP'
  | 'VOLUME_DOWN'
  | 'CLOSE_CHROME_TAB'
  | 'NEXT_CHROME_TAB'
  | 'PREVIOUS_CHROME_TAB'
  | 'OPEN_VSCODE'
  | 'TOGGLE_VOICE_LISTENING'
  | 'TOGGLE_VOICE_OUTPUT'
  | 'SCROLL_UP'
  | 'SCROLL_DOWN'
  | 'SELECT'
  | 'APPROVE'
  | 'CANCEL'
  | 'NONE';

export type GesturePhase =
  | 'NO_HAND'
  | 'OPEN'
  | 'CANDIDATE_CLOSED'
  | 'CLOSED_CONFIRMED'
  | 'ACTION_TRIGGERED'
  | 'COOLDOWN'
  | 'WAITING_FOR_OPEN'
  | 'PARTIAL'
  | 'UNKNOWN';

export interface GestureClassification {
  gesture: GestureLabel;
  action: GestureAction;
  confidence: number | null;
  extendedFingers: number;
  curledFingers: number;
}

export interface GestureState extends GestureClassification {
  phase: GesturePhase;
  stabilityMs: number;
  cooldownRemainingMs: number;
  triggerUiAction: boolean;
}

const MIN_LANDMARK_CONFIDENCE = 0.8;
const MIN_CLASSIFICATION_CONFIDENCE = 0.85;
const MIN_STABLE_FRAMES = 4;
export const GESTURE_HOLD_MS = 650;
const NEUTRAL_RESET_MS = 350;
const ACTION_COOLDOWN_MS = 1_200;
const MAX_TRACKING_GAP_MS = 500;
const MOTION_WINDOW_MS = 900;
const MIN_MOTION_FRAMES = 4;

const fingerChains = [
  [5, 6, 7, 8],
  [9, 10, 11, 12],
  [13, 14, 15, 16],
  [17, 18, 19, 20]
] as const;

type FingerState = 'extended' | 'curled' | 'uncertain';

function distance(first: LandmarkPoint, second: LandmarkPoint): number {
  return Math.hypot(
    first.x - second.x,
    first.y - second.y,
    (first.z || 0) - (second.z || 0)
  );
}

function jointAngle(first: LandmarkPoint, vertex: LandmarkPoint, last: LandmarkPoint): number {
  const firstVector = {
    x: first.x - vertex.x,
    y: first.y - vertex.y,
    z: (first.z || 0) - (vertex.z || 0)
  };
  const lastVector = {
    x: last.x - vertex.x,
    y: last.y - vertex.y,
    z: (last.z || 0) - (vertex.z || 0)
  };
  const magnitude = Math.hypot(firstVector.x, firstVector.y, firstVector.z) *
    Math.hypot(lastVector.x, lastVector.y, lastVector.z);
  if (!Number.isFinite(magnitude) || magnitude < 1e-6) return Number.NaN;
  const cosine = (
    firstVector.x * lastVector.x +
    firstVector.y * lastVector.y +
    firstVector.z * lastVector.z
  ) / magnitude;
  return Math.acos(Math.max(-1, Math.min(1, cosine))) * 180 / Math.PI;
}

function classifyFinger(points: LandmarkPoint[], chain: readonly [number, number, number, number]): FingerState {
  const [mcp, pip, dip, tip] = chain.map(index => points[index]);
  const pipAngle = jointAngle(mcp, pip, dip);
  const dipAngle = jointAngle(pip, dip, tip);
  if (!Number.isFinite(pipAngle) || !Number.isFinite(dipAngle)) return 'uncertain';
  if (pipAngle >= 150 && dipAngle >= 145) return 'extended';
  if (pipAngle <= 132 || dipAngle <= 125) return 'curled';
  return 'uncertain';
}

function classifyThumb(points: LandmarkPoint[], palmScale: number): FingerState {
  const thumbTipToIndexBase = distance(points[4], points[5]) / palmScale;
  const thumbTipToWrist = distance(points[4], points[0]) / palmScale;
  if (!Number.isFinite(thumbTipToIndexBase) || !Number.isFinite(thumbTipToWrist)) return 'uncertain';
  if (thumbTipToIndexBase >= 0.62 && thumbTipToWrist >= 0.72) return 'extended';
  if (thumbTipToIndexBase <= 0.48 && thumbTipToWrist <= 1.05) return 'curled';
  return 'uncertain';
}

function gestureAction(gesture: GestureLabel): GestureAction {
  switch (gesture) {
    case 'OPEN_PALM': return 'OPEN_ANTIGRAVITY';
    case 'CLOSED_FIST': return 'OPEN_VSCODE';
    case 'HAND_ROTATION': return 'NEXT_CHROME_TAB';
    case 'HAND_WAVE': return 'LOCK_SCREEN';
    case 'ONE_FINGER': return 'START_VOICE_LISTENING';
    case 'TWO_FINGERS': return 'TAKE_SCREENSHOT';
    case 'THREE_FINGERS': return 'MINIMIZE_WINDOWS';
    case 'FOUR_FINGERS': return 'OPEN_AI_WORKSPACE';
    case 'PINCH_IN': return 'VOLUME_DOWN';
    case 'PINCH_OUT': return 'VOLUME_UP';
    case 'TURN_RIGHT': return 'NEXT_CHROME_TAB';
    case 'TURN_LEFT': return 'PREVIOUS_CHROME_TAB';
    case 'THUMBS_UP': return 'STOP_SPEECH';
    case 'THUMBS_DOWN': return 'CANCEL';
    case 'POINT': return 'SELECT';
    case 'POINT_RIGHT': return 'NEXT_CHROME_TAB';
    case 'POINT_LEFT': return 'PREVIOUS_CHROME_TAB';
    case 'V_SIGN': return 'TOGGLE_VOICE_OUTPUT';
    case 'PINCH': return 'NONE';
    default: return 'NONE';
  }
}

export function classifyHandLandmarks(
  points: LandmarkPoint[],
  landmarkConfidence: number | null
): GestureClassification {
  const empty = (gesture: GestureLabel, confidence = landmarkConfidence): GestureClassification => ({
    gesture,
    action: gestureAction(gesture),
    confidence,
    extendedFingers: 0,
    curledFingers: 0
  });
  if (landmarkConfidence === null || landmarkConfidence < MIN_LANDMARK_CONFIDENCE || points.length < 21) {
    return empty('UNKNOWN');
  }
  if (points.some(point => !Number.isFinite(point.x) || !Number.isFinite(point.y))) {
    return empty('UNKNOWN');
  }

  const palmScale = distance(points[0], points[9]);
  if (!Number.isFinite(palmScale) || palmScale < 0.015) return empty('UNKNOWN');

  const fingerStates = fingerChains.map(chain => classifyFinger(points, chain));
  const thumbState = classifyThumb(points, palmScale);
  const extendedFingers = fingerStates.filter(state => state === 'extended').length;
  const curledFingers = fingerStates.filter(state => state === 'curled').length;
  const evidenceCount = [...fingerStates, thumbState].filter(state => state !== 'uncertain').length;
  const confidence = landmarkConfidence;
  const classifyAs = (gesture: GestureLabel, action = gestureAction(gesture)): GestureClassification => ({
    gesture,
    action,
    confidence,
    extendedFingers,
    curledFingers
  });

  if (confidence < MIN_CLASSIFICATION_CONFIDENCE || evidenceCount < 3) {
    return classifyAs('UNKNOWN');
  }

  const thumbIndexDistance = distance(points[4], points[8]) / palmScale;
  if (curledFingers <= 2 && Number.isFinite(thumbIndexDistance) && thumbIndexDistance < 0.32) {
    return classifyAs('PINCH');
  }

  if (extendedFingers === 4 && thumbState === 'extended') return classifyAs('OPEN_PALM');
  if (curledFingers === 4 && thumbState === 'curled') return classifyAs('CLOSED_FIST');

  if (curledFingers === 4 && thumbState === 'extended') {
    const thumbVertical = points[4].y - points[2].y;
    if (thumbVertical < -palmScale * 0.2) return classifyAs('THUMBS_UP');
    if (thumbVertical > palmScale * 0.2) return classifyAs('THUMBS_DOWN');
  }

  if (fingerStates[0] === 'extended' && fingerStates.slice(1).every(state => state === 'curled')) {
    const indexHorizontal = points[8].x - points[5].x;
    const indexVertical = points[8].y - points[5].y;
    if (Math.abs(indexHorizontal) > palmScale * 0.55 &&
        Math.abs(indexHorizontal) > Math.abs(indexVertical) * 1.2) {
      return classifyAs(indexHorizontal > 0 ? 'POINT_RIGHT' : 'POINT_LEFT');
    }
    if (thumbState === 'curled') return classifyAs('ONE_FINGER');
    return classifyAs('POINT');
  }

  if (extendedFingers === 4 && thumbState === 'curled') return classifyAs('FOUR_FINGERS');
  if (extendedFingers === 3 && curledFingers === 1 && thumbState === 'curled') return classifyAs('THREE_FINGERS');
  if (extendedFingers === 2 && curledFingers === 2 && thumbState === 'curled') return classifyAs('TWO_FINGERS');
  if (fingerStates[0] === 'extended' && fingerStates[1] === 'extended' &&
      fingerStates[2] === 'curled' && fingerStates[3] === 'curled') return classifyAs('V_SIGN');

  if (fingerStates.every(state => state === 'uncertain')) return classifyAs('UNKNOWN');
  return classifyAs('PARTIAL');
}

function emptyState(gesture: GestureLabel, phase: GesturePhase, remaining = 0): GestureState {
  return {
    gesture,
    action: 'NONE',
    confidence: null,
    extendedFingers: 0,
    curledFingers: 0,
    phase,
    stabilityMs: 0,
    cooldownRemainingMs: remaining,
    triggerUiAction: false
  };
}

function phaseForGesture(gesture: GestureLabel): GesturePhase {
  if (gesture === 'OPEN_PALM') return 'OPEN';
  if (gesture === 'CLOSED_FIST') return 'CLOSED_CONFIRMED';
  if (gesture === 'PARTIAL') return 'PARTIAL';
  if (gesture === 'UNKNOWN') return 'UNKNOWN';
  return 'CANDIDATE_CLOSED';
}

export class GestureRecognizer {
  private candidate: GestureLabel | null = null;
  private candidateStartedAt = 0;
  private candidateFrames = 0;
  private lastCandidateFrameAt = 0;
  private latchedGesture: GestureLabel | null = null;
  private lastActionAt = Number.NEGATIVE_INFINITY;
  private neutralStartedAt: number | null = null;
  private neutralFrames = 0;
  private stableOrientation: number | null = null;
  private orientationCandidate: number | null = null;
  private orientationCandidateFrames = 0;
  private pinchStartedAt: number | null = null;
  private pinchStartDistance = 0;
  private pinchFrames = 0;
  private waveSamples: Array<{ x: number; at: number }> = [];

  update(hands: LandmarkPoint[][], confidence: number | null, now: number): GestureState {
    const cooldownRemainingMs = Math.max(0, ACTION_COOLDOWN_MS - (now - this.lastActionAt));
    if (hands.length !== 1) {
      this.resetCandidate();
      this.resetMotionCandidates();
      this.updateNeutral(now);
      return emptyState(hands.length === 0 ? 'NO_HAND' : 'UNKNOWN',
        cooldownRemainingMs > 0 ? 'COOLDOWN' : this.latchedGesture ? 'WAITING_FOR_OPEN' : 'NO_HAND',
        cooldownRemainingMs);
    }

    if (this.candidate !== null &&
        (now < this.lastCandidateFrameAt || now - this.lastCandidateFrameAt > MAX_TRACKING_GAP_MS)) {
      this.resetCandidate();
      this.resetMotionCandidates();
    }
    const classification = classifyHandLandmarks(hands[0], confidence);
    const { gesture, action } = classification;
    if (gesture === 'UNKNOWN') {
      this.resetCandidate();
      this.resetMotionCandidates();
      this.updateNeutral(now);
      return {
        ...classification,
        phase: cooldownRemainingMs > 0 ? 'COOLDOWN' : this.latchedGesture ? 'WAITING_FOR_OPEN' : phaseForGesture(gesture),
        stabilityMs: 0,
        cooldownRemainingMs,
        triggerUiAction: false
      };
    }

    this.neutralStartedAt = null;
    this.neutralFrames = 0;
    const motionGesture = this.detectMotionGesture(hands[0], gesture, now);
    if (motionGesture && cooldownRemainingMs === 0 && this.latchedGesture === null) {
      return this.triggerAction(classification, motionGesture, gestureAction(motionGesture), now);
    }

    if (action === 'NONE') {
      this.resetCandidate();
      return {
        ...classification,
        phase: cooldownRemainingMs > 0 ? 'COOLDOWN' : this.latchedGesture ? 'WAITING_FOR_OPEN' : phaseForGesture(gesture),
        stabilityMs: 0,
        cooldownRemainingMs,
        triggerUiAction: false
      };
    }

    if (this.candidate !== gesture) {
      this.candidate = gesture;
      this.candidateStartedAt = now;
      this.candidateFrames = 1;
    } else {
      this.candidateFrames += 1;
    }
    this.lastCandidateFrameAt = now;
    const stabilityMs = this.candidateFrames >= MIN_STABLE_FRAMES
      ? Math.max(0, now - this.candidateStartedAt)
      : 0;
    if (cooldownRemainingMs > 0) {
      return { ...classification, phase: 'COOLDOWN', stabilityMs, cooldownRemainingMs, triggerUiAction: false };
    }
    if (this.latchedGesture !== null) {
      return { ...classification, phase: 'WAITING_FOR_OPEN', stabilityMs, cooldownRemainingMs: 0, triggerUiAction: false };
    }

    if (this.candidateFrames < MIN_STABLE_FRAMES || stabilityMs < GESTURE_HOLD_MS) {
      return {
        ...classification,
        phase: phaseForGesture(gesture),
        stabilityMs,
        cooldownRemainingMs: 0,
        triggerUiAction: false
      };
    }

    return this.triggerAction(classification, gesture, action, now, stabilityMs);
  }

  reset(): void {
    this.resetCandidate();
    this.latchedGesture = null;
    this.lastActionAt = Number.NEGATIVE_INFINITY;
    this.neutralStartedAt = null;
    this.neutralFrames = 0;
    this.stableOrientation = null;
    this.resetMotionCandidates();
  }

  private triggerAction(
    classification: GestureClassification,
    gesture: GestureLabel,
    action: GestureAction,
    now: number,
    stabilityMs = 0
  ): GestureState {
    this.lastActionAt = now;
    this.latchedGesture = gesture;
    this.resetCandidate();
    return {
      ...classification,
      gesture,
      action,
      phase: 'ACTION_TRIGGERED',
      stabilityMs,
      cooldownRemainingMs: ACTION_COOLDOWN_MS,
      triggerUiAction: true
    };
  }

  private detectMotionGesture(
    points: LandmarkPoint[],
    gesture: GestureLabel,
    now: number
  ): GestureLabel | null {
    const palmScale = distance(points[0], points[9]);
    if (!Number.isFinite(palmScale) || palmScale < 0.015) {
      this.resetMotionCandidates();
      return null;
    }

    const pinchDistance = distance(points[4], points[8]) / palmScale;
    if (!Number.isFinite(pinchDistance)) {
      this.pinchStartedAt = null;
      this.pinchFrames = 0;
    } else if (this.pinchStartedAt === null || now - this.pinchStartedAt > MOTION_WINDOW_MS) {
      this.pinchStartedAt = now;
      this.pinchStartDistance = pinchDistance;
      this.pinchFrames = 1;
    } else {
      this.pinchFrames += 1;
      if (this.pinchFrames >= MIN_MOTION_FRAMES) {
        if (this.pinchStartDistance >= 0.4 && pinchDistance <= 0.24) return 'PINCH_IN';
        if (this.pinchStartDistance <= 0.24 && pinchDistance >= 0.4) return 'PINCH_OUT';
      }
    }

    if (gesture !== 'OPEN_PALM') {
      this.waveSamples = [];
      this.orientationCandidate = null;
      this.orientationCandidateFrames = 0;
      return null;
    }

    const facing = this.palmFacing(points);
    if (facing !== null) {
      if (this.orientationCandidate === facing) {
        this.orientationCandidateFrames += 1;
      } else {
        this.orientationCandidate = facing;
        this.orientationCandidateFrames = 1;
      }
      if (this.orientationCandidateFrames >= MIN_MOTION_FRAMES) {
        const previousOrientation = this.stableOrientation;
        this.stableOrientation = facing;
        if (previousOrientation !== null && previousOrientation !== facing) return 'HAND_ROTATION';
      }
    }

    const wrist = points[0];
    this.waveSamples = this.waveSamples.filter(sample => now - sample.at <= MOTION_WINDOW_MS);
    this.waveSamples.push({ x: wrist.x, at: now });
    if (this.waveSamples.length > 12) this.waveSamples.shift();
    let reversals = 0;
    let lastDirection = 0;
    let minimumX = Number.POSITIVE_INFINITY;
    let maximumX = Number.NEGATIVE_INFINITY;
    for (let index = 0; index < this.waveSamples.length; index += 1) {
      const sample = this.waveSamples[index];
      minimumX = Math.min(minimumX, sample.x);
      maximumX = Math.max(maximumX, sample.x);
      if (index === 0) continue;
      const delta = sample.x - this.waveSamples[index - 1].x;
      if (Math.abs(delta) < 0.045) continue;
      const direction = Math.sign(delta);
      if (lastDirection !== 0 && direction !== lastDirection) reversals += 1;
      lastDirection = direction;
    }
    if (reversals >= 3 && maximumX - minimumX >= 0.18) {
      this.waveSamples = [];
      return 'HAND_WAVE';
    }
    return null;
  }

  private palmFacing(points: LandmarkPoint[]): number | null {
    const wrist = points[0];
    const indexBase = points[5];
    const pinkyBase = points[17];
    const indexVector = {
      x: indexBase.x - wrist.x,
      y: indexBase.y - wrist.y,
      z: (indexBase.z || 0) - (wrist.z || 0)
    };
    const pinkyVector = {
      x: pinkyBase.x - wrist.x,
      y: pinkyBase.y - wrist.y,
      z: (pinkyBase.z || 0) - (wrist.z || 0)
    };
    const normal = {
      x: indexVector.y * pinkyVector.z - indexVector.z * pinkyVector.y,
      y: indexVector.z * pinkyVector.x - indexVector.x * pinkyVector.z,
      z: indexVector.x * pinkyVector.y - indexVector.y * pinkyVector.x
    };
    const magnitude = Math.hypot(normal.x, normal.y, normal.z);
    if (magnitude < 1e-6 || Math.abs(normal.z / magnitude) < 0.65) return null;
    return Math.sign(normal.z);
  }

  private resetMotionCandidates(): void {
    this.orientationCandidate = null;
    this.orientationCandidateFrames = 0;
    this.pinchStartedAt = null;
    this.pinchStartDistance = 0;
    this.pinchFrames = 0;
    this.waveSamples = [];
  }

  private resetCandidate(): void {
    this.candidate = null;
    this.candidateStartedAt = 0;
    this.candidateFrames = 0;
    this.lastCandidateFrameAt = 0;
  }

  private updateNeutral(now: number): void {
    this.neutralStartedAt ??= now;
    this.neutralFrames += 1;
    if (this.neutralFrames >= MIN_STABLE_FRAMES &&
        now - this.neutralStartedAt >= NEUTRAL_RESET_MS) {
      this.latchedGesture = null;
    }
  }
}
