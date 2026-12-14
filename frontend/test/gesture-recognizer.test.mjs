import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import ts from 'typescript';

const source = await readFile(new URL('../src/vision/GestureRecognizer.ts', import.meta.url), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
}).outputText;
const moduleUrl = `data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`;
const { GestureRecognizer, classifyHandLandmarks } = await import(moduleUrl);

function makeHand({ extended, curled, thumb = 'uncertain', thumbDirection = 'up' }) {
  const points = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.6, z: 0 }));
  points[0] = { x: 0.5, y: 0.9, z: 0 };
  points[9] = { x: 0.45, y: 0.58, z: 0 };

  const chains = [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]];
  const xs = [0.34, 0.45, 0.55, 0.66];
  for (let finger = 0; finger < chains.length; finger += 1) {
    const [mcp, pip, dip, tip] = chains[finger];
    points[mcp] = { x: xs[finger], y: 0.58, z: 0 };
    if (extended.includes(finger)) {
      points[pip] = { x: xs[finger], y: 0.44, z: 0 };
      points[dip] = { x: xs[finger], y: 0.30, z: 0 };
      points[tip] = { x: xs[finger], y: 0.16, z: 0 };
    } else if (curled.includes(finger)) {
      points[pip] = { x: xs[finger], y: 0.44, z: 0 };
      points[dip] = { x: xs[finger], y: 0.53, z: 0 };
      points[tip] = { x: xs[finger], y: 0.65, z: 0 };
    } else {
      points[pip] = { x: xs[finger], y: 0.48, z: 0 };
      points[dip] = { x: xs[finger], y: 0.43, z: 0 };
      points[tip] = { x: xs[finger], y: 0.48, z: 0 };
    }
  }

  points[1] = { x: 0.39, y: 0.77, z: 0 };
  points[2] = { x: 0.34, y: 0.70, z: 0 };
  points[3] = { x: thumb === 'extended' ? 0.18 : 0.37, y: thumb === 'extended' ? 0.62 : 0.66, z: 0 };
  points[4] = {
    x: thumb === 'extended' ? 0.04 : 0.40,
    y: thumb === 'extended' ? thumbDirection === 'down' ? 0.92 : 0.50 : 0.65,
    z: 0
  };
  return points;
}

function rotateAndMirror(points, degrees = 0, mirror = false) {
  const angle = degrees * Math.PI / 180;
  const origin = points[0];
  return points.map(point => {
    const x = point.x - origin.x;
    const y = point.y - origin.y;
    const rotatedX = x * Math.cos(angle) - y * Math.sin(angle);
    const rotatedY = x * Math.sin(angle) + y * Math.cos(angle);
    return {
      x: origin.x + (mirror ? -rotatedX : rotatedX),
      y: origin.y + rotatedY,
      z: point.z
    };
  });
}

function feed(recognizer, hand, count, startAt, confidence = 0.95, interval = 180) {
  return Array.from({ length: count }, (_, index) =>
    recognizer.update(hand ? [hand] : [], confidence, startAt + index * interval)
  );
}

const openHand = makeHand({ extended: [0, 1, 2, 3], curled: [], thumb: 'extended' });
const fourFingers = makeHand({ extended: [0, 1, 2, 3], curled: [], thumb: 'curled' });
const threeFingers = makeHand({ extended: [0, 1, 2], curled: [3], thumb: 'curled' });
const twoFingers = makeHand({ extended: [0, 1], curled: [2, 3], thumb: 'curled' });
const oneFinger = makeHand({ extended: [0], curled: [1, 2, 3], thumb: 'curled' });
const closedHand = makeHand({ extended: [], curled: [0, 1, 2, 3], thumb: 'curled' });
const thumbsUp = makeHand({ extended: [], curled: [0, 1, 2, 3], thumb: 'extended' });
const thumbsDown = makeHand({ extended: [], curled: [0, 1, 2, 3], thumb: 'extended', thumbDirection: 'down' });
const pointingHand = makeHand({ extended: [0], curled: [1, 2, 3], thumb: 'extended' });
const pointRightHand = rotateAndMirror(pointingHand, 90);
const pointLeftHand = rotateAndMirror(pointingHand, -90);
const pinchHand = openHand.map(point => ({ ...point }));
pinchHand[4] = { ...pinchHand[8] };

test('uncertain, low-confidence, and multiple hands never trigger', () => {
  const recognizer = new GestureRecognizer();
  assert.equal(recognizer.update([], null, 0).phase, 'NO_HAND');
  assert.equal(recognizer.update([closedHand, closedHand], 0.95, 200).gesture, 'UNKNOWN');
  assert.equal(classifyHandLandmarks(closedHand, 0.5).gesture, 'UNKNOWN');
  assert.equal(classifyHandLandmarks(openHand, 0.84).gesture, 'UNKNOWN');
  assert.equal(feed(recognizer, closedHand, 8, 1_000, 0.5).some(result => result.triggerUiAction), false);
});

test('static finger poses classify to the requested actions', () => {
  for (const [hand, gesture, action] of [
    [openHand, 'OPEN_PALM', 'OPEN_ANTIGRAVITY'],
    [closedHand, 'CLOSED_FIST', 'OPEN_VSCODE'],
    [oneFinger, 'ONE_FINGER', 'START_VOICE_LISTENING'],
    [twoFingers, 'TWO_FINGERS', 'TAKE_SCREENSHOT'],
    [threeFingers, 'THREE_FINGERS', 'MINIMIZE_WINDOWS'],
    [fourFingers, 'FOUR_FINGERS', 'OPEN_AI_WORKSPACE'],
    [thumbsUp, 'THUMBS_UP', 'STOP_SPEECH'],
    [thumbsDown, 'THUMBS_DOWN', 'CANCEL'],
    [pointingHand, 'POINT', 'SELECT'],
    [pointRightHand, 'POINT_RIGHT', 'NEXT_CHROME_TAB'],
    [pointLeftHand, 'POINT_LEFT', 'PREVIOUS_CHROME_TAB']
  ]) {
    const classification = classifyHandLandmarks(hand, 0.95);
    assert.equal(classification.gesture, gesture);
    assert.equal(classification.action, action);
  }
});

test('a stable fist opens VS Code once and requires a neutral pause before rearming', () => {
  const recognizer = new GestureRecognizer();
  const first = feed(recognizer, closedHand, 5, 0);
  const held = feed(recognizer, closedHand, 14, 900);
  assert.equal(first.filter(result => result.triggerUiAction).length, 1);
  assert.equal(first.at(-1).action, 'OPEN_VSCODE');
  assert.equal(held.some(result => result.triggerUiAction), false);
  assert.equal(feed(recognizer, null, 4, 3_000, null).at(-1).phase, 'NO_HAND');
  assert.equal(feed(recognizer, openHand, 5, 4_000).filter(result => result.triggerUiAction).length, 1);
});

test('a stale camera-frame gap resets the gesture hold timer', () => {
  const recognizer = new GestureRecognizer();
  feed(recognizer, closedHand, 3, 0);
  const afterGap = recognizer.update([closedHand], 0.95, 1_000);
  assert.equal(afterGap.stabilityMs, 0);
  assert.equal(afterGap.triggerUiAction, false);
  assert.equal(feed(recognizer, closedHand, 5, 1_200).filter(result => result.triggerUiAction).length, 1);
});

test('palm orientation change triggers one tab switch after cooldown and neutral rearm', () => {
  const recognizer = new GestureRecognizer();
  const initial = feed(recognizer, openHand, 5, 0);
  assert.equal(initial.filter(result => result.triggerUiAction).length, 1);
  feed(recognizer, null, 4, 1_600, null);
  const turned = feed(recognizer, rotateAndMirror(openHand, 0, true), 5, 2_400);
  const action = turned.find(result => result.triggerUiAction);
  assert.equal(action?.gesture, 'HAND_ROTATION');
  assert.equal(action?.action, 'NEXT_CHROME_TAB');
});

test('a wave is motion-classified as a lock request rather than a static pose', () => {
  const recognizer = new GestureRecognizer();
  const results = [0, 0.2, 0, 0.2, 0].map((offset, index) => {
    const hand = openHand.map(point => ({ ...point, x: point.x + offset }));
    return recognizer.update([hand], 0.95, index * 100);
  });
  const action = results.find(result => result.triggerUiAction);
  assert.equal(action?.gesture, 'HAND_WAVE');
  assert.equal(action?.action, 'LOCK_SCREEN');
});

test('pinching in and out produces volume actions instead of repeating a static pose', () => {
  const pinchIn = new GestureRecognizer();
  const inward = [
    pinchIn.update([openHand], 0.95, 0),
    pinchIn.update([openHand], 0.95, 100),
    pinchIn.update([pinchHand], 0.95, 200),
    pinchIn.update([pinchHand], 0.95, 300)
  ];
  assert.equal(inward.find(result => result.triggerUiAction)?.action, 'VOLUME_DOWN');

  const pinchOut = new GestureRecognizer();
  const outward = [
    pinchOut.update([pinchHand], 0.95, 0),
    pinchOut.update([pinchHand], 0.95, 100),
    pinchOut.update([openHand], 0.95, 200),
    pinchOut.update([openHand], 0.95, 300)
  ];
  assert.equal(outward.find(result => result.triggerUiAction)?.action, 'VOLUME_UP');
});
