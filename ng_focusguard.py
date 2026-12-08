"""NG FocusGuard — context-checked voice insertion with gesture confirmation.

Windows-only prototype.

Global hotkeys (work while another application is focused):
  Ctrl+Alt+Shift+D       start one short dictation
  Ctrl+Alt+Shift+Enter   commit the preview if the original focus is unchanged
  Ctrl+Alt+Shift+X       discard the preview

Gestures while a draft is pending:
  Fist       commit, but only if the original target context still matches
  Open palm  discard

Normal gesture controls when no draft is pending:
  Index finger = move pointer; pinch = left click; two fingers = scroll;
  open palm = pause; fist = resume.

The app uses Google's online speech-recognition endpoint after the user starts
 dictation. It does not intentionally save audio. No transcript is pasted until
 the focus-context check and explicit confirmation both succeed.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import cv2
import mediapipe as mp
import pyautogui
import pyperclip
import speech_recognition as sr
import time
import math
import threading
import queue
import textwrap
from dataclasses import dataclass

if not hasattr(ctypes, "windll"):
    raise SystemExit("NG FocusGuard currently requires Windows.")

# ---------- Windows focus-context fingerprint ----------
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

DWORD = wintypes.DWORD
HWND = wintypes.HWND
LONG = wintypes.LONG
UINT = wintypes.UINT
WPARAM = wintypes.WPARAM
LPARAM = wintypes.LPARAM

class POINT(ctypes.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]

class RECT(ctypes.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]

class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", DWORD), ("flags", DWORD),
        ("hwndActive", HWND), ("hwndFocus", HWND),
        ("hwndCapture", HWND), ("hwndMenuOwner", HWND),
        ("hwndMoveSize", HWND), ("hwndCaret", HWND),
        ("rcCaret", RECT),
    ]

@dataclass(frozen=True)
class FocusSnapshot:
    foreground: int
    focused_control: int
    caret_control: int
    process_id: int
    title: str
    caret_xy: tuple[int, int] | None
    captured_at: float


def _hwnd_int(hwnd) -> int:
    return int(hwnd or 0)


def get_focus_snapshot() -> FocusSnapshot | None:
    fg = user32.GetForegroundWindow()
    if not fg:
        return None
    pid = DWORD(0)
    tid = user32.GetWindowThreadProcessId(HWND(fg), ctypes.byref(pid))
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(GUITHREADINFO)
    got = bool(user32.GetGUIThreadInfo(tid, ctypes.byref(info))) if tid else False
    focus_hwnd = _hwnd_int(info.hwndFocus) if got else 0
    caret_hwnd = _hwnd_int(info.hwndCaret) if got else 0
    if not focus_hwnd:
        focus_hwnd = _hwnd_int(fg)
    caret_xy = None
    if got and caret_hwnd:
        point = POINT(info.rcCaret.left, info.rcCaret.top)
        if user32.ClientToScreen(HWND(caret_hwnd), ctypes.byref(point)):
            caret_xy = (int(point.x), int(point.y))
    title_buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(HWND(fg), title_buf, len(title_buf))
    return FocusSnapshot(
        foreground=_hwnd_int(fg), focused_control=focus_hwnd,
        caret_control=caret_hwnd, process_id=int(pid.value),
        title=title_buf.value[:100], caret_xy=caret_xy, captured_at=time.time()
    )


def compare_focus(expected: FocusSnapshot | None) -> tuple[bool, str]:
    if expected is None:
        return False, "No target field was captured. Click a text field and retry."
    current = get_focus_snapshot()
    if current is None:
        return False, "Windows did not return the current focus information."
    if current.foreground != expected.foreground:
        return False, "Active application changed after dictation started. Draft blocked."
    if current.process_id != expected.process_id:
        return False, "Active process changed. Draft blocked."
    if current.focused_control != expected.focused_control:
        return False, "Focused control changed. Draft blocked."
    # If Windows exposes a caret window for both snapshots, compare it too.
    if expected.caret_control and current.caret_control != expected.caret_control:
        return False, "Caret moved to a different control. Draft blocked."
    # A small tolerance allows the caret's bounding box to vary slightly.
    if expected.caret_xy and current.caret_xy:
        dx = abs(expected.caret_xy[0] - current.caret_xy[0])
        dy = abs(expected.caret_xy[1] - current.caret_xy[1])
        if dx > 12 or dy > 12:
            return False, "Text insertion point changed. Draft blocked."
    return True, "Target context matches the captured focus."

# ---------- Global hotkeys (no administrator privileges requested) ----------
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x4000
HOTKEY_MODS = MOD_ALT | MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT
VK_D, VK_RETURN, VK_X = 0x44, 0x0D, 0x58
HOTKEY_START, HOTKEY_COMMIT, HOTKEY_CANCEL = 1, 2, 3

class MSG(ctypes.Structure):
    _fields_ = [("hwnd", HWND), ("message", UINT), ("wParam", WPARAM),
                ("lParam", LPARAM), ("time", DWORD), ("pt", POINT)]

hotkey_events: queue.Queue[str] = queue.Queue()
hotkey_status = "Registering global shortcuts..."
hotkey_thread_id = 0


def hotkey_loop():
    global hotkey_status, hotkey_thread_id
    hotkey_thread_id = kernel32.GetCurrentThreadId()
    registered = []
    for ident, vk in ((HOTKEY_START, VK_D), (HOTKEY_COMMIT, VK_RETURN), (HOTKEY_CANCEL, VK_X)):
        ok = user32.RegisterHotKey(None, ident, HOTKEY_MODS, vk)
        if ok:
            registered.append(ident)
    if len(registered) == 3:
        hotkey_status = "Global shortcuts ready: Ctrl+Alt+Shift+D / Enter / X"
    else:
        hotkey_status = "Some global shortcuts could not register. They may conflict with another app."
    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            if msg.wParam == HOTKEY_START:
                hotkey_events.put("start")
            elif msg.wParam == HOTKEY_COMMIT:
                hotkey_events.put("commit")
            elif msg.wParam == HOTKEY_CANCEL:
                hotkey_events.put("cancel")
    for ident in registered:
        user32.UnregisterHotKey(None, ident)


def stop_hotkeys():
    if hotkey_thread_id:
        user32.PostThreadMessageW(hotkey_thread_id, WM_QUIT, 0, 0)

# ---------- Gesture + speech pipeline ----------
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.03
SCREEN_W, SCREEN_H = pyautogui.size()
CAM_W, CAM_H = 960, 540
SMOOTHING = 0.25
PINCH_THRESHOLD = 0.045
CLICK_COOLDOWN = 0.70
SCROLL_SENSITIVITY = 3.0

mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(static_image_mode=False, max_num_hands=1,
                        model_complexity=1, min_detection_confidence=0.65,
                        min_tracking_confidence=0.65)
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
if not cap.isOpened():
    cap = cv2.VideoCapture(0)
if not cap.isOpened():
    hands.close()
    raise SystemExit("Could not open webcam. Close other camera apps and retry.")

prev_x = prev_y = None
last_click = 0.0
pinch_was_down = False
paused = False
prev_scroll_y = None
status = "Show one hand"
voice_feedback = False
language = "en-IN"
voice_busy = False
voice_message = "Ready — click a text field, then use the global dictation shortcut."
pending_text = ""
pending_focus: FocusSnapshot | None = None
state_lock = threading.RLock()
speech_queue: queue.Queue[str | None] = queue.Queue()


def log_status(message: str):
    global voice_message
    with state_lock:
        voice_message = message
    print("[NG FocusGuard]", message)


def say(message: str):
    # Optional TTS is intentionally omitted from this focus-safe prototype so
    # speech output cannot change focus or feed back into the microphone.
    return


def finger_extended(lm, tip: int, pip: int) -> bool:
    return lm[tip].y < lm[pip].y


def distance(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def run_dictation(snapshot: FocusSnapshot):
    global voice_busy, pending_text, pending_focus
    recognizer = sr.Recognizer()
    try:
        log_status("Listening (up to 7 seconds). Keep the destination text field focused.")
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.45)
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=7)
        log_status("Recognizing speech online; destination focus is being monitored...")
        transcript = recognizer.recognize_google(audio, language=language).strip()
        if not transcript:
            log_status("No words recognized. Nothing was inserted.")
            return
        ok, reason = compare_focus(snapshot)
        if not ok:
            log_status(reason + " Transcript discarded without insertion.")
            return
        with state_lock:
            pending_text = transcript
            pending_focus = snapshot
        log_status("DRAFT READY — review the words. Fist / global Enter confirms; open palm / global X cancels.")
    except sr.WaitTimeoutError:
        log_status("No speech detected. Press the dictation shortcut to retry.")
    except sr.UnknownValueError:
        log_status("Speech was unclear. Nothing was inserted.")
    except sr.RequestError:
        log_status("Speech service unavailable. Check internet and retry.")
    except Exception as exc:
        log_status(f"Dictation error: {type(exc).__name__}: {exc}")
    finally:
        with state_lock:
            voice_busy = False


def start_dictation():
    global voice_busy
    snapshot = get_focus_snapshot()
    with state_lock:
        if voice_busy or pending_text:
            log_status("A dictation draft is already active. Commit or cancel it first.")
            return
        voice_busy = True
    if snapshot is None:
        with state_lock:
            voice_busy = False
        log_status("Could not read Windows focus. Click a text field and retry.")
        return
    if not snapshot.caret_control and snapshot.focused_control == snapshot.foreground:
        log_status("Focus may not be a text field. Click inside a text box before dictating.")
        # Continue in a reduced-confidence mode, but a user must review before commit.
    with state_lock:
        pending_focus = snapshot
    label = snapshot.title or "Untitled window"
    log_status(f"Captured target: {label} (PID {snapshot.process_id}). Listening...")
    threading.Thread(target=run_dictation, args=(snapshot,), daemon=True).start()


def discard_transcript(reason="Draft discarded by user."):
    global pending_text, pending_focus
    with state_lock:
        pending_text = ""
        pending_focus = None
    log_status(reason + " No text was inserted.")


def commit_transcript():
    global pending_text, pending_focus
    with state_lock:
        text = pending_text
        snapshot = pending_focus
    if not text:
        log_status("There is no pending draft to commit.")
        return
    ok, reason = compare_focus(snapshot)
    if not ok:
        discard_transcript(reason + " Commit blocked.")
        return
    try:
        old_clipboard = pyperclip.paste()
    except Exception:
        old_clipboard = None
    try:
        pyperclip.copy(text)
        time.sleep(0.08)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.25)
        if old_clipboard is not None:
            pyperclip.copy(old_clipboard)
        with state_lock:
            pending_text = ""
            pending_focus = None
        log_status("COMMITTED — text inserted into the same focused control. Previous clipboard restored.")
    except pyautogui.FailSafeException:
        discard_transcript("Emergency mouse failsafe activated.")
        raise
    except Exception as exc:
        discard_transcript(f"Paste failed ({type(exc).__name__}).")


def _rounded_panel(image, x1, y1, x2, y2, color=(20, 31, 50), alpha=0.92, radius=14):
    """Draw a translucent rounded panel using the FocusGuard navy palette."""
    h, w = image.shape[:2]
    x1, x2 = max(0, x1), min(w, x2)
    y1, y2 = max(0, y1), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return
    roi = image[y1:y2, x1:x2]
    layer = roi.copy()
    hh, ww = layer.shape[:2]
    r = max(2, min(radius, hh // 2, ww // 2))
    cv2.rectangle(layer, (r, 0), (ww-r, hh-1), color, -1, cv2.LINE_AA)
    cv2.rectangle(layer, (0, r), (ww-1, hh-r), color, -1, cv2.LINE_AA)
    for cx, cy in ((r, r), (ww-r-1, r), (r, hh-r-1), (ww-r-1, hh-r-1)):
        cv2.circle(layer, (cx, cy), r, color, -1, cv2.LINE_AA)
    cv2.addWeighted(layer, alpha, roi, 1.0-alpha, 0, roi)


def _hud_text(image, text, xy, scale=0.43, color=(235, 245, 255), thickness=1):
    cv2.putText(image, text, xy, cv2.FONT_HERSHEY_SIMPLEX, scale,
                color, thickness, cv2.LINE_AA)


def _draw_hud(frame, state_text, message, draft_text, target_title, busy, is_paused, has_hand):
    """Draw a consistent FocusGuard UI around the live camera feed."""
    h, w = frame.shape[:2]
    navy = (52, 31, 17)       # #111f34 BGR
    navy_deep = (34, 20, 10)   # #0a1422 BGR
    cyan = (243, 229, 108)     # #6ce5f3 BGR
    white = (239, 245, 255)
    muted = (180, 199, 220)
    green = (164, 224, 108)
    amber = (110, 211, 255)
    blue = (255, 156, 124)

    # Top identity and live-state panel.
    _rounded_panel(frame, 12, 12, w-12, 82, navy, 0.91, 16)
    _rounded_panel(frame, 23, 22, 70, 72, cyan, 1.0, 10)
    _hud_text(frame, "NG", (31, 55), 0.56, (24, 17, 6), 2)
    _hud_text(frame, "NG FOCUSGUARD", (84, 42), 0.55, cyan, 2)
    _hud_text(frame, "GESTURE + VOICE  /  CONTEXT VERIFICATION", (85, 63), 0.31, muted, 1)

    if draft_text:
        state_color, state_label = green, "REVIEW DRAFT"
    elif busy:
        state_color, state_label = blue, "LISTENING"
    elif is_paused:
        state_color, state_label = amber, "PAUSED"
    elif has_hand:
        state_color, state_label = green, "HAND TRACKED"
    else:
        state_color, state_label = amber, "SHOW ONE HAND"
    pill_w = max(138, 15 + len(state_label) * 9)
    _rounded_panel(frame, w-pill_w-25, 27, w-24, 65, (64, 44, 29), 0.98, 12)
    cv2.circle(frame, (w-pill_w-10, 46), 5, state_color, -1, cv2.LINE_AA)
    _hud_text(frame, state_label, (w-pill_w+2, 51), 0.34, white, 1)

    # Optional pending transcript card; it remains separate from the camera feed.
    if draft_text:
        card_bottom = min(h-104, 198)
        _rounded_panel(frame, 14, 94, w-14, card_bottom, (54, 43, 19), 0.94, 13)
        _hud_text(frame, "VOICE DRAFT  /  NOT INSERTED YET", (29, 118), 0.34, green, 1)
        wrapped = textwrap.wrap(draft_text, width=max(42, int(w/10)))[:2]
        y = 145
        for line in wrapped:
            _hud_text(frame, line, (29, y), 0.43, white, 1)
            y += 23
        if target_title:
            _hud_text(frame, "TARGET: " + target_title[:78], (29, card_bottom-13), 0.29, muted, 1)

    # Bottom guidance strip using the same design tokens as the launcher and website.
    _rounded_panel(frame, 12, h-79, w-12, h-12, navy_deep, 0.94, 14)
    _hud_text(frame, state_text[:100], (27, h-54), 0.39, cyan, 1)
    _hud_text(frame, "INDEX  MOVE     PINCH  CLICK     TWO FINGERS  SCROLL     PALM  PAUSE     FIST  RESUME",
              (27, h-32), 0.29, muted, 1)
    _hud_text(frame, "Ctrl+Alt+Shift+D Dictate  |  Enter Confirm  |  X Cancel  |  L Language  |  Q Quit  •  Speech is sent online after dictation starts",
              (27, h-17), 0.245, muted, 1)


def draw_lines(frame, lines, y_start, color=(220, 235, 250), scale=0.43):
    y = y_start
    for line in lines:
        cv2.putText(frame, line, (18, y), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, color, 1, cv2.LINE_AA)
        y += 22

threading.Thread(target=hotkey_loop, daemon=True).start()
log_status("Ready. Click a text field in another app before using the global dictation shortcut.")

cv2.namedWindow("NG FocusGuard | Live Interaction Studio", cv2.WINDOW_NORMAL)
cv2.resizeWindow("NG FocusGuard | Live Interaction Studio", 1120, 630)

try:
    while True:
        while not hotkey_events.empty():
            event = hotkey_events.get_nowait()
            if event == "start":
                start_dictation()
            elif event == "commit":
                commit_transcript()
            elif event == "cancel":
                discard_transcript("Draft cancelled with global shortcut.")

        ok, frame = cap.read()
        if not ok:
            log_status("Camera frame unavailable.")
            time.sleep(0.02)
            continue
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = hands.process(rgb)
        status = "No hand detected"
        with state_lock:
            has_pending = bool(pending_text)
            is_busy = voice_busy
            draft = pending_text
            focus_snapshot = pending_focus
            msg = voice_message

        if result.multi_hand_landmarks:
            hand = result.multi_hand_landmarks[0]
            lm = hand.landmark
            mp_draw.draw_landmarks(
                frame, hand, mp_hands.HAND_CONNECTIONS,
                landmark_drawing_spec=mp_draw.DrawingSpec(color=(245, 245, 255), thickness=1, circle_radius=2),
                connection_drawing_spec=mp_draw.DrawingSpec(color=(243, 229, 108), thickness=2, circle_radius=2)
            )
            idx = finger_extended(lm, 8, 6)
            mid = finger_extended(lm, 12, 10)
            ring = finger_extended(lm, 16, 14)
            pinky = finger_extended(lm, 20, 18)
            pinch = distance(lm[4], lm[8]) < PINCH_THRESHOLD
            thumb_open = distance(lm[4], lm[5]) > 0.10
            open_palm = idx and mid and ring and pinky and thumb_open
            fist = not idx and not mid and not ring and not pinky

            if has_pending and open_palm:
                discard_transcript("Draft cancelled by open-palm gesture.")
                status = "DRAFT CANCELLED"
            elif has_pending and fist:
                commit_transcript()
                status = "FIST = guarded commit"
            elif is_busy:
                status = "DICTATING — pointer actions temporarily gated"
            elif open_palm:
                paused = True
                status = "PAUSED — fist to resume"
                pinch_was_down = False
                prev_scroll_y = None
            elif fist:
                paused = False
                status = "RESUMED — index finger to move"
                pinch_was_down = False
                prev_scroll_y = None
            elif paused:
                status = "PAUSED — fist to resume"
            elif has_pending:
                status = "DRAFT READY — use fist to commit or palm to cancel"
            elif pinch:
                status = "Pinch = left click"
                now = time.time()
                if not pinch_was_down and now - last_click > CLICK_COOLDOWN:
                    pyautogui.click()
                    last_click = now
                pinch_was_down = True
                prev_scroll_y = None
            elif idx and mid and not ring and not pinky:
                status = "Two fingers = scroll"
                y = (lm[8].y + lm[12].y) / 2
                if prev_scroll_y is not None:
                    delta = prev_scroll_y - y
                    if abs(delta) > 0.008:
                        pyautogui.scroll(int(delta * 100 * SCROLL_SENSITIVITY))
                prev_scroll_y = y
                pinch_was_down = False
            elif idx and not mid and not ring and not pinky:
                status = "Index = Windows pointer"
                target_x = int((1.0 - lm[8].x) * SCREEN_W)
                target_y = int(lm[8].y * SCREEN_H)
                if prev_x is None:
                    prev_x, prev_y = target_x, target_y
                smooth_x = int(prev_x + (target_x - prev_x) * SMOOTHING)
                smooth_y = int(prev_y + (target_y - prev_y) * SMOOTHING)
                pyautogui.moveTo(max(0, min(SCREEN_W - 1, smooth_x)),
                                 max(0, min(SCREEN_H - 1, smooth_y)), duration=0)
                prev_x, prev_y = smooth_x, smooth_y
                pinch_was_down = False
                prev_scroll_y = None
            else:
                status = "Hand seen — show index, pinch, two fingers, palm or fist"
                pinch_was_down = False
                prev_scroll_y = None
        else:
            pinch_was_down = False
            prev_scroll_y = None

        target_title = focus_snapshot.title if focus_snapshot else ""
        _draw_hud(
            frame=frame,
            state_text=status,
            message=msg,
            draft_text=draft,
            target_title=target_title,
            busy=is_busy,
            is_paused=paused,
            has_hand=bool(result.multi_hand_landmarks),
        )
        cv2.imshow("NG FocusGuard | Live Interaction Studio", frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord('q'), ord('Q')):
            break
        elif key in (27,):
            if has_pending:
                discard_transcript("Draft cancelled with Escape.")
            else:
                break
        elif key in (ord('l'), ord('L')):
            language = "ta-IN" if language == "en-IN" else "en-IN"
            log_status("Recognition language: " + ("Tamil (India)" if language == "ta-IN" else "English (India)"))
except pyautogui.FailSafeException:
    print("PyAutoGUI emergency failsafe activated; stopping.")
finally:
    stop_hotkeys()
    try:
        speech_queue.put(None)
    except Exception:
        pass
    cap.release()
    hands.close()
    cv2.destroyAllWindows()
